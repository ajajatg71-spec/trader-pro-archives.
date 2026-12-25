"""Conservative research execution-cost quotes and partial-fill capacity.

This is a research-only model. It has no broker or network side effects.
"""
from __future__ import annotations

from math import isfinite, sqrt

_ALLOWED = {"spread_bps", "impact_bps", "min_commission", "max_participation"}


def validate_execution_cost_model(model):
    if model is None:
        return None
    if not isinstance(model, dict) or set(model) - _ALLOWED:
        raise ValueError("execution_cost_model contains unsupported fields")
    result = {"spread_bps": 0.0, "impact_bps": 0.0, "min_commission": 0.0,
              "max_participation": 0.10, **model}
    for key in _ALLOWED:
        value = result[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)):
            raise ValueError(f"{key} must be finite numeric")
        result[key] = float(value)
    if not 0 <= result["spread_bps"] <= 500:
        raise ValueError("spread_bps must be between 0 and 500")
    if not 0 <= result["impact_bps"] <= 1000:
        raise ValueError("impact_bps must be between 0 and 1000")
    if result["min_commission"] < 0:
        raise ValueError("min_commission must be non-negative")
    if not 0 < result["max_participation"] <= 1:
        raise ValueError("max_participation must be in (0, 1]")
    return result


def _finite_positive(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)) or value <= 0:
        raise ValueError(f"{name} must be finite and positive")
    return float(value)


def quote_execution(*, side, reference_price, quantity, volume, fee_rate, base_slippage, model):
    """Legacy all-or-reject quote retained for backwards compatibility."""
    requested = _finite_positive("quantity", quantity)
    available = _finite_positive("volume", volume)
    cfg = validate_execution_cost_model(model) or validate_execution_cost_model({})
    if requested / available > cfg["max_participation"] + 1e-12:
        raise ValueError("order exceeds configured maximum bar-volume participation")
    return _quote_for_quantity(side, reference_price, requested, available, fee_rate, base_slippage, cfg)


def quote_execution_with_partials(*, side, reference_price, quantity, volume,
                                  fee_rate, base_slippage, model):
    """Quote only the conservative capacity available in this bar.

    The caller must carry remaining_quantity to a later bar explicitly; this
    function never assumes that unfilled quantity executes automatically.
    """
    requested = _finite_positive("quantity", quantity)
    available = _finite_positive("volume", volume)
    cfg = validate_execution_cost_model(model) or validate_execution_cost_model({})
    capacity = available * cfg["max_participation"]
    filled = min(requested, capacity)
    quote = _quote_for_quantity(side, reference_price, filled, available, fee_rate, base_slippage, cfg)
    quote.update({
        "requested_quantity": requested,
        "filled_quantity": filled,
        "remaining_quantity": max(0.0, requested - filled),
        "fill_status": "filled" if filled >= requested - 1e-12 else "partially_filled",
    })
    return quote


def _quote_for_quantity(side, reference_price, quantity, volume, fee_rate, base_slippage, cfg):
    if side not in {"buy", "sell"}:
        raise ValueError("side must be buy or sell")
    values = (reference_price, fee_rate, base_slippage)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(float(v)) for v in values):
        raise ValueError("execution quote inputs must be finite numeric")
    if reference_price <= 0 or fee_rate < 0 or base_slippage < 0:
        raise ValueError("execution quote inputs outside valid range")
    participation = quantity / volume
    spread_rate = cfg["spread_bps"] / 20000.0
    impact_rate = cfg["impact_bps"] * sqrt(participation) / 10000.0
    adverse_rate = float(base_slippage) + spread_rate + impact_rate
    fill_price = float(reference_price) * (1.0 + adverse_rate if side == "buy" else 1.0 - adverse_rate)
    if fill_price <= 0 or not isfinite(fill_price):
        raise ValueError("execution cost model produced invalid fill price")
    notional = float(quantity) * fill_price
    proportional_fee = notional * float(fee_rate)
    return {
        "fill_price": fill_price,
        "notional": notional,
        "commission": max(cfg["min_commission"], proportional_fee),
        "proportional_commission": proportional_fee,
        "minimum_commission": cfg["min_commission"],
        "participation_rate": participation,
        "spread_cost": float(quantity) * float(reference_price) * spread_rate,
        "market_impact_cost": float(quantity) * float(reference_price) * impact_rate,
        "base_slippage_cost": float(quantity) * float(reference_price) * float(base_slippage),
    }
