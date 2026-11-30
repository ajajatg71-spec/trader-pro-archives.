"""PostgreSQL-backed opaque customer sessions for the R120 SaaS boundary.

This module is deliberately not wired into the legacy shared-password app yet.
Callers own the SQLAlchemy transaction and must commit mutations.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import secrets

from sqlalchemy import case, exists, select, update
from sqlalchemy.orm import Session

from db.models import UserRecord, UserSessionRecord

DEFAULT_IDLE_TTL_SECONDS = 30 * 60
DEFAULT_ABSOLUTE_TTL_SECONDS = 12 * 60 * 60


@dataclass(frozen=True)
class SessionPrincipal:
    user_id: str
    session_id: str
    credential_version: int


def _utc(value: datetime | None = None) -> datetime:
    value = value or datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(
    db: Session,
    *,
    user: UserRecord,
    now: datetime | None = None,
    idle_ttl_seconds: int = DEFAULT_IDLE_TTL_SECONDS,
    absolute_ttl_seconds: int = DEFAULT_ABSOLUTE_TTL_SECONDS,
) -> str:
    """Create a random opaque session; return the raw token exactly once."""
    persisted_user = db.execute(
        select(UserRecord).where(UserRecord.id == user.id, UserRecord.status == "active")
    ).scalar_one_or_none()
    if persisted_user is None:
        raise ValueError("Only active users can receive sessions")
    if idle_ttl_seconds < 60 or absolute_ttl_seconds < idle_ttl_seconds:
        raise ValueError("Invalid session lifetime policy")
    issued = _utc(now)
    absolute_expiry = issued + timedelta(seconds=absolute_ttl_seconds)
    token = secrets.token_urlsafe(32)
    row = UserSessionRecord(
        user_id=user.id,
        token_hash=_token_hash(token),
        credential_version=persisted_user.credential_version,
        created_at=issued,
        last_seen_at=issued,
        idle_expires_at=min(issued + timedelta(seconds=idle_ttl_seconds), absolute_expiry),
        absolute_expires_at=absolute_expiry,
    )
    db.add(row)
    db.flush()
    return token


def authenticate_session(
    db: Session,
    token: str | None,
    *,
    now: datetime | None = None,
    idle_ttl_seconds: int = DEFAULT_IDLE_TTL_SECONDS,
) -> SessionPrincipal | None:
    """Validate and atomically touch a session against current user state.

    The conditional UPDATE re-checks revocation, expiry, user status and
    credential_version in the database. A different worker therefore sees a
    committed logout/revoke on its next request.
    """
    if not token or len(token) > 256 or idle_ttl_seconds < 60:
        return None
    instant = _utc(now)
    token_digest = _token_hash(token)
    row = db.execute(
        select(UserSessionRecord).where(UserSessionRecord.token_hash == token_digest)
    ).scalar_one_or_none()
    if row is None:
        return None
    proposed_idle = instant + timedelta(seconds=idle_ttl_seconds)
    next_idle = case(
        (UserSessionRecord.absolute_expires_at < proposed_idle, UserSessionRecord.absolute_expires_at),
        else_=proposed_idle,
    )
    valid_user = exists(
        select(UserRecord.id).where(
            UserRecord.id == UserSessionRecord.user_id,
            UserRecord.status == "active",
            UserRecord.credential_version == UserSessionRecord.credential_version,
        )
    )
    result = db.execute(
        update(UserSessionRecord)
        .where(
            UserSessionRecord.id == row.id,
            UserSessionRecord.revoked_at.is_(None),
            UserSessionRecord.idle_expires_at > instant,
            UserSessionRecord.absolute_expires_at > instant,
            valid_user,
        )
        .values(last_seen_at=instant, idle_expires_at=next_idle)
    )
    if result.rowcount != 1:
        return None
    return SessionPrincipal(
        user_id=str(row.user_id),
        session_id=str(row.id),
        credential_version=row.credential_version,
    )


def revoke_session(
    db: Session,
    *,
    user_id,
    token: str,
    now: datetime | None = None,
    reason: str = "logout",
) -> bool:
    if not token:
        return False
    result = db.execute(
        update(UserSessionRecord)
        .where(
            UserSessionRecord.user_id == user_id,
            UserSessionRecord.token_hash == _token_hash(token),
            UserSessionRecord.revoked_at.is_(None),
        )
        .values(revoked_at=_utc(now), revoke_reason=reason[:48])
    )
    return result.rowcount == 1


def revoke_all_user_sessions(
    db: Session,
    *,
    user_id,
    now: datetime | None = None,
    reason: str = "logout_all",
) -> int:
    result = db.execute(
        update(UserSessionRecord)
        .where(
            UserSessionRecord.user_id == user_id,
            UserSessionRecord.revoked_at.is_(None),
        )
        .values(revoked_at=_utc(now), revoke_reason=reason[:48])
    )
    return int(result.rowcount or 0)
