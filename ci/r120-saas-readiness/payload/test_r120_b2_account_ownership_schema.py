"""R120-B2-A additive ownership schema tests; synthetic identities only."""
from datetime import datetime, timezone
from decimal import Decimal
import os
import uuid

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db.base import Base
from db.models import AuditEventRecord, FillRecord, OrderRecord, StrategyConfigRecord, TradingAccountRecord, UserRecord


@pytest.fixture()
def engine():
    url = os.getenv("DATABASE_URL")
    if url and url.startswith(("postgres://", "postgresql://", "postgresql+")):
        value = url.replace("postgres://", "postgresql+psycopg://", 1).replace(
            "postgresql://", "postgresql+psycopg://", 1
        )
        db_engine = create_engine(value, pool_pre_ping=True)
    else:
        # SQLite remains a fast, isolated dev fallback. CI always takes the
        # PostgreSQL branch above, after applying the real Alembic chain.
        db_engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        from sqlalchemy import event

        @event.listens_for(db_engine, "connect")
        def _sqlite_fk(dbapi_connection, _):
            dbapi_connection.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(db_engine)
    yield db_engine
    if not (url and url.startswith(("postgres://", "postgresql://", "postgresql+"))):
        Base.metadata.drop_all(db_engine)
    db_engine.dispose()


def add_user_and_account(db, suffix):
    user = UserRecord(
        email_normalized=f"{uuid.uuid4().hex}@example.invalid",
        password_hash="$argon2id$synthetic-fixture-not-a-real-hash",
        status="active",
        email_verified_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()
    account = TradingAccountRecord(
        owner_user_id=user.id,
        broker="alpaca",
        environment="paper",
        display_name=f"Paper {suffix}",
        status="active",
    )
    db.add(account)
    db.flush()
    return user, account


def add_order(db, account_id=None, client_order_id=None):
    order = OrderRecord(
        trading_account_id=account_id,
        client_order_id=client_order_id or f"legacy-{uuid.uuid4().hex}",
        broker_order_id=None,
        symbol="SPY",
        side="buy",
        quantity=Decimal("1"),
        notional=None,
        status="submitted",
        submitted_at=datetime.now(timezone.utc),
    )
    db.add(order)
    db.flush()
    return order


def add_fill(db, order_id, account_id=None, broker_fill_id=None):
    fill = FillRecord(
        trading_account_id=account_id,
        broker_fill_id=broker_fill_id or f"fill-{uuid.uuid4().hex}",
        order_id=order_id,
        symbol="SPY",
        quantity=Decimal("1"),
        price=Decimal("500"),
        fee=Decimal("0"),
        executed_at=datetime.now(timezone.utc),
    )
    db.add(fill)
    db.flush()
    return fill


def test_ownership_keys_are_additive_and_nullable_for_legacy_rows(engine):
    inspector = inspect(engine)
    expected = {
        "strategy_configs", "orders", "fills", "account_snapshots", "audit_events",
        "risk_events", "strategy_proposals", "position_snapshots", "broker_event_inbox",
        "reconciliation_runs",
    }
    for table in expected:
        columns = {c["name"]: c for c in inspector.get_columns(table)}
        assert "trading_account_id" in columns
        assert columns["trading_account_id"]["nullable"] is True
    audit_columns = {c["name"]: c for c in inspector.get_columns("audit_events")}
    family_columns = {c["name"]: c for c in inspector.get_columns("research_hypothesis_families")}
    assert audit_columns["actor_user_id"]["nullable"] is True
    assert family_columns["owner_user_id"]["nullable"] is True


def test_legacy_unscoped_order_and_fill_rows_remain_valid(engine):
    with Session(engine) as db:
        order = add_order(db, account_id=None)
        fill = add_fill(db, order.id, account_id=None)
        db.commit()
        assert fill.trading_account_id is None
        assert order.trading_account_id is None


def test_fill_cannot_reference_an_order_from_another_account(engine):
    with Session(engine) as db:
        _, account_a = add_user_and_account(db, "A")
        _, account_b = add_user_and_account(db, "B")
        account_a_id, account_b_id = account_a.id, account_b.id
        order = add_order(db, account_id=account_a_id)
        order_id = order.id
        db.commit()
    with Session(engine) as db:
        with pytest.raises(IntegrityError):
            add_fill(db, order_id, account_id=account_b_id)
            db.commit()
        db.rollback()
    with Session(engine) as db:
        add_fill(db, order_id, account_id=account_a_id)
        db.commit()


def test_strategy_configs_gain_account_key_without_relaxing_legacy_global_name_rule(engine):
    with Session(engine) as db:
        _, account_a = add_user_and_account(db, "A")
        _, account_b = add_user_and_account(db, "B")
        db.add(StrategyConfigRecord(trading_account_id=account_a.id, name="mean-reversion", parameters={}))
        db.commit()
        # Until the later, explicitly reviewed uniqueness migration, keep the
        # old installation-wide strategy-name uniqueness as a conservative cap.
        db.add(StrategyConfigRecord(trading_account_id=account_b.id, name="mean-reversion", parameters={}))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_owner_foreign_keys_reject_unknown_customer_ids(engine):
    with Session(engine) as db:
        event = AuditEventRecord(
            actor_user_id=uuid.uuid4(),
            occurred_at=datetime.now(timezone.utc),
            event_type="test",
            message="synthetic",
            details={},
        )
        db.add(event)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_trading_account_fk_rejects_unknown_account(engine):
    with Session(engine) as db:
        with pytest.raises(IntegrityError):
            add_order(db, account_id=uuid.uuid4())
        db.rollback()
