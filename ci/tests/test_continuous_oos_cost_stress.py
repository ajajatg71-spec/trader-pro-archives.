import math
import random
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from research_v1.backtesting.continuous_validation import (
    run_continuous_oos, _drawdown_diagnostics, _tail_risk_diagnostics,
)
from research_v1.backtesting.walk_forward import run_walk_forward_parameter_search


def _bars(seed, count=360):
    rng = random.Random(seed)
    price = 100.0
    rows = []
    for index in range(count):
        price *= math.exp(0.0003 + rng.gauss(0, 0.006))
        open_price = price * (1 + rng.uniform(-0.001, 0.001))
        spread = price * 0.008
        rows.append(SimpleNamespace(
            o=open_price, h=max(open_price, price) + spread,
            l=min(open_price, price) - spread, c=price,
            v=100000 + rng.randrange(10000),
            ts=(datetime(2020, 1, 1, tzinfo=timezone.utc) + timedelta(days=index)).isoformat(),
        ))
    return rows


@pytest.fixture(scope="module")
def continuous_inputs():
    bars = {"AAA": _bars(101), "BBB": _bars(202)}
    folds = run_walk_forward_parameter_search(
        "low_volatility", bars,
        [{"vol_n": 20, "top_n": 1}, {"vol_n": 40, "top_n": 2}],
        train_bars=240, validation_bars=30, test_bars=40, step_bars=40,
    )["folds"]
    return bars, folds


def test_oos_folds_replay_on_one_persistent_portfolio(continuous_inputs):
    bars, folds = continuous_inputs
    report = run_continuous_oos("low_volatility", bars, folds, initial_cash=50000,
        warmup=60, cost_multipliers=(1.0,), bootstrap_samples=200, bootstrap_block_size=5)
    scenario = report["cost_scenarios"][0]
    assert report["capital_policy"] == "single_persistent_portfolio_across_non_overlapping_oos_folds"
    assert scenario["initial_equity"] == 50000
    assert len(scenario["equity_curve"]) == scenario["observations"] + 1
    assert len(scenario["segments"]) == len(folds)
    assert report["capital_authorized"] is False
    assert report["orders_created"] == 0


def test_cost_stress_reports_higher_costs_without_changing_selection(continuous_inputs):
    bars, folds = continuous_inputs
    report = run_continuous_oos("low_volatility", bars, folds, initial_cash=50000,
        warmup=60, cost_multipliers=(1.0, 1.5, 2.0), bootstrap_samples=200, bootstrap_block_size=5)
    base, stress = report["cost_scenarios"][0], report["cost_scenarios"][-1]
    assert stress["fees_total"] >= base["fees_total"]
    assert stress["slippage_total"] >= base["slippage_total"]
    assert base["segments"][0]["selected_params"] == stress["segments"][0]["selected_params"]


def test_bootstrap_is_reproducible_and_discloses_conditional_limit(continuous_inputs):
    bars, folds = continuous_inputs
    kwargs = dict(initial_cash=50000, warmup=60, cost_multipliers=(1.0,),
                  bootstrap_samples=200, bootstrap_block_size=5, bootstrap_seed=99)
    first = run_continuous_oos("low_volatility", bars, folds, **kwargs)
    second = run_continuous_oos("low_volatility", bars, folds, **kwargs)
    assert first["cost_scenarios"][0]["bootstrap"] == second["cost_scenarios"][0]["bootstrap"]
    assert "does not eliminate" in " ".join(first["limitations"])



def test_drawdown_episode_depth_duration_and_unrecovered_state_are_reported():
    report = _drawdown_diagnostics([100.0, 110.0, 99.0, 88.0, 110.0, 121.0, 108.9, 121.0])
    assert report["max_drawdown_pct"] == -20.0
    assert report["episode_count"] == 2
    assert report["recovered_episode_count"] == 2
    assert report["unrecovered_episode_count"] == 0
    assert report["max_duration_bars"] == 2
    assert report["deepest_episodes"][0]["trough_index"] == 3

    open_drawdown = _drawdown_diagnostics([100.0, 95.0, 80.0])
    assert open_drawdown["unrecovered_episode_count"] == 1
    assert open_drawdown["deepest_episodes"][0]["recovered"] is False
    assert open_drawdown["deepest_episodes"][0]["recovery_index"] is None


def test_historical_var_cvar_and_bootstrap_confidence_intervals_are_reported(continuous_inputs):
    bars, folds = continuous_inputs
    returns = [-0.10, -0.08, -0.06, -0.04, -0.02, -0.01] + [0.001] * 94
    tail = _tail_risk_diagnostics(returns)
    assert tail["status"] == "DIAGNOSTIC_ONLY"
    assert tail["var95_pct"] > 0
    assert tail["cvar95_pct"] >= tail["var95_pct"]

    report = run_continuous_oos(
        "low_volatility", bars, folds, initial_cash=50000, warmup=60,
        cost_multipliers=(1.0,), bootstrap_samples=200, bootstrap_block_size=5,
    )
    scenario = report["cost_scenarios"][0]
    assert scenario["tail_risk_status"] in {"DIAGNOSTIC_ONLY", "INSUFFICIENT_OBSERVATIONS"}
    assert "drawdown_diagnostics" in scenario
    assert "max_drawdown_ci_95_pct" in scenario["bootstrap"]
    assert "cvar95_ci_95_pct" in scenario["bootstrap"]


def test_drawdown_rejects_non_positive_or_non_finite_equity():
    with pytest.raises(ValueError, match="finite positive"):
        _drawdown_diagnostics([100.0, float("nan")])
    with pytest.raises(ValueError, match="finite positive"):
        _drawdown_diagnostics([100.0, 0.0])

def test_rejects_non_contiguous_oos_folds(continuous_inputs):
    bars, folds = continuous_inputs
    broken = [dict(row) for row in folds]
    broken[1]["test_start_index"] += 1
    with pytest.raises(ValueError, match="contiguës"):
        run_continuous_oos("low_volatility", bars, broken, cost_multipliers=(1.0,))


def test_continuous_oos_passes_spread_impact_and_minimum_commission_to_fills(continuous_inputs):
    bars, folds = continuous_inputs
    report = run_continuous_oos(
        "low_volatility", bars, folds, initial_cash=50000, warmup=60,
        cost_multipliers=(1.0, 2.0),
        execution_cost_model={
            "spread_bps": 8, "impact_bps": 12,
            "min_commission": 1.0, "max_participation": 0.1,
        },
        bootstrap_samples=200, bootstrap_block_size=5,
    )
    base, stress = report["cost_scenarios"]
    assert base["spread_cost_total"] > 0
    assert base["market_impact_cost_total"] > 0
    assert stress["spread_cost_total"] >= base["spread_cost_total"]
    assert stress["market_impact_cost_total"] >= base["market_impact_cost_total"]
