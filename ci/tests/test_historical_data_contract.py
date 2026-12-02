from datetime import datetime, timedelta, timezone

import pytest

from research_v1.validation.historical_data_contract import (
    convert_amount, point_in_time_universe, select_fx_rate,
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


def event(symbol, action, effective, available=None, event_id=None, universe="US_LARGE_CAP"):
    return {
        "universe_id": universe, "symbol": symbol, "action": action,
        "effective_at": effective, "available_at": available or effective,
        "event_id": event_id or f"{symbol}-{action}-{effective.isoformat()}",
        "source": "fixture-vendor",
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
    with pytest.raises(ValueError, match="finite numeric|strictly positive"):
        select_fx_rate([quote(rate=bad_rate)], base_currency="EUR",
            quote_currency="USD", decision_time=T0, max_age_seconds=600)


def test_fx_rejects_naive_timestamps_and_missing_provenance():
    with pytest.raises(ValueError, match="timezone-aware"):
        select_fx_rate([quote(observed_at=datetime(2025, 1, 2, 11, 0))],
            base_currency="EUR", quote_currency="USD", decision_time=T0, max_age_seconds=600)
    with pytest.raises(ValueError, match="source"):
        select_fx_rate([quote(source="")], base_currency="EUR",
            quote_currency="USD", decision_time=T0, max_age_seconds=600)


def test_fx_rejects_conflicting_latest_quotes_and_bad_currency_codes():
    with pytest.raises(ValueError, match="ambiguous"):
        select_fx_rate([quote(rate=1.04, source="a"), quote(rate=1.05, source="b")],
            base_currency="EUR", quote_currency="USD", decision_time=T0, max_age_seconds=600)
    with pytest.raises(ValueError, match="three-letter"):
        select_fx_rate([quote()], base_currency="€UR", quote_currency="USD",
            decision_time=T0, max_age_seconds=600)


def test_fx_identity_rate_and_age_validation():
    identity = select_fx_rate([], base_currency="EUR", quote_currency="EUR",
        decision_time=T0, max_age_seconds=0)
    assert identity["rate"] == 1.0
    with pytest.raises(ValueError, match="max_age_seconds"):
        select_fx_rate([], base_currency="EUR", quote_currency="USD",
            decision_time=T0, max_age_seconds=True)


def test_convert_amount_uses_direct_point_in_time_rate():
    result = convert_amount(100, base_currency="EUR", quote_currency="USD",
        decision_time=T0, quotes=[quote()], max_age_seconds=600)
    assert result["converted_amount"] == pytest.approx(104.0)
    assert result["fx_rate"] == 1.04
    assert result["source"] == "fixture-vendor"


def test_convert_amount_rejects_boolean_and_non_finite_amounts():
    for value in (True, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="amount"):
            convert_amount(value, base_currency="EUR", quote_currency="USD",
                decision_time=T0, quotes=[quote()], max_age_seconds=600)


def test_universe_reconstructs_historical_members_including_later_delisted_symbol():
    rows = [
        event("AAA", "ADD", T0 - timedelta(days=100), event_id="aaa-add"),
        event("AAA", "REMOVE", T0 - timedelta(days=2),
              available=T0 - timedelta(days=1), event_id="aaa-remove"),
        event("BBB", "ADD", T0 - timedelta(days=20), event_id="bbb-add"),
    ]
    before_removal = point_in_time_universe(rows, universe_id="US_LARGE_CAP",
        as_of=T0 - timedelta(days=3))
    after_effective_before_announcement = point_in_time_universe(rows,
        universe_id="US_LARGE_CAP", as_of=T0 - timedelta(days=1, hours=12))
    after_removal_known = point_in_time_universe(rows, universe_id="US_LARGE_CAP",
        as_of=T0 - timedelta(hours=12))
    assert before_removal == ["AAA", "BBB"]
    assert after_effective_before_announcement == ["AAA", "BBB"]
    assert after_removal_known == ["BBB"]


def test_universe_hides_membership_change_not_yet_announced():
    future_known = event("NEW", "ADD", T0 - timedelta(days=1),
        available=T0 + timedelta(days=1))
    assert point_in_time_universe([future_known], universe_id="US_LARGE_CAP",
        as_of=T0) == []


def test_universe_does_not_apply_future_effective_event_even_when_announced():
    future = event("NEW", "ADD", T0 + timedelta(days=2), available=T0 - timedelta(days=1))
    assert point_in_time_universe([future], universe_id="US_LARGE_CAP",
        as_of=T0) == []


def test_universe_requires_full_transition_history_and_rejects_duplicate_add():
    with pytest.raises(ValueError, match="without active symbol"):
        point_in_time_universe([event("AAA", "REMOVE", T0 - timedelta(days=1))],
            universe_id="US_LARGE_CAP", as_of=T0)
    rows = [
        event("AAA", "ADD", T0 - timedelta(days=10), event_id="add-1"),
        event("AAA", "ADD", T0 - timedelta(days=1), event_id="add-2"),
    ]
    with pytest.raises(ValueError, match="duplicate ADD"):
        point_in_time_universe(rows, universe_id="US_LARGE_CAP", as_of=T0)


def test_universe_rejects_conflicting_events_and_duplicate_ids():
    rows = [
        event("AAA", "ADD", T0, event_id="a"),
        event("AAA", "REMOVE", T0, event_id="b"),
    ]
    with pytest.raises(ValueError, match="conflicting"):
        point_in_time_universe(rows, universe_id="US_LARGE_CAP", as_of=T0)
    duplicate = [
        event("AAA", "ADD", T0 - timedelta(days=1), event_id="same"),
        event("BBB", "ADD", T0 - timedelta(days=1), event_id="same"),
    ]
    with pytest.raises(ValueError, match="duplicate membership event_id"):
        point_in_time_universe(duplicate, universe_id="US_LARGE_CAP", as_of=T0)


def test_universe_ignores_other_universe_and_normalizes_symbols():
    rows = [
        event(" aaa ", "ADD", T0 - timedelta(days=1)),
        event("BBB", "ADD", T0 - timedelta(days=1), universe="OTHER"),
    ]
    assert point_in_time_universe(rows, universe_id="US_LARGE_CAP",
        as_of=T0) == ["AAA"]


def test_universe_rejects_naive_or_invalid_event_timestamps_and_missing_source():
    with pytest.raises(ValueError, match="timezone-aware"):
        point_in_time_universe([event("AAA", "ADD", datetime(2025, 1, 1))],
            universe_id="US_LARGE_CAP", as_of=T0)
    invalid = event("AAA", "ADD", T0)
    invalid["source"] = ""
    with pytest.raises(ValueError, match="source"):
        point_in_time_universe([invalid], universe_id="US_LARGE_CAP", as_of=T0)
