from datetime import date, datetime, timedelta, timezone

import pytest

from research_v1.backtesting.portfolio_event_overlay import (
    apply_corporate_actions, apply_universe_transitions, value_cash_balances,
    apply_session_event_batch,
)
from research_v1.quant.corporate_actions import CorporateActionEvent

UTC = timezone.utc
T = datetime(2025, 1, 2, 16, 0, tzinfo=UTC)


def pos(qty=10, avg=100, currency="USD"):
    return {"AAA": {"qty": qty, "avg": avg,
        "held_since": "2024-01-01T00:00:00+00:00", "currency": currency}}


def membership(symbol, action, effective, event_id, available=None):
    return {"universe_id": "IDX", "symbol": symbol, "action": action,
        "effective_at": effective, "available_at": available or effective,
        "event_id": event_id, "source": "index-vendor"}


def test_split_adjusts_quantity_and_basis_without_changing_market_value():
    e = CorporateActionEvent("AAA", "split", date(2025, 1, 2),
        T - timedelta(days=1), "vendor", split_ratio=2, event_id="split-1")
    out = apply_corporate_actions(positions=pos(), cash_by_currency={"USD": 0},
        events=[e], session_date=date(2025, 1, 2), as_of=T)
    assert out["positions"]["AAA"]["qty"] == 20
    assert out["positions"]["AAA"]["avg"] == 50
    assert out["positions"]["AAA"]["qty"] * out["positions"]["AAA"]["avg"] == 1000


def test_dividend_credits_position_qty_and_is_idempotent():
    e = CorporateActionEvent("AAA", "dividend", date(2025, 1, 2),
        T - timedelta(days=1), "vendor", cash_amount="1.25", currency="USD", event_id="div-1")
    first = apply_corporate_actions(positions=pos(), cash_by_currency={"USD": 5},
        events=[e], session_date=date(2025, 1, 2), as_of=T)
    second = apply_corporate_actions(positions=first["positions"],
        cash_by_currency=first["cash_by_currency"], events=[e],
        session_date=date(2025, 1, 2), as_of=T,
        applied_event_ids=first["applied_event_ids"])
    assert first["cash_by_currency"]["USD"] == 17.5
    assert second["cash_by_currency"] == first["cash_by_currency"]


def test_late_published_corporate_action_is_rejected_for_past_session():
    late = CorporateActionEvent("AAA", "split", date(2025, 1, 2),
        T + timedelta(seconds=1), "vendor", split_ratio=2, event_id="late-split")
    with pytest.raises(ValueError, match="not yet available"):
        apply_corporate_actions(positions=pos(), cash_by_currency={"USD": 0},
            events=[late], session_date=date(2025, 1, 2), as_of=T)


def test_dividend_currency_mismatch_fails_closed():
    e = CorporateActionEvent("AAA", "dividend", date(2025, 1, 2), T,
        "vendor", cash_amount=1, currency="EUR", event_id="div-eur")
    with pytest.raises(ValueError, match="FX conversion required"):
        apply_corporate_actions(positions=pos(), cash_by_currency={},
            events=[e], session_date=date(2025, 1, 2), as_of=T)


def test_cash_valuation_requires_direct_fresh_fx_and_preserves_base_cash():
    quotes = [{"base_currency": "EUR", "quote_currency": "USD", "rate": 1.1,
        "observed_at": T - timedelta(minutes=1), "available_at": T - timedelta(seconds=30),
        "source": "fx-vendor"}]
    result = value_cash_balances({"USD": 100, "EUR": 50}, base_currency="USD",
        decision_time=T, fx_quotes=quotes, max_age_seconds=120)
    assert result["cash_value"] == pytest.approx(155)


def test_cash_valuation_fails_closed_for_missing_or_stale_fx():
    with pytest.raises(ValueError, match="no point-in-time FX quote"):
        value_cash_balances({"EUR": 10}, base_currency="USD", decision_time=T,
            fx_quotes=[], max_age_seconds=120)
    stale = [{"base_currency": "EUR", "quote_currency": "USD", "rate": 1.1,
        "observed_at": T - timedelta(days=1), "available_at": T - timedelta(days=1),
        "source": "fx-vendor"}]
    with pytest.raises(ValueError, match="stale"):
        value_cash_balances({"EUR": 10}, base_currency="USD", decision_time=T,
            fx_quotes=stale, max_age_seconds=120)


def test_delisting_transition_requires_sourced_settlement_for_open_position():
    events = [membership("AAA", "ADD", T - timedelta(days=10), "add"),
        membership("AAA", "REMOVE", T - timedelta(days=1), "remove")]
    with pytest.raises(ValueError, match="delisting settlement required"):
        apply_universe_transitions(active_symbols=["AAA"], membership_events=events,
            universe_id="IDX", as_of=T, positions=pos())


def test_delisting_settlement_closes_position_and_credits_cash():
    events = [membership("AAA", "ADD", T - timedelta(days=10), "add"),
        membership("AAA", "REMOVE", T - timedelta(days=1), "remove")]
    settlement = {"price": 12.5, "currency": "USD", "source": "delisting-vendor",
        "available_at": T - timedelta(hours=1)}
    out = apply_universe_transitions(active_symbols=["AAA"], membership_events=events,
        universe_id="IDX", as_of=T, positions=pos(), delisting_settlements={"AAA": settlement},
        cash_by_currency={"USD": 2})
    assert out["active_symbols"] == []
    assert out["positions"] == {}
    assert out["cash_by_currency"]["USD"] == 127


def test_delisting_settlement_cannot_use_future_information():
    events = [membership("AAA", "ADD", T - timedelta(days=10), "add"),
        membership("AAA", "REMOVE", T - timedelta(days=1), "remove")]
    settlement = {"price": 12.5, "currency": "USD", "source": "delisting-vendor",
        "available_at": T + timedelta(seconds=1)}
    with pytest.raises(ValueError, match="not yet available"):
        apply_universe_transitions(active_symbols=["AAA"], membership_events=events,
            universe_id="IDX", as_of=T, positions=pos(), delisting_settlements={"AAA": settlement})


def test_combined_session_batch_handles_split_dividend_fx_and_delisting_then_resumes():
    split = CorporateActionEvent("AAA", "split", date(2025, 1, 2),
        T - timedelta(days=1), "vendor", split_ratio=2, event_id="split-combined")
    dividend = CorporateActionEvent("AAA", "dividend", date(2025, 1, 2),
        T - timedelta(days=1), "vendor", cash_amount="1.25", currency="USD",
        event_id="dividend-combined")
    memberships = [membership("AAA", "ADD", T - timedelta(days=10), "member-add"),
        membership("AAA", "REMOVE", T - timedelta(days=1), "member-remove")]
    settlement = {"price": 12.5, "currency": "USD", "source": "delisting-vendor",
        "available_at": T - timedelta(hours=1)}
    fx = [{"base_currency": "EUR", "quote_currency": "USD", "rate": 1.1,
        "observed_at": T - timedelta(minutes=1), "available_at": T - timedelta(seconds=30),
        "source": "fx-vendor"}]
    initial = {"active_symbols": ["AAA"], "positions": pos(),
        "cash_by_currency": {"USD": 5, "EUR": 10}, "applied_event_ids": []}
    first = apply_session_event_batch(state=initial, session_date=date(2025, 1, 2),
        session_timestamp=T, corporate_action_events=[split, dividend],
        membership_events=memberships, universe_id="IDX", base_currency="USD",
        fx_quotes=fx, max_fx_age_seconds=120, delisting_settlements={"AAA": settlement})
    assert first["state"]["positions"] == {}
    assert first["state"]["active_symbols"] == []
    assert first["cash_valuation"]["cash_value"] == pytest.approx(153.5)
    assert len(first["state"]["applied_event_ids"]) == 2

    second = apply_session_event_batch(state=first["state"],
        session_date=date(2025, 1, 3), session_timestamp=T + timedelta(days=1),
        corporate_action_events=[split, dividend], membership_events=memberships,
        universe_id="IDX", base_currency="USD", fx_quotes=fx,
        max_fx_age_seconds=172800, delisting_settlements={"AAA": settlement})
    assert second["state"]["cash_by_currency"] == first["state"]["cash_by_currency"]
    assert second["state"]["applied_event_ids"] == first["state"]["applied_event_ids"]
    assert second["state"]["positions"] == {}


def test_combined_session_rejects_non_monotonic_resume():
    state = {"active_symbols": [], "positions": {}, "cash_by_currency": {"USD": 10},
        "applied_event_ids": [], "last_session_date": "2025-01-02"}
    with pytest.raises(ValueError, match="strictly increasing"):
        apply_session_event_batch(state=state, session_date=date(2025, 1, 2),
            session_timestamp=T, corporate_action_events=[], membership_events=[],
            universe_id="IDX", base_currency="USD", fx_quotes=[], max_fx_age_seconds=0)
