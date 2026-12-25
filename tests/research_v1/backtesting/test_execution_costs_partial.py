import pytest

from research_v1.backtesting.execution_costs import (
    quote_execution, quote_execution_with_partials, validate_execution_cost_model,
)


def test_partial_quote_caps_fill_to_bar_liquidity_and_carries_remainder():
    quote = quote_execution_with_partials(
        side="buy", reference_price=100, quantity=250, volume=1000,
        fee_rate=0.001, base_slippage=0.0001,
        model={"spread_bps": 8, "impact_bps": 15, "max_participation": 0.1},
    )
    assert quote["requested_quantity"] == 250
    assert quote["filled_quantity"] == 100
    assert quote["remaining_quantity"] == 150
    assert quote["fill_status"] == "partially_filled"
    assert quote["participation_rate"] == pytest.approx(0.1)


def test_partial_quote_does_not_invent_liquidity_when_volume_is_zero():
    with pytest.raises(ValueError, match="volume"):
        quote_execution_with_partials(
            side="buy", reference_price=100, quantity=10, volume=0,
            fee_rate=0, base_slippage=0, model=None,
        )


def test_legacy_quote_keeps_rejecting_over_participation():
    with pytest.raises(ValueError, match="maximum bar-volume"):
        quote_execution(
            side="buy", reference_price=100, quantity=101, volume=100,
            fee_rate=0, base_slippage=0, model={"max_participation": 0.1},
        )


def test_partial_sell_uses_adverse_price_and_separates_cost_components():
    quote = quote_execution_with_partials(
        side="sell", reference_price=100, quantity=20, volume=100,
        fee_rate=0.001, base_slippage=0.0002,
        model={"spread_bps": 10, "impact_bps": 20, "max_participation": 0.1},
    )
    assert quote["fill_price"] < 100
    assert quote["filled_quantity"] == 10
    assert quote["spread_cost"] > 0
    assert quote["market_impact_cost"] > 0
    assert quote["base_slippage_cost"] > 0


@pytest.mark.parametrize("value", [True, float("nan"), float("inf"), -1])
def test_model_rejects_boolean_nonfinite_or_negative_cost_inputs(value):
    with pytest.raises(ValueError):
        validate_execution_cost_model({"spread_bps": value})
