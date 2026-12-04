"""R211: PostgreSQL concurrency proof for continuous portfolio checkpoints.

This test deliberately requires a disposable PostgreSQL URL. SQLite is not an
acceptable substitute for proving row-lock/CAS behavior under concurrency.
"""
import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine, text

from research_v1.backtesting.continuous_portfolio_engine import ContinuousPortfolioEngine
from research_v1.backtesting.continuous_portfolio_repository import (
    CheckpointConflict,
    ContinuousPortfolioRepository,
)


@pytest.fixture
def pg_repository():
    url = os.environ.get("TRADER_PRO_TEST_DATABASE_URL")
    if not url:
        pytest.skip("R211 requires disposable PostgreSQL; SQLite cannot prove row-lock atomicity")
    engine = create_engine(url, pool_size=60, max_overflow=0, pool_pre_ping=True)
    if engine.dialect.name != "postgresql":
        pytest.fail("R211 atomicity proof must run on PostgreSQL")
    repo = ContinuousPortfolioRepository(engine)
    repo.create_schema_for_tests()
    yield repo
    engine.dispose()


def _checkpoint(index: int):
    engine = ContinuousPortfolioEngine(
        base_currency="USD", cash_by_currency={"USD": 1000.0}, active_symbols=["AAA"]
    )
    engine.seal_decision([], last_index=index)
    return engine.checkpoint()


def test_50_concurrent_writers_have_one_atomic_winner(pg_repository):
    owner, account, portfolio = str(uuid.uuid4()), str(uuid.uuid4()), "r211-" + uuid.uuid4().hex
    initial = pg_repository.save(owner, account, portfolio, _checkpoint(1), expected_revision=0)
    assert initial["revision"] == 1

    barrier = threading.Barrier(50)

    def writer(i):
        barrier.wait(timeout=20)
        try:
            result = pg_repository.save(
                owner, account, portfolio, _checkpoint(i + 2), expected_revision=1
            )
            return ("committed", result)
        except CheckpointConflict as exc:
            return ("conflict", str(exc))

    with ThreadPoolExecutor(max_workers=50) as pool:
        outcomes = list(pool.map(writer, range(50)))

    committed = [item for item in outcomes if item[0] == "committed"]
    conflicts = [item for item in outcomes if item[0] == "conflict"]
    assert len(committed) == 1, outcomes
    assert len(conflicts) == 49, outcomes

    final = pg_repository.load(owner, account, portfolio)
    assert final is not None
    assert final["revision"] == 2
    assert final["last_index"] >= 2
    assert final["state_hash"] == committed[0][1]["state_hash"]
    with pg_repository.engine.connect() as conn:
        count = conn.execute(text("""
            SELECT count(*) FROM research_continuous_portfolio_states
            WHERE owner_user_id = :owner AND trading_account_id = :account
              AND portfolio_id = :portfolio
        """), {"owner": owner, "account": account, "portfolio": portfolio}).scalar_one()
    assert count == 1


def test_concurrent_create_race_leaves_exactly_one_checkpoint(pg_repository):
    owner, account, portfolio = str(uuid.uuid4()), str(uuid.uuid4()), "r211-create-" + uuid.uuid4().hex
    barrier = threading.Barrier(50)

    def writer(i):
        barrier.wait(timeout=20)
        try:
            return ("created", pg_repository.save(
                owner, account, portfolio, _checkpoint(i + 1), expected_revision=0
            ))
        except CheckpointConflict as exc:
            return ("conflict", str(exc))

    with ThreadPoolExecutor(max_workers=50) as pool:
        outcomes = list(pool.map(writer, range(50)))

    assert sum(kind == "created" for kind, _ in outcomes) == 1, outcomes
    assert sum(kind == "conflict" for kind, _ in outcomes) == 49, outcomes
    final = pg_repository.load(owner, account, portfolio)
    assert final is not None and final["revision"] == 1
