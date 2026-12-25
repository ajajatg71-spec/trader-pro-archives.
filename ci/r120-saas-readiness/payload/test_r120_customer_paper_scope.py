"""Customer account resolution is restricted to the supported Alpaca Paper product."""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db.base import Base
from db.models import TradingAccountRecord, UserRecord
from tenant_repositories import AccountNotFound, resolve_account_context


@pytest.fixture()
def account_database():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


def test_customer_account_context_requires_alpaca_paper_but_legacy_callers_remain_generic(account_database):
    owner_id = uuid.uuid4()
    paper_id = uuid.uuid4()
    other_broker_id = uuid.uuid4()
    live_id = uuid.uuid4()
    principal = SimpleNamespace(user_id=str(owner_id))

    with Session(account_database) as db:
        db.add(UserRecord(
            id=owner_id,
            email_normalized="r120-paper-scope@example.test",
            password_hash="test-only-hash",
            status="active",
            email_verified_at=datetime.now(timezone.utc),
        ))
        db.flush()

        db.add(TradingAccountRecord(
            id=paper_id,
            owner_user_id=owner_id,
            broker="alpaca",
            environment="paper",
            display_name="Paper",
            status="active",
        ))
        db.flush()

        # Deliberately simulate a legacy/corrupt row to test the application
        # predicate independently of the schema CHECK constraints. Production
        # PostgreSQL also enforces broker='alpaca' and environment='paper'.
        db.connection().exec_driver_sql("PRAGMA ignore_check_constraints = ON")
        db.add_all([
            TradingAccountRecord(
                id=other_broker_id,
                owner_user_id=owner_id,
                broker="other-broker",
                environment="paper",
                display_name="Other broker fixture",
                status="active",
            ),
            TradingAccountRecord(
                id=live_id,
                owner_user_id=owner_id,
                broker="alpaca",
                environment="live",
                display_name="Live fixture",
                status="active",
            ),
        ])
        db.flush()
        db.connection().exec_driver_sql("PRAGMA ignore_check_constraints = OFF")
        db.commit()

        paper = resolve_account_context(
            db,
            principal=principal,
            requested_account_id=paper_id,
            for_update=False,
            required_broker="alpaca",
            required_environment="paper",
        )
        assert paper.trading_account_id == paper_id

        for unsupported_id in (other_broker_id, live_id):
            with pytest.raises(AccountNotFound):
                resolve_account_context(
                    db,
                    principal=principal,
                    requested_account_id=unsupported_id,
                    for_update=False,
                    required_broker="alpaca",
                    required_environment="paper",
                )

        # The shared repository remains generic unless callers explicitly
        # request the customer product boundary.
        assert resolve_account_context(
            db,
            principal=principal,
            requested_account_id=other_broker_id,
            for_update=False,
        ).trading_account_id == other_broker_id
        assert resolve_account_context(
            db,
            principal=principal,
            requested_account_id=live_id,
            for_update=False,
        ).trading_account_id == live_id
