import threading

import pytest

import core
from services.institutional_risk import InstitutionalRiskEngine, RiskInputError
from services.orders import OrderService, OrderServiceError


def _account():
    return {"equity": "10000", "cash": "10000", "trading_blocked": False}


def test_legacy_order_checker_rejects_gross_limit_above_equity():
    result = core.check(
        ("AAPL", "buy", 100), _account(), [],
        {"max_order": 1000, "max_pos": 25, "min_cash": 0,
         "max_gross": 100.01, "max_daily_loss": 3}, [], 0,
    )
    assert result == "Limite d'exposition brute invalide : effet de levier interdit"


def test_legacy_order_checker_rejects_nonfinite_or_boolean_gross_limit():
    for value in (float("nan"), float("inf"), True, -0.01):
        result = core.check(
            ("AAPL", "buy", 100), _account(), [],
            {"max_order": 1000, "max_pos": 25, "min_cash": 0,
             "max_gross": value, "max_daily_loss": 3}, [], 0,
        )
        assert result == "Limite d'exposition brute invalide : effet de levier interdit"


def test_institutional_pretrade_rejects_gross_limit_above_100_percent():
    engine = InstitutionalRiskEngine()
    state = {"limits": {"max_gross": 100.01, "max_order_pct": 10,
                        "max_pos": 25, "min_cash": 0}}
    result = engine.pre_trade_check(
        symbol="AAPL", side="buy", notional=100, account=_account(),
        positions=[], state=state,
    )
    assert result == "Contrôle de risque impossible : données financières invalides"


def test_portfolio_snapshot_rejects_leveraged_gross_limit_configuration():
    engine = InstitutionalRiskEngine()
    state = {"limits": {"max_gross": 100.01, "max_pos": 25}}
    with pytest.raises(RiskInputError, match="effet de levier est interdit"):
        engine.portfolio_snapshot(_account(), [], state)


@pytest.mark.parametrize("gross_limit", [100.01, 1000, True, float("nan")])
def test_atomic_buy_reservation_rejects_invalid_or_leveraged_gross_limit(gross_limit):
    state = {"pending": {}, "paused": False,
             "limits": {"max_gross": gross_limit, "min_cash": 0, "max_pos": 25}}
    service = OrderService(
        state=state, lock=threading.RLock(), save=lambda: None, history=lambda *a, **k: None,
        account_reader=_account, positions_reader=lambda: [], orders_reader=lambda *a, **k: [],
        order_submitter=lambda *a, **k: {}, order_canceller=lambda *a, **k: None,
        daily_loss=lambda _acct: 0, order_checker=lambda *a, **k: None,
        orders_today_reader=lambda: 0,
    )
    with pytest.raises(OrderServiceError, match="Plafond de réservation agrégé indisponible"):
        service._atomic_buy_reservation_ceiling(_account(), [], "AAPL")
