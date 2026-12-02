from unittest.mock import patch

from research_v1.strategies.cycle import run_cycle


class Ledger:
    realized = {}

    def positions(self, _strategy):
        return {}


def test_research_cycle_redacts_internal_strategy_exception_text():
    definition = {
        "name": "faulty-strategy",
        "state": "active",
        "budget": 1000.0,
        "priority": 1,
        "kind": "momentum",
        "params": {},
        "universe": ["AAA"],
        "risk_limits": {},
    }
    with patch("research_v1.strategies.cycle.make", side_effect=RuntimeError("api_key=TOP-SECRET database=private")):
        result = run_cycle(
            [definition], Ledger(), data={}, prices={}, equity_total=1000.0,
            now="2026-12-02T10:00:00+00:00", settings={"enabled": False},
        )

    assert len(result["errors"]) == 1
    error = result["errors"][0]
    assert error["error"] == "Erreur interne de stratégie"
    assert error["error_code"] == "STRATEGY_INTERNAL_ERROR"
    assert error["error_type"] == "RuntimeError"
    assert "TOP-SECRET" not in repr(result)
    assert "database=private" not in repr(result)
    assert result["orders"] == []
