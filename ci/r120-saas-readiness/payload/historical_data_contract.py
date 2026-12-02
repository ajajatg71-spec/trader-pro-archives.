"""Strict point-in-time contracts for historical FX and universe membership.

Research-only utilities. They prevent future-known quotes or membership changes
from leaking into historical decisions. They do not fetch or certify vendor data.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
import re
from typing import Iterable, Mapping

_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_ACTIONS = {"ADD", "REMOVE"}


def _utc(value: object, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def _currency(value: object, field: str) -> str:
    if not isinstance(value, str) or not _CURRENCY_RE.fullmatch(value):
        raise ValueError(f"{field} must be a three-letter uppercase ISO-style code")
    return value


def _finite_number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)):
        raise ValueError(f"{field} must be finite numeric")
    return float(value)


def select_fx_rate(
    quotes: Iterable[Mapping],
    *,
    base_currency: str,
    quote_currency: str,
    decision_time: datetime,
    max_age_seconds: int,
) -> dict:
    """Select the latest exact-pair quote observable at decision_time.

    Rate convention: one unit of base_currency is worth rate units of
    quote_currency. observed_at is market time; available_at is when the
    strategy could first know the quote. Both must be <= decision_time.
    No implicit inversion, cross-rate construction or stale forward-fill occurs.
    """
    base = _currency(base_currency, "base_currency")
    quote = _currency(quote_currency, "quote_currency")
    at = _utc(decision_time, "decision_time")
    if isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, int) or max_age_seconds < 0:
        raise ValueError("max_age_seconds must be a non-negative integer")
    if base == quote:
        return {
            "base_currency": base, "quote_currency": quote, "rate": 1.0,
            "observed_at": at, "available_at": at, "age_seconds": 0.0,
            "source": "IDENTITY",
        }

    eligible = []
    for row in quotes:
        if not isinstance(row, Mapping):
            raise ValueError("each FX quote must be a mapping")
        row_base = _currency(row.get("base_currency"), "base_currency")
        row_quote = _currency(row.get("quote_currency"), "quote_currency")
        observed = _utc(row.get("observed_at"), "observed_at")
        available = _utc(row.get("available_at"), "available_at")
        rate = _finite_number(row.get("rate"), "FX rate")
        source = row.get("source")
        if rate <= 0:
            raise ValueError("FX rate must be strictly positive")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("FX source must be a non-empty identifier")
        if available < observed:
            raise ValueError("FX available_at cannot precede observed_at")
        if row_base == base and row_quote == quote and observed <= at and available <= at:
            eligible.append((observed, available, rate, source.strip()))

    if not eligible:
        raise ValueError(f"no point-in-time FX quote for {base}/{quote}")
    latest_observed = max(row[0] for row in eligible)
    at_latest = [row for row in eligible if row[0] == latest_observed]
    latest_available = max(row[1] for row in at_latest)
    tied = [row for row in at_latest if row[1] == latest_available]
    rates = {row[2] for row in tied}
    if len(rates) > 1:
        raise ValueError(f"ambiguous FX quotes for {base}/{quote} at the latest timestamp")
    observed, available, rate, source = sorted(tied, key=lambda row: row[3])[0]
    age = (at - observed).total_seconds()
    if age > max_age_seconds:
        raise ValueError(f"FX quote is stale: age_seconds={int(age)}")
    return {
        "base_currency": base, "quote_currency": quote, "rate": rate,
        "observed_at": observed, "available_at": available,
        "age_seconds": age, "source": source,
    }


def convert_amount(
    amount: object,
    *,
    base_currency: str,
    quote_currency: str,
    decision_time: datetime,
    quotes: Iterable[Mapping],
    max_age_seconds: int,
) -> dict:
    """Convert an amount using a direct, point-in-time FX quote."""
    value = _finite_number(amount, "amount")
    selected = select_fx_rate(
        quotes, base_currency=base_currency, quote_currency=quote_currency,
        decision_time=decision_time, max_age_seconds=max_age_seconds,
    )
    return {
        "amount": value,
        "base_currency": selected["base_currency"],
        "quote_currency": selected["quote_currency"],
        "converted_amount": value * selected["rate"],
        "fx_rate": selected["rate"],
        "observed_at": selected["observed_at"],
        "available_at": selected["available_at"],
        "source": selected["source"],
    }


def point_in_time_universe(
    membership_events: Iterable[Mapping],
    *,
    universe_id: str,
    as_of: datetime,
) -> list[str]:
    """Reconstruct constituents using ADD/REMOVE events known at the decision time.

    Each event must contain universe_id, symbol, action (ADD or REMOVE),
    effective_at, available_at, event_id and source. An event is applied only
    when both effective_at and available_at are <= as_of. This distinction
    prevents a later-published removal from being applied before it was known.
    Symbol changes are represented as a REMOVE and an ADD event.
    """
    if not isinstance(universe_id, str) or not universe_id.strip():
        raise ValueError("universe_id must be non-empty")
    at = _utc(as_of, "as_of")
    target_universe = universe_id.strip()
    events = []
    seen_ids = set()
    for row in membership_events:
        if not isinstance(row, Mapping):
            raise ValueError("each membership event must be a mapping")
        uid, symbol = row.get("universe_id"), row.get("symbol")
        action, event_id, source = row.get("action"), row.get("event_id"), row.get("source")
        if not isinstance(uid, str) or not uid.strip():
            raise ValueError("membership universe_id must be non-empty")
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("membership symbol must be non-empty")
        if action not in _ACTIONS:
            raise ValueError("membership action must be ADD or REMOVE")
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("membership event_id must be non-empty")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("membership source must be non-empty")
        effective = _utc(row.get("effective_at"), "effective_at")
        available = _utc(row.get("available_at"), "available_at")
        if uid.strip() != target_universe:
            continue
        if event_id in seen_ids:
            raise ValueError(f"duplicate membership event_id: {event_id}")
        seen_ids.add(event_id)
        events.append({
            "symbol": symbol.strip().upper(), "action": action,
            "effective_at": effective, "available_at": available,
            "event_id": event_id.strip(),
        })

    # Two opposing transitions for the same symbol at one effective instant
    # are ambiguous; never resolve them by input order.
    transitions = {}
    for event in events:
        key = (event["symbol"], event["effective_at"])
        transitions.setdefault(key, set()).add(event["action"])
    if any(len(actions) > 1 for actions in transitions.values()):
        raise ValueError("conflicting membership events at the same effective timestamp")

    eligible = [
        event for event in events
        if event["effective_at"] <= at and event["available_at"] <= at
    ]
    eligible.sort(key=lambda event: (
        event["effective_at"], event["available_at"], event["event_id"]
    ))
    active = set()
    for event in eligible:
        symbol = event["symbol"]
        if event["action"] == "ADD":
            if symbol in active:
                raise ValueError(f"duplicate ADD membership transition for {symbol}")
            active.add(symbol)
        else:
            if symbol not in active:
                raise ValueError(f"REMOVE membership transition without active symbol {symbol}")
            active.remove(symbol)
    return sorted(active)
