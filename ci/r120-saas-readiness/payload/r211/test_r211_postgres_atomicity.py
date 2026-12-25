"""R211: PostgreSQL concurrency proof for continuous portfolio checkpoints.

The repository contract is tested directly; no unrelated engine modules are
imported, because this branch intentionally carries only the audited overlay.
"""
import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine, text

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


def _seed_tenant(repo: ContinuousPortfolioRepository):
    """Create the parent rows required by the real migrated PostgreSQL FKs."""
    owner, account = uuid.uuid4(), uuid.uuid4()
    suffix = uuid.uuid4().hex
    with repo.engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO users (id, email_normalized, password_hash, status)
            VALUES (:id, :email, :password_hash, 'active')
        """), {
            "id": owner,
            "email": f"r211-{suffix}@example.invalid",
            "password_hash": "synthetic-r211-test-fixture-not-a-real-credential",
        })
        conn.execute(text("""
            INSERT INTO trading_accounts (id, owner_user_id, display_name, status)
            VALUES (:id, :owner, :display_name, 'active')
        """), {
            "id": account,
            "owner": owner,
            "display_name": f"R211 synthetic {suffix}",
        })
    return str(owner), str(account)


def _checkpoint(index: int):
    return {
        "schema": "trader-pro-continuous-engine/v1",
        "ledger": {"cash": {"USD": 1000.0}, "positions": {}},
        "last_index": index,
    }


def test_50_concurrent_writers_have_one_atomic_winner(pg_repository):
    owner, account = _seed_tenant(pg_repository)
    portfolio = "r211-" + uuid.uuid4().hex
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
    assert final["state_hash"] == committed[0][1]["state_hash"]
    with pg_repository.engine.connect() as conn:
        count = conn.execute(text("""
            SELECT count(*) FROM research_continuous_portfolio_states
            WHERE owner_user_id = :owner AND trading_account_id = :account
              AND portfolio_id = :portfolio
        """), {"owner": owner, "account": account, "portfolio": portfolio}).scalar_one()
    assert count == 1


def test_concurrent_create_race_leaves_exactly_one_checkpoint(pg_repository):
    owner, account = _seed_tenant(pg_repository)
    portfolio = "r211-create-" + uuid.uuid4().hex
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
