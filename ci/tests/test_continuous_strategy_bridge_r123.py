from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
import research_v1.backtesting.continuous_strategy_bridge as bridge

class FakeEngine:
    def __init__(self):
        self.ledger=SimpleNamespace(base_currency="USD")
        self._state={"active_symbols":["AAA","BBB"],"positions":{},"cash_by_currency":{"USD":1000}}
        self._cursor=-1; self._pending=[]; self.fills=[]; self.sessions=[]
    @property
    def state(self): return self._state
    def checkpoint(self): return {"last_index":self._cursor,"pending_intents":list(self._pending)}
    def open_session(self,**kwargs): self.sessions.append(kwargs)
    def mark(self,prices,**kwargs):
        position_values = {
            symbol: {"base_value": float(position.get("qty", 0)) * float(prices[symbol])}
            for symbol, position in self._state["positions"].items() if symbol in prices
        }
        return {"equity":self._state["cash_by_currency"]["USD"]+sum(v["base_value"] for v in position_values.values()),
                "positions":position_values}
    def execute_fill(self,fill,**kwargs):
        self.fills.append(fill); s=fill["symbol"]
        if fill["side"]=="buy":
            self._state["cash_by_currency"]["USD"]-=fill["qty"]*fill["price"]+fill["fees"]
            self._state["positions"][s]={"qty":fill["qty"],"avg":fill["price"],"currency":"USD","held_since":fill["timestamp"]}
        else:
            self._state["cash_by_currency"]["USD"]+=fill["qty"]*fill["price"]-fill["fees"]
            self._state["positions"].pop(s,None)
        return True
    def seal_decision(self,intents,*,last_index): self._pending=list(intents); self._cursor=last_index; return True

class DummyStrategy:
    params={"position_pct":0.5}; universe=[]
    def evaluate(self,ctx):
        if not ctx.positions:
            return [SimpleNamespace(strategy="dummy",symbol="AAA",side="buy",kind="entry",reason="test",weight=.5,confidence=1,evidence=[],notional=None)]
        return []

def bar(ts,close): return SimpleNamespace(ts=ts.isoformat(),o=close,h=close+1,l=close-1,c=close,v=100000)

def test_strategy_bridge_routes_close_decision_to_next_open_fill(monkeypatch):
    monkeypatch.setattr(bridge,"make",lambda *args:DummyStrategy())
    start=datetime(2025,1,2,16,tzinfo=timezone.utc)
    bars={"AAA":[bar(start+timedelta(days=i),100+i) for i in range(4)],
          "BBB":[bar(start+timedelta(days=i),50+i) for i in range(4)]}
    engine=FakeEngine()
    result=bridge.simulate_continuous_strategy("dummy",bars,engine=engine,warmup=1,fee=0,slippage=0)
    assert result["mode"]=="RESEARCH_CONTINUOUS_LEDGER"
    assert engine.fills[0]["timestamp"]==(start+timedelta(days=2)).isoformat()
    assert engine.fills[0]["price"]==102
    assert engine.fills[0]["symbol"]=="AAA"
    assert engine.sessions[0]["session_date"]==start.date()
    assert result["portfolio_state"]["last_index"]==3
    assert result["broker_access"] is False and result["orders_created"]==0

def test_bridge_rejects_unsynchronized_or_naive_bars():
    start=datetime(2025,1,2,16,tzinfo=timezone.utc)
    bars={"AAA":[bar(start,100),bar(start+timedelta(days=1),101),bar(start+timedelta(days=2),102)],
          "BBB":[bar(start,50),bar(start+timedelta(days=2),51),bar(start+timedelta(days=3),52)]}
    with pytest.raises(ValueError,match="identical timestamps"): bridge._validate_bars(bars,1)
    naive={"AAA":[bar(start.replace(tzinfo=None),100),bar((start+timedelta(days=1)).replace(tzinfo=None),101),bar((start+timedelta(days=2)).replace(tzinfo=None),102)],
           "BBB":[bar(start.replace(tzinfo=None),50),bar((start+timedelta(days=1)).replace(tzinfo=None),51),bar((start+timedelta(days=2)).replace(tzinfo=None),102)]}
    with pytest.raises(ValueError,match="timezone"): bridge._validate_bars(naive,1)


@pytest.mark.parametrize("kwargs", [
    {"fee": float("nan")},
    {"fee": float("inf")},
    {"fee": True},
    {"slippage": float("nan")},
    {"slippage": float("-inf")},
    {"slippage": False},
])
def test_bridge_rejects_non_finite_or_boolean_cost_parameters(monkeypatch, kwargs):
    monkeypatch.setattr(bridge, "make", lambda *args: DummyStrategy())
    start = datetime(2025, 1, 2, 16, tzinfo=timezone.utc)
    bars = {"AAA": [bar(start + timedelta(days=i), 100+i) for i in range(4)],
            "BBB": [bar(start + timedelta(days=i), 50+i) for i in range(4)]}
    with pytest.raises(ValueError, match="fee|slippage"):
        bridge.simulate_continuous_strategy("dummy", bars, engine=FakeEngine(), warmup=1, **kwargs)


@pytest.mark.parametrize("end_index", [True, False, 2.5, "3"])
def test_bridge_rejects_non_integer_end_index(monkeypatch, end_index):
    monkeypatch.setattr(bridge, "make", lambda *args: DummyStrategy())
    start = datetime(2025, 1, 2, 16, tzinfo=timezone.utc)
    bars = {"AAA": [bar(start + timedelta(days=i), 100+i) for i in range(4)],
            "BBB": [bar(start + timedelta(days=i), 50+i) for i in range(4)]}
    with pytest.raises(ValueError, match="end_index"):
        bridge.simulate_continuous_strategy("dummy", bars, engine=FakeEngine(), warmup=1, end_index=end_index)


def test_bridge_rejects_multiple_bars_in_one_ledger_session_date():
    start = datetime(2025, 1, 2, 14, tzinfo=timezone.utc)
    times = [start, start.replace(hour=16), start + timedelta(days=1)]
    bars = {"AAA": [bar(times[0], 100), bar(times[1], 101), bar(times[2], 102)],
            "BBB": [bar(times[0], 50), bar(times[1], 51), bar(times[2], 52)]}
    with pytest.raises(ValueError, match="one bar per symbol per session date"):
        bridge._validate_bars(bars, 1)


def test_bridge_exposure_uses_fx_converted_position_values_not_native_cash_sum(monkeypatch):
    from research_v1.backtesting.continuous_portfolio_engine import ContinuousPortfolioEngine

    class HoldStrategy:
        params = {}
        universe = []
        def evaluate(self, context):
            return []

    monkeypatch.setattr(bridge, "make", lambda *args: HoldStrategy())
    start = datetime(2025, 1, 2, 16, tzinfo=timezone.utc)
    bars = {
        "AAA": [bar(start + timedelta(days=i), 100 + i) for i in range(4)],
        "BBB": [bar(start + timedelta(days=i), 50 + i) for i in range(4)],
    }
    engine = ContinuousPortfolioEngine(
        base_currency="USD", cash_by_currency={"USD": 1000, "EUR": 500},
        active_symbols=["AAA", "BBB"],
        positions={"AAA": {"qty": 2, "avg": 90, "currency": "EUR",
                            "held_since": "2024-01-01T00:00:00+00:00"}},
    )
    membership = [
        {"universe_id": "TEST", "symbol": symbol, "action": "ADD",
         "effective_at": start - timedelta(days=30),
         "available_at": start - timedelta(days=30),
         "event_id": f"add-{symbol}", "source": "test-universe"}
        for symbol in ("AAA", "BBB")
    ]

    def fx_at(decision_time):
        return [{
            "base_currency": "EUR", "quote_currency": "USD", "rate": 1.1,
            "observed_at": decision_time - timedelta(seconds=30),
            "available_at": decision_time - timedelta(seconds=20),
            "source": "test-fx",
        }]

    result = bridge.simulate_continuous_strategy(
        "hold", bars, engine=engine, warmup=1, fee=0, slippage=0,
        currencies={"AAA": "EUR", "BBB": "USD"}, fx_quotes_at=fx_at,
        membership_events=membership, universe_id="TEST",
    )

    # USD cash 1,000 + EUR cash 500*1.1 + EUR position 2*100*1.1 = USD 1,770.
    # Gross exposure is the EUR position's USD value (220), not equity minus
    # the unconverted native cash sum (which would incorrectly report 270).
    assert result["equity_curve"][0] == pytest.approx(1770)
    assert result["exposure_curve"][0] == pytest.approx(220 / 1770)

def test_bridge_exposure_is_gross_and_short_values_do_not_offset(monkeypatch):
    class HoldStrategy:
        params = {}
        universe = []
        def evaluate(self, context):
            return []

    monkeypatch.setattr(bridge, "make", lambda *args: HoldStrategy())
    start = datetime(2025, 1, 2, 16, tzinfo=timezone.utc)
    bars = {
        "AAA": [bar(start + timedelta(days=i), 100 + i) for i in range(4)],
        "BBB": [bar(start + timedelta(days=i), 50 + i) for i in range(4)],
    }
    engine = FakeEngine()
    engine.state["positions"]["AAA"] = {
        "qty": -2, "avg": 100, "currency": "USD",
        "held_since": "2024-01-01T00:00:00+00:00",
    }
    engine.state["positions"]["BBB"] = {
        "qty": 1, "avg": 50, "currency": "USD",
        "held_since": "2024-01-01T00:00:00+00:00",
    }

    result = bridge.simulate_continuous_strategy(
        "hold", bars, engine=engine, warmup=1, fee=0, slippage=0,
    )

    # At checkpoint index 0, AAA is -200 and BBB is +50: equity is 850,
    # but gross exposure is 200 + 50 = 250, not the net 150.
    assert result["equity_curve"][0] == pytest.approx(850)
    assert result["exposure_curve"][0] == pytest.approx(250 / 850)



def test_partial_fill_checkpoint_preserves_exact_remaining_quantity(monkeypatch):
    monkeypatch.setattr(bridge, "make", lambda *args: DummyStrategy())
    start = datetime(2025, 1, 2, 16, tzinfo=timezone.utc)
    bars = {
        "AAA": [bar(start + timedelta(days=i), 100 + i) for i in range(5)],
        "BBB": [bar(start + timedelta(days=i), 50 + i) for i in range(5)],
    }
    for rows in bars.values():
        for row in rows:
            row.v = 1
    engine = FakeEngine()
    result = bridge.simulate_continuous_strategy(
        "dummy", bars, engine=engine, warmup=1, fee=0, slippage=0,
        execution_cost_model={"max_participation": 0.1},
    )
    expected_order_qty = 500.0 / 102.0
    assert sum(fill["qty"] for fill in result["fills"]) == pytest.approx(0.3)
    pending = result["portfolio_state"]["pending_intents"]
    assert len(pending) == 1
    assert pending[0]["_remaining_qty"] == pytest.approx(expected_order_qty - 0.3)
    assert result["decisions"][-1]["carried_partial_intents"] == 1


def test_bridge_stops_when_ledger_refuses_a_fill(monkeypatch):
    monkeypatch.setattr(bridge, "make", lambda *args: DummyStrategy())
    start = datetime(2025, 1, 2, 16, tzinfo=timezone.utc)
    bars = {
        "AAA": [bar(start + timedelta(days=i), 100 + i) for i in range(4)],
        "BBB": [bar(start + timedelta(days=i), 50 + i) for i in range(4)],
    }

    class RefusingEngine(FakeEngine):
        def execute_fill(self, fill, **kwargs):
            return False

    with pytest.raises(RuntimeError, match="refused fill"):
        bridge.simulate_continuous_strategy(
            "dummy", bars, engine=RefusingEngine(), warmup=1, fee=0, slippage=0,
        )
