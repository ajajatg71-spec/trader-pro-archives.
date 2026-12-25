from __future__ import annotations

from datetime import datetime, timedelta, timezone
import sys
import types

import pytest
from sqlalchemy.engine import make_url

import scripts.run_customer_email_worker as entrypoint
import scripts.probe_customer_email_worker_health as health_probe


class _Engine:
    def __init__(self):
        self.disposed = False

    def dispose(self):
        self.disposed = True


class _Provider:
    def send(self, **_kwargs):
        return None


class _AsyncProvider:
    async def send(self, **_kwargs):
        return None


class _Connection:
    def __init__(self, row):
        self.row = row

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, *_args, **_kwargs):
        class _Result:
            def __init__(self, row):
                self.row = row

            def mappings(self):
                return self

            def one_or_none(self):
                return self.row

        return _Result(self.row)


class _HealthEngine(_Engine):
    def __init__(self, row):
        super().__init__()
        self.row = row

    def connect(self):
        return _Connection(self.row)


def _env(**overrides):
    env = {
        "TRADER_WORKER_INSTANCE_ID": "customer-email-01",
        "TRADER_CUSTOMER_EMAIL_WORKER_DATABASE_URL": (
            "postgresql+psycopg://trader_customer_email_worker:secret@postgres:5432/trader_pro"
        ),
        "TRADER_CUSTOMER_EMAIL_PROVIDER_FACTORY": "example_provider:build_provider",
        "TRADER_CUSTOMER_EMAIL_AES_KEYRING": (
            '{"v1":"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="}'
        ),
    }
    env.update(overrides)
    return env


def test_worker_database_url_requires_dedicated_postgres_role():
    assert make_url(entrypoint._worker_database_url(_env())).username == "trader_customer_email_worker"
    with pytest.raises(ValueError):
        entrypoint._worker_database_url(_env(
            TRADER_CUSTOMER_EMAIL_WORKER_DATABASE_URL="postgresql://admin:secret@postgres/db"
        ))
    with pytest.raises(ValueError):
        entrypoint._worker_database_url(_env(
            TRADER_CUSTOMER_EMAIL_WORKER_DATABASE_URL="sqlite:///tmp.db"
        ))
    with pytest.raises(ValueError):
        entrypoint._worker_database_url(_env(
            TRADER_CUSTOMER_EMAIL_WORKER_DATABASE_URL=""
        ))


def test_provider_factory_is_explicit_and_must_return_a_sync_sender(monkeypatch):
    fake_module = types.ModuleType("example_provider")
    fake_module.build_provider = lambda: _Provider()
    fake_module.build_async_provider = lambda: _AsyncProvider()
    monkeypatch.setitem(sys.modules, "example_provider", fake_module)
    assert isinstance(entrypoint._load_provider(_env()), _Provider)
    with pytest.raises(ValueError):
        entrypoint._load_provider(_env(TRADER_CUSTOMER_EMAIL_PROVIDER_FACTORY=""))
    with pytest.raises(ValueError):
        entrypoint._load_provider(_env(
            TRADER_CUSTOMER_EMAIL_PROVIDER_FACTORY="bad reference"
        ))
    with pytest.raises(RuntimeError):
        entrypoint._load_provider(_env(
            TRADER_CUSTOMER_EMAIL_PROVIDER_FACTORY="builtins:eval"
        ))
    with pytest.raises(RuntimeError):
        entrypoint._load_provider(_env(
            TRADER_CUSTOMER_EMAIL_PROVIDER_FACTORY="example_provider:build_async_provider"
        ))


def test_worker_settings_are_bounded():
    assert entrypoint._worker_settings(_env()).batch_limit == 10
    with pytest.raises(ValueError):
        entrypoint._worker_settings(_env(TRADER_WORKER_BATCH_LIMIT="0"))
    with pytest.raises(ValueError):
        entrypoint._worker_settings(_env(TRADER_WORKER_IDLE_POLL_SECONDS="nan"))
    with pytest.raises(ValueError):
        entrypoint._worker_settings(_env(TRADER_WORKER_MAX_CONSECUTIVE_FAILURES="99"))


def test_run_worker_injects_least_privilege_dependencies_and_disposes_engine(monkeypatch):
    engine = _Engine()
    calls = {}
    monkeypatch.setattr(entrypoint, "_load_provider", lambda _env: _Provider())
    monkeypatch.setattr(entrypoint, "load_keyring", lambda *_a, **_k: {"v1": b"k" * 32})
    monkeypatch.setattr(entrypoint, "build_engine", lambda url: calls.setdefault("url", url) and engine)
    monkeypatch.setattr(
        entrypoint,
        "build_session_factory",
        lambda actual_engine: (calls.setdefault("engine", actual_engine), "session-factory")[1],
    )
    monkeypatch.setattr(
        entrypoint,
        "run_supervised_customer_email_worker",
        lambda **kwargs: calls.setdefault("run", kwargs) or {"sent": 0},
    )
    result = entrypoint.run_worker(_env())
    assert result is calls["run"]
    assert calls["engine"] is engine
    assert calls["run"]["session_factory"] == "session-factory"
    assert calls["run"]["env"]["TRADER_WORKER_INSTANCE_ID"] == "customer-email-01"
    assert engine.disposed is True


def test_run_worker_disposes_engine_even_when_supervisor_exits_with_error(monkeypatch):
    engine = _Engine()
    monkeypatch.setattr(entrypoint, "_load_provider", lambda _env: _Provider())
    monkeypatch.setattr(entrypoint, "load_keyring", lambda *_a, **_k: {"v1": b"k" * 32})
    monkeypatch.setattr(entrypoint, "build_engine", lambda _url: engine)
    monkeypatch.setattr(entrypoint, "build_session_factory", lambda _engine: object())
    monkeypatch.setattr(
        entrypoint,
        "run_supervised_customer_email_worker",
        lambda **_kwargs: (_ for _ in ()).throw(RuntimeError("failure")),
    )
    with pytest.raises(RuntimeError):
        entrypoint.run_worker(_env())
    assert engine.disposed is True


def test_health_probe_accepts_only_fresh_running_or_idle_heartbeat(monkeypatch):
    now = datetime.now(timezone.utc)
    engine = _HealthEngine({"status": "idle", "last_heartbeat_at": now - timedelta(seconds=30)})
    monkeypatch.setattr(health_probe, "build_engine", lambda _url: engine)
    assert health_probe.worker_is_healthy(_env(), now=now) is True
    assert engine.disposed is True


def test_health_probe_rejects_missing_stale_failed_and_wrong_role(monkeypatch):
    now = datetime.now(timezone.utc)
    for row in (
        None,
        {"status": "failed", "last_heartbeat_at": now},
        {"status": "idle", "last_heartbeat_at": now - timedelta(seconds=400)},
    ):
        engine = _HealthEngine(row)
        monkeypatch.setattr(health_probe, "build_engine", lambda _url, engine=engine: engine)
        assert health_probe.worker_is_healthy(_env(), now=now) is False
        assert engine.disposed is True
    assert health_probe.worker_is_healthy(
        _env(TRADER_CUSTOMER_EMAIL_WORKER_DATABASE_URL="postgresql://admin:pw@db/x"),
        now=now,
    ) is False
    assert health_probe.worker_is_healthy(_env(TRADER_WORKER_INSTANCE_ID=""), now=now) is False


def test_health_probe_rejects_future_timestamp(monkeypatch):
    now = datetime.now(timezone.utc)
    engine = _HealthEngine({"status": "running", "last_heartbeat_at": now + timedelta(seconds=2)})
    monkeypatch.setattr(health_probe, "build_engine", lambda _url: engine)
    assert health_probe.worker_is_healthy(_env(), now=now) is False


def test_compose_worker_service_is_opt_in_and_uses_only_worker_credentials():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    compose = (root / "compose.yaml").read_text(encoding="utf-8")
    assert "\n  customer_email_worker:\n" in compose
    block = compose.split("\n  customer_email_worker:\n", 1)[1].split("\nvolumes:\n", 1)[0]
    assert "      - customer-worker" in block
    assert 'restart: "on-failure:5"' in block
    assert "healthcheck:" in block
    assert "ports:" not in block
    assert "      DATABASE_URL:" not in block
    assert "TRADER_CUSTOMER_EMAIL_WORKER_DATABASE_URL" in block
    assert "TRADER_CUSTOMER_EMAIL_PROVIDER_FACTORY" in block
    assert "TRADER_WORKER_INSTANCE_ID" in block
