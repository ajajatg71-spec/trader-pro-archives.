from datetime import date, datetime, timedelta, timezone
import pytest
from research_v1.backtesting.portfolio_event_overlay import apply_corporate_actions, value_cash_balances, apply_universe_transitions
from research_v1.quant.corporate_actions import CorporateActionEvent
UTC=timezone.utc
T=datetime(2025,1,2,16,tzinfo=UTC)
def pos(): return {"AAA":{"qty":10,"avg":100,"held_since":"2024-01-01T00:00:00+00:00","currency":"USD"}}
def test_split_changes_qty_and_basis_preserving_cost_basis():
 e=CorporateActionEvent("AAA","split",date(2025,1,2),T-timedelta(days=1),"vendor",split_ratio=2,event_id="s1")
 r=apply_corporate_actions(positions=pos(),cash_by_currency={"USD":0},events=[e],session_date=date(2025,1,2))
 assert r["positions"]["AAA"]["qty"]==20 and r["positions"]["AAA"]["avg"]==50
def test_dividend_credits_currency_cash_and_is_idempotent():
 e=CorporateActionEvent("AAA","dividend",date(2025,1,2),T-timedelta(days=1),"vendor",cash_amount=1.25,currency="USD",event_id="d1")
 r=apply_corporate_actions(positions=pos(),cash_by_currency={"USD":0},events=[e],session_date=date(2025,1,2))
 again=apply_corporate_actions(positions=r["positions"],cash_by_currency=r["cash_by_currency"],events=[e],session_date=date(2025,1,2),applied_event_ids=r["applied_event_ids"])
 assert r["cash_by_currency"]["USD"]==12.5 and again["cash_by_currency"]==r["cash_by_currency"]
def test_dividend_currency_mismatch_fails_closed():
 e=CorporateActionEvent("AAA","dividend",date(2025,1,2),T,"vendor",cash_amount=1,currency="EUR",event_id="d2")
 with pytest.raises(ValueError,match="FX conversion required"):
  apply_corporate_actions(positions=pos(),cash_by_currency={},events=[e],session_date=date(2025,1,2))
def test_cash_multicurrency_valuation_uses_fresh_asof_fx():
 q=[{"base_currency":"EUR","quote_currency":"USD","rate":1.1,"observed_at":T-timedelta(minutes=1),"available_at":T-timedelta(seconds=30),"source":"fx"}]
 r=value_cash_balances({"USD":100,"EUR":50},base_currency="USD",decision_time=T,fx_quotes=q,max_age_seconds=120)
 assert r["cash_value"]==pytest.approx(155)
def test_cash_multicurrency_valuation_rejects_missing_fx():
 with pytest.raises(ValueError,match="no point-in-time FX quote"):
  value_cash_balances({"EUR":50},base_currency="USD",decision_time=T,fx_quotes=[],max_age_seconds=120)
def event(symbol,action,effective,id):
 return {"universe_id":"IDX","symbol":symbol,"action":action,"effective_at":effective,"available_at":effective,"event_id":id,"source":"index"}
def test_removed_held_symbol_requires_delisting_settlement():
 ev=[event("AAA","ADD",T-timedelta(days=10),"a"),event("AAA","REMOVE",T-timedelta(days=1),"r")]
 with pytest.raises(ValueError,match="delisting settlement required"):
  apply_universe_transitions(active_symbols=["AAA"],membership_events=ev,universe_id="IDX",as_of=T,positions=pos())
def test_delisting_settlement_closes_position_and_credits_cash():
 ev=[event("AAA","ADD",T-timedelta(days=10),"a"),event("AAA","REMOVE",T-timedelta(days=1),"r")]
 settlement={"price":12.5,"currency":"USD","source":"vendor","available_at":T-timedelta(hours=1)}
 r=apply_universe_transitions(active_symbols=["AAA"],membership_events=ev,universe_id="IDX",as_of=T,positions=pos(),delisting_settlements={"AAA":settlement},cash_by_currency={"USD":2})
 assert r["positions"]=={} and r["cash_by_currency"]["USD"]==127 and r["active_symbols"]==[]
def test_future_delisting_settlement_is_rejected():
 ev=[event("AAA","ADD",T-timedelta(days=10),"a"),event("AAA","REMOVE",T-timedelta(days=1),"r")]
 settlement={"price":12.5,"currency":"USD","source":"vendor","available_at":T+timedelta(seconds=1)}
 with pytest.raises(ValueError,match="not yet available"):
  apply_universe_transitions(active_symbols=["AAA"],membership_events=ev,universe_id="IDX",as_of=T,positions=pos(),delisting_settlements={"AAA":settlement})


def test_late_published_corporate_action_is_not_applied_to_past_session():
    late=CorporateActionEvent("AAA","split",date(2025,1,2),T+timedelta(seconds=1),
        "vendor",split_ratio=2,event_id="late-split")
    with pytest.raises(ValueError,match="not yet available"):
        apply_corporate_actions(positions={"AAA":position()},cash_by_currency={"USD":0},
            events=[late],session_date=date(2025,1,2),as_of=T)


def test_combined_session_events_resume_without_double_application():
    split=CorporateActionEvent("AAA","split",date(2025,1,2),T-timedelta(days=1),
        "vendor",split_ratio=2,event_id="split-combined")
    dividend=CorporateActionEvent("AAA","dividend",date(2025,1,2),T-timedelta(days=1),
        "vendor",cash_amount="1.25",currency="USD",event_id="dividend-combined")
    memberships=[member("AAA","ADD",T-timedelta(days=10),event_id="member-add"),
        member("AAA","REMOVE",T-timedelta(days=1),event_id="member-remove")]
    settlement={"price":12.5,"currency":"USD","source":"delisting-vendor",
        "available_at":T-timedelta(hours=1)}
    fx=[{"base_currency":"EUR","quote_currency":"USD","rate":1.1,
        "observed_at":T-timedelta(minutes=1),"available_at":T-timedelta(seconds=30),
        "source":"fx-vendor"}]
    initial={"active_symbols":["AAA"],"positions":{"AAA":position()},
        "cash_by_currency":{"USD":5,"EUR":10},"applied_event_ids":[]}
    first=apply_session_event_batch(state=initial,session_date=date(2025,1,2),
        session_timestamp=T,corporate_action_events=[split,dividend],membership_events=memberships,
        universe_id="IDX",base_currency="USD",fx_quotes=fx,max_fx_age_seconds=120,
        delisting_settlements={"AAA":settlement})
    assert first["state"]["positions"]=={}
    assert first["state"]["active_symbols"]==[]
    assert first["cash_valuation"]["cash_value"]==pytest.approx(153.5)
    assert len(first["state"]["applied_event_ids"])==2
    second=apply_session_event_batch(state=first["state"],session_date=date(2025,1,3),
        session_timestamp=T+timedelta(days=1),corporate_action_events=[split,dividend],
        membership_events=memberships,universe_id="IDX",base_currency="USD",
        fx_quotes=fx,max_fx_age_seconds=172800,delisting_settlements={"AAA":settlement})
    assert second["state"]["cash_by_currency"]==first["state"]["cash_by_currency"]
    assert second["state"]["applied_event_ids"]==first["state"]["applied_event_ids"]
    assert second["state"]["positions"]=={}


def test_combined_session_rejects_non_monotonic_resume():
    state={"active_symbols":[],"positions":{},"cash_by_currency":{"USD":10},
        "applied_event_ids":[],"last_session_date":"2025-01-02"}
    with pytest.raises(ValueError,match="strictly increasing"):
        apply_session_event_batch(state=state,session_date=date(2025,1,2),
            session_timestamp=T,corporate_action_events=[],membership_events=[],
            universe_id="IDX",base_currency="USD",fx_quotes=[],max_fx_age_seconds=0)
