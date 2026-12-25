"""Fail-closed persistence contract for R217 customer Paper snapshots."""
from __future__ import annotations

from datetime import datetime, timezone
import tempfile
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, select, func

from db.base import Base
from db.models import (
    AccountSnapshotRecord, AuditEventRecord, PositionSnapshotRecord,
    TradingAccountRecord, UserRecord,
)
from db.order_repository import OrderRepository, OrderRepositoryError
from db.session import build_session_factory


@pytest.fixture()
def customer_repo():
    tmp = tempfile.TemporaryDirectory()
    engine = create_engine(f"sqlite:///{Path(tmp.name) / 'r217.db'}")
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    try:
        yield OrderRepository(sessions), sessions
    finally:
        engine.dispose()
        tmp.cleanup()


def add_account(sessions, provider_account_id="paper-provider-001", status="active"):
    owner_id, account_id = uuid.uuid4(), uuid.uuid4()
    with sessions.begin() as db:
        db.add(UserRecord(
            id=owner_id, email_normalized=f"{owner_id}@example.test",
            password_hash="test-only-password-hash", status="active",
            email_verified_at=datetime.now(timezone.utc),
        ))
        db.flush()
        db.add(TradingAccountRecord(
            id=account_id, owner_user_id=owner_id, broker="alpaca",
            environment="paper", provider_account_id=provider_account_id,
            display_name="Paper test account", status=status,
        ))
    return account_id


def valid_account(provider_account_id="paper-provider-001"):
    return {"id": provider_account_id, "equity": "10000.25",
            "cash": "5500.00", "buying_power": "11000.00"}


def test_customer_snapshot_persists_scope_on_all_rows(customer_repo):
    repo, sessions = customer_repo
    account_id = add_account(sessions)
    repo.record_customer_reconciliation_snapshot(
        trading_account_id=account_id, account=valid_account(),
        positions=[{"symbol": "aapl", "qty": "2", "market_value": "400.50",
                    "avg_entry_price": "190.00", "unrealized_pl": "20.50"}],
        captured_at=datetime(2026, 12, 14, 20, 0, tzinfo=timezone.utc),
    )
    with sessions() as db:
        snapshot = db.scalar(select(AccountSnapshotRecord))
        position = db.scalar(select(PositionSnapshotRecord))
        audit = db.scalar(select(AuditEventRecord).where(
            AuditEventRecord.event_type == "customer_paper_snapshot"))
        assert snapshot.trading_account_id == position.trading_account_id == account_id
        assert position.symbol == "AAPL" and snapshot.source == position.source == "paper"
        assert audit.trading_account_id == account_id
        assert audit.details["provider_account_id_verified"] is True


def test_customer_snapshot_rejects_missing_inactive_or_mismatched_account(customer_repo):
    repo, sessions = customer_repo
    account_id = add_account(sessions)
    with pytest.raises(OrderRepositoryError):
        repo.record_customer_reconciliation_snapshot(
            trading_account_id=uuid.uuid4(), account=valid_account(), positions=[])
    with pytest.raises(OrderRepositoryError):
        repo.record_customer_reconciliation_snapshot(
            trading_account_id=account_id, account=valid_account("another-provider-id"), positions=[])
    with sessions.begin() as db:
        db.get(TradingAccountRecord, account_id).status = "suspended"
    with pytest.raises(OrderRepositoryError):
        repo.record_customer_reconciliation_snapshot(
            trading_account_id=account_id, account=valid_account(), positions=[])
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(AccountSnapshotRecord)) == 0
        assert db.scalar(select(func.count()).select_from(PositionSnapshotRecord)) == 0
        assert db.scalar(select(func.count()).select_from(AuditEventRecord)) == 0


def test_customer_snapshot_requires_explicit_uuid_and_aware_timestamp(customer_repo):
    repo, sessions = customer_repo
    account_id = add_account(sessions)
    with pytest.raises(OrderRepositoryError):
        repo.record_customer_reconciliation_snapshot(
            trading_account_id=str(account_id), account=valid_account(), positions=[])
    with pytest.raises(OrderRepositoryError):
        repo.record_customer_reconciliation_snapshot(
            trading_account_id=account_id, account=valid_account(), positions=[],
            captured_at=datetime(2026, 12, 14, 20, 0))


def test_two_customer_snapshots_remain_scoped_and_disjoint(customer_repo):
    repo, sessions = customer_repo
    first_id = add_account(sessions, provider_account_id="provider-A")
    second_id = add_account(sessions, provider_account_id="provider-B")
    repo.record_customer_reconciliation_snapshot(
        trading_account_id=first_id, account=valid_account("provider-A"),
        positions=[{"symbol": "AAPL", "qty": "2", "market_value": "400"}])
    repo.record_customer_reconciliation_snapshot(
        trading_account_id=second_id, account=valid_account("provider-B"),
        positions=[{"symbol": "MSFT", "qty": "3", "market_value": "900"}])
    with sessions() as db:
        accounts = db.scalars(select(AccountSnapshotRecord)).all()
        positions = db.scalars(select(PositionSnapshotRecord)).all()
        assert {row.trading_account_id for row in accounts} == {first_id, second_id}
        assert {row.trading_account_id: row.symbol for row in positions} == {
            first_id: "AAPL", second_id: "MSFT"}


def test_customer_snapshot_rolls_back_all_rows_on_write_failure(customer_repo):
    repo, sessions = customer_repo
    account_id = add_account(sessions)

    def fail_position_flush(session, flush_context, instances):
        if any(isinstance(obj, PositionSnapshotRecord) for obj in session.new):
            raise RuntimeError("injected R217 position flush failure")

    event.listen(sessions.class_, "before_flush", fail_position_flush)
    try:
        with pytest.raises(OrderRepositoryError, match="Snapshot client de réconciliation non persisté"):
            repo.record_customer_reconciliation_snapshot(
                trading_account_id=account_id, account=valid_account(),
                positions=[{"symbol": "AAPL", "qty": "2", "market_value": "400"}])
    finally:
        event.remove(sessions.class_, "before_flush", fail_position_flush)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(AccountSnapshotRecord)) == 0
        assert db.scalar(select(func.count()).select_from(PositionSnapshotRecord)) == 0
        assert db.scalar(select(func.count()).select_from(AuditEventRecord)) == 0
