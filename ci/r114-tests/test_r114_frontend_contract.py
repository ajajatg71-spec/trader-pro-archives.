from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_eight_approved_terminal_workspaces_are_present():
    source = read("frontend/src/main.tsx")
    for label in ("Overview", "Markets", "Portfolio", "Strategies", "Risk Management", "Execution", "Backtesting", "System Health"):
        assert f"label: '{label}'" in source


def test_terminal_is_read_only_and_does_not_expose_live_or_order_mutations():
    source = read("frontend/src/main.tsx")
    for forbidden in ("/api/approve/", "/api/reject/", "/api/cancel/", "/api/plan", "/api/rebalance", "submit_order", "place_order"):
        assert forbidden not in source
    assert "Le mode Live n’est pas autorisé" in source
    assert "Aucune action de trading n’est disponible" in source


def test_market_data_uses_daily_ohlcv_api_and_authentication_headers():
    source = read("frontend/src/main.tsx")
    client = read("frontend/src/api.ts")
    assert "/api/market-data/ohlcv" in source
    assert "X-Trader" in client or "x-trader" in client
    assert "credentials: 'same-origin'" in client or 'credentials: "same-origin"' in client


def test_backtest_is_explicit_user_triggered_research_only():
    source = read("frontend/src/main.tsx")
    assert "onSubmit={run}" in source
    assert "method: 'POST'" in source
    assert "portfolio-strategies/scoreboard" in source
    assert "orders_created" in source
    assert "profitability_guaranteed" in source or "garantie de rentabilité" in source
