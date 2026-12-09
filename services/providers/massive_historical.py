"""Read-only Massive Stocks REST adapter for auditable historical research.

The adapter never manufactures intraday availability timestamps. Dividend
availability is conservatively placed at the start of the day after the vendor's
declaration_date; split availability must be supplied by an independently
verified announcement-time resolver. Historical universe snapshots are marked
as retrospective reconstructions, not contemporaneous feed captures.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
import os
import math
import re
from typing import Callable, Mapping
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
import json

BASE_URL = "https://api.massive.com"
_ALLOWED_HOST = "api.massive.com"


class _MassiveRedirectHandler(HTTPRedirectHandler):
    """Permit HTTPS redirects only when they remain on the credential host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlparse(newurl)
        if (parsed.scheme != "https" or parsed.hostname != _ALLOWED_HOST
                or parsed.port not in (None, 443)
                or parsed.username is not None or parsed.password is not None):
            raise MassiveAPIError("refusing redirect outside the Massive API host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _safe_urlopen(request, *, timeout):
    return build_opener(_MassiveRedirectHandler()).open(request, timeout=timeout)


class MassiveAPIError(RuntimeError):
    pass


class MassiveHistoricalClient:
    def __init__(self, api_key: str, *, opener: Callable | None = None, timeout: float = 20.0):
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("MASSIVE_API_KEY is required")
        self._api_key = api_key.strip()
        self._opener = opener or _safe_urlopen
        self._timeout = timeout

    def _get(self, url: str, params: Mapping | None = None) -> dict:
        parsed = urlparse(url)
        if (parsed.scheme != "https" or parsed.hostname != _ALLOWED_HOST
                or parsed.port not in (None, 443)
                or parsed.username is not None or parsed.password is not None):
            raise MassiveAPIError("refusing pagination URL outside the Massive API host")
        query = parse_qs(parsed.query, keep_blank_values=True)
        if params:
            for key, value in params.items():
                if value is not None:
                    query[key] = [str(value)]
        query["apiKey"] = [self._api_key]
        target = urlunparse(parsed._replace(query=urlencode(query, doseq=True)))
        request = Request(target, headers={"Accept": "application/json", "User-Agent": "TraderPro2/1.0"})
        try:
            with self._opener(request, timeout=self._timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise MassiveAPIError(f"Massive request failed: {type(exc).__name__}") from exc
        if not isinstance(payload, dict) or payload.get("status") not in {"OK", "DELAYED", None}:
            raise MassiveAPIError("Massive returned an invalid or unsuccessful response")
        return payload

    def _pages(self, path: str, params: Mapping) -> list[dict]:
        url = f"{BASE_URL}{path}"
        rows, seen = [], set()
        first = True
        while url:
            if url in seen:
                raise MassiveAPIError("Massive pagination loop detected")
            seen.add(url)
            payload = self._get(url, params if first else None)
            first = False
            results = payload.get("results", [])
            if not isinstance(results, list) or any(not isinstance(x, dict) for x in results):
                raise MassiveAPIError("Massive results must be a list of objects")
            rows.extend(results)
            url = payload.get("next_url")
            if url is not None and not isinstance(url, str):
                raise MassiveAPIError("Massive next_url is invalid")
        return rows

    def list_tickers(self, *, as_of: date, active: bool = True) -> list[dict]:
        if not isinstance(as_of, date) or isinstance(as_of, datetime):
            raise ValueError("as_of must be a date")
        return self._pages("/v3/reference/tickers", {
            "market": "stocks", "date": as_of.isoformat(), "active": str(bool(active)).lower(), "limit": 1000,
        })

    def universe_snapshot(self, *, as_of: date) -> dict:
        rows = self.list_tickers(as_of=as_of, active=True)
        symbols = sorted({str(r["ticker"]).upper() for r in rows if isinstance(r.get("ticker"), str) and r["ticker"]})
        return {"as_of": as_of.isoformat(), "symbols": symbols, "count": len(symbols),
                "source": "massive:/v3/reference/tickers",
                "availability_basis": "retrospective_point_in_time_snapshot_not_intraday_publication_time"}

    def delisted_snapshot(self, *, as_of: date) -> dict:
        """Return inactive ticker reference records; never invent settlement prices.

        Massive inactive ticker reference is useful for discovering delisting
        candidates and delisted_utc metadata. It is not a delisting return,
        cash settlement, or proof of historical index membership.
        """
        rows = self.list_tickers(as_of=as_of, active=False)
        records = []
        for row in rows:
            ticker = row.get("ticker")
            delisted = row.get("delisted_utc")
            if not isinstance(ticker, str) or not ticker.strip():
                raise MassiveAPIError("inactive ticker record lacks ticker")
            if not isinstance(delisted, str) or not delisted.strip():
                raise MassiveAPIError(f"inactive ticker {ticker} lacks delisted_utc")
            try:
                parsed = datetime.fromisoformat(delisted.replace("Z", "+00:00"))
            except ValueError as exc:
                raise MassiveAPIError(f"inactive ticker {ticker} has invalid delisted_utc") from exc
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise MassiveAPIError(f"inactive ticker {ticker} has timezone-naive delisted_utc")
            if parsed.date() > as_of:
                raise MassiveAPIError(f"inactive ticker {ticker} has delisted_utc after as_of")
            records.append({
                "symbol": ticker.upper(), "delisted_at": parsed.isoformat(),
                "currency": row.get("currency_name"), "type": row.get("type"),
                "primary_exchange": row.get("primary_exchange"), "cik": row.get("cik"),
                "composite_figi": row.get("composite_figi"),
                "last_updated_at": row.get("last_updated_utc"),
                "source": "massive:/v3/reference/tickers",
            })
        records.sort(key=lambda item: (item["delisted_at"], item["symbol"]))
        return {"as_of": as_of.isoformat(), "records": records, "count": len(records),
                "availability_basis": "retrospective_inactive_reference_not_settlement_or_index_membership"}

    @staticmethod
    def _validate_aggregate_request(*, start: date, end: date, multiplier: int,
                                    timespan: str, limit: int) -> None:
        """Validate bounded aggregate requests before constructing a vendor URL."""
        if not isinstance(start, date) or isinstance(start, datetime):
            raise ValueError("start must be a date")
        if not isinstance(end, date) or isinstance(end, datetime):
            raise ValueError("end must be a date")
        if start > end:
            raise ValueError("start must not be after end")
        if not isinstance(multiplier, int) or isinstance(multiplier, bool) or multiplier < 1:
            raise ValueError("multiplier must be a positive integer")
        if timespan not in {"second", "minute", "hour", "day", "week", "month", "quarter", "year"}:
            raise ValueError("unsupported Massive aggregate timespan")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 50000:
            raise ValueError("limit must be an integer from 1 to 50000")

    @staticmethod
    def _aggregate_number(value, *, field: str, positive: bool = False) -> float:
        if isinstance(value, bool):
            raise MassiveAPIError(f"Massive aggregate {field} is not numeric")
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise MassiveAPIError(f"Massive aggregate {field} is not numeric") from exc
        if not math.isfinite(number) or (positive and number <= 0):
            raise MassiveAPIError(f"Massive aggregate {field} is outside the allowed range")
        return number

    @classmethod
    def _normalize_aggregate_rows(cls, rows: list[dict], *, ticker: str,
                                  market: str) -> list[dict]:
        """Normalize compact Massive OHLC fields without confusing FX quotes with volume."""
        if market not in {"stocks", "forex"}:
            raise ValueError("unsupported aggregate market")
        bars = []
        previous_timestamp = None
        for row in rows:
            required = {"o", "h", "l", "c", "t", "v"}
            if not required.issubset(row):
                raise MassiveAPIError("Massive aggregate row lacks required OHLC fields")
            opened = cls._aggregate_number(row["o"], field="open", positive=True)
            high = cls._aggregate_number(row["h"], field="high", positive=True)
            low = cls._aggregate_number(row["l"], field="low", positive=True)
            close = cls._aggregate_number(row["c"], field="close", positive=True)
            raw_v = cls._aggregate_number(row["v"], field="v")
            if raw_v < 0 or high < max(opened, close, low) or low > min(opened, close, high):
                raise MassiveAPIError("Massive aggregate OHLC envelope or count is invalid")
            timestamp = row["t"]
            if not isinstance(timestamp, int) or isinstance(timestamp, bool) or timestamp <= 0:
                raise MassiveAPIError("Massive aggregate timestamp must be positive milliseconds")
            if previous_timestamp is not None and timestamp <= previous_timestamp:
                raise MassiveAPIError("Massive aggregate timestamps must be strictly increasing")
            previous_timestamp = timestamp
            raw_n = row.get("n")
            if raw_n is not None:
                if not isinstance(raw_n, int) or isinstance(raw_n, bool) or raw_n < 0:
                    raise MassiveAPIError("Massive aggregate observation count is invalid")
            vwap = row.get("vw")
            if vwap is not None:
                vwap = cls._aggregate_number(vwap, field="vwap", positive=True)
            bar = {
                "symbol": ticker,
                "market": market,
                "timestamp_ms": timestamp,
                "open": opened,
                "high": high,
                "low": low,
                "close": close,
                "vwap": vwap,
                "source_v": raw_v,
                "source_n": raw_n,
                "source": "massive:/v2/aggs",
            }
            if market == "stocks":
                bar["volume"] = raw_v
                bar["volume_semantics"] = "reported_stock_trade_volume"
            else:
                # Massive FX bars are constructed from quote updates, not
                # executed currency transactions. Do not expose counts as volume.
                bar["volume"] = None
                bar["volume_semantics"] = "quote_derived_not_traded_volume"
            bars.append(bar)
        return bars

    def stock_bars(self, *, ticker: str, start: date, end: date,
                   multiplier: int = 1, timespan: str = "day",
                   adjusted: bool = False, limit: int = 50000) -> dict:
        """Fetch paginated stock bars; unadjusted by default for point-in-time replay.

        Set adjusted=True only when the caller explicitly wants vendor split-adjusted
        history instead of applying corporate actions through the portfolio ledger.
        """
        if not isinstance(ticker, str) or not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,31}", ticker):
            raise ValueError("ticker must be a valid uppercase stock symbol")
        if not isinstance(adjusted, bool):
            raise ValueError("adjusted must be a boolean")
        self._validate_aggregate_request(
            start=start, end=end, multiplier=multiplier, timespan=timespan, limit=limit
        )
        path = f"/v2/aggs/ticker/{ticker}/range/{multiplier}/{timespan}/{start.isoformat()}/{end.isoformat()}"
        rows = self._pages(path, {
            "adjusted": str(adjusted).lower(), "sort": "asc", "limit": limit,
        })
        bars = self._normalize_aggregate_rows(rows, ticker=ticker, market="stocks")
        return {
            "ticker": ticker, "market": "stocks", "start": start.isoformat(),
            "end": end.isoformat(), "multiplier": multiplier, "timespan": timespan,
            "adjusted": adjusted, "bars": bars,
            "source": "massive:/v2/aggs",
            "availability_basis": "historical_stock_trade_aggregates_not_quote_level_execution_data",
        }

    def forex_bars(self, *, pair: str, start: date, end: date,
                   multiplier: int = 1, timespan: str = "minute",
                   limit: int = 50000) -> dict:
        """Fetch paginated historical FX OHLC bars; never label quote counts as volume."""
        if not isinstance(pair, str) or not re.fullmatch(r"[A-Z]{6}", pair):
            raise ValueError("pair must be an uppercase six-letter forex pair such as EURUSD")
        self._validate_aggregate_request(
            start=start, end=end, multiplier=multiplier, timespan=timespan, limit=limit
        )
        massive_ticker = f"C:{pair}"
        path = f"/v2/aggs/ticker/{massive_ticker}/range/{multiplier}/{timespan}/{start.isoformat()}/{end.isoformat()}"
        rows = self._pages(path, {"sort": "asc", "limit": limit})
        bars = self._normalize_aggregate_rows(rows, ticker=pair, market="forex")
        return {
            "ticker": massive_ticker, "pair": pair, "market": "forex",
            "start": start.isoformat(), "end": end.isoformat(),
            "multiplier": multiplier, "timespan": timespan,
            "bars": bars, "source": "massive:/v2/aggs",
            "availability_basis": "historical_bid_quote_derived_aggregates_not_executable_bid_ask_or_traded_volume",
        }

    def stock_history_reader(self, *, start: date | None = None, end: date | None = None,
                             adjusted: bool = True, utc_clock: Callable[[], datetime] | None = None):
        """Build a live daily reader matching the ProviderChain contract.

        With no explicit range, its calendar window is recalculated on every
        read. Split-adjusted prices are the default to match the Alpaca primary.
        Each result is checked against the application's XNYS freshness gate;
        an incomplete newest bar is discarded once, never date-shifted.
        """
        if (start is None) != (end is None):
            raise ValueError("start and end must either both be supplied or both be omitted")
        if not isinstance(adjusted, bool):
            raise ValueError("adjusted must be a boolean")
        if utc_clock is not None and not callable(utc_clock):
            raise ValueError("utc_clock must be callable")
        if start is not None:
            self._validate_aggregate_request(
                start=start, end=end, multiplier=1, timespan="day", limit=50000,
            )
        clock = utc_clock or (lambda: datetime.now(timezone.utc))

        def read(symbol: str, limit: int):
            if not isinstance(limit, int) or isinstance(limit, bool) or not 2 <= limit <= 10000:
                raise ValueError("reader limit must be an integer from 2 to 10000")
            now = clock()
            if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
                raise ValueError("utc_clock must return a timezone-aware datetime")
            now = now.astimezone(timezone.utc)
            if start is None:
                end_date = now.date()
                start_date = end_date - timedelta(days=max(400, limit * 2))
            else:
                start_date, end_date = start, end
            response = self.stock_bars(
                ticker=symbol, start=start_date, end=end_date, multiplier=1,
                timespan="day", adjusted=adjusted, limit=50000,
            )
            selected = response["bars"][-limit:]
            if len(selected) < 2:
                raise MassiveAPIError("Massive returned fewer than two daily bars")
            from services.market_data import DailyBars, MarketDataError, require_fresh_daily_bars

            def validate_fresh(rows):
                timestamps = tuple(
                    datetime.fromtimestamp(row["timestamp_ms"] / 1000.0, tz=timezone.utc)
                    for row in rows
                )
                daily = DailyBars(
                    symbol=str(symbol).strip().upper(),
                    closes=tuple(row["close"] for row in rows),
                    volumes=tuple(row["volume"] for row in rows),
                    fetched_at=now, source="massive", timestamps=timestamps,
                    adjustment_mode="split" if adjusted else "raw",
                )
                require_fresh_daily_bars(daily, now=now, calendar_name="XNYS")
                return timestamps, daily.closes, daily.volumes

            try:
                return validate_fresh(selected)
            except MarketDataError:
                if len(selected) <= 2:
                    raise MassiveAPIError("Massive daily bars failed the XNYS freshness gate") from None
                try:
                    return validate_fresh(selected[:-1])
                except MarketDataError:
                    raise MassiveAPIError("Massive daily bars failed the XNYS freshness gate") from None

        read.adjustment_mode = "split" if adjusted else "raw"
        return read

    def list_splits(self, *, ticker: str | None = None, start: date | None = None,
                    end: date | None = None) -> list[dict]:
        if ticker is not None and (not ticker or ticker != ticker.upper()):
            raise ValueError("ticker must be uppercase")
        return self._pages("/stocks/v1/splits", {
            "ticker": ticker, "execution_date.gte": start.isoformat() if start else None,
            "execution_date.lte": end.isoformat() if end else None, "limit": 5000,
            "sort": "execution_date.asc",
        })

    def list_dividends(self, *, ticker: str | None = None, start: date | None = None,
                       end: date | None = None) -> list[dict]:
        if ticker is not None and (not ticker or ticker != ticker.upper()):
            raise ValueError("ticker must be uppercase")
        return self._pages("/stocks/v1/dividends", {
            "ticker": ticker, "ex_dividend_date.gte": start.isoformat() if start else None,
            "ex_dividend_date.lte": end.isoformat() if end else None, "limit": 5000,
            "sort": "ex_dividend_date.asc",
        })

    @staticmethod
    def dividend_to_event(row: Mapping):
        """Normalize a dividend only when its declaration date supports PIT use."""
        from research_v1.quant.corporate_actions import CorporateActionEvent
        required = {"id", "ticker", "ex_dividend_date", "declaration_date", "cash_amount", "currency"}
        if not required.issubset(row) or any(row.get(k) in (None, "") for k in required):
            raise ValueError("Massive dividend lacks fields required for point-in-time normalization")
        declared = date.fromisoformat(str(row["declaration_date"]))
        ex_date = date.fromisoformat(str(row["ex_dividend_date"]))
        if declared > ex_date:
            raise ValueError("dividend declaration_date occurs after ex_dividend_date")
        available = datetime.combine(declared + timedelta(days=1), time.min, tzinfo=timezone.utc)
        return CorporateActionEvent(symbol=str(row["ticker"]).upper(), action_type="dividend",
            ex_date=ex_date, available_at=available, source="massive", event_id=str(row["id"]),
            cash_amount=row["cash_amount"], currency=str(row["currency"]).upper())

    @staticmethod
    def split_to_event(row: Mapping, *, available_at: datetime):
        """Normalize a split only with externally verified announcement availability."""
        from research_v1.quant.corporate_actions import CorporateActionEvent
        required = {"id", "ticker", "execution_date", "split_from", "split_to"}
        if not required.issubset(row) or any(row.get(k) in (None, "") for k in required):
            raise ValueError("Massive split lacks fields required for normalization")
        if not isinstance(available_at, datetime) or available_at.tzinfo is None or available_at.utcoffset() is None:
            raise ValueError("split available_at must be supplied as an aware announcement timestamp")
        ratio = float(row["split_to"]) / float(row["split_from"])
        return CorporateActionEvent(symbol=str(row["ticker"]).upper(), action_type="split",
            ex_date=date.fromisoformat(str(row["execution_date"])), available_at=available_at,
            source="massive", event_id=str(row["id"]), split_ratio=ratio)



def configured_massive_stock_reader(*, environ=None, opener: Callable | None = None,
                                     utc_clock: Callable[[], datetime] | None = None):
    """Return the optional Massive daily reader only when explicitly enabled.

    The default is disabled. Enabling requires MASSIVE_API_KEY and uses
    split-adjusted daily bars to match the Alpaca ProviderChain primary.
    """
    values = os.environ if environ is None else environ
    flag = str(values.get("TRADER_MARKET_DATA_MASSIVE_ENABLED", "false")).strip().lower()
    if flag in {"false", "0"}:
        return None
    if flag not in {"true", "1"}:
        raise ValueError("TRADER_MARKET_DATA_MASSIVE_ENABLED must be true or false")
    api_key = str(values.get("MASSIVE_API_KEY", "")).strip()
    if not api_key:
        raise ValueError("MASSIVE_API_KEY is required when the Massive provider is enabled")
    client = MassiveHistoricalClient(api_key, opener=opener)
    return client.stock_history_reader(adjusted=True, utc_clock=utc_clock)
