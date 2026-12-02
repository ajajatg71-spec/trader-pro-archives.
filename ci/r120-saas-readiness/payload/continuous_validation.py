"""Continuous walk-forward OOS validation, cost stress and block-bootstrap diagnostics.

This research-only module never connects to a broker or creates executable orders.
"""
from __future__ import annotations

import random
from math import isfinite
from statistics import mean, pstdev

from research_v1.backtesting.portfolio_backtest import simulate_portfolio
from research_v1.backtesting.portfolio_state import PortfolioState
from research_v1.backtesting.execution_costs import validate_execution_cost_model
from research_v1.risk.risklib import var_cvar


def _validate_folds(folds: list[dict], n: int) -> None:
    if not isinstance(folds, list) or not folds:
        raise ValueError("folds must be a non-empty list")
    previous_end = None
    for row in folds:
        if not isinstance(row, dict) or not isinstance(row.get("selected_params"), dict):
            raise ValueError("Chaque fold doit contenir selected_params")
        start, end = row.get("test_start_index"), row.get("test_end_index_exclusive")
        if any(isinstance(v, bool) or not isinstance(v, int) for v in (start, end)):
            raise ValueError("Bornes de fold invalides")
        if start < 1 or end <= start or end > n:
            raise ValueError("Bornes de fold hors historique")
        if previous_end is not None and start != previous_end:
            raise ValueError("Les fenêtres OOS doivent être contiguës et non chevauchantes")
        previous_end = end


def _drawdown_diagnostics(equity_curve: list[float]) -> dict:
    """Summarize peak-to-trough episodes; depths are negative percentages."""
    if not isinstance(equity_curve, list) or not equity_curve:
        raise ValueError("equity_curve must be a non-empty list")
    values = []
    for value in equity_curve:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)) or value <= 0:
            raise ValueError("equity_curve must contain finite positive values")
        values.append(float(value))

    peak, peak_index, active = values[0], 0, None
    episodes, underwater_depths = [], []
    max_drawdown = 0.0

    def close_episode(row, recovery_index, recovered):
        end_index = recovery_index if recovered else len(values) - 1
        episodes.append({
            "start_index": row["start_index"], "peak_index": row["peak_index"],
            "trough_index": row["trough_index"],
            "recovery_index": recovery_index if recovered else None,
            "duration_bars": max(0, end_index - row["start_index"] + (0 if recovered else 1)),
            "depth_pct": round((row["trough_equity"] / row["peak_equity"] - 1.0) * 100.0, 4),
            "recovered": recovered,
        })

    for index, value in enumerate(values[1:], start=1):
        if value >= peak:
            underwater_depths.append(0.0)
            if active is not None:
                close_episode(active, index, True)
                active = None
            peak, peak_index = value, index
            continue
        depth = value / peak - 1.0
        underwater_depths.append(depth)
        max_drawdown = min(max_drawdown, depth)
        if active is None:
            active = {"start_index": index, "peak_index": peak_index,
                      "peak_equity": peak, "trough_index": index, "trough_equity": value}
        elif value < active["trough_equity"]:
            active["trough_index"], active["trough_equity"] = index, value

    if active is not None:
        close_episode(active, None, False)

    depths = sorted(-value * 100.0 for value in underwater_depths)
    p95_index = min(len(depths) - 1, int(0.95 * (len(depths) - 1))) if depths else 0
    durations = [row["duration_bars"] for row in episodes]
    return {
        "max_drawdown_pct": round(max_drawdown * 100.0, 4),
        "episode_count": len(episodes),
        "recovered_episode_count": sum(1 for row in episodes if row["recovered"]),
        "unrecovered_episode_count": sum(1 for row in episodes if not row["recovered"]),
        "max_duration_bars": max(durations, default=0),
        "mean_duration_bars": round(mean(durations), 4) if durations else 0.0,
        "p95_underwater_depth_pct": round(depths[p95_index], 4) if depths else 0.0,
        "deepest_episodes": sorted(episodes, key=lambda row: row["depth_pct"])[:5],
    }


def _tail_risk_diagnostics(returns: list[float]) -> dict:
    """Historical daily VaR/CVaR at 95%; loss magnitudes are positive percentages."""
    if any(isinstance(value, bool) or not isinstance(value, (int, float))
           or not isfinite(float(value)) or value <= -1.0 for value in returns):
        raise ValueError("returns must be finite numeric values greater than -100%")
    risk = var_cvar(returns, level=0.95)
    if risk is None:
        return {"status": "INSUFFICIENT_OBSERVATIONS", "observations": len(returns),
                "var95_pct": None, "cvar95_pct": None}
    return {"status": "DIAGNOSTIC_ONLY", "observations": len(returns),
            "var95_pct": round(risk[0] * 100.0, 4),
            "cvar95_pct": round(risk[1] * 100.0, 4)}


def _block_bootstrap(returns: list[float], *, block_size: int, samples: int, seed: int) -> dict:
    if any(isinstance(value, bool) or not isinstance(value, (int, float))
           or not isfinite(float(value)) or value <= -1.0 for value in returns):
        raise ValueError("returns must be finite numeric values greater than -100%")
    if len(returns) < 20:
        return {"status": "INSUFFICIENT_OBSERVATIONS", "observations": len(returns)}
    if isinstance(block_size, bool) or not isinstance(block_size, int) or not 1 <= block_size <= len(returns):
        raise ValueError("block_size invalide")
    if isinstance(samples, bool) or not isinstance(samples, int) or not 200 <= samples <= 20000:
        raise ValueError("samples doit être compris entre 200 et 20000")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed doit être un entier")
    rng = random.Random(seed)
    n = len(returns)
    terminal_returns, mean_returns, drawdown_values, cvar_values = [], [], [], []
    for _ in range(samples):
        draw = []
        while len(draw) < n:
            start = rng.randrange(n)
            draw.extend(returns[(start + offset) % n] for offset in range(block_size))
        draw = draw[:n]
        growth = 1.0
        for value in draw:
            growth *= 1.0 + value
        terminal_returns.append(growth - 1.0)
        mean_returns.append(mean(draw))
        sample_equity = [1.0]
        for value in draw:
            sample_equity.append(sample_equity[-1] * (1.0 + value))
        drawdown_values.append(_drawdown_diagnostics(sample_equity)["max_drawdown_pct"])
        sample_risk = var_cvar(draw, level=0.95)
        cvar_values.append(float(sample_risk[1] * 100.0) if sample_risk is not None else 0.0)
    terminal_returns.sort()
    mean_returns.sort()
    drawdown_values.sort()
    cvar_values.sort()
    lo, hi = int(0.025 * (samples - 1)), int(0.975 * (samples - 1))
    return {
        "status": "DIAGNOSTIC_ONLY",
        "method": "circular_moving_block_bootstrap",
        "block_size": block_size,
        "samples": samples,
        "seed": seed,
        "observations": n,
        "terminal_return_ci_95_pct": [round(terminal_returns[lo] * 100, 4), round(terminal_returns[hi] * 100, 4)],
        "mean_daily_return_ci_95_pct": [round(mean_returns[lo] * 100, 6), round(mean_returns[hi] * 100, 6)],
        "max_drawdown_ci_95_pct": [round(drawdown_values[lo], 4), round(drawdown_values[hi], 4)],
        "cvar95_ci_95_pct": [round(cvar_values[lo], 4), round(cvar_values[hi], 4)],
        "warning": "Intervalle conditionnel aux données, à la stratégie et au modèle de coûts fournis ; ne corrige pas à lui seul le data snooping ni les biais de données.",
    }


def run_continuous_oos(kind: str, bars_by_symbol: dict, folds: list[dict], *,
                       initial_cash: float = 100_000.0, fee: float = 0.0005,
                       slippage: float = 0.0005, warmup: int = 60,
                       cost_multipliers: tuple[float, ...] = (1.0, 1.5, 2.0),
                       bootstrap_samples: int = 2000, bootstrap_block_size: int = 5,
                       bootstrap_seed: int = 20261202,
                       execution_cost_model: dict | None = None) -> dict:
    """Replay selected OOS parameters on one persistent portfolio for each cost case."""
    if not isinstance(bars_by_symbol, dict) or len(bars_by_symbol) < 2:
        raise ValueError("Au moins deux séries OHLCV sont requises")
    lengths = {len(rows) for rows in bars_by_symbol.values()}
    if len(lengths) != 1:
        raise ValueError("Historique non synchronisé")
    n = next(iter(lengths))
    _validate_folds(folds, n)
    if not isfinite(float(initial_cash)) or initial_cash <= 0:
        raise ValueError("initial_cash doit être strictement positif")
    if not isfinite(float(fee)) or not isfinite(float(slippage)) or not 0 <= fee <= .02 or not 0 <= slippage <= .02:
        raise ValueError("Frais et slippage doivent être finis et compris entre 0 et 2 %")
    if not isinstance(cost_multipliers, tuple) or not cost_multipliers or 1.0 not in cost_multipliers:
        raise ValueError("cost_multipliers doit être un tuple contenant le scénario 1.0")
    if any(isinstance(x, bool) or not isfinite(float(x)) or x < 1.0 or x > 4.0 for x in cost_multipliers):
        raise ValueError("Multiplicateur de coûts hors limites (1 à 4)")
    base_execution_cost_model = validate_execution_cost_model(execution_cost_model)
    first_start = folds[0]["test_start_index"]
    symbols = sorted(str(s).strip().upper() for s in bars_by_symbol)
    base_state = PortfolioState(
        universe=symbols, cash=float(initial_cash), last_index=first_start - 1,
        last_timestamp=bars_by_symbol[symbols[0]][first_start - 1].ts,
        last_equity=float(initial_cash),
    ).validate()
    scenarios = []
    for multiplier in cost_multipliers:
        scenario_fee, scenario_slippage = fee * multiplier, slippage * multiplier
        if scenario_fee > .02 or scenario_slippage > .02:
            raise ValueError("Scénario de stress supérieur au plafond de coûts du simulateur")
        state = PortfolioState.from_dict(base_state.to_dict())
        scenario_cost_model = None
        if base_execution_cost_model is not None:
            scenario_cost_model = dict(base_execution_cost_model)
            scenario_cost_model['spread_bps'] *= multiplier
            scenario_cost_model['impact_bps'] *= multiplier
            scenario_cost_model['min_commission'] *= multiplier
        curve = [float(initial_cash)]
        segment_results = []
        for fold in folds:
            result = simulate_portfolio(
                kind, bars_by_symbol, params=fold["selected_params"],
                initial_cash=initial_cash, fee=scenario_fee, slip=scenario_slippage,
                warmup=warmup, include_asset_weights=False, state=state,
                start_index=fold["test_start_index"], end_index=fold["test_end_index_exclusive"],
                execution_cost_model=scenario_cost_model,
            )
            state = PortfolioState.from_dict(result["portfolio_state"])
            curve.extend(result["equity_curve"])
            segment_results.append({
                "test_start_index": fold["test_start_index"],
                "test_end_index_exclusive": fold["test_end_index_exclusive"],
                "selected_params": dict(fold["selected_params"]),
                "final_equity": result["final_equity"],
                "fees_cumulative": result["costs"]["cumulative_fees"],
                "slippage_cumulative": result["costs"]["cumulative_slippage"],
            })
        returns = [right / left - 1.0 for left, right in zip(curve, curve[1:]) if left > 0]
        drawdown = _drawdown_diagnostics(curve)
        tail_risk = _tail_risk_diagnostics(returns)
        vol = pstdev(returns) if len(returns) > 1 else 0.0
        years = len(returns) / 252.0
        terminal = curve[-1] / curve[0] - 1.0
        scenarios.append({
            "cost_multiplier": multiplier,
            "fee_rate": scenario_fee,
            "slippage_rate": scenario_slippage,
            "initial_equity": round(curve[0], 2),
            "final_equity": round(curve[-1], 2),
            "total_return_pct": round(terminal * 100, 4),
            "cagr_pct": round(((curve[-1] / curve[0]) ** (1 / years) - 1) * 100, 4) if years > 0 and curve[-1] > 0 else -100.0,
            "max_drawdown_pct": drawdown["max_drawdown_pct"],
            "drawdown_diagnostics": drawdown,
            "var95_pct": tail_risk["var95_pct"],
            "cvar95_pct": tail_risk["cvar95_pct"],
            "tail_risk_status": tail_risk["status"],
            "sharpe": round(mean(returns) / vol * (252 ** .5), 4) if vol else 0.0,
            "observations": len(returns),
            "fees_total": round(state.cumulative_fees, 6),
            "slippage_total": round(state.cumulative_slippage, 6),
            "spread_cost_total": round(sum(fill.get("spread_cost", 0.0) for fill in state.fills), 6),
            "market_impact_cost_total": round(sum(fill.get("market_impact_cost", 0.0) for fill in state.fills), 6),
            "execution_cost_model": scenario_cost_model,
            "closed_trades": len(state.closed_trades),
            "open_positions": {k: dict(v) for k, v in state.positions.items()},
            "equity_curve": [round(x, 6) for x in curve],
            "segments": segment_results,
            "bootstrap": _block_bootstrap(returns, block_size=bootstrap_block_size,
                                           samples=bootstrap_samples, seed=bootstrap_seed),
        })
    return {
        "mode": "RESEARCH_CONTINUOUS_WALK_FORWARD_OOS",
        "strategy": kind,
        "fold_count": len(folds),
        "capital_policy": "single_persistent_portfolio_across_non_overlapping_oos_folds",
        "cost_scenarios": scenarios,
        "broker_access": False,
        "orders_created": 0,
        "capital_authorized": False,
        "limitations": [
            "selection remains determined by the supplied walk-forward folds; no fold test data is used for parameter selection",
            "this is a continuous historical simulation, not live or paper execution evidence",
            "optional execution-cost model estimates half-spread, square-root volume impact, minimum commissions and a hard participation cap; it still omits borrow, funding, FX conversion, queue position, partial fills and intrabar liquidity",
            "block bootstrap is conditional on the observed return sequence and does not eliminate selection bias, survivorship bias or bad source data",
        ],
    }
