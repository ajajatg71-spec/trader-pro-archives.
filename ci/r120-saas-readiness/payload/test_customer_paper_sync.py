"""Tests for the isolated, account-scoped, read-only customer Paper sync."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import tempfile
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select, func

from db.base import Base
from db.models import (
    AccountSnapshotRecord, AuditEventRecord, FillRecord, OrderRecord,
    PositionSnapshotRecord, TradingAccountRecord, UserRecord,
)
from db.session import build_session_factory
from customer_broker_credentials import CustomerBrokerCredentialError, ResolvedAlpacaPaperCredential
from customer_paper_sync import CustomerPaperReadOnlySyncService, CustomerPaperSyncError


class FakeCredentials:
    def __init__(self, account_ids):
        self.account_ids = account_ids
        self.resolved = []

    def resolve(self, *, trading_account_id):
        provider_id = self.account_ids[trading_account_id]
        value = ResolvedAlpacaPaperCredential(
            trading_account_id=trading_account_id,
            provider_account_id=provider_id,
            api_key_id=f"PK-{str(trading_account_id)[:8]}",
            api_secret_key="TEST-SECRET-KEY-ONLY",
        )
        self.resolved.append(trading_account_id)
        return value


class FakePaperHttp:
    def __init__(self, provider_id, *, positions=None, orders=None, fills=None, account_id_override=None):
        self.provider_id = provider_id
        self.positions_payload = positions if positions is not None else [{
            "symbol": "AAPL", "qty": "2", "market_value": "400.50",
            "avg_entry_price": "190.00", "unrealized_pl": "20.50",
        }]
        self.orders_payload = orders if orders is not None else [{
            "id": f"provider-order-{provider_id}", "client_order_id": "same-client-id-in-two-accounts",
            "symbol": "AAPL", "side": "buy", "status": "new", "qty": "2",
            "notional": None, "submitted_at": "2026-12-14T20:00:00Z",
        }]
        self.fills_payload = fills if fills is not None else [{
            "id": f"provider-fill-{provider_id}",
            "order_id": f"provider-order-{provider_id}",
            "symbol": "AAPL", "side": "buy", "qty": "2", "price": "190.00",
            "transaction_time": "2026-12-14T20:01:00Z", "fee": "0.01",
        }]
        self.account_id_override = account_id_override
        self.calls = []

    def __call__(self, url, *, headers, params, timeout, allow_redirects):
        self.calls.append((url, headers, params, allow_redirects))
        assert url.startswith("https://paper-api.alpaca.markets/")
        assert allow_redirects is False
        assert headers["APCA-API-KEY-ID"].startswith("PK-")
        if url.endswith("/v2/account"):
            return SimpleNamespace(status_code=200, json=lambda: {
                "id": self.account_id_override or self.provider_id,
                "status": "ACTIVE", "account_blocked": False,
                "trading_blocked": False, "trade_suspended_by_user": False,
                "equity": "10000.25", "cash": "5500.00", "buying_power": "11000.00",
            })
        if url.endswith("/v2/positions"):
            return SimpleNamespace(status_code=200, json=lambda: self.positions_payload)
        if url.endswith("/v2/orders"):
            return SimpleNamespace(status_code=200, json=lambda: self.orders_payload)
        if url.endswith("/v2/account/activities/FILL"):
            return SimpleNamespace(status_code=200, json=lambda: self.fills_payload)
        raise AssertionError(f"unexpected URL: {url}")


@pytest.fixture()
def fixture():
    tmp = tempfile.TemporaryDirectory()
    engine = create_engine(f"sqlite:///{Path(tmp.name) / 'r217-sync.db'}")
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    accounts = {}
    with sessions.begin() as db:
        for suffix, provider_id in (("one", "paper-provider-001"), ("two", "paper-provider-002")):
            owner_id, account_id = uuid.uuid4(), uuid.uuid4()
            db.add(UserRecord(
                id=owner_id, email_normalized=f"{suffix}-{owner_id}@example.test",
                password_hash="test-only-password-hash", status="active",
                email_verified_at=datetime.now(timezone.utc),
            ))
            db.add(TradingAccountRecord(
                id=account_id, owner_user_id=owner_id, broker="alpaca",
                environment="paper", provider_account_id=provider_id,
                display_name=f"Paper {suffix}", status="active",
            ))
            accounts[account_id] = provider_id
    credentials = FakeCredentials(accounts)
    try:
        yield sessions, credentials, list(accounts)
    finally:
        engine.dispose()
        tmp.cleanup()


def test_sync_persists_account_positions_and_orders_in_account_scope(fixture):
    sessions, credentials, (first_id, second_id) = fixture
    first_http = FakePaperHttp("paper-provider-001")
    second_http = FakePaperHttp("paper-provider-002")
    first = CustomerPaperReadOnlySyncService(
        session_factory=sessions, credential_service=credentials, request_get=first_http)
    second = CustomerPaperReadOnlySyncService(
        session_factory=sessions, credential_service=credentials, request_get=second_http)
    first_result = first.sync_account(trading_account_id=first_id)
    second_result = second.sync_account(trading_account_id=second_id)
    assert first_result["positions_saved"] == second_result["positions_saved"] == 1
    assert first_result["orders_seen"] == second_result["orders_seen"] == 1
    assert first_result["fills_synced"] is True
    assert first_result["reconciliation_complete"] is False
    assert len(first_http.calls) == len(second_http.calls) == 4
    with sessions() as db:
        snapshots = db.scalars(select(AccountSnapshotRecord)).all()
        positions = db.scalars(select(PositionSnapshotRecord)).all()
        orders = db.scalars(select(OrderRecord)).all()
        fills = db.scalars(select(FillRecord)).all()
        audits = db.scalars(select(AuditEventRecord).where(
            AuditEventRecord.event_type == "customer_paper_sync_completed")).all()
        assert {row.trading_account_id for row in snapshots} == {first_id, second_id}
        assert {row.trading_account_id for row in positions} == {first_id, second_id}
        assert {row.trading_account_id for row in orders} == {first_id, second_id}
        assert {row.trading_account_id for row in fills} == {first_id, second_id}
        assert len({row.broker_fill_id for row in fills}) == 2
        assert len({row.client_order_id for row in orders}) == 2
        assert len({row.broker_order_id for row in orders}) == 2
        assert all("same-client-id-in-two-accounts" not in row.client_order_id for row in orders)
        assert {row.trading_account_id for row in audits} == {first_id, second_id}


def test_sync_refuses_provider_identity_change_without_writes(fixture):
    sessions, credentials, (account_id, _) = fixture
    http = FakePaperHttp("paper-provider-001", account_id_override="wrong-provider")
    service = CustomerPaperReadOnlySyncService(
        session_factory=sessions, credential_service=credentials, request_get=http)
    with pytest.raises(CustomerBrokerCredentialError):
        service.sync_account(trading_account_id=account_id)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(AccountSnapshotRecord)) == 0
        assert db.scalar(select(func.count()).select_from(OrderRecord)) == 0
        assert db.scalar(select(func.count()).select_from(FillRecord)) == 0


def test_sync_validates_all_orders_before_transaction(fixture):
    sessions, credentials, (account_id, _) = fixture
    bad_orders = [{
        "id": "provider-order-bad", "symbol": "AAPL", "side": "buy",
        "status": "mystery", "qty": "1", "submitted_at": "2026-12-14T20:00:00Z",
    }]
    http = FakePaperHttp("paper-provider-001", orders=bad_orders)
    service = CustomerPaperReadOnlySyncService(
        session_factory=sessions, credential_service=credentials, request_get=http)
    with pytest.raises(CustomerPaperSyncError):
        service.sync_account(trading_account_id=account_id)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(AccountSnapshotRecord)) == 0
        assert db.scalar(select(func.count()).select_from(PositionSnapshotRecord)) == 0
        assert db.scalar(select(func.count()).select_from(OrderRecord)) == 0
        assert db.scalar(select(func.count()).select_from(FillRecord)) == 0


def test_sync_rejects_order_history_that_reaches_safety_limit(fixture):
    sessions, credentials, (account_id, _) = fixture
    orders = [{
        "id": f"provider-order-{i}", "symbol": "AAPL", "side": "buy",
        "status": "new", "qty": "1", "submitted_at": "2026-12-14T20:00:00Z",
    } for i in range(2)]
    http = FakePaperHttp("paper-provider-001", orders=orders)
    service = CustomerPaperReadOnlySyncService(
        session_factory=sessions, credential_service=credentials, request_get=http, order_limit=2)
    with pytest.raises(CustomerPaperSyncError, match="truncated"):
        service.sync_account(trading_account_id=account_id)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(AccountSnapshotRecord)) == 0
        assert db.scalar(select(func.count()).select_from(OrderRecord)) == 0
        assert db.scalar(select(func.count()).select_from(FillRecord)) == 0


def test_sync_is_idempotent_for_orders_and_does_not_duplicate_snapshots_on_error(fixture):
    sessions, credentials, (account_id, _) = fixture
    http = FakePaperHttp("paper-provider-001")
    service = CustomerPaperReadOnlySyncService(
        session_factory=sessions, credential_service=credentials, request_get=http)
    service.sync_account(trading_account_id=account_id)
    service.sync_account(trading_account_id=account_id)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(AccountSnapshotRecord)) == 2
        assert db.scalar(select(func.count()).select_from(PositionSnapshotRecord)) == 2
        assert db.scalar(select(func.count()).select_from(OrderRecord)) == 1
        assert db.scalar(select(func.count()).select_from(FillRecord)) == 1


def test_sync_rejects_cross_tenant_reuse_of_existing_broker_order_id_atomically(fixture):
    sessions, credentials, (first_id, second_id) = fixture
    first_http = FakePaperHttp("paper-provider-001")
    CustomerPaperReadOnlySyncService(
        session_factory=sessions, credential_service=credentials,
        request_get=first_http).sync_account(trading_account_id=first_id)
    second_http = FakePaperHttp("paper-provider-002", orders=[{
        "id": "provider-order-paper-provider-001", "symbol": "MSFT", "side": "buy",
        "status": "new", "qty": "1", "submitted_at": "2026-12-14T20:00:00Z",
    }])
    with pytest.raises(CustomerPaperSyncError, match="another customer"):
        CustomerPaperReadOnlySyncService(
            session_factory=sessions, credential_service=credentials,
            request_get=second_http).sync_account(trading_account_id=second_id)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(AccountSnapshotRecord)) == 1
        assert db.scalar(select(func.count()).select_from(OrderRecord)) == 1
        assert db.scalar(select(func.count()).select_from(FillRecord)) == 1
        assert db.scalar(select(func.count()).select_from(PositionSnapshotRecord)) == 1


def test_sync_rejects_fill_without_account_scoped_parent_order_atomically(fixture):
    sessions, credentials, (account_id, _) = fixture
    fills = [{
        "id": "provider-fill-orphan", "order_id": "missing-order", "symbol": "AAPL",
        "side": "buy", "qty": "1", "price": "100", "transaction_time": "2026-12-14T20:01:00Z",
    }]
    http = FakePaperHttp("paper-provider-001", fills=fills)
    service = CustomerPaperReadOnlySyncService(
        session_factory=sessions, credential_service=credentials, request_get=http)
    with pytest.raises(CustomerPaperSyncError, match="parent order"):
        service.sync_account(trading_account_id=account_id)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(AccountSnapshotRecord)) == 0
        assert db.scalar(select(func.count()).select_from(PositionSnapshotRecord)) == 0
        assert db.scalar(select(func.count()).select_from(OrderRecord)) == 0
        assert db.scalar(select(func.count()).select_from(FillRecord)) == 0


def test_sync_is_idempotent_for_fills_and_keeps_account_scope(fixture):
    sessions, credentials, (first_id, _) = fixture
    http = FakePaperHttp("paper-provider-001")
    service = CustomerPaperReadOnlySyncService(
        session_factory=sessions, credential_service=credentials, request_get=http)
    first = service.sync_account(trading_account_id=first_id)
    second = service.sync_account(trading_account_id=first_id)
    assert first["fills_saved"] == 1 and second["fills_saved"] == 0
    assert second["fills_duplicate"] == 1
    with sessions() as db:
        fill = db.scalar(select(FillRecord))
        assert fill.trading_account_id == first_id
        assert fill.symbol == "AAPL" and fill.quantity == Decimal("2.0000000000")


def test_sync_rejects_replayed_fill_id_with_changed_payload_and_rolls_back(fixture):
    sessions, credentials, (account_id, _) = fixture
    service = CustomerPaperReadOnlySyncService(
        session_factory=sessions, credential_service=credentials,
        request_get=FakePaperHttp("paper-provider-001"))
    service.sync_account(trading_account_id=account_id)
    changed = [{
        "id": "provider-fill-paper-provider-001",
        "order_id": "provider-order-paper-provider-001",
        "symbol": "AAPL", "side": "buy", "qty": "2", "price": "191.00",
        "transaction_time": "2026-12-14T20:01:00Z", "fee": "0.01",
    }]
    with pytest.raises(CustomerPaperSyncError, match="reused with different data"):
        CustomerPaperReadOnlySyncService(
            session_factory=sessions, credential_service=credentials,
            request_get=FakePaperHttp("paper-provider-001", fills=changed)
        ).sync_account(trading_account_id=account_id)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(AccountSnapshotRecord)) == 1
        assert db.scalar(select(func.count()).select_from(FillRecord)) == 1
        stored_fill = db.scalar(select(FillRecord))
        assert stored_fill.price == Decimal("190.00000000")


def test_sync_rejects_fill_that_exceeds_parent_order_quantity(fixture):
    sessions, credentials, (account_id, _) = fixture
    fills = [{
        "id": "provider-fill-over", "order_id": "provider-order-paper-provider-001",
        "symbol": "AAPL", "side": "buy", "qty": "3", "price": "190.00",
        "transaction_time": "2026-12-14T20:01:00Z",
    }]
    with pytest.raises(CustomerPaperSyncError, match="exceeds its parent order quantity"):
        CustomerPaperReadOnlySyncService(
            session_factory=sessions, credential_service=credentials,
            request_get=FakePaperHttp("paper-provider-001", fills=fills)
        ).sync_account(trading_account_id=account_id)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(AccountSnapshotRecord)) == 0
        assert db.scalar(select(func.count()).select_from(OrderRecord)) == 0
        assert db.scalar(select(func.count()).select_from(FillRecord)) == 0


def test_sync_rejects_fill_precision_loss_before_database_write(fixture):
    sessions, credentials, (account_id, _) = fixture
    fills = [{
        "id": "provider-fill-precision", "order_id": "provider-order-paper-provider-001",
        "symbol": "AAPL", "side": "buy", "qty": "2.00000000001", "price": "190.00",
        "transaction_time": "2026-12-14T20:01:00Z",
    }]
    with pytest.raises(CustomerPaperSyncError, match="exceeds database precision"):
        CustomerPaperReadOnlySyncService(
            session_factory=sessions, credential_service=credentials,
            request_get=FakePaperHttp("paper-provider-001", fills=fills)
        ).sync_account(trading_account_id=account_id)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(AccountSnapshotRecord)) == 0
        assert db.scalar(select(func.count()).select_from(FillRecord)) == 0
