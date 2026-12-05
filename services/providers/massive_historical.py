"""Read-only Massive Stocks REST adapter for auditable historical research.

The adapter never manufactures intraday availability timestamps. Dividend
availability is conservatively placed at the start of the day after the vendor's
declaration_date; split availability must be supplied by an independently
verified announcement-time resolver. Historical universe snapshots are marked
as retrospective reconstructions, not contemporaneous feed captures.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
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

