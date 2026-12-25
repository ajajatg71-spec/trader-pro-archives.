from datetime import date
import pytest

from services.market_data_entitlements import provider_entitled


def _env(provider="massive"):
    p = "MASSIVE" if provider == "massive" else "TWELVEDATA"
    return {
        f"TRADER_MARKET_DATA_{p}_ENABLED": "true",
        f"{p}_API_KEY": "test-key",
        f"TRADER_MARKET_DATA_{p}_LICENSE_ID": "contract-2026-001",
        f"TRADER_MARKET_DATA_{p}_LICENSE_SCOPE": "internal_research",
        f"TRADER_MARKET_DATA_{p}_LICENSE_EXPIRES_AT": "2027-12-31",
    }


def test_api_key_alone_never_enables_provider():
    assert provider_entitled("twelvedata", environ={"TWELVEDATA_API_KEY": "key"}) is False


@pytest.mark.parametrize("provider", ["massive", "twelvedata"])
def test_enabled_provider_requires_license(provider):
    env = _env(provider)
    prefix = "MASSIVE" if provider == "massive" else "TWELVEDATA"
    env.pop(f"TRADER_MARKET_DATA_{prefix}_LICENSE_ID")
    with pytest.raises(ValueError, match="LICENSE_ID"):
        provider_entitled(provider, environ=env, today=date(2026, 12, 18))


def test_internal_license_cannot_authorize_customer_display():
    with pytest.raises(ValueError, match="does not authorize customer display"):
        provider_entitled("massive", environ=_env(), customer_display=True,
                          today=date(2026, 12, 18))


def test_customer_display_scope_must_be_explicit():
    env = _env()
    env["TRADER_MARKET_DATA_MASSIVE_LICENSE_SCOPE"] = "customer_display"
    assert provider_entitled("massive", environ=env, customer_display=True,
                             today=date(2026, 12, 18)) is True


def test_expired_license_is_rejected():
    env = _env()
    env["TRADER_MARKET_DATA_MASSIVE_LICENSE_EXPIRES_AT"] = "2026-12-17"
    with pytest.raises(ValueError, match="expired"):
        provider_entitled("massive", environ=env, today=date(2026, 12, 18))


def test_invalid_flag_and_unknown_provider_fail_closed():
    with pytest.raises(ValueError, match="true or false"):
        provider_entitled("massive", environ={"TRADER_MARKET_DATA_MASSIVE_ENABLED": "treu"})
    with pytest.raises(ValueError, match="Unknown"):
        provider_entitled("unknown", environ={})
