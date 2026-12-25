"""Fail-closed process entrypoint for the optional customer email worker.

The hosting operator supplies an idempotent, time-bounded provider adapter.
The worker connects only with the dedicated PostgreSQL worker role.
"""
from __future__ import annotations

import importlib
import inspect
import logging
import math
import os
import re
from collections.abc import Mapping

from sqlalchemy.engine import make_url

from customer_email_worker_runtime import WorkerLoopSettings
from customer_email_worker_supervisor import (
    resolve_worker_instance_id,
    run_supervised_customer_email_worker,
)
from customer_lifecycle import load_keyring
from db.session import build_engine, build_session_factory

_LOGGER = logging.getLogger("trader_pro.customer_email_worker_entrypoint")
_PROVIDER_FACTORY_RE = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*:[A-Za-z_][A-Za-z0-9_]*$"
)
_WORKER_ROLE = "trader_customer_email_worker"


def _required_text(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "")
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be configured")
    return value.strip()


def _worker_database_url(env: Mapping[str, str]) -> str:
    """Accept only PostgreSQL URLs authenticated as the least-privilege worker role."""
    value = _required_text(env, "TRADER_CUSTOMER_EMAIL_WORKER_DATABASE_URL")
    try:
        parsed = make_url(value)
    except Exception:
        raise ValueError("Worker PostgreSQL URL is invalid") from None
    if not parsed.drivername.startswith("postgresql") or parsed.username != _WORKER_ROLE:
        raise ValueError("Worker PostgreSQL URL must use the dedicated email worker role")
    return value


def _load_provider(env: Mapping[str, str]):
    """Load an operator-installed provider factory; never fall back to a real provider."""
    spec = _required_text(env, "TRADER_CUSTOMER_EMAIL_PROVIDER_FACTORY")
    if not _PROVIDER_FACTORY_RE.fullmatch(spec):
        raise ValueError("TRADER_CUSTOMER_EMAIL_PROVIDER_FACTORY must be a module:factory reference")
    module_name, factory_name = spec.split(":", 1)
    try:
        factory = getattr(importlib.import_module(module_name), factory_name)
        if not callable(factory):
            raise TypeError
        provider = factory()
        send = getattr(provider, "send", None)
        if not callable(send) or inspect.iscoroutinefunction(send):
            raise TypeError
        return provider
    except Exception:
        raise RuntimeError("Configured customer email provider is unavailable or incompatible") from None


def _worker_settings(env: Mapping[str, str]) -> WorkerLoopSettings:
    def int_value(name: str, default: int, minimum: int, maximum: int) -> int:
        try:
            value = int(env.get(name, str(default)))
        except (TypeError, ValueError):
            raise ValueError(f"{name} must be an integer in [{minimum}, {maximum}]") from None
        if not minimum <= value <= maximum:
            raise ValueError(f"{name} must be an integer in [{minimum}, {maximum}]")
        return value

    def float_value(name: str, default: float) -> float:
        try:
            value = float(env.get(name, str(default)))
        except (TypeError, ValueError):
            raise ValueError(f"{name} must be a finite number between 0.1 and 300") from None
        if not math.isfinite(value) or not 0.1 <= value <= 300:
            raise ValueError(f"{name} must be a finite number between 0.1 and 300")
        return value

    return WorkerLoopSettings(
        batch_limit=int_value("TRADER_WORKER_BATCH_LIMIT", 10, 1, 100),
        idle_poll_seconds=float_value("TRADER_WORKER_IDLE_POLL_SECONDS", 5.0),
        error_backoff_seconds=float_value("TRADER_WORKER_ERROR_BACKOFF_SECONDS", 15.0),
        max_consecutive_failures=int_value("TRADER_WORKER_MAX_CONSECUTIVE_FAILURES", 5, 1, 20),
    )


def run_worker(env: Mapping[str, str] | None = None):
    source = os.environ if env is None else env
    # Validate all external configuration before opening a database connection.
    resolve_worker_instance_id(source)
    database_url = _worker_database_url(source)
    provider = _load_provider(source)
    encryption_keys = load_keyring(
        _required_text(source, "TRADER_CUSTOMER_EMAIL_AES_KEYRING"),
        expected_bytes=32,
        label="Customer email AES",
    )
    settings = _worker_settings(source)

    try:
        engine = build_engine(database_url)
    except Exception:
        raise RuntimeError("Worker PostgreSQL engine could not be initialized") from None
    try:
        session_factory = build_session_factory(engine)
        return run_supervised_customer_email_worker(
            session_factory=session_factory,
            provider=provider,
            encryption_keys=encryption_keys,
            env=source,
            settings=settings,
        )
    finally:
        engine.dispose()


def main() -> int:
    try:
        run_worker()
    except Exception as exc:
        # Never log DSNs, keyrings, provider responses, exception text or recipients.
        event = (
            "customer_email_worker_configuration_failed"
            if isinstance(exc, ValueError)
            else "customer_email_worker_process_failed"
        )
        _LOGGER.error("%s", event)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
