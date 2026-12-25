"""R121 regression: durable PostgreSQL pause is restored only in ASGI startup."""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path


def test_kill_switch_database_read_is_deferred_to_asgi_lifespan(tmp_path):
    source_root = Path(os.environ["TRADER_PRO_SOURCE"])
    script = textwrap.dedent(
        r"""
        import asyncio
        import os

        os.environ.setdefault(
            "DATABASE_URL",
            "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/traderpro",
        )
        os.environ["BROKER"] = "sim"
        os.environ["APP_PASSWORD"] = "research-test-password-long-enough"

        from db.order_repository import OrderRepository

        def fail_if_read_during_import(self):
            raise AssertionError("durable kill switch queried during module import")

        OrderRepository.get_operational_pause = fail_if_read_during_import
        import app

        assert app.DB_ENGINE is not None
        assert app.DB_ORDER_REPOSITORY is not None

        reads = []
        scheduler_starts = []
        durable_state = {"paused": True, "reason": "R121 startup test", "actor": "test"}

        def read_durable_state():
            reads.append(dict(durable_state))
            return dict(durable_state)

        app.DB_ORDER_REPOSITORY.get_operational_pause = read_durable_state
        app.DB_PERSISTENCE.restore_pending = lambda: {}
        app._start_scheduler = lambda: scheduler_starts.append("started")

        async def enter_lifespan():
            async with app.lifespan(app.app):
                pass

        # An unavailable database aborts startup before the pause table is read.
        app.check_database = lambda _engine: {"reachable": False}
        try:
            asyncio.run(enter_lifespan())
        except RuntimeError as exc:
            assert "PostgreSQL est inaccessible" in str(exc)
        else:
            raise AssertionError("startup unexpectedly accepted an unavailable database")
        assert reads == []
        assert scheduler_starts == []

        # A configured database without its pause repository must fail closed.
        app.check_database = lambda _engine: {"reachable": True}
        repository = app.DB_ORDER_REPOSITORY
        app.DB_ORDER_REPOSITORY = None
        try:
            asyncio.run(enter_lifespan())
        except RuntimeError as exc:
            assert "Dépôt PostgreSQL du coupe-circuit indisponible" in str(exc)
        else:
            raise AssertionError("startup accepted a missing durable pause repository")
        app.DB_ORDER_REPOSITORY = repository
        assert reads == []
        assert scheduler_starts == []

        # Invalid durable values must abort startup (never coerce truthy strings).
        durable_state.update(paused="false", reason="invalid")
        try:
            asyncio.run(enter_lifespan())
        except RuntimeError as exc:
            assert "État durable du coupe-circuit invalide" in str(exc)
        else:
            raise AssertionError("startup accepted an invalid durable pause state")
        assert scheduler_starts == []

        # A valid paused state is restored before the scheduler is started.
        durable_state.update(paused=True, reason="R121 startup test")
        app.ST["paused"] = False
        app.ST.pop("pause_reason", None)
        asyncio.run(enter_lifespan())
        assert app.ST["paused"] is True
        assert app.ST["pause_reason"] == "R121 startup test"
        assert scheduler_starts == ["started"]

        # PostgreSQL is authoritative: a persisted unpaused state clears stale reason.
        durable_state.update(paused=False, reason=None)
        app.ST["paused"] = True
        app.ST["pause_reason"] = "stale local reason"
        asyncio.run(enter_lifespan())
        assert app.ST["paused"] is False
        assert "pause_reason" not in app.ST
        assert len(reads) == 3
        assert scheduler_starts == ["started", "started"]
        print("R121 deferred kill-switch bootstrap: import-safe, startup-gated and fail-closed.")
        """
    )
    environment = os.environ.copy()
    environment["DATABASE_URL"] = environment.get("DATABASE_URL") or (
        "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/traderpro"
    )
    environment["BROKER"] = "sim"
    environment["APP_PASSWORD"] = "research-test-password-long-enough"
    environment["TRADER_STATE_DIR"] = str(tmp_path / "state")
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=source_root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "R121 deferred kill-switch bootstrap" in result.stdout
