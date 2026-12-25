from datetime import date, datetime, timedelta, timezone
import json
import pytest
from research_v1.backtesting.continuous_portfolio_engine import ContinuousPortfolioEngine
from research_v1.quant.corporate_actions import CorporateActionEvent

UTC = timezone.utc
T = datetime(2025, 1, 2, 16, 0, tzinfo=UTC)

def fx(at=T):
    return [
        {"base_currency": "EUR", "quote_currency": "USD", "rate": 1.1,
         "observed_at": at - timedelta(seconds=30), "available_at": at - timedelta(seconds=10), "source": "fx-vendor-eur-usd"},
        {"base_currency": "USD", "quote_currency": "EUR", "rate": 1/1.1,
         "observed_at": at - timedelta(seconds=30), "available_at": at - timedelta(seconds=10), "source": "fx-vendor-usd-eur"},
    ]

def member(action, effective, event_id):
    return {"universe_id": "IDX", "symbol": "AAA", "action": action,
            "effective_at": effective, "available_at": effective,
            "event_id": event_id, "source": "index-vendor"}

def engine():
    return ContinuousPortfolioEngine(base_currency="USD", cash_by_currency={"USD": 2000},
        active_symbols=["AAA", "BBB"], positions={"AAA": {
            "qty": 10, "avg": 100, "currency": "USD",
            "held_since": "2024-01-01T00:00:00+00:00"}})

def test_five_workstreams_in_one_restartable_lifecycle():
    e = engine()
    actions = [
        CorporateActionEvent("AAA", "dividend", date(2025, 1, 2), T-timedelta(days=1),
            "corp-vendor", cash_amount="1", currency="USD", event_id="div-1"),
        CorporateActionEvent("AAA", "split", date(2025, 1, 2), T-timedelta(days=1),
            "corp-vendor", split_ratio=2, event_id="split-1"),
    ]
    e.open_session(session_date=date(2025, 1, 2), session_timestamp=T.isoformat(), corporate_action_events=actions)
    assert e.state["positions"]["AAA"]["qty"] == 20
    assert e.state["positions"]["AAA"]["avg"] == 50
    assert e.state["cash_by_currency"]["USD"] == 2020
    fill = {"fill_id": "fill-BBB-1", "side": "buy", "symbol": "BBB", "qty": 5,
        "price": 10, "currency": "EUR", "fees": 0.5,
        "timestamp": (T+timedelta(seconds=1)).isoformat(), "source": "research"}
    assert e.execute_fill(fill, fx_quotes=fx(T+timedelta(seconds=1))) is True
    assert e.execute_fill(fill, fx_quotes=fx(T+timedelta(seconds=1))) is False
    assert e.state["cash_by_currency"]["USD"] == pytest.approx(1964.45)
    assert e.state["cash_by_currency"]["EUR"] == pytest.approx(0)
    t2 = T + timedelta(days=1)
    transition = [member("ADD", T-timedelta(days=10), "add-aaa"),
                  {"universe_id": "IDX", "symbol": "BBB", "action": "ADD",
                   "effective_at": T-timedelta(days=10), "available_at": T-timedelta(days=10),
                   "event_id": "add-bbb", "source": "index-vendor"},
                  member("REMOVE", T+timedelta(hours=1), "remove-aaa")]
    settlement = {"AAA": {"event_id": "settle-aaa", "price": 48,
        "currency": "USD", "source": "delisting-vendor",
        "available_at": (t2-timedelta(minutes=1)).isoformat()}}
    e.open_session(session_date=date(2025, 1, 3), session_timestamp=t2.isoformat(),
        membership_events=transition, universe_id="IDX", delisting_settlements=settlement)
    assert "AAA" not in e.state["positions"]
    assert "AAA" not in e.state["active_symbols"]
    assert e.state["cash_by_currency"]["USD"] == pytest.approx(2924.45)
    valuation = e.mark({"BBB": 12}, decision_time=(t2+timedelta(seconds=1)).isoformat(),
                       fx_quotes=fx(t2+timedelta(seconds=1)))
    assert valuation["equity"] == pytest.approx(2990.45)
    intent = {"strategy": "test", "symbol": "BBB", "side": "sell", "kind": "market", "reason": "checkpoint"}
    assert e.seal_decision([intent], last_index=42) is True
    assert e.seal_decision([intent], last_index=42) is False
    checkpoint = e.checkpoint()
    json.dumps(checkpoint)
    resumed = ContinuousPortfolioEngine.resume(checkpoint)
    assert resumed.checkpoint() == checkpoint
    assert resumed.execute_fill(fill, fx_quotes=fx(T+timedelta(seconds=1))) is False
    assert resumed.state["positions"] == e.state["positions"]

def test_engine_rejects_stale_or_future_fx_for_valuation():
    e = ContinuousPortfolioEngine(base_currency="USD", cash_by_currency={"USD": 100},
        active_symbols=["AAA"], positions={"AAA": {"qty": 1, "avg": 10, "currency": "EUR",
        "held_since": "2024-01-01T00:00:00+00:00"}})
    with pytest.raises(ValueError, match="no point-in-time FX quote"):
        e.mark({"AAA": 100}, decision_time=T.isoformat(), fx_quotes=[])

def test_engine_requires_sourced_delisting_settlement():
    e = engine()
    events = [member("ADD", T-timedelta(days=10), "add"),
              member("REMOVE", T-timedelta(hours=1), "remove")]
    with pytest.raises(ValueError, match="delisting settlement required"):
        e.open_session(session_date=date(2025, 1, 2), session_timestamp=T.isoformat(),
            membership_events=events, universe_id="IDX")

def test_checkpoint_rejects_conflicting_replay():
    e = engine()
    intent = {"strategy": "test", "symbol": "AAA", "side": "sell", "kind": "market", "reason": "one"}
    e.seal_decision([intent], last_index=10)
    changed = dict(intent, reason="changed")
    with pytest.raises(ValueError, match="conflicting decision replay"):
        e.seal_decision([changed], last_index=10)

def test_split_is_applied_before_dividend_and_duplicate_session_is_rejected():
    e = engine()
    actions = [
        CorporateActionEvent("AAA", "dividend", date(2025, 1, 2), T-timedelta(days=1),
            "corp-vendor", cash_amount="1", currency="USD", event_id="div-order"),
        CorporateActionEvent("AAA", "split", date(2025, 1, 2), T-timedelta(days=1),
            "corp-vendor", split_ratio=3, event_id="split-order"),
    ]
    e.open_session(session_date=date(2025, 1, 2), session_timestamp=T.isoformat(), corporate_action_events=actions)
    assert e.state["cash_by_currency"]["USD"] == pytest.approx(2030)
    assert e.state["positions"]["AAA"]["qty"] == pytest.approx(30)
    with pytest.raises(ValueError, match="strictly increasing"):
        e.open_session(session_date=date(2025, 1, 2), session_timestamp=(T+timedelta(hours=1)).isoformat())

def test_restart_preserves_execution_policy_configuration():
    e = ContinuousPortfolioEngine(base_currency="USD", cash_by_currency={"USD": 100},
        active_symbols=["AAA", "BBB"], max_fx_age_seconds=45, fx_fee_rate=0.002)
    restored = ContinuousPortfolioEngine.resume(e.checkpoint())
    assert restored.max_fx_age_seconds == 45
    assert restored.fx_fee_rate == pytest.approx(0.002)
