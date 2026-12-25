"""Conservative, broker-independent execution-cost estimates for research backtests."""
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

def quote_execution(*, side, reference_price, quantity, volume, fee_rate, base_slippage, model):
    if side not in {"buy", "sell"}:
        raise ValueError("side must be buy or sell")
    values = (reference_price, quantity, volume, fee_rate, base_slippage)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(float(v)) for v in values):
        raise ValueError("execution quote inputs must be finite numeric")
    if reference_price <= 0 or quantity <= 0 or volume <= 0 or fee_rate < 0 or base_slippage < 0:
        raise ValueError("execution quote inputs outside valid range")
    cfg = validate_execution_cost_model(model) or validate_execution_cost_model({})
    participation = quantity / volume
    if participation > cfg["max_participation"] + 1e-12:
        raise ValueError("order exceeds configured maximum bar-volume participation")
    spread_rate = cfg["spread_bps"] / 20000.0
    impact_rate = cfg["impact_bps"] * sqrt(participation) / 10000.0
    adverse_rate = float(base_slippage) + spread_rate + impact_rate
    fill_price = float(reference_price) * (1.0 + adverse_rate if side == "buy" else 1.0 - adverse_rate)
    if fill_price <= 0 or not isfinite(fill_price):
        raise ValueError("execution cost model produced invalid fill price")
    notional = float(quantity) * fill_price
    proportional_fee = notional * float(fee_rate)
    return {"fill_price": fill_price, "notional": notional,
            "commission": max(cfg["min_commission"], proportional_fee),
            "participation_rate": participation,
            "spread_cost": float(quantity) * float(reference_price) * spread_rate,
            "market_impact_cost": float(quantity) * float(reference_price) * impact_rate,
            "base_slippage_cost": float(quantity) * float(reference_price) * float(base_slippage)}
