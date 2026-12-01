"""Safe worker-loop contracts; no email provider, database or secrets are needed."""
from __future__ import annotations

import logging
import signal

import pytest

import customer_email_worker_runtime as runtime
import customer_email_worker_supervisor as supervisor


class _Session:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class _SessionFactory:
    def begin(self):
        return _Session()


class _Provider:
    def send(self, **_kwargs):
        raise AssertionError("provider must not be called by runtime-loop unit tests")


class _StopAfterWait:
    def __init__(self, stop_after: int = 1):
        self.stopped = False
        self.waits: list[float] = []
        self.stop_after = stop_after

    def is_set(self):
        return self.stopped

    def wait(self, timeout=None):
        self.waits.append(timeout)
        if len(self.waits) >= self.stop_after:
            self.stopped = True
        return self.stopped


def _record_status_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(
        runtime,
        "record_customer_worker_heartbeat",
        lambda _db, **kwargs: calls.append(kwargs),
    )
    return calls


def test_worker_loop_waits_when_queue_is_empty_and_records_stopped(monkeypatch):
    calls = _record_status_calls(monkeypatch)
    stop = _StopAfterWait()
    invocations = []

    def processor(**kwargs):
        invocations.append(kwargs)
        return {"claimed": 0, "sent": 0, "retry": 0, "dead_letter": 0, "lease_lost": 0}

    result = runtime.run_customer_email_worker_loop(
        session_factory=_SessionFactory(),
        provider=_Provider(),
        worker_id="worker-instance-01",
        encryption_keys={},
        stop_event=stop,
        batch_processor=processor,
    )
    assert len(invocations) == 1
    assert stop.waits == [5.0]
    assert result == {"claimed": 0, "sent": 0, "retry": 0, "dead_letter": 0, "lease_lost": 0}
    assert [call["status"] for call in calls] == ["stopped"]


def test_worker_loop_processes_contiguous_batches_without_idle_sleep(monkeypatch):
    calls = _record_status_calls(monkeypatch)
    stop = _StopAfterWait()
    sequence = iter([
        {"claimed": 2, "sent": 2, "retry": 0, "dead_letter": 0, "lease_lost": 0},
        {"claimed": 0, "sent": 0, "retry": 0, "dead_letter": 0, "lease_lost": 0},
    ])

    def processor(**_kwargs):
        return next(sequence)

    result = runtime.run_customer_email_worker_loop(
        session_factory=_SessionFactory(),
        provider=_Provider(),
        worker_id="worker-instance-02",
        encryption_keys={},
        stop_event=stop,
        batch_processor=processor,
    )
    assert result["claimed"] == 2 and result["sent"] == 2
    assert stop.waits == [5.0]
    assert [call["status"] for call in calls] == ["stopped"]


def test_worker_loop_fails_closed_after_bounded_errors_without_logging_exception_text(monkeypatch, caplog):
    calls = _record_status_calls(monkeypatch)
    stop = _StopAfterWait(stop_after=99)

    def processor(**_kwargs):
        raise RuntimeError("secret DSN and provider response must not be logged")

    with caplog.at_level(logging.WARNING):
        with pytest.raises(RuntimeError, match="repeated batch failures"):
            runtime.run_customer_email_worker_loop(
                session_factory=_SessionFactory(),
                provider=_Provider(),
                worker_id="worker-instance-03",
                encryption_keys={},
                stop_event=stop,
                settings=runtime.WorkerLoopSettings(
                    idle_poll_seconds=1,
                    error_backoff_seconds=2,
                    max_consecutive_failures=2,
                ),
                batch_processor=processor,
            )
    assert stop.waits == [2]
    assert [call["status"] for call in calls] == ["failed", "failed"]
    assert "secret DSN" not in caplog.text
    assert "provider response" not in caplog.text


@pytest.mark.parametrize("worker_id", ["", "person@example.test", "contains space", "x" * 129])
def test_worker_loop_rejects_non_instance_or_personal_ids(worker_id):
    with pytest.raises(ValueError):
        runtime.run_customer_email_worker_loop(
            session_factory=_SessionFactory(),
            provider=_Provider(),
            worker_id=worker_id,
            encryption_keys={},
            stop_event=_StopAfterWait(),
            batch_processor=lambda **_kwargs: {},
        )


@pytest.mark.parametrize(
    "settings",
    [
        runtime.WorkerLoopSettings(batch_limit=0),
        runtime.WorkerLoopSettings(idle_poll_seconds=0),
        runtime.WorkerLoopSettings(error_backoff_seconds=301),
        runtime.WorkerLoopSettings(max_consecutive_failures=0),
    ],
)
def test_worker_loop_rejects_unbounded_or_invalid_settings(settings):
    with pytest.raises(ValueError):
        runtime.run_customer_email_worker_loop(
            session_factory=_SessionFactory(),
            provider=_Provider(),
            worker_id="worker-instance-04",
            encryption_keys={},
            stop_event=_StopAfterWait(),
            settings=settings,
            batch_processor=lambda **_kwargs: {},
        )


def test_supervisor_requires_an_orchestrator_instance_id():
    assert supervisor.resolve_worker_instance_id({"TRADER_WORKER_INSTANCE_ID": "email-worker-01"}) == "email-worker-01"
    for env in (
        {},
        {"TRADER_WORKER_INSTANCE_ID": ""},
        {"TRADER_WORKER_INSTANCE_ID": "person@example.test"},
        {"TRADER_WORKER_INSTANCE_ID": "worker instance"},
        {"TRADER_WORKER_INSTANCE_ID": "x" * 129},
    ):
        with pytest.raises(ValueError):
            supervisor.resolve_worker_instance_id(env)


def test_supervisor_translates_termination_signals_and_restores_handlers(monkeypatch):
    handlers = {
        signal.SIGTERM: "old-term-handler",
        signal.SIGINT: "old-int-handler",
    }

    def fake_signal(signum, handler):
        previous = handlers[signum]
        handlers[signum] = handler
        return previous

    monkeypatch.setattr(supervisor.signal, "signal", fake_signal)
    with supervisor.worker_signal_stop_event() as stop_event:
        assert stop_event.is_set() is False
        handlers[signal.SIGTERM](signal.SIGTERM, None)
        assert stop_event.is_set() is True
    assert handlers[signal.SIGTERM] == "old-term-handler"
    assert handlers[signal.SIGINT] == "old-int-handler"


def test_supervisor_rejects_signal_installation_from_non_main_thread(monkeypatch):
    monkeypatch.setattr(supervisor, "current_thread", lambda: object())
    monkeypatch.setattr(supervisor, "main_thread", lambda: object())
    with pytest.raises(RuntimeError, match="main process thread"):
        with supervisor.worker_signal_stop_event():
            pass


def test_supervisor_restores_sigterm_if_sigint_installation_fails(monkeypatch):
    handlers = {
        signal.SIGTERM: "old-term-handler",
        signal.SIGINT: "old-int-handler",
    }
    calls = {signal.SIGTERM: 0, signal.SIGINT: 0}

    def fake_signal(signum, handler):
        calls[signum] += 1
        if signum == signal.SIGINT and calls[signum] == 1:
            raise RuntimeError("signal setup failed")
        previous = handlers[signum]
        handlers[signum] = handler
        return previous

    monkeypatch.setattr(supervisor.signal, "signal", fake_signal)
    with pytest.raises(RuntimeError, match="signal setup failed"):
        with supervisor.worker_signal_stop_event():
            pass
    assert handlers[signal.SIGTERM] == "old-term-handler"
    assert handlers[signal.SIGINT] == "old-int-handler"
