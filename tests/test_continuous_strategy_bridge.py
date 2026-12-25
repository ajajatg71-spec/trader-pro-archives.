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
        return {"equity":self._state["cash_by_currency"]["USD"]+sum(self._state["positions"].get(s,{}).get("qty",0)*p for s,p in prices.items())}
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
           "BBB":[bar(start.replace(tzinfo=None),50),bar((start+timedelta(days=1)).replace(tzinfo=None),51),bar((start+timedelta(days=2)).replace(tzinfo=None),52)]}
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


def test_partial_execution_model_carries_unfilled_quantity_across_sessions(monkeypatch):
    monkeypatch.setattr(bridge, "make", lambda *args: DummyStrategy())
    start = datetime(2025, 1, 2, 16, tzinfo=timezone.utc)
    bars = {
        "AAA": [bar(start + timedelta(days=i), 100 + i) for i in range(5)],
        "BBB": [bar(start + timedelta(days=i), 50 + i) for i in range(5)],
    }
    # Constrain the entry bar's available volume so the intent cannot fill at once.
    for rows in bars.values():
        for row in rows:
            row.v = 1
    engine = FakeEngine()
    result = bridge.simulate_continuous_strategy(
        "dummy", bars, engine=engine, warmup=1, fee=0, slippage=0,
        execution_cost_model={"max_participation": 0.1},
    )
    assert result["broker_access"] is False
    assert result["orders_created"] == 0
    assert result["fills"]
    assert all(fill["qty"] <= 0.1 + 1e-12 for fill in result["fills"])
    # The target order is 50% of the initial $1,000 equity at the next open
    # ($102); three sessions each permit exactly 0.1 shares at 10% participation.
    expected_order_qty = 500.0 / 102.0
    assert sum(fill["qty"] for fill in result["fills"]) == pytest.approx(0.3)
    pending = result["portfolio_state"]["pending_intents"]
    assert len(pending) == 1
    assert pending[0]["_remaining_qty"] == pytest.approx(expected_order_qty - 0.3)
    assert result["decisions"][-1]["carried_partial_intents"] == 1


def test_bridge_stops_when_ledger_refuses_a_fill(monkeypatch):
    monkeypatch.setattr(bridge, "make", lambda *args: DummyStrategy())
    start = datetime(2025, 1, 2, 16, tzinfo=timezone.utc)
    bars = {"AAA": [bar(start + timedelta(days=i), 100+i) for i in range(4)],
            "BBB": [bar(start + timedelta(days=i), 50+i) for i in range(4)]}

    class RefusingEngine(FakeEngine):
        def execute_fill(self, fill, **kwargs):
            return False

    with pytest.raises(RuntimeError, match="refused fill"):
        bridge.simulate_continuous_strategy(
            "dummy", bars, engine=RefusingEngine(), warmup=1, fee=0, slippage=0,
        )


def test_partial_order_charges_minimum_commission_once_and_uses_unique_fill_ids(monkeypatch):
    monkeypatch.setattr(bridge, 'make', lambda *args: DummyStrategy())
    start = datetime(2025, 1, 2, 16, tzinfo=timezone.utc)
    bars = {'AAA': [bar(start + timedelta(days=i), 100+i) for i in range(5)],
            'BBB': [bar(start + timedelta(days=i), 50+i) for i in range(5)]}
    for rows in bars.values():
        for row in rows:
            row.v = 1000
    bars['AAA'][2].v = 1  # first fill is capacity-limited
    engine = FakeEngine()
    result = bridge.simulate_continuous_strategy(
        'dummy', bars, engine=engine, warmup=1, fee=0.0005, slippage=0,
        execution_cost_model={'max_participation': 0.1, 'min_commission': 5.0},
    )
    aaa_fills = [fill for fill in result['fills'] if fill['symbol'] == 'AAA']
    assert len(aaa_fills) >= 2
    assert len({fill['fill_id'] for fill in aaa_fills}) == len(aaa_fills)
    assert sum(fill['fees'] for fill in aaa_fills) == pytest.approx(5.0)
    assert result['portfolio_state']['pending_intents'] == []
