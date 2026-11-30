"""R120-B2-G deployment configuration tests; no network or secrets required."""
from __future__ import annotations

import pytest

from customer_deployment import get_customer_api_deployment_settings


def valid_env():
    return {
        "TRADER_CUSTOMER_API_ENABLED": "true",
        "TRADER_CUSTOMER_ORIGIN": "https://trader.example.test",
        "TRUSTED_PROXY_IPS": "10.44.0.8/32,2001:db8:abcd::8/128",
        "DATABASE_URL": "postgresql+psycopg://control:control-secret-strong-32-chars-at-least@db.example.test:5432/traderpro",
        "TRADER_CUSTOMER_DATABASE_URL": "postgresql+psycopg://trader_customer_runtime:customer-secret-strong-32-chars-at-least@db.example.test:5432/traderpro",
    }


def test_customer_api_is_disabled_when_flag_is_missing_or_false():
    for value in (None, "", "0", "false", "no"):
        env = valid_env()
        if value is None:
            env.pop("TRADER_CUSTOMER_API_ENABLED")
        else:
            env["TRADER_CUSTOMER_API_ENABLED"] = value
        assert get_customer_api_deployment_settings(env) is None


@pytest.mark.parametrize("value", ["on", "enabled", "TRUE PLEASE", "2"])
def test_unknown_feature_flag_values_fail_closed(value):
    env = valid_env()
    env["TRADER_CUSTOMER_API_ENABLED"] = value
    with pytest.raises(ValueError, match="explicitement"):
        get_customer_api_deployment_settings(env)


def test_valid_customer_configuration_returns_only_validated_settings():
    settings = get_customer_api_deployment_settings(valid_env())
    assert settings is not None
    assert settings.customer_origin == "https://trader.example.test"
    assert settings.trusted_proxy_networks == ("10.44.0.8/32", "2001:db8:abcd::8/128")
    assert "customer-secret-strong-32-chars-at-least" in settings.database_url


@pytest.mark.parametrize(
    "key,value,fragment",
    [
        ("TRADER_CUSTOMER_ORIGIN", "http://trader.example.test", "origine HTTPS"),
        ("TRADER_CUSTOMER_ORIGIN", "https://trader.example.test/app", "origine HTTPS"),
        ("TRADER_CUSTOMER_ORIGIN", "https://user:pass@trader.example.test", "origine HTTPS"),
        ("TRADER_CUSTOMER_DATABASE_URL", "", "obligatoires"),
        ("TRADER_CUSTOMER_DATABASE_URL", "sqlite:///tmp/customer.db", "PostgreSQL"),
        ("DATABASE_URL", "", "obligatoires"),
        ("TRUSTED_PROXY_IPS", "", "TRUSTED_PROXY_IPS"),
        ("TRUSTED_PROXY_IPS", "*", "TRUSTED_PROXY_IPS"),
        ("TRUSTED_PROXY_IPS", "10.0.0.0/8", "TRUSTED_PROXY_IPS"),
        ("TRUSTED_PROXY_IPS", "not-an-ip", "TRUSTED_PROXY_IPS"),
    ],
)
def test_missing_or_unsafe_customer_deployment_settings_fail_closed(key, value, fragment):
    env = valid_env()
    env[key] = value
    with pytest.raises(ValueError, match=fragment):
        get_customer_api_deployment_settings(env)


@pytest.mark.parametrize(
    "customer_dsn",
    [
        "postgresql+psycopg://control:other-secret@db.example.test:5432/traderpro",
        "postgresql+psycopg://other_role:customer-secret-strong-32-chars-at-least@db.example.test:5432/traderpro",
        "postgresql+psycopg://trader_customer_runtime:control-secret-strong-32-chars-at-least@db.example.test:5432/traderpro",
        "postgresql+psycopg://trader_customer_runtime:customer-secret-strong-32-chars-at-least@other-db.example.test:5432/traderpro",
        "postgresql+psycopg://trader_customer_runtime:customer-secret-strong-32-chars-at-least@db.example.test:5433/traderpro",
        "postgresql+psycopg://trader_customer_runtime:customer-secret-strong-32-chars-at-least@db.example.test:5432/otherdb",
    ],
)
def test_customer_dsn_requires_dedicated_role_distinct_secret_and_same_database(customer_dsn):
    env = valid_env()
    env["TRADER_CUSTOMER_DATABASE_URL"] = customer_dsn
    with pytest.raises(ValueError):
        get_customer_api_deployment_settings(env)


def test_duplicate_or_excessive_proxy_networks_are_rejected():
    env = valid_env()
    env["TRUSTED_PROXY_IPS"] = "10.44.0.8/32,10.44.0.8/32"
    with pytest.raises(ValueError, match="doublons"):
        get_customer_api_deployment_settings(env)
