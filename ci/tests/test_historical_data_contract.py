from datetime import datetime, timedelta, timezone

import pytest

from research_v1.validation.historical_data_contract import (
    point_in_time_universe, select_fx_rate,
)

UTC = timezone.utc
T0 = datetime(2025, 1, 2, 12, 0, tzinfo=UTC)


def quote(**overrides):
    row = {
        "base_currency": "EUR", "quote_currency": "USD", "rate": 1.04,
        "observed_at": T0 - timedelta(minutes=5),
        "available_at": T0 - timedelta(minutes=4), "source": "fixture-vendor",
    }
    row.update(overrides)
    return row


def member(symbol, start, end=None, announced=None):
    return {
        "universe_id": "US_LARGE_CAP", "symbol": symbol,
        "effective_from": start, "effective_to": end,
        "announced_at": announced or start,
    }


def test_fx_selects_latest_quote_known_at_decision_time():
    older = quote(rate=1.02, observed_at=T0 - timedelta(hours=2),
                  available_at=T0 - timedelta(hours=2))
    newer = quote()
    future = quote(rate=9.9, observed_at=T0 + timedelta(seconds=1),
                   available_at=T0 + timedelta(seconds=1))
    result = select_fx_rate([older, newer, future], base_currency="EUR",
        quote_currency="USD", decision_time=T0, max_age_seconds=600)
    assert result["rate"] == 1.04
    assert result["source"] == "fixture-vendor"


def test_fx_rejects_quote_observed_before_but_published_after_decision():
    delayed = quote(available_at=T0 + timedelta(seconds=1))
    with pytest.raises(ValueError, match="no point-in-time FX quote"):
        select_fx_rate([delayed], base_currency="EUR", quote_currency="USD",
            decision_time=T0, max_age_seconds=600)


def test_fx_rejects_stale_quote_instead_of_unbounded_forward_fill():
    with pytest.raises(ValueError, match="stale"):
        select_fx_rate([quote(observed_at=T0 - timedelta(days=2),
            available_at=T0 - timedelta(days=2))], base_currency="EUR",
            quote_currency="USD", decision_time=T0, max_age_seconds=3600)


def test_fx_requires_exact_pair_and_does_not_silently_invert():
    with pytest.raises(ValueError, match="no point-in-time FX quote"):
        select_fx_rate([quote(base_currency="USD", quote_currency="EUR", rate=0.96)],
            base_currency="EUR", quote_currency="USD", decision_time=T0, max_age_seconds=600)


@pytest.mark.parametrize("bad_rate", [0, -1, float("nan"), float("inf"), True])
def test_fx_rejects_invalid_rates(bad_rate):
    with pytest.raises(ValueError, match="finite and strictly positive"):
        select_fx_rate([quote(rate=bad_rate)], base_currency="EUR",
            quote_currency="USD", decision_time=T0, max_age_seconds=600)


def test_fx_rejects_naive_timestamps_and_missing_provenance():
    with pytest.raises(ValueError, match="timezone-aware"):
        select_fx_rate([quote(observed_at=datetime(2025, 1, 2, 11, 0))],
            base_currency="EUR", quote_currency="USD", decision_time=T0, max_age_seconds=600)
    with pytest.raises(ValueError, match="source"):
        select_fx_rate([quote(source="")], base_currency="EUR",
            quote_currency="USD", decision_time=T0, max_age_seconds=600)


def test_universe_reconstructs_historical_members_including_later_delisted_symbol():
    rows = [
        member("AAA", T0 - timedelta(days=100), T0 - timedelta(days=2)),
        member("BBB", T0 - timedelta(days=20)),
    ]
    before_delisting = point_in_time_universe(rows, universe_id="US_LARGE_CAP",
        as_of=T0 - timedelta(days=3))
    after_delisting = point_in_time_universe(rows, universe_id="US_LARGE_CAP",
        as_of=T0 - timedelta(days=1))
    assert before_delisting == ["AAA", "BBB"]
    assert after_delisting == ["BBB"]


def test_universe_hides_membership_change_not_yet_announced():
    future_known = member("NEW", T0 - timedelta(days=1),
        announced=T0 + timedelta(days=1))
    assert point_in_time_universe([future_known], universe_id="US_LARGE_CAP",
        as_of=T0) == []


def test_universe_respects_effective_start_and_exclusive_end():
    rows = [member("AAA", T0, T0 + timedelta(days=1))]
    assert point_in_time_universe(rows, universe_id="US_LARGE_CAP",
        as_of=T0 - timedelta(seconds=1)) == []
    assert point_in_time_universe(rows, universe_id="US_LARGE_CAP",
        as_of=T0) == ["AAA"]
    assert point_in_time_universe(rows, universe_id="US_LARGE_CAP",
        as_of=T0 + timedelta(days=1)) == []


def test_universe_rejects_overlapping_intervals_for_same_symbol():
    rows = [
        member("AAA", T0 - timedelta(days=10), T0 + timedelta(days=2)),
        member("AAA", T0 - timedelta(days=1), T0 + timedelta(days=3)),
    ]
    with pytest.raises(ValueError, match="overlapping"):
        point_in_time_universe(rows, universe_id="US_LARGE_CAP", as_of=T0)


def test_universe_ignores_other_universe_and_normalizes_symbols():
    rows = [
        member(" aaa ", T0 - timedelta(days=1)),
        dict(member("BBB", T0 - timedelta(days=1)), universe_id="OTHER"),
    ]
    assert point_in_time_universe(rows, universe_id="US_LARGE_CAP",
        as_of=T0) == ["AAA"]


def test_universe_rejects_naive_or_invalid_interval_timestamps():
    with pytest.raises(ValueError, match="timezone-aware"):
        point_in_time_universe([member("AAA", datetime(2025, 1, 1))],
            universe_id="US_LARGE_CAP", as_of=T0)
    with pytest.raises(ValueError, match="later than"):
        point_in_time_universe([member("AAA", T0, T0)],
            universe_id="US_LARGE_CAP", as_of=T0)
