from datetime import date, datetime, timezone
import uuid
import pytest
from sqlalchemy import create_engine, text
from research_v1.backtesting.continuous_portfolio_repository import CheckpointConflict, ContinuousPortfolioRepository
from research_v1.backtesting.continuous_portfolio_engine import ContinuousPortfolioEngine

def make_engine():
    return create_engine("sqlite+pysqlite:///:memory:")

def portfolio_scope(engine):
    owner, account, pid = str(uuid.uuid4()), str(uuid.uuid4()), "ci-" + uuid.uuid4().hex
    return owner, account, pid

def payload(index=0, cash=100):
    e = ContinuousPortfolioEngine(base_currency="USD", cash_by_currency={"USD": cash}, active_symbols=["AAA"])
    if index >= 0:
        e.seal_decision([], last_index=index)
    return e.checkpoint()

def test_checkpoint_save_load_idempotency_and_compare_swap():
    engine = make_engine()
    repo = ContinuousPortfolioRepository(engine)
    repo.create_schema_for_tests()
    owner, account, pid = portfolio_scope(engine)
    first = repo.save(owner, account, pid, payload(1), expected_revision=0)
    assert first["revision"] == 1 and not first["idempotent"]
    assert repo.save(owner, account, pid, payload(1), expected_revision=1)["idempotent"]
    second = repo.save(owner, account, pid, payload(2, 95), expected_revision=1)
    assert second["revision"] == 2
    loaded = repo.load(owner, account, pid)
    assert loaded["payload"] == payload(2, 95)
    with pytest.raises(CheckpointConflict, match="revision changed"):
        repo.save(owner, account, pid, payload(3), expected_revision=1)
    with pytest.raises(CheckpointConflict, match="cannot move backwards"):
        repo.save(owner, account, pid, payload(1, 80), expected_revision=2)

def test_same_cursor_different_state_is_rejected():
    engine = make_engine()
    repo = ContinuousPortfolioRepository(engine)
    repo.create_schema_for_tests()
    owner, account, pid = portfolio_scope(engine)
    repo.save(owner, account, pid, payload(5), expected_revision=0)
    with pytest.raises(CheckpointConflict, match="same decision cursor"):
        repo.save(owner, account, pid, payload(5, 90), expected_revision=1)

def test_engine_persist_and_restore_are_one_api_boundary():
    engine = make_engine()
    repo = ContinuousPortfolioRepository(engine)
    repo.create_schema_for_tests()
    portfolio = ContinuousPortfolioEngine(base_currency="USD", cash_by_currency={"USD": 250}, active_symbols=["AAA"])
    portfolio.seal_decision([], last_index=10)
    owner, account, pid = portfolio_scope(engine)
    saved = portfolio.persist(repo, pid, owner_user_id=owner, trading_account_id=account, expected_revision=0)
    restored, record = ContinuousPortfolioEngine.restore_from_repository(
        repo, pid, owner_user_id=owner, trading_account_id=account)
    assert record["revision"] == saved["revision"]
    assert restored.checkpoint() == portfolio.checkpoint()
    assert repo.load(str(uuid.uuid4()), account, pid) is None
