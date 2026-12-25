"""Fail-closed provider entitlement checks for market-data activation."""
from __future__ import annotations

from datetime import date
import re
from typing import Mapping

_TRUE = {"true", "1"}
_FALSE = {"false", "0", ""}
_SCOPE = {"internal_research", "customer_display"}
_ENV = {
    "massive": ("TRADER_MARKET_DATA_MASSIVE_ENABLED", "MASSIVE_API_KEY",
                "TRADER_MARKET_DATA_MASSIVE_LICENSE_ID", "TRADER_MARKET_DATA_MASSIVE_LICENSE_SCOPE",
                "TRADER_MARKET_DATA_MASSIVE_LICENSE_EXPIRES_AT"),
    "twelvedata": ("TRADER_MARKET_DATA_TWELVEDATA_ENABLED", "TWELVEDATA_API_KEY",
                   "TRADER_MARKET_DATA_TWELVEDATA_LICENSE_ID", "TRADER_MARKET_DATA_TWELVEDATA_LICENSE_SCOPE",
                   "TRADER_MARKET_DATA_TWELVEDATA_LICENSE_EXPIRES_AT"),
}


def _enabled(value: object, *, name: str) -> bool:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be true or false")
    value = value.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise ValueError(f"{name} must be true or false")


def provider_entitled(provider: str, *, environ: Mapping[str, str],
                      customer_display: bool = False, today: date | None = None) -> bool:
    """API keys never grant rights; enabled sources require a current scoped license attestation."""
    if provider not in _ENV:
        raise ValueError("Unknown market-data provider")
    enabled, api_key, license_id, scope_key, expiry_key = _ENV[provider]
    if not _enabled(environ.get(enabled, "false"), name=enabled):
        return False
    if not str(environ.get(api_key, "")).strip():
        raise ValueError(f"{api_key} is required when the provider is enabled")
    license_value = str(environ.get(license_id, "")).strip()
    if not license_value or len(license_value) > 128 or not re.fullmatch(r"[A-Za-z0-9._:/-]+", license_value):
        raise ValueError(f"{license_id} must identify an approved vendor license")
    scope = str(environ.get(scope_key, "")).strip().lower()
    if scope not in _SCOPE:
        raise ValueError(f"{scope_key} must be internal_research or customer_display")
    if customer_display and scope != "customer_display":
        raise ValueError("Market-data license does not authorize customer display")
    try:
        expires = date.fromisoformat(str(environ.get(expiry_key, "")).strip())
    except ValueError:
        raise ValueError(f"{expiry_key} must be an ISO date") from None
    if expires < (today or date.today()):
        raise ValueError("Market-data license attestation has expired")
    return True
