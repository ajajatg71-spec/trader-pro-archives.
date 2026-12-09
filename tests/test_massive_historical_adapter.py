from datetime import date, datetime, timedelta, timezone
import json
import pytest
from services.providers.massive_historical import MassiveHistoricalClient, MassiveAPIError
from services.market_data import DailyBars, MarketDataError, require_fresh_daily_bars

class Response:
    def __init__(self, value): self.value = value
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self): return json.dumps(self.value).encode()

def test_massive_paginated_ticker_snapshot_uses_historical_date_and_active_flag():
    calls=[]
    def opener(req, timeout):
        calls.append(req.full_url)
        if len(calls)==1:
            return Response({"status":"OK","results":[{"ticker":"AAA"}],"next_url":"https://api.massive.com/v3/reference/tickers?cursor=abc"})
        return Response({"status":"OK","results":[{"ticker":"BBB"}]})
    client=MassiveHistoricalClient("test-key", opener=opener)
    snap=client.universe_snapshot(as_of=date(2008,1,15))
    assert snap["symbols"] == ["AAA","BBB"]
    assert "date=2008-01-15" in calls[0] and "active=true" in calls[0]
    assert "apiKey=test-key" in calls[1]
    assert "retrospective_point_in_time_snapshot" in snap["availability_basis"]

def test_massive_pagination_rejects_external_host_to_prevent_key_leak():
    def opener(req, timeout):
        return Response({"status":"OK","results":[],"next_url":"https://attacker.example/steal"})
    client=MassiveHistoricalClient("secret", opener=opener)
    with pytest.raises(MassiveAPIError, match="outside the Massive API host"):
        client.list_tickers(as_of=date(2024,1,1))

def test_dividend_normalization_uses_conservative_declaration_availability():
    row={"id":"d1","ticker":"AAA","ex_dividend_date":"2025-02-10",
         "declaration_date":"2025-01-30","cash_amount":0.25,"currency":"USD"}
    event=MassiveHistoricalClient.dividend_to_event(row)
    assert event.available_at == datetime(2025,1,31,tzinfo=timezone.utc)
    assert event.ex_date == date(2025,2,10)

def test_split_normalization_refuses_inferred_availability():
    row={"id":"s1","ticker":"AAA","execution_date":"2025-03-10","split_from":1,"split_to":4}
    with pytest.raises(TypeError):
        MassiveHistoricalClient.split_to_event(row)
    with pytest.raises(ValueError, match="announcement timestamp"):
        MassiveHistoricalClient.split_to_event(row, available_at="2025-03-01T00:00:00Z")

def test_delisted_snapshot_preserves_sourced_dates_and_does_not_claim_settlement(monkeypatch):
    client=MassiveHistoricalClient("test-key", opener=lambda *a, **k: None)
    monkeypatch.setattr(client, "list_tickers", lambda *, as_of, active: [
        {"ticker":"AABA","delisted_utc":"2019-10-07T04:00:00Z",
         "currency_name":"usd","type":"CS","last_updated_utc":"2024-12-03T20:52:45Z"}]
        if active is False else [])
    result=client.delisted_snapshot(as_of=date(2020,1,1))
    assert result["count"]==1
    assert result["records"][0]["symbol"]=="AABA"
    assert result["records"][0]["delisted_at"]=="2019-10-07T04:00:00+00:00"
    assert "settlement" in result["availability_basis"]
    assert "settlement_price" not in result["records"][0]


def test_delisted_snapshot_rejects_future_or_missing_delisting_time(monkeypatch):
    client=MassiveHistoricalClient("test-key", opener=lambda *a, **k: None)
    monkeypatch.setattr(client, "list_tickers", lambda **kwargs: [
        {"ticker":"AAA","delisted_utc":"2021-01-01T00:00:00Z"}])
    with pytest.raises(MassiveAPIError, match="after as_of"):
        client.delisted_snapshot(as_of=date(2020,1,1))
    monkeypatch.setattr(client, "list_tickers", lambda **kwargs: [
        {"ticker":"AAA","delisted_utc":None}])
    with pytest.raises(MassiveAPIError, match="lacks delisted_utc"):
        client.delisted_snapshot(as_of=date(2020,1,1))


def test_massive_pagination_rejects_legacy_polygon_host():
    client = MassiveHistoricalClient("secret", opener=lambda *a, **k: None)
    with pytest.raises(MassiveAPIError, match="outside the Massive API host"):
        client._get("https://api.polygon.io/v3/reference/tickers")


def test_massive_redirect_handler_rejects_cross_host_before_following():
    from urllib.request import Request
    from services.providers.massive_historical import _MassiveRedirectHandler

    handler = _MassiveRedirectHandler()
    request = Request("https://api.massive.com/v3/reference/tickers?apiKey=secret")
    with pytest.raises(MassiveAPIError, match="refusing redirect outside"):
        handler.redirect_request(
            request, None, 302, "Found", {}, "https://attacker.example/collect"
        )


def test_massive_redirect_handler_allows_same_host_https_redirect():
    from urllib.request import Request
    from services.providers.massive_historical import _MassiveRedirectHandler

    handler = _MassiveRedirectHandler()
    request = Request("https://api.massive.com/v3/reference/tickers?apiKey=secret")
    redirected = handler.redirect_request(
        request, None, 302, "Found", {}, "https://api.massive.com/v3/reference/tickers?cursor=next"
    )
    assert redirected.full_url.startswith("https://api.massive.com/")




def test_stock_bars_normalize_ohlcv_and_follow_pagination():
    calls = []

    def opener(req, timeout):
        calls.append(req.full_url)
        if len(calls) == 1:
            return Response({
                "status": "OK",
                "results": [
                    {"o": 100.0, "h": 103.0, "l": 99.0, "c": 102.0,
                     "v": 1200.5, "vw": 101.5, "t": 1765200000000, "n": 42}
                ],
                "next_url": "https://api.massive.com/v2/aggs/ticker/SPY/range/1/day/2025-12-08/2025-12-09?cursor=next",
            })
        return Response({
            "status": "OK",
            "results": [
                {"o": 102.0, "h": 104.0, "l": 101.0, "c": 103.0,
                 "v": 1400.0, "vw": 102.5, "t": 1765286400000, "n": 51}
            ],
        })

    client = MassiveHistoricalClient("test-key", opener=opener)
    result = client.stock_bars(
        ticker="SPY", start=date(2025, 12, 8), end=date(2025, 12, 9),
        adjusted=True, limit=50000,
    )
    assert len(result["bars"]) == 2
    assert result["bars"][0]["volume"] == 1200.5
    assert result["bars"][0]["source_n"] == 42
    assert result["bars"][1]["timestamp_ms"] > result["bars"][0]["timestamp_ms"]
    assert "adjusted=true" in calls[0]
    assert "sort=asc" in calls[0]
    assert "limit=50000" in calls[0]
    assert "apiKey=test-key" in calls[1]


def test_stock_bars_default_to_unadjusted_for_point_in_time_replay():
    calls = []

    def opener(req, timeout):
        calls.append(req.full_url)
        return Response({"status": "OK", "results": []})

    result = MassiveHistoricalClient("test-key", opener=opener).stock_bars(
        ticker="SPY", start=date(2025, 12, 8), end=date(2025, 12, 8)
    )
    assert result["adjusted"] is False
    assert "adjusted=false" in calls[0]


def test_forex_bars_keep_quote_derived_counts_out_of_volume():
    def opener(req, timeout):
        return Response({
            "status": "OK",
            "results": [
                {"o": 1.10, "h": 1.12, "l": 1.09, "c": 1.11,
                 "v": 420, "vw": 1.105, "t": 1765152000000, "n": 420}
            ],
        })

    result = MassiveHistoricalClient("test-key", opener=opener).forex_bars(
        pair="EURUSD", start=date(2025, 12, 8), end=date(2025, 12, 8),
        multiplier=5, timespan="minute",
    )
    bar = result["bars"][0]
    assert result["ticker"] == "C:EURUSD"
    assert bar["volume"] is None
    assert bar["volume_semantics"] == "quote_derived_not_traded_volume"
    assert bar["source_v"] == 420
    assert result["availability_basis"].endswith("not_executable_bid_ask_or_traded_volume")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"ticker": "spy", "start": date(2025, 1, 1), "end": date(2025, 1, 2)},
        {"ticker": "BAD\\SYMBOL", "start": date(2025, 1, 1), "end": date(2025, 1, 2)},
        {"ticker": "AAPL", "start": date(2025, 1, 2), "end": date(2025, 1, 1)},
        {"ticker": "AAPL", "start": date(2025, 1, 1), "end": date(2025, 1, 2), "multiplier": True},
        {"ticker": "AAPL", "start": date(2025, 1, 1), "end": date(2025, 1, 2), "timespan": "fortnight"},
        {"ticker": "AAPL", "start": date(2025, 1, 1), "end": date(2025, 1, 2), "limit": 50001},
    ],
)
def test_stock_bars_reject_invalid_requests_without_network(kwargs):
    client = MassiveHistoricalClient("test-key", opener=lambda *a, **k: pytest.fail("network must not be called"))
    with pytest.raises(ValueError):
        client.stock_bars(**kwargs)


def test_forex_bars_reject_invalid_pair_without_network():
    client = MassiveHistoricalClient("test-key", opener=lambda *a, **k: pytest.fail("network must not be called"))
    with pytest.raises(ValueError, match="six-letter"):
        client.forex_bars(
            pair="C:EURUSD", start=date(2025, 1, 1), end=date(2025, 1, 2)
        )


@pytest.mark.parametrize(
    "row",
    [
        {"o": 1, "h": float("nan"), "l": 1, "c": 1, "v": 1, "t": 1765152000000, "n": 1},
        {"o": 1, "h": 1, "l": 2, "c": 1, "v": 1, "t": 1765152000000, "n": 1},
        {"o": 1, "h": 1, "l": 1, "c": 1, "v": -1, "t": 1765152000000, "n": 1},
        {"o": 1, "h": 1, "l": 1, "c": 1, "v": 1, "t": True, "n": 1},
    ],
)
def test_aggregate_rows_reject_invalid_market_data(row):
    with pytest.raises(MassiveAPIError):
        MassiveHistoricalClient._normalize_aggregate_rows(
            [row], ticker="EURUSD", market="forex"
        )



def test_stock_history_reader_matches_provider_chain_contract():
    calls = []
    now = datetime(2025, 12, 10, 12, tzinfo=timezone.utc)
    def opener(req, timeout):
        calls.append(req.full_url)
        return Response({
            "status": "OK",
            "results": [
                {"o": 100.0, "h": 103.0, "l": 99.0, "c": 102.0,
                 "v": 1200.0, "vw": 101.5, "t": 1765200000000, "n": 42},
                {"o": 102.0, "h": 104.0, "l": 101.0, "c": 103.0,
                 "v": 1400.0, "vw": 102.5, "t": 1765286400000, "n": 51},
            ],
        })
    client = MassiveHistoricalClient("test-key", opener=opener)
    reader = client.stock_history_reader(
        start=date(2025, 12, 8), end=date(2025, 12, 9), utc_clock=lambda: now
    )
    timestamps, closes, volumes = reader("SPY", 2)
    assert len(timestamps) == len(closes) == len(volumes) == 2
    assert timestamps[0].tzinfo is not None
    assert timestamps[0].utcoffset().total_seconds() == 0
    assert closes == (102.0, 103.0)
    assert volumes == (1200.0, 1400.0)
    assert reader.adjustment_mode == "split"
    assert "adjusted=true" in calls[0]


def test_stock_history_reader_reports_split_default_and_explicit_raw_mode():
    split_reader = MassiveHistoricalClient("test-key").stock_history_reader(
        start=date(2025, 12, 8), end=date(2025, 12, 9)
    )
    raw_reader = MassiveHistoricalClient("test-key").stock_history_reader(
        start=date(2025, 12, 8), end=date(2025, 12, 9), adjusted=False
    )
    assert split_reader.adjustment_mode == "split"
    assert raw_reader.adjustment_mode == "raw"


def test_stock_history_reader_rejects_invalid_limit_before_network():
    client = MassiveHistoricalClient(
        "test-key", opener=lambda *a, **k: pytest.fail("network must not be called")
    )
    reader = client.stock_history_reader(start=date(2025, 1, 1), end=date(2025, 1, 2))
    for value in (True, 0, 1, -1, 10001):
        with pytest.raises(ValueError, match="reader limit must be an integer from 2 to 10000"):
            reader("SPY", value)


def test_stock_history_reader_uses_a_fresh_date_window_for_each_call():
    calls = []
    clocks = [
        datetime(2025, 12, 10, 12, tzinfo=timezone.utc),
        datetime(2025, 12, 11, 12, tzinfo=timezone.utc),
    ]
    def stamp(day):
        return int(datetime.fromisoformat(day + "T14:30:00+00:00").timestamp() * 1000)
    def opener(req, timeout):
        calls.append(req.full_url)
        days = ("2025-12-08", "2025-12-09") if len(calls) == 1 else ("2025-12-09", "2025-12-10")
        return Response({"status": "OK", "results": [
            {"o": 100, "h": 102, "l": 99, "c": 101, "v": 1000, "t": stamp(day), "n": 20}
            for day in days
        ]})
    client = MassiveHistoricalClient("test-key", opener=opener)
    reader = client.stock_history_reader(utc_clock=lambda: clocks.pop(0))
    first = reader("SPY", 2)
    second = reader("SPY", 2)
    assert len(first[0]) == len(second[0]) == 2
    assert "/2024-11-05/2025-12-10" in calls[0]
    assert "/2024-11-06/2025-12-11" in calls[1]


def test_stock_history_reader_requires_both_or_neither_fixed_dates():
    client = MassiveHistoricalClient("test-key")
    with pytest.raises(ValueError, match="both be supplied or both be omitted"):
        client.stock_history_reader(start=date(2025, 1, 1))
    with pytest.raises(ValueError, match="both be supplied or both be omitted"):
        client.stock_history_reader(end=date(2025, 1, 2))


def test_configured_massive_reader_is_disabled_by_default_and_requires_key_when_enabled():
    from services.providers.massive_historical import configured_massive_stock_reader
    assert configured_massive_stock_reader(environ={}) is None
    with pytest.raises(ValueError, match="MASSIVE_API_KEY is required"):
        configured_massive_stock_reader(environ={"TRADER_MARKET_DATA_MASSIVE_ENABLED": "true"})
    with pytest.raises(ValueError, match="must be true or false"):
        configured_massive_stock_reader(environ={"TRADER_MARKET_DATA_MASSIVE_ENABLED": "treu"})
    reader = configured_massive_stock_reader(
        environ={"TRADER_MARKET_DATA_MASSIVE_ENABLED": "true", "MASSIVE_API_KEY": "unit-test-key"},
        opener=lambda *a, **k: pytest.fail("reader construction must not access the network"),
    )
    assert callable(reader)
    assert reader.adjustment_mode == "split"


def test_massive_daily_aggregate_21_et_timestamp_uses_next_xnys_session_date():
    ny = timezone(timedelta(hours=-5))  # December is standard time in New York.
    timestamps = (
        datetime(2026, 12, 7, 21, 0, tzinfo=ny),
        datetime(2026, 12, 8, 21, 0, tzinfo=ny),
    )
    after_close = datetime(2026, 12, 9, 16, 30, tzinfo=ny).astimezone(timezone.utc)
    bars = DailyBars(
        symbol="SPY", closes=(100.0, 101.0), volumes=(1000.0, 1100.0),
        fetched_at=after_close, source="massive", timestamps=timestamps,
        adjustment_mode="split",
    )
    # Keep Massive's original 21:00 timestamps; map only the documented XNYS session label.
    assert bars.timestamps == timestamps
    age = require_fresh_daily_bars(bars, now=after_close, calendar_name="XNYS")
    assert age.total_seconds() >= 0

    before_close = datetime(2026, 12, 9, 15, 45, tzinfo=ny).astimezone(timezone.utc)
    with pytest.raises(MarketDataError, match="avance sur la dernière séance clôturée"):
        require_fresh_daily_bars(bars, now=before_close, calendar_name="XNYS")


def test_massive_session_date_rule_does_not_change_other_provider_timestamps():
    ny = timezone(timedelta(hours=-5))
    timestamps = (
        datetime(2026, 12, 7, 21, 0, tzinfo=ny),
        datetime(2026, 12, 8, 21, 0, tzinfo=ny),
    )
    now = datetime(2026, 12, 9, 16, 30, tzinfo=ny).astimezone(timezone.utc)
    bars = DailyBars(
        symbol="SPY", closes=(100.0, 101.0), volumes=(1000.0, 1100.0),
        fetched_at=now, source="alpaca", timestamps=timestamps,
        adjustment_mode="split",
    )
    with pytest.raises(MarketDataError, match="Données périmées"):
        require_fresh_daily_bars(bars, now=now, calendar_name="XNYS")
