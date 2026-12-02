"""Strict point-in-time contracts for historical FX and universe membership.

Research-only utilities. They prevent future-known quotes or membership changes
from leaking into historical decisions. They do not fetch or certify vendor data.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from typing import Iterable, Mapping


def _utc(value: object, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def _currency(value: object, field: str) -> str:
    if not isinstance(value, str) or len(value) != 3 or not value.isalpha() or value.upper() != value:
        raise ValueError(f"{field} must be a three-letter uppercase currency code")
    return value


def select_fx_rate(
    quotes: Iterable[Mapping],
    *,
    base_currency: str,
    quote_currency: str,
    decision_time: datetime,
    max_age_seconds: int,
) -> dict:
    """Select the latest exact-pair quote observable at decision_time.

    observed_at is market time; available_at is when the strategy could first
    know the quote. Both must be <= decision_time. No forward fill beyond the
    explicit maximum age and no implicit inversion are allowed.
    """
    base = _currency(base_currency, "base_currency")
    quote = _currency(quote_currency, "quote_currency")
    at = _utc(decision_time, "decision_time")
    if base == quote:
        return {"base_currency": base, "quote_currency": quote, "rate": 1.0,
                "observed_at": at, "available_at": at, "source": "IDENTITY"}
    if isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, int) or max_age_seconds < 0:
        raise ValueError("max_age_seconds must be a non-negative integer")

    eligible = []
    for row in quotes:
        if not isinstance(row, Mapping):
            raise ValueError("each FX quote must be a mapping")
        row_base = _currency(row.get("base_currency"), "base_currency")
        row_quote = _currency(row.get("quote_currency"), "quote_currency")
        observed = _utc(row.get("observed_at"), "observed_at")
        available = _utc(row.get("available_at"), "available_at")
        rate = row.get("rate")
        source = row.get("source")
        if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not isfinite(float(rate)) or rate <= 0:
            raise ValueError("FX rate must be finite and strictly positive")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("FX source must be a non-empty identifier")
        if available < observed:
            raise ValueError("FX available_at cannot precede observed_at")
        if row_base == base and row_quote == quote and observed <= at and available <= at:
            eligible.append((observed, available, float(rate), source.strip()))

    if not eligible:
        raise ValueError(f"no point-in-time FX quote for {base}/{quote}")
    observed, available, rate, source = max(eligible, key=lambda item: (item[0], item[1]))
    age = (at - observed).total_seconds()
    if age > max_age_seconds:
        raise ValueError(f"FX quote is stale: age_seconds={int(age)}")
    return {
        "base_currency": base, "quote_currency": quote, "rate": rate,
        "observed_at": observed, "available_at": available,
        "age_seconds": age, "source": source,
    }


def point_in_time_universe(
    memberships: Iterable[Mapping],
    *,
    universe_id: str,
    as_of: datetime,
) -> list[str]:
    """Return symbols whose membership was effective and knowable at as_of.

    Each record has universe_id, symbol, effective_from, optional effective_to,
    and announced_at. Future-announced additions/removals are not visible.
    Records are intervals [effective_from, effective_to). Overlapping intervals
    for the same symbol/universe are rejected instead of silently deduplicated.
    """
    if not isinstance(universe_id, str) or not universe_id.strip():
        raise ValueError("universe_id must be non-empty")
    at = _utc(as_of, "as_of")
    rows = []
    for row in memberships:
        if not isinstance(row, Mapping):
            raise ValueError("each membership must be a mapping")
        uid, symbol = row.get("universe_id"), row.get("symbol")
        if not isinstance(uid, str) or not uid.strip():
            raise ValueError("membership universe_id must be non-empty")
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("membership symbol must be non-empty")
        start = _utc(row.get("effective_from"), "effective_from")
        announced = _utc(row.get("announced_at"), "announced_at")
        end_value = row.get("effective_to")
        end = None if end_value is None else _utc(end_value, "effective_to")
        if end is not None and end <= start:
            raise ValueError("effective_to must be later than effective_from")
        if uid == universe_id.strip():
            rows.append((symbol.strip().upper(), start, end, announced))

    by_symbol = {}
    for symbol, start, end, announced in rows:
        by_symbol.setdefault(symbol, []).append((start, end, announced))
    for symbol, intervals in by_symbol.items():
        ordered = sorted(intervals, key=lambda item: item[0])
        for previous, current in zip(ordered, ordered[1:]):
            prev_end = previous[1]
            if prev_end is None or current[0] < prev_end:
                raise ValueError(f"overlapping membership intervals for {symbol}")

    active = []
    for symbol, start, end, announced in rows:
        if start <= at and (end is None or at < end) and announced <= at:
            active.append(symbol)
    return sorted(set(active))
