from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from customer_email_outbox import enqueue_customer_email
from customer_email_outbox_health import get_customer_email_outbox_health
from db.base import Base
from db.models import CustomerEmailOutboxRecord, UserRecord


@pytest.fixture()
def session_factory():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    yield factory
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_outbox_health_returns_aggregate_alerts_without_pii(session_factory):
    now = datetime.now(timezone.utc)
    user_id = uuid.uuid4()
    with session_factory.begin() as db:
        db.add(UserRecord(id=user_id, email_normalized="private@example.test", password_hash="never-log", status="pending_verification", credential_version=1))
        db.flush()
        rows = []
        for n in range(4):
            rows.append(enqueue_customer_email(
                db, user_id=user_id, purpose="email_verification",
                payload={"to": "private@example.test", "subject": "Verify", "text_body": "secret-link"},
                idempotency_key=f"health-test-{n}", active_key_version="e1", keys={"e1": b"e" * 32},
            ))
        db.flush()
        db.execute(update(CustomerEmailOutboxRecord).where(CustomerEmailOutboxRecord.id == rows[0].id).values(
            created_at=now-timedelta(minutes=12), available_at=now-timedelta(seconds=1),
        ))
        db.execute(update(CustomerEmailOutboxRecord).where(CustomerEmailOutboxRecord.id == rows[1].id).values(
            status="in_progress", lease_owner="worker-1", lease_token=uuid.uuid4(), lease_expires_at=now-timedelta(seconds=10),
        ))
        db.execute(update(CustomerEmailOutboxRecord).where(CustomerEmailOutboxRecord.id == rows[2].id).values(
            status="dead_letter", last_error_code="provider_error",
        ))
        db.execute(update(CustomerEmailOutboxRecord).where(CustomerEmailOutboxRecord.id == rows[3].id).values(
            created_at=now-timedelta(minutes=12), available_at=now+timedelta(hours=1),
        ))
    with session_factory() as db:
        result = get_customer_email_outbox_health(db, now=now, pending_sla_seconds=300)
    assert result["pending_count"] == 2
    assert result["due_pending_count"] == 1
    assert result["in_progress_count"] == 1
    assert result["dead_letter_count"] == 1
    assert result["expired_lease_count"] == 1
    assert result["pending_over_sla"] is True
    assert result["oldest_due_pending_age_seconds"] >= 700
    assert set(result["alert_codes"]) == {"pending_backlog_sla_breached", "expired_worker_lease", "dead_letter_present"}
    rendered = repr(result)
    assert "private@example.test" not in rendered and "secret-link" not in rendered and "never-log" not in rendered


def test_outbox_health_empty_queue_is_clean_and_sla_is_bounded(session_factory):
    with session_factory() as db:
        result = get_customer_email_outbox_health(db)
    assert result["pending_count"] == 0
    assert result["due_pending_count"] == 0
    assert result["expired_lease_count"] == 0
    assert result["alert_codes"] == []
    with session_factory() as db:
        with pytest.raises(ValueError):
            get_customer_email_outbox_health(db, pending_sla_seconds=1)


def test_future_retry_does_not_trigger_backlog_sla(session_factory):
    now = datetime.now(timezone.utc)
    user_id = uuid.uuid4()
    with session_factory.begin() as db:
        db.add(UserRecord(id=user_id, email_normalized="scheduled@example.test", password_hash="hash", status="pending_verification", credential_version=1))
        db.flush()
        row = enqueue_customer_email(
            db, user_id=user_id, purpose="email_verification",
            payload={"to": "scheduled@example.test", "subject": "Verify", "text_body": "secret-link"},
            idempotency_key="scheduled-retry", active_key_version="e1", keys={"e1": b"e" * 32},
        )
        db.flush()
        db.execute(update(CustomerEmailOutboxRecord).where(CustomerEmailOutboxRecord.id == row.id).values(
            created_at=now-timedelta(hours=2), available_at=now+timedelta(hours=1),
        ))
    with session_factory() as db:
        result = get_customer_email_outbox_health(db, now=now, pending_sla_seconds=300)
    assert result["pending_count"] == 1
    assert result["due_pending_count"] == 0
    assert result["pending_over_sla"] is False
    assert "pending_backlog_sla_breached" not in result["alert_codes"]
