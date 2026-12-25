#!/usr/bin/env python3
"""Read-only smoke test for the Alpaca PAPER Trading and Market Data APIs.

This script is deliberately limited to HTTP GET requests against the fixed
paper-api host. It never submits, replaces, or cancels an order.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

PAPER_BASE = "https://paper-api.alpaca.markets"
DATA_BASE = "https://data.alpaca.markets"


def get_json(base: str, path: str, key_id: str, secret: str) -> dict:
    request = urllib.request.Request(
        base + path,
        headers={
            "APCA-API-KEY-ID": key_id,
            "APCA-API-SECRET-KEY": secret,
            "Accept": "application/json",
            "User-Agent": "TraderPro-R113-AlpacaPaper-ReadOnlySmoke/1.0",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            if response.status != 200:
                raise RuntimeError(f"Unexpected HTTP status {response.status} for {path}")
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # Never print request headers or credential material.
        detail = exc.read(2048).decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} for {path}: {detail}") from None
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error for {path}: {exc.reason}") from None


def main() -> int:
    key_id = os.environ.get("APCA_API_KEY_ID", "").strip()
    secret = os.environ.get("APCA_API_SECRET_KEY", "").strip()
    if not key_id or not secret:
        print(
            "::error::Missing GitHub Actions secrets APCA_API_KEY_ID and/or "
            "APCA_API_SECRET_KEY. Configure PAPER credentials only; do not use Live keys.",
            file=sys.stderr,
        )
        return 2

    # Fixed paper endpoint: no configurable URL and no Live endpoint fallback.
    account = get_json(PAPER_BASE, "/v2/account", key_id, secret)
    if account.get("status") != "ACTIVE":
        raise RuntimeError(f"Paper account is not ACTIVE (status={account.get('status')!r})")
    if account.get("account_blocked") or account.get("trading_blocked"):
        raise RuntimeError("Paper account is blocked from trading")

    clock = get_json(PAPER_BASE, "/v2/clock", key_id, secret)
    orders = get_json(PAPER_BASE, "/v2/orders?" + urllib.parse.urlencode({
        "status": "open", "limit": 10
    }), key_id, secret)
    positions = get_json(PAPER_BASE, "/v2/positions", key_id, secret)
    asset = get_json(PAPER_BASE, "/v2/assets/SPY", key_id, secret)
    if asset.get("status") != "active" or not asset.get("tradable"):
        raise RuntimeError("SPY asset metadata is not active and tradable")

    bars = get_json(DATA_BASE, "/v2/stocks/SPY/bars?" + urllib.parse.urlencode({
        "timeframe": "1Day", "limit": 3, "feed": "iex"
    }), key_id, secret)
    bar_rows = bars.get("bars") or []
    if not bar_rows:
        raise RuntimeError("Alpaca Market Data returned no SPY daily bars")

    summary = {
        "endpoint": "paper-api.alpaca.markets (fixed; read-only)",
        "paper_account_status": account.get("status"),
        "account_blocked": bool(account.get("account_blocked")),
        "trading_blocked": bool(account.get("trading_blocked")),
        "market_open": bool(clock.get("is_open")),
        "open_orders_count": len(orders) if isinstance(orders, list) else None,
        "positions_count": len(positions) if isinstance(positions, list) else None,
        "spy_asset": {
            "status": asset.get("status"),
            "tradable": bool(asset.get("tradable")),
        },
        "spy_daily_bars_count": len(bar_rows),
        "latest_bar_timestamp": bar_rows[-1].get("t"),
        "orders_created": 0,
        "write_operations": 0,
    }
    print(json.dumps(summary, indent=2))
    print("ALPACA PAPER READ-ONLY SMOKE: PASS")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ALPACA PAPER READ-ONLY SMOKE: FAIL — {exc}", file=sys.stderr)
        raise SystemExit(1)
