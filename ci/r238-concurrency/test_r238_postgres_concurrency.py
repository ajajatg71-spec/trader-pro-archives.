"""R238 PostgreSQL concurrency proofs. Runs only against the isolated CI PostgreSQL database."""
from __future__ import annotations

import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from customer_broker_event_intake import receive_customer_broker_event
from customer_paper_sync_queue import (
    claim_customer_paper_sync_jobs,
    complete_customer_paper_sync_success,
    record_customer_paper_worker_heartbeat,
)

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
            # Start from a real pending queue row. The production claim function
            # must establish the lease under the dedicated worker DB role; a
            # hand-written in_progress row bypasses the RLS/lease acquisition path.
            conn.execute(text("""
                INSERT INTO customer_paper_sync_jobs
                  (id, owner_user_id, trading_account_id, status, attempt_count,
                   available_at, created_at, updated_at)
                VALUES (:id, :owner, :account, 'pending', 0, :now, :now, :now)
            """), {"id": job_id, "owner": owner_id, "account": account_id, "now": now})
    if active_job:
        worker = f"r238-race-{owner_id.hex[:12]}"
        with sessionmaker(bind=engine, expire_on_commit=False).begin() as db:
            # The worker RLS policy requires a registered heartbeat for this
            # process identity before it may claim or mutate queue rows.
            record_customer_paper_worker_heartbeat(
                db, worker_id=worker, status="running", now=now,
            )
            claims = claim_customer_paper_sync_jobs(
                db, worker_id=worker, limit=1, lease_seconds=300, now=now,
            )
        assert len(claims) == 1, f"Production worker claim did not claim fixture job: {claims}"
        job_id, lease_token = claims[0].id, claims[0].lease_token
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
        event_id = f"r238-admission-{uuid.uuid4().hex}-{index}"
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
                  AND event_id LIKE 'r238-admission-%'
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
    owner_id, account_id, order_id, job_id, lease_token = _fixture(engine, active_job=True)
    worker = f"r238-race-{owner_id.hex[:12]}"
    barrier = threading.Barrier(2)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)

    def admit_event():
        barrier.wait(timeout=20)
        with sessions.begin() as db:
            return receive_customer_broker_event(
                db, provider_account_id=f"r238-paper-{account_id}",
                event_id=f"r238-race-{uuid.uuid4().hex}", event=_event(order_id),
            )

    def complete_sync():
        barrier.wait(timeout=20)
        with sessions.begin() as db:
            # Exercise the production completion function, including its lease-token
            # fence and atomic sync_requested -> pending transition.
            complete_customer_paper_sync_success(
                db,
                job_id=job_id,
                worker_id=worker,
                lease_token=lease_token,
                trading_account_id=account_id,
                captured_at=datetime.now(timezone.utc),
                positions_saved=0,
                orders_seen=1,
                fills_seen=0,
                now=datetime.now(timezone.utc),
            )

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
                WHERE trading_account_id=:account AND event_id LIKE 'r238-race-%'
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
