"""Optional, privacy-minimized PostHog service telemetry.

No user/account identity is attached. The client is only initialized when both
an explicit project token and host are configured and telemetry is not disabled.
"""
from __future__ import annotations

import logging
import os
import re
from urllib.parse import urlsplit
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Mapping

logger = logging.getLogger(__name__)

_ALLOWED_EVENTS = frozenset({
    "trader_pro_api_started",
    "trader_pro_api_stopped",
})
_ALLOWED_PROPERTIES = frozenset({"service", "version", "environment"})
_EVENT_RE = re.compile(r"^trader_pro_[a-z0-9_]{1,64}$")
_ALLOWED_POSTHOG_HOSTS = frozenset({"eu.i.posthog.com", "us.i.posthog.com"})


def _validated_posthog_origin(host: str) -> str | None:
    try:
        parsed = urlsplit(host)
        if (
            parsed.scheme != "https"
            or parsed.hostname not in _ALLOWED_POSTHOG_HOSTS
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            return None
        return f"https://{parsed.hostname}"
    except ValueError:
        return None


def posthog_csp_origin(environ: Mapping[str, str] | None = None) -> str | None:
    """Return one validated HTTPS origin for CSP, only when telemetry is enabled."""
    env = os.environ if environ is None else environ
    disabled = env.get("POSTHOG_DISABLED", "true").strip().lower() in {
        "1", "true", "yes", "on",
    }
    token = env.get("POSTHOG_PROJECT_TOKEN", "").strip()
    host = env.get("POSTHOG_HOST", "").strip()
    if disabled or not token or not host:
        return None
    return _validated_posthog_origin(host)


def _enabled_config(environ: Mapping[str, str]) -> tuple[str, str] | None:
    disabled = environ.get("POSTHOG_DISABLED", "true").strip().lower() in {
        "1", "true", "yes", "on",
    }
    if disabled:
        return None

    token = environ.get("POSTHOG_PROJECT_TOKEN", "").strip()
    host = environ.get("POSTHOG_HOST", "").strip()
    if not token or not host:
        if environ.get("APP_ENV", "development").strip().lower() != "production":
            missing = "POSTHOG_PROJECT_TOKEN" if not token else "POSTHOG_HOST"
            logger.warning(
                "%s variable required by PostHog is missing or un-configured; analytics remains disabled",
                missing,
            )
        return None
    origin = _validated_posthog_origin(host)
    if origin is None:
        logger.warning("POSTHOG_HOST must use an approved PostHog HTTPS ingestion host; analytics remains disabled")
        return None
    return token, origin


@asynccontextmanager
async def posthog_lifespan(application: Any, *, environ: Mapping[str, str] | None = None) -> AsyncIterator[Any | None]:
    """Yield one optional AsyncPosthog client for this ASGI process."""
    env = os.environ if environ is None else environ
    config = _enabled_config(env)
    client = None
    if config is not None:
        token, host = config
        try:
            from posthog import AsyncPosthog

            client = AsyncPosthog(token, host=host)
        except ImportError:
            logger.warning("PostHog SDK is not installed; service continues without analytics")
        except Exception:
            # Never log constructor details: they may contain remote configuration.
            logger.warning("PostHog client could not be initialized; service continues without analytics")

    application.state.posthog = client
    try:
        yield client
    finally:
        if client is not None:
            try:
                await client.shutdown()
            except Exception:
                logger.warning("PostHog shutdown did not complete cleanly")
        application.state.posthog = None


def capture_operational_event(
    client: Any | None,
    event: str,
    properties: Mapping[str, Any] | None = None,
) -> None:
    """Queue a personless event with a strict, low-cardinality property allowlist."""
    if client is None or event not in _ALLOWED_EVENTS or not _EVENT_RE.fullmatch(event):
        return
    safe_properties: dict[str, str] = {}
    for key, value in (properties or {}).items():
        if key not in _ALLOWED_PROPERTIES or not isinstance(value, (str, int, bool)):
            continue
        safe_properties[key] = str(value)[:64]
    try:
        # No distinct_id, user ID, account ID, PII, broker payload, or GeoIP.
        client.capture(
            event,
            properties=safe_properties,
            disable_geoip=True,
            options={"process_person_profile": False},
        )
    except Exception:
        # Analytics must never interrupt the trading/API service.
        logger.warning("PostHog event queue rejected an operational event")
