"""Graceful, supervisor-friendly loop for the provider-neutral customer email worker.

The hosting platform owns process restart and signal delivery. This module owns
only bounded polling, retry backoff, safe heartbeat transitions and batch calls.
A concrete provider and secret source must be injected by a deployment adapter.
"""
from __future__ import annotations

from dataclasses import dataclass
import logging
import re
from threading import Event
from typing import Callable, Mapping

from customer_email_worker import CustomerEmailProvider, process_customer_email_batch
from customer_worker_heartbeat import record_customer_worker_heartbeat

_LOGGER = logging.getLogger("trader_pro.customer_email_worker_runtime")
_WORKER_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_COUNTER_KEYS = ("claimed", "sent", "retry", "dead_letter", "lease_lost")


@dataclass(frozen=True)
class WorkerLoopSettings:
    batch_limit: int = 10
    idle_poll_seconds: float = 5.0
    error_backoff_seconds: float = 15.0
    max_consecutive_failures: int = 5


def _validate_settings(settings: WorkerLoopSettings) -> None:
    if not isinstance(settings.batch_limit, int) or isinstance(settings.batch_limit, bool) or not 1 <= settings.batch_limit <= 100:
        raise ValueError("Invalid worker batch limit")
    for value in (settings.idle_poll_seconds, settings.error_backoff_seconds):
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0.1 <= value <= 300:
            raise ValueError("Invalid worker polling interval")
    if (
        not isinstance(settings.max_consecutive_failures, int)
        or isinstance(settings.max_consecutive_failures, bool)
        or not 1 <= settings.max_consecutive_failures <= 20
    ):
        raise ValueError("Invalid worker failure threshold")


def _record_status(session_factory, *, worker_id: str, status: str, error_code: str | None = None) -> bool:
    try:
        with session_factory.begin() as db:
            record_customer_worker_heartbeat(
                db,
                worker_id=worker_id,
                worker_name="customer_email",
                status=status,
                error_code=error_code,
            )
        return True
    except Exception:
        # Keep DB/provider exception content and connection details out of logs.
        _LOGGER.warning("customer_email_worker_status_write_failed status=%s", status)
        return False


def run_customer_email_worker_loop(
    *,
    session_factory,
    provider: CustomerEmailProvider,
    worker_id: str,
    encryption_keys: Mapping[str, bytes],
    stop_event: Event,
    settings: WorkerLoopSettings = WorkerLoopSettings(),
    batch_processor: Callable = process_customer_email_batch,
) -> dict[str, int]:
    """Run batches until a supervisor signals stop; return aggregate safe counters.

    The instance identifier is supplied by the process manager and is preserved
    across the worker's lifetime. It is not generated from a user or an email.
    Repeated infrastructure errors terminate the process so an external
    supervisor can restart it with bounded backoff.
    """
    if not isinstance(worker_id, str) or not _WORKER_ID_RE.fullmatch(worker_id) or "@" in worker_id:
        raise ValueError("TRADER_WORKER_INSTANCE_ID must be a non-personal stable identifier")
    if not hasattr(stop_event, "is_set") or not hasattr(stop_event, "wait"):
        raise ValueError("A supervisor stop event is required")
    _validate_settings(settings)

    totals = {key: 0 for key in _COUNTER_KEYS}
    consecutive_failures = 0
    failed_terminally = False

    try:
        while not stop_event.is_set():
            try:
                counts = batch_processor(
                    session_factory=session_factory,
                    provider=provider,
                    worker_id=worker_id,
                    encryption_keys=encryption_keys,
                    limit=settings.batch_limit,
                )
                if not isinstance(counts, Mapping):
                    raise TypeError("Worker batch returned invalid counters")
                normalized: dict[str, int] = {}
                for key in _COUNTER_KEYS:
                    value = counts.get(key, 0)
                    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                        raise ValueError("Worker batch returned invalid counters")
                    normalized[key] = value
            except Exception:
                consecutive_failures += 1
                _LOGGER.warning(
                    "customer_email_worker_batch_failed consecutive_failures=%d",
                    consecutive_failures,
                )
                _record_status(
                    session_factory,
                    worker_id=worker_id,
                    status="failed",
                    error_code="batch_failed",
                )
                if consecutive_failures >= settings.max_consecutive_failures:
                    failed_terminally = True
                    raise RuntimeError("Customer email worker stopped after repeated batch failures") from None
                stop_event.wait(settings.error_backoff_seconds)
                continue

            consecutive_failures = 0
            for key, value in normalized.items():
                totals[key] += value
            if normalized["claimed"] == 0:
                stop_event.wait(settings.idle_poll_seconds)

        return totals
    finally:
        if not failed_terminally:
            _record_status(session_factory, worker_id=worker_id, status="stopped")
