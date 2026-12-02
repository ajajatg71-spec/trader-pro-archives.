import math
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from research_v1.backtesting.execution_costs import quote_execution, validate_execution_cost_model
from research_v1.backtesting.portfolio_backtest import simulate_portfolio

def _series(drift, phase=0.0, n=220, volume=100_000):
    rows = []
    for i in range(n):
        close = 80 + drift * i + math.sin(i / 5 + phase) * 1.8
        op = close - 0.15
        rows.append(SimpleNamespace(o=op, h=close + 1, l=close - 1, c=close, v=volume,
            ts=(datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(days=i)).isoformat()))
    return rows

class ExecutionCostTests(unittest.TestCase):
    def setUp(self):
        self.data = {"AAA": _series(.22), "BBB": _series(.12, 1.2), "CCC": _series(.08, 2.1)}

    def test_quote_includes_half_spread_impact_and_minimum_commission(self):
        quote = quote_execution(side="buy", reference_price=100, quantity=100, volume=10_000,
            fee_rate=.0001, base_slippage=.0001,
            model={"spread_bps": 10, "impact_bps": 20, "min_commission": 2, "max_participation": .1})
        self.assertGreater(quote["fill_price"], 100)
        self.assertEqual(quote["commission"], 2)
        self.assertGreater(quote["spread_cost"], 0)
        self.assertGreater(quote["market_impact_cost"], 0)
        self.assertAlmostEqual(quote["participation_rate"], .01)

    def test_refuses_volume_participation_above_limit(self):
        with self.assertRaisesRegex(ValueError, "maximum bar-volume"):
            quote_execution(side="buy", reference_price=10, quantity=101, volume=100,
                fee_rate=.001, base_slippage=.001, model={"max_participation": .1})

    def test_cost_model_changes_fills_and_reports_cost_components(self):
        params={"lookback":60,"top_n":1,"exit_rank":2,"position_pct":.8,"abs_min":-.2}
        base=simulate_portfolio("dual_momentum",self.data,params=params,initial_cash=50_000,warmup=70)
        stressed=simulate_portfolio("dual_momentum",self.data,params=params,initial_cash=50_000,warmup=70,
            execution_cost_model={"spread_bps":8,"impact_bps":15,"min_commission":1,"max_participation":.1})
        self.assertEqual(stressed["orders_created"],0)
        self.assertLessEqual(stressed["final_equity"],base["final_equity"])
        self.assertGreater(stressed["costs"]["spread"],0)
        self.assertGreater(stressed["costs"]["market_impact"],0)
        self.assertTrue(all("participation_rate" in fill for fill in stressed["fills"]))

    def test_invalid_cost_model_rejected(self):
        with self.assertRaises(ValueError): validate_execution_cost_model({"spread_bps":float("nan")})
        with self.assertRaises(ValueError): validate_execution_cost_model({"max_participation":0})

if __name__ == "__main__":
    unittest.main()


def test_sell_quote_is_adverse_and_exact_participation_cap_is_allowed():
    model = {"spread_bps": 10, "impact_bps": 20,
             "min_commission": 0.0, "max_participation": 0.1}
    sell = quote_execution(side="sell", reference_price=100, quantity=10, volume=100,
                           fee_rate=0.0001, base_slippage=0.0001, model=model)
    assert sell["fill_price"] < 100
    assert sell["participation_rate"] == 0.1
    assert sell["spread_cost"] > 0
    assert sell["market_impact_cost"] > 0
