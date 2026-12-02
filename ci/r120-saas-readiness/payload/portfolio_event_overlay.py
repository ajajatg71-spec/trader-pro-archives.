"""Fail-closed, idempotent event overlay for continuous research portfolios."""
from __future__ import annotations
from copy import deepcopy
from datetime import date, datetime
from math import isfinite
from typing import Iterable, Mapping
from research_v1.quant.corporate_actions import CorporateActionEvent, validate_corporate_action_batch
from research_v1.validation.historical_data_contract import select_fx_rate, point_in_time_universe

def _num(value, label, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int,float)) or not isfinite(float(value)):
        raise ValueError(f"{label} must be finite numeric")
    n=float(value)
    if positive and n<=0: raise ValueError(f"{label} must be strictly positive")
    return n

def apply_corporate_actions(*, positions: Mapping, cash_by_currency: Mapping, events: Iterable[CorporateActionEvent],
                            session_date: date, as_of: datetime, applied_event_ids: Iterable[str]=()) -> dict:
    """Apply ex-date splits/dividends to a copied snapshot; event IDs make resume idempotent."""
    if isinstance(session_date,datetime) or not isinstance(session_date,date): raise ValueError("session_date must be a date")
    if not isinstance(as_of,datetime) or as_of.tzinfo is None or as_of.utcoffset() is None: raise ValueError("as_of must be a timezone-aware session timestamp")
    batch=validate_corporate_action_batch(events)
    pos=deepcopy(dict(positions)); cash={str(k):_num(v,f"cash.{k}") for k,v in cash_by_currency.items()}
    applied=set(applied_event_ids)
    # Apply splits before cash dividends on the same ex-date so dividend entitlement uses post-split shares.\n    for e in sorted(batch,key=lambda x:(x.ex_date,x.symbol,0 if x.action_type=="split" else 1,x.event_id or "")):
        if not e.event_id: raise ValueError("stable provider event_id required")
        identity=f"{e.source.strip()}:{e.event_id.strip()}"
        if identity in applied or e.ex_date!=session_date: continue
        if e.available_at>as_of: raise ValueError("corporate action was not yet available at the session timestamp")
        p=pos.get(e.symbol)
        if p is None: applied.add(identity); continue
        if not isinstance(p,dict) or set(p)!={"qty","avg","held_since","currency"}:
            raise ValueError(f"position {e.symbol} requires qty, avg, held_since, currency")
        qty=_num(p["qty"],"position qty",True); avg=_num(p["avg"],"position avg",True)
        c=p["currency"]
        if not isinstance(c,str) or len(c)!=3 or c!=c.upper(): raise ValueError("position currency invalid")
        if e.action_type=="split":
            ratio=float(e.split_ratio); p["qty"]=qty*ratio; p["avg"]=avg/ratio
        else:
            if c!=e.currency: raise ValueError("dividend currency mismatch; FX conversion required")
            cash[c]=cash.get(c,0.0)+qty*float(e.cash_amount)
        applied.add(identity)
    return {"positions":pos,"cash_by_currency":cash,"applied_event_ids":sorted(applied)}

def value_cash_balances(cash_by_currency: Mapping, *, base_currency: str, decision_time: datetime,
                        fx_quotes: Iterable[Mapping], max_age_seconds: int) -> dict:
    """Value each currency balance using direct, fresh, point-in-time FX only."""
    if not isinstance(base_currency,str) or len(base_currency)!=3 or base_currency!=base_currency.upper():
        raise ValueError("base_currency invalid")
    quotes=tuple(fx_quotes); converted={}; details={}; total=0.0
    for c,raw in sorted(cash_by_currency.items()):
        if not isinstance(c,str) or len(c)!=3 or c!=c.upper(): raise ValueError("cash currency invalid")
        amount=_num(raw,f"cash.{c}")
        if c==base_currency:
            q={"rate":1.0,"source":"IDENTITY","observed_at":decision_time,"available_at":decision_time}
        else:
            q=select_fx_rate(quotes,base_currency=c,quote_currency=base_currency,
                             decision_time=decision_time,max_age_seconds=max_age_seconds)
        value=amount*q["rate"]; converted[c]=value; details[c]={**q,"amount":amount,"converted_amount":value}; total+=value
    return {"base_currency":base_currency,"cash_value":total,"converted_by_currency":converted,"fx_details":details}

def apply_universe_transitions(*, active_symbols: Iterable[str], membership_events: Iterable[Mapping],
                               universe_id: str, as_of: datetime, positions: Mapping,
                               delisting_settlements: Mapping|None=None, cash_by_currency: Mapping|None=None) -> dict:
    """Apply membership changes; open removed positions require a sourced known settlement."""
    target=set(point_in_time_universe(membership_events,universe_id=universe_id,as_of=as_of))
    active={str(s).strip().upper() for s in active_symbols}; pos=deepcopy(dict(positions))
    cash={str(k):_num(v,f"cash.{k}") for k,v in (cash_by_currency or {}).items()}
    settlements=delisting_settlements or {}; settled=[]
    for symbol in sorted(active-target):
        p=pos.get(symbol)
        if p is None: continue
        s=settlements.get(symbol)
        if not isinstance(s,Mapping): raise ValueError(f"delisting settlement required for open position {symbol}")
        price=_num(s.get("price"),f"settlement.{symbol}.price",True); c=s.get("currency")
        if not isinstance(c,str) or len(c)!=3 or c!=c.upper(): raise ValueError("settlement currency invalid")
        if not isinstance(s.get("source"),str) or not s["source"].strip(): raise ValueError("settlement source required")
        available=s.get("available_at")
        if not isinstance(available,datetime) or available.tzinfo is None or available.utcoffset() is None:
            raise ValueError("settlement available_at required")
        if available>as_of: raise ValueError("delisting settlement not yet available")
        qty=_num(p.get("qty"),f"position {symbol} qty",True); proceeds=qty*price
        cash[c]=cash.get(c,0.0)+proceeds; pos.pop(symbol)
        settled.append({"symbol":symbol,"qty":qty,"price":price,"currency":c,"source":s["source"].strip(),"proceeds":proceeds})
    return {"active_symbols":sorted(target),"positions":pos,"cash_by_currency":cash,"delisting_settlements":settled}


def apply_session_event_batch(*, state: Mapping, session_date: date, session_timestamp: datetime,
                              corporate_action_events: Iterable[CorporateActionEvent],
                              membership_events: Iterable[Mapping], universe_id: str,
                              base_currency: str, fx_quotes: Iterable[Mapping],
                              max_fx_age_seconds: int, delisting_settlements: Mapping|None=None) -> dict:
    """Compose event handlers into a serializable per-session overlay.

    This composes existing research helpers; it does not replace simulate_portfolio
    or claim order/fill engine integration.
    """
    required={"active_symbols","positions","cash_by_currency","applied_event_ids"}
    if not isinstance(state,Mapping) or not required.issubset(state) or set(state)-required-{"last_session_date"}:
        raise ValueError("event state schema invalid")
    if not isinstance(session_timestamp,datetime) or session_timestamp.tzinfo is None or session_timestamp.utcoffset() is None:
        raise ValueError("session_timestamp must be timezone-aware")
    if isinstance(session_date,datetime) or not isinstance(session_date,date):
        raise ValueError("session_date must be a date")
    previous=state.get("last_session_date")
    if previous is not None and session_date<=date.fromisoformat(previous):
        raise ValueError("session dates must be strictly increasing across resumes")
    actions=apply_corporate_actions(positions=state["positions"],cash_by_currency=state["cash_by_currency"],
        events=corporate_action_events,session_date=session_date,as_of=session_timestamp,
        applied_event_ids=state["applied_event_ids"])
    universe=apply_universe_transitions(active_symbols=state["active_symbols"],membership_events=membership_events,
        universe_id=universe_id,as_of=session_timestamp,positions=actions["positions"],
        delisting_settlements=delisting_settlements,cash_by_currency=actions["cash_by_currency"])
    valuation=value_cash_balances(universe["cash_by_currency"],base_currency=base_currency,
        decision_time=session_timestamp,fx_quotes=fx_quotes,max_age_seconds=max_fx_age_seconds)
    next_state={"active_symbols":universe["active_symbols"],"positions":universe["positions"],
        "cash_by_currency":universe["cash_by_currency"],"applied_event_ids":actions["applied_event_ids"],
        "last_session_date":session_date.isoformat()}
    return {"state":next_state,"cash_valuation":valuation,
        "delisting_settlements":universe["delisting_settlements"]}
