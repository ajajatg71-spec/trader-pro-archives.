import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from neon_r120_online_migration import main


@pytest.mark.parametrize(
    "dsn",
    [
        "postgresql+psycopg://user:password@wrong-host.example/trader_pro_test",
        "postgresql+psycopg://user:password@ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech/production",
        "sqlite:///trader_pro_test.db",
        "postgresql://user:password@ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech/trader_pro_test?sslmode=require",
        "postgresql+psycopg://user:password@ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech/trader_pro_test",
    ],
)
def test_migration_runner_refuses_non_validation_targets(monkeypatch, dsn):
    monkeypatch.setenv("TRADER_PRO_R120_VALIDATION_DATABASE_URL", dsn)
    with pytest.raises(SystemExit, match="Refusing migration"):
        main()


def test_migration_runner_requires_explicit_validation_dsn(monkeypatch):
    monkeypatch.delenv("TRADER_PRO_R120_VALIDATION_DATABASE_URL", raising=False)
    with pytest.raises(SystemExit, match="Missing TRADER_PRO_R120_VALIDATION_DATABASE_URL"):
        main()

@pytest.mark.parametrize(
    ("dsn", "expected_field"),
    [
        ("postgresql://user:password@ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech/trader_pro_test?sslmode=require", "driver"),
        ("postgresql+psycopg://user:password@wrong-host.example/trader_pro_test?sslmode=require", "host"),
        ("postgresql+psycopg://user:password@ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech/other?sslmode=require", "database"),
        ("postgresql+psycopg://tp2-sensitive-user:DO-NOT-LOG-SECRET@ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech/trader_pro_test", "sslmode"),
        ("postgresql+psycopg://@ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech/trader_pro_test?sslmode=require", "username_present"),
        ("postgresql+psycopg://tp2-sensitive-user@ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech/trader_pro_test?sslmode=require", "password_present"),
    ],
)
def test_migration_runner_reports_only_safe_dsn_field_names(monkeypatch, dsn, expected_field):
    monkeypatch.setenv("TRADER_PRO_R120_VALIDATION_DATABASE_URL", dsn)
    with pytest.raises(SystemExit) as exc:
        main()
    message = str(exc.value)
    assert expected_field in message
    assert "tp2-sensitive-user" not in message
    assert "DO-NOT-LOG-SECRET" not in message
    assert "ep-wild-wildflower" not in message

def test_migration_runner_requires_reconstructed_source_root(monkeypatch, tmp_path):
    host = "ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech"
    monkeypatch.setenv(
        "TRADER_PRO_R120_VALIDATION_DATABASE_URL",
        f"postgresql+psycopg://user:password@{host}/trader_pro_test?sslmode=require",
    )
    monkeypatch.setenv("TRADER_PRO_SOURCE", str(tmp_path))
    with pytest.raises(SystemExit, match="TRADER_PRO_SOURCE must point"):
        main()


from types import SimpleNamespace
import neon_r120_online_migration as migration


def _prepare_head_source_root(tmp_path, monkeypatch):
    (tmp_path / "alembic" / "versions").mkdir(parents=True)
    (tmp_path / "alembic.ini").write_text("[alembic]\nscript_location = alembic\n")
    (tmp_path / "alembic" / "env.py").write_text("# test fixture\n")
    (tmp_path / "alembic" / "versions" / "4c120c2c2026_owner_scoped_research_families.py").write_text("# test fixture\n")
    (tmp_path / "alembic" / "versions" / "9f120e3a2026_worker_runtime_and_export_jobs.py").write_text("# test fixture\n")
    (tmp_path / "alembic" / "versions" / "a120c0ffee01_continuous_portfolio_state.py").write_text("# test fixture\n")
    (tmp_path / "alembic" / "versions" / "c221d7e4c801_customer_paper_control_worker_role.py").write_text("# test fixture\n")
    (tmp_path / "alembic" / "versions" / "d225e3a12026_email_worker_heartbeat_rls.py").write_text("# test fixture\n")
    monkeypatch.setenv("TRADER_PRO_SOURCE", str(tmp_path))
    monkeypatch.setenv(
        "TRADER_PRO_R120_VALIDATION_DATABASE_URL",
        "postgresql+psycopg://user:password@ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech/trader_pro_test?sslmode=require",
    )


class _HeadConnection:
    def __init__(self, values, secured):
        self.values = iter(values)
        self.secured = secured

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def scalar(self, _statement):
        return next(self.values)

    def execute(self, _statement, _parameters=None):
        return SimpleNamespace(all=lambda: self.secured)


class _HeadEngine:
    def __init__(self, values, secured):
        self.connection = _HeadConnection(values, secured)
        self.disposed = False

    def connect(self):
        return self.connection

    def dispose(self):
        self.disposed = True


def test_migration_runner_is_idempotent_when_head_and_force_rls_are_verified(monkeypatch, tmp_path, capsys):
    _prepare_head_source_root(tmp_path, monkeypatch)
    secured = [
        SimpleNamespace(relrowsecurity=True, relforcerowsecurity=True)
        for _ in migration.RLS_TABLES
    ]
    engine = _HeadEngine(
        [180007, "trader_pro_test", "trader_pro_ci",
         migration.EXPECTED_HEAD_REVISION, 29, len(migration.RLS_TABLES)],
        secured,
    )
    monkeypatch.setattr(migration, "create_engine", lambda *args, **kwargs: engine)
    monkeypatch.setattr(
        migration.command, "upgrade",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("head must not rerun Alembic")),
    )
    assert migration.main() == 0
    assert engine.disposed
    assert "R120_NEON_VALIDATION_ALREADY_CURRENT" in capsys.readouterr().out


def test_migration_runner_refuses_head_revision_without_force_rls(monkeypatch, tmp_path):
    _prepare_head_source_root(tmp_path, monkeypatch)
    secured = [
        SimpleNamespace(relrowsecurity=True, relforcerowsecurity=True)
        for _ in migration.RLS_TABLES[:-1]
    ]
    engine = _HeadEngine(
        [180007, "trader_pro_test", "trader_pro_ci",
         migration.EXPECTED_HEAD_REVISION, 29, len(migration.RLS_TABLES)],
        secured,
    )
    monkeypatch.setattr(migration, "create_engine", lambda *args, **kwargs: engine)
    with pytest.raises(SystemExit, match="expected customer tables are not all FORCE RLS"):
        migration.main()
    assert engine.disposed


def test_migration_runner_refuses_unexpected_database_role(monkeypatch, tmp_path):
    _prepare_head_source_root(tmp_path, monkeypatch)
    secured = [
        SimpleNamespace(relrowsecurity=True, relforcerowsecurity=True)
        for _ in migration.RLS_TABLES
    ]
    engine = _HeadEngine(
        [180007, "trader_pro_test", "unexpected_role",
         migration.EXPECTED_HEAD_REVISION, 29, len(migration.RLS_TABLES)],
        secured,
    )
    monkeypatch.setattr(migration, "create_engine", lambda *args, **kwargs: engine)
    with pytest.raises(SystemExit, match="database identity, role or PostgreSQL version"):
        migration.main()
    assert engine.disposed


def test_migration_runner_refuses_unexpected_role_before_alembic_upgrade(monkeypatch, tmp_path):
    _prepare_head_source_root(tmp_path, monkeypatch)
    engine = _HeadEngine(
        [180007, "trader_pro_test", "unexpected_role",
         migration.EXPECTED_START_REVISION, 17, 0],
        [],
    )
    monkeypatch.setattr(migration, "create_engine", lambda *args, **kwargs: engine)
    monkeypatch.setattr(
        migration.command, "upgrade",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("unexpected role must never reach Alembic")),
    )
    with pytest.raises(SystemExit, match="database identity, role or PostgreSQL version"):
        migration.main()
    assert engine.disposed


def test_migration_runner_tracks_current_alembic_head_and_force_rls_tables():
    repo_root = Path(__file__).resolve().parents[2]
    r225_patch = (repo_root / "ci" / "patches" / "r225-worker-heartbeat-rls.patch").read_text(encoding="utf-8")
    assert migration.EXPECTED_HEAD_REVISION == "d225e3a12026"
    assert 'revision = "d225e3a12026"' in r225_patch
    assert 'down_revision = "c221d7e4c801"' in r225_patch
    assert "r225_email_worker_heartbeat_self" in r225_patch
    assert {
        "customer_email_outbox",
        "customer_export_jobs",
        "research_continuous_portfolio_states",
        "customer_paper_sync_jobs",
        "customer_paper_worker_heartbeats",
        "customer_worker_heartbeats",
    } <= set(migration.RLS_TABLES)
    assert len(migration.RLS_TABLES) == 20
