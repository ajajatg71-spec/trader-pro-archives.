"""R238 PostgreSQL concurrency proofs. Runs only against the isolated CI PostgreSQL database."""
from __future__ import annotations

import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from customer_broker_event_intake import receive_customer_broker_event

pytestmark = pytest.mark.skipif(
    not os.getenv("DATABASE_URL", "").startswith("postgresql"),
    reason="requires the isolated PostgreSQL CI database",
)


def _fixture(engine, *, active_job: bool = False):
    owner_id, account_id = uuid.uuid4(), uuid.uuid4()
    order_id = uuid.uuid4().int % 2_000_000_000
    job_id, lease_token = uuid.uuid4(), uuid.uuid4()
    now = datetime.now(timezone.utc)
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO users (id, email_normalized, password_hash, status, email_verified_at)
            VALUES (:id, :email, 'r238-ci-only-hash', 'active', :verified)
        """), {"id": owner_id, "email": f"r238-concurrency-{owner_id}@example.test", "verified": now})
        conn.execute(text("""
            INSERT INTO trading_accounts
              (id, owner_user_id, broker, environment, provider_account_id, display_name, status)
            VALUES (:id, :owner, 'alpaca', 'paper', :provider, :name, 'active')
        """), {"id": account_id, "owner": owner_id, "provider": f"r238-paper-{account_id}",
                "name": f"R238 CI {str(account_id)[:8]}"})
        conn.execute(text("""
            INSERT INTO orders (id, trading_account_id, client_order_id, broker_order_id,
                                symbol, side, quantity, status)
            VALUES (:id, :account, :client, :broker, 'SPY', 'buy', 1, 'new')
        """), {"id": order_id, "account": account_id, "client": f"r238-client-{order_id}",
                "broker": f"r238-broker-{order_id}"})
        if active_job:
            conn.execute(text("""
                INSERT INTO customer_paper_sync_jobs
                  (id, owner_user_id, trading_account_id, status, attempt_count,
                   available_at, created_at, updated_at, lease_owner, lease_token, lease_expires_at)
                VALUES (:id, :owner, :account, 'in_progress', 1,
                        :now, :now, :now, :worker, :token, :expires)
            """), {"id": job_id, "owner": owner_id, "account": account_id, "now": now,
                    "worker": f"r238-race-{owner_id.hex[:12]}", "token": lease_token,
                    "expires": now + timedelta(minutes=5)})
    return owner_id, account_id, order_id, job_id, lease_token


def _event(order_id: int):
    return {
        "event": "order_update",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "order": {
            "id": f"r238-broker-{order_id}",
            "client_order_id": f"r238-client-{order_id}",
            "symbol": "SPY",
            "side": "buy",
            "status": "new",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
    }


def test_r238_postgres_50_concurrent_admissions_are_lossless_and_enqueue_one_sync():
    """50 independent PostgreSQL transactions admit 50 events and one active sync."""
    engine = create_engine(os.environ["DATABASE_URL"], pool_size=60, max_overflow=0, pool_pre_ping=True)
    owner_id, account_id, order_id, _, _ = _fixture(engine)
    barrier = threading.Barrier(50)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)

    def admit(index: int):
        event_id = f"r238-pg16-admission-{uuid.uuid4().hex}-{index}"
        barrier.wait(timeout=20)
        with sessions.begin() as db:
            result = receive_customer_broker_event(
                db, provider_account_id=f"r238-paper-{account_id}",
                event_id=event_id, event=_event(order_id),
            )
        return event_id, result

    try:
        with ThreadPoolExecutor(max_workers=50) as pool:
            outcomes = list(pool.map(admit, range(50)))
        assert all(result["status"] == "awaiting_sync" for _, result in outcomes), outcomes
        with engine.connect() as conn:
            event_rows = conn.execute(text("""
                SELECT count(*), count(DISTINCT event_id), count(*) FILTER (WHERE status='awaiting_sync')
                FROM broker_event_inbox WHERE trading_account_id=:account
                  AND event_id LIKE 'r238-pg16-admission-%'
            """), {"account": account_id}).one()
            active_jobs = conn.execute(text("""
                SELECT count(*), count(DISTINCT id)
                FROM customer_paper_sync_jobs
                WHERE trading_account_id=:account AND status IN ('pending','in_progress')
            """), {"account": account_id}).one()
        assert event_rows == (50, 50, 50), f"50-way admission loss/duplicate detected: {event_rows}"
        assert active_jobs == (1, 1), f"Expected exactly one active sync job: {active_jobs}"
        print("R238_PG16_50_CONCURRENT_ADMISSIONS_PASSED events=50 unique=50 awaiting_sync=50 active_sync_jobs=1")
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM broker_event_quarantine WHERE broker_event_id IN (SELECT id FROM broker_event_inbox WHERE trading_account_id=:account)"), {"account": account_id})
            conn.execute(text("DELETE FROM broker_event_inbox WHERE trading_account_id=:account"), {"account": account_id})
            conn.execute(text("DELETE FROM customer_paper_sync_jobs WHERE trading_account_id=:account"), {"account": account_id})
            conn.execute(text("DELETE FROM orders WHERE trading_account_id=:account"), {"account": account_id})
            # Remove only fixture-generated audit rows before deleting their account.
            # Production foreign-key constraints and application schema are unchanged.
            conn.execute(text("DELETE FROM audit_events WHERE trading_account_id=:account"), {"account": account_id})
            conn.execute(text("DELETE FROM trading_accounts WHERE id=:account"), {"account": account_id})
            conn.execute(text("DELETE FROM users WHERE id=:owner"), {"owner": owner_id})
        engine.dispose()


def test_r238_postgres_event_racing_sync_completion_preserves_followup_sync():
    """A broker event racing the sync terminal transition cannot be stranded."""
    engine = create_engine(os.environ["DATABASE_URL"], pool_size=4, max_overflow=0, pool_pre_ping=True)
    owner_id, account_id, order_id, job_id, _ = _fixture(engine, active_job=True)
    worker = f"r238-race-{owner_id.hex[:12]}"
    barrier = threading.Barrier(2)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)

    def admit_event():
        barrier.wait(timeout=20)
        with sessions.begin() as db:
            return receive_customer_broker_event(
                db, provider_account_id=f"r238-paper-{account_id}",
                event_id=f"r238-pg16-race-{uuid.uuid4().hex}", event=_event(order_id),
            )

    def complete_sync():
        barrier.wait(timeout=20)
        with engine.begin() as conn:
            # This is the same atomic fence used by complete_customer_paper_sync_success:
            # sync_requested wins over succeeded and leaves a fresh pending pass.
            result = conn.execute(text("""
                UPDATE customer_paper_sync_jobs
                SET status = CASE WHEN sync_requested THEN 'pending' ELSE 'succeeded' END,
                    sync_requested = false,
                    lease_owner = NULL, lease_token = NULL, lease_expires_at = NULL,
                    captured_at = CASE WHEN sync_requested THEN NULL ELSE :captured END,
                    positions_saved = CASE WHEN sync_requested THEN NULL ELSE 0 END,
                    orders_seen = CASE WHEN sync_requested THEN NULL ELSE 1 END,
                    fills_seen = CASE WHEN sync_requested THEN NULL ELSE 0 END,
                    updated_at = :captured
                WHERE id=:job AND status='in_progress' AND lease_owner=:worker
            """), {"job": job_id, "worker": worker, "captured": datetime.now(timezone.utc)})
            assert result.rowcount == 1

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_event = pool.submit(admit_event)
            f_complete = pool.submit(complete_sync)
            event_result = f_event.result(timeout=30)
            f_complete.result(timeout=30)
        assert event_result["status"] == "awaiting_sync", event_result
        with engine.connect() as conn:
            event_row = conn.execute(text("""
                SELECT status, sync_job_id FROM broker_event_inbox
                WHERE trading_account_id=:account AND event_id LIKE 'r238-pg16-race-%'
            """), {"account": account_id}).one()
            job_rows = conn.execute(text("""
                SELECT id, status, sync_requested FROM customer_paper_sync_jobs
                WHERE trading_account_id=:account AND status IN ('pending','in_progress')
            """), {"account": account_id}).all()
        assert len(job_rows) == 1, f"Expected one follow-up sync job, got {job_rows}"
        assert job_rows[0].status == "pending" and job_rows[0].sync_requested is False, job_rows
        assert str(event_row.sync_job_id) == str(job_rows[0].id), (event_row, job_rows)
        assert event_row.status == "awaiting_sync", event_row
        print("R238_PG16_EVENT_SYNC_COMPLETION_RACE_PASSED event=awaiting_sync followup_job=pending exactly_one_active_job=1")
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM broker_event_quarantine WHERE broker_event_id IN (SELECT id FROM broker_event_inbox WHERE trading_account_id=:account)"), {"account": account_id})
            conn.execute(text("DELETE FROM broker_event_inbox WHERE trading_account_id=:account"), {"account": account_id})
            conn.execute(text("DELETE FROM customer_paper_sync_jobs WHERE trading_account_id=:account"), {"account": account_id})
            conn.execute(text("DELETE FROM orders WHERE trading_account_id=:account"), {"account": account_id})
            # Remove only fixture-generated audit rows before deleting their account.
            # Production foreign-key constraints and application schema are unchanged.
            conn.execute(text("DELETE FROM audit_events WHERE trading_account_id=:account"), {"account": account_id})
            conn.execute(text("DELETE FROM trading_accounts WHERE id=:account"), {"account": account_id})
            conn.execute(text("DELETE FROM users WHERE id=:owner"), {"owner": owner_id})
        engine.dispose()
