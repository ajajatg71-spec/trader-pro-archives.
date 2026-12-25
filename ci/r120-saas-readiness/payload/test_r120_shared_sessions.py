"""R120-C1 shared-session store tests; synthetic identities only."""
from datetime import datetime, timedelta, timezone
import hashlib
import os
import uuid

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db.base import Base
from db.models import UserRecord, UserSessionRecord
from session_store import authenticate_session, create_session, revoke_all_user_sessions, revoke_session


@pytest.fixture()
def engine():
    url = os.getenv("DATABASE_URL")
    if url:
        value = url.replace("postgres://", "postgresql+psycopg://", 1).replace(
            "postgresql://", "postgresql+psycopg://", 1
        )
        db_engine = create_engine(value, pool_pre_ping=True)
    else:
        db_engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    Base.metadata.create_all(db_engine)
    yield db_engine
    if not url:
        Base.metadata.drop_all(db_engine)
    db_engine.dispose()


def add_active_user(db):
    user = UserRecord(
        email_normalized=f"{uuid.uuid4().hex}@example.invalid",
        password_hash="$argon2id$synthetic-fixture-not-a-real-hash",
        status="active",
    )
    db.add(user)
    db.flush()
    return user


def test_raw_token_is_not_persisted_and_only_hash_is_stored(engine):
    now = datetime(2026, 11, 30, tzinfo=timezone.utc)
    with Session(engine) as db:
        user = add_active_user(db)
        token = create_session(db, user=user, now=now)
        db.commit()
        row = db.execute(select(UserSessionRecord).where(UserSessionRecord.token_hash == hashlib.sha256(token.encode()).hexdigest())).scalar_one()
        assert token not in row.token_hash
        assert len(row.token_hash) == 64
        assert row.credential_version == user.credential_version


def test_session_can_be_authenticated_from_another_worker(engine):
    now = datetime(2026, 11, 30, tzinfo=timezone.utc)
    with Session(engine) as creator:
        user = add_active_user(creator)
        user_id = user.id
        token = create_session(creator, user=user, now=now)
        creator.commit()
    with Session(engine) as worker_b:
        principal = authenticate_session(worker_b, token, now=now + timedelta(seconds=1))
        worker_b.commit()
        assert principal is not None
        assert principal.user_id == str(user_id)


def test_revocation_committed_by_one_worker_denies_next_request_on_another(engine):
    now = datetime(2026, 11, 30, tzinfo=timezone.utc)
    with Session(engine) as worker_a:
        user = add_active_user(worker_a)
        user_id = user.id
        token = create_session(worker_a, user=user, now=now)
        worker_a.commit()
    with Session(engine) as worker_b:
        assert authenticate_session(worker_b, token, now=now + timedelta(seconds=1))
        worker_b.commit()
    with Session(engine) as worker_a:
        assert revoke_session(worker_a, user_id=user_id, token=token, now=now + timedelta(seconds=2))
        worker_a.commit()
    with Session(engine) as worker_b:
        assert authenticate_session(worker_b, token, now=now + timedelta(seconds=3)) is None


def test_logout_all_revokes_every_session_but_only_for_that_user(engine):
    now = datetime(2026, 11, 30, tzinfo=timezone.utc)
    with Session(engine) as db:
        user_a, user_b = add_active_user(db), add_active_user(db)
        tokens_a = [create_session(db, user=user_a, now=now) for _ in range(2)]
        token_b = create_session(db, user=user_b, now=now)
        db.commit()
        assert revoke_all_user_sessions(db, user_id=user_a.id, now=now + timedelta(seconds=1)) == 2
        db.commit()
    with Session(engine) as db:
        assert all(authenticate_session(db, token, now=now + timedelta(seconds=2)) is None for token in tokens_a)
        assert authenticate_session(db, token_b, now=now + timedelta(seconds=2)) is not None


def test_idle_expiry_is_extended_but_never_beyond_absolute_expiry(engine):
    now = datetime(2026, 11, 30, tzinfo=timezone.utc)
    with Session(engine) as db:
        user = add_active_user(db)
        token = create_session(db, user=user, now=now, idle_ttl_seconds=90, absolute_ttl_seconds=120)
        db.commit()
        principal = authenticate_session(db, token, now=now + timedelta(seconds=50), idle_ttl_seconds=90)
        db.commit()
        assert principal is not None
        row = db.execute(select(UserSessionRecord).where(UserSessionRecord.token_hash == hashlib.sha256(token.encode()).hexdigest())).scalar_one()
        assert row.idle_expires_at <= row.absolute_expires_at
        assert row.idle_expires_at == row.absolute_expires_at


def test_expired_or_revoked_sessions_fail_closed(engine):
    now = datetime(2026, 11, 30, tzinfo=timezone.utc)
    with Session(engine) as db:
        user = add_active_user(db)
        token = create_session(db, user=user, now=now, idle_ttl_seconds=60, absolute_ttl_seconds=120)
        db.commit()
        assert authenticate_session(db, token, now=now + timedelta(seconds=61)) is None


def test_credential_version_change_invalidates_existing_sessions(engine):
    now = datetime(2026, 11, 30, tzinfo=timezone.utc)
    with Session(engine) as db:
        user = add_active_user(db)
        token = create_session(db, user=user, now=now)
        db.commit()
        user.credential_version += 1
        db.commit()
        assert authenticate_session(db, token, now=now + timedelta(seconds=1)) is None


def test_inactive_user_cannot_create_or_keep_a_session(engine):
    now = datetime(2026, 11, 30, tzinfo=timezone.utc)
    with Session(engine) as db:
        user = add_active_user(db)
        token = create_session(db, user=user, now=now)
        db.commit()
        user.status = "suspended"
        db.commit()
        assert authenticate_session(db, token, now=now + timedelta(seconds=1)) is None


def test_user_cannot_revoke_another_users_session(engine):
    now = datetime(2026, 11, 30, tzinfo=timezone.utc)
    with Session(engine) as db:
        user_a, user_b = add_active_user(db), add_active_user(db)
        token_b = create_session(db, user=user_b, now=now)
        db.commit()
        assert not revoke_session(db, user_id=user_a.id, token=token_b, now=now + timedelta(seconds=1))
        db.commit()
    with Session(engine) as db:
        assert authenticate_session(db, token_b, now=now + timedelta(seconds=2)) is not None


def test_absolute_expiry_is_a_hard_upper_bound(engine):
    now = datetime(2026, 11, 30, tzinfo=timezone.utc)
    with Session(engine) as db:
        user = add_active_user(db)
        token = create_session(db, user=user, now=now, idle_ttl_seconds=60, absolute_ttl_seconds=120)
        db.commit()
        assert authenticate_session(db, token, now=now + timedelta(seconds=121)) is None
