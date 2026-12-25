"""Docker health probe using the worker's own restricted PostgreSQL identity."""
from __future__ import annotations

from datetime import datetime, timezone
import os

from sqlalchemy import text
from sqlalchemy.engine import make_url

from customer_email_worker_supervisor import resolve_worker_instance_id
from db.session import build_engine

_WORKER_ROLE = "trader_customer_email_worker"
_STALE_AFTER_SECONDS = 180


def worker_is_healthy(env=None, *, now: datetime | None = None) -> bool:
    source = os.environ if env is None else env
    try:
        worker_id = resolve_worker_instance_id(source)
        database_url = source.get("TRADER_CUSTOMER_EMAIL_WORKER_DATABASE_URL", "")
        if not isinstance(database_url, str) or not database_url.strip():
            return False
        parsed = make_url(database_url)
        if not parsed.drivername.startswith("postgresql") or parsed.username != _WORKER_ROLE:
            return False
        engine = build_engine(database_url)
        try:
            with engine.connect() as connection:
                row = connection.execute(
                    text("""
                        SELECT status, last_heartbeat_at
                        FROM customer_worker_heartbeats
                        WHERE worker_id = :worker_id AND worker_name = 'customer_email'
                    """),
                    {"worker_id": worker_id},
                ).mappings().one_or_none()
            if row is None or row["status"] not in {"running", "idle"}:
                return False
            instant = now or datetime.now(timezone.utc)
            if instant.tzinfo is None:
                instant = instant.replace(tzinfo=timezone.utc)
            heartbeat = row["last_heartbeat_at"]
            if heartbeat.tzinfo is None:
                heartbeat = heartbeat.replace(tzinfo=timezone.utc)
            age = (
                instant.astimezone(timezone.utc)
                - heartbeat.astimezone(timezone.utc)
            ).total_seconds()
            return 0 <= age <= _STALE_AFTER_SECONDS
        finally:
            engine.dispose()
    except Exception:
        return False


def main() -> int:
    return 0 if worker_is_healthy() else 1


if __name__ == "__main__":
    raise SystemExit(main())
