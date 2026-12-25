"""Run the exact Alembic R120 chain on the isolated Neon validation endpoint only.

Required environment:
  TRADER_PRO_R120_VALIDATION_DATABASE_URL
  TRADER_PRO_SOURCE (reconstructed source root; defaults to the current directory)

This script intentionally hard-pins the Neon endpoint ID hostname, database,
PostgreSQL major version and starting Alembic revision. It refuses every other
target, including Neon production. It does not print the DSN or SQL parameters.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

EXPECTED_HOST = "ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech"
EXPECTED_DATABASE = "trader_pro_test"
EXPECTED_ROLE = "trader_pro_ci"
EXPECTED_PG_MAJOR = 18
EXPECTED_START_REVISION = "f19a6c3d8b42"
EXPECTED_HEAD_REVISION = "d225e3a12026"
RLS_TABLES = (
    # R120-B2-E tenant-owned tables.
    "users", "trading_accounts", "broker_credentials", "research_hypothesis_families",
    "strategy_configs", "orders", "fills", "account_snapshots", "position_snapshots",
    "strategy_proposals", "risk_events", "broker_event_inbox", "reconciliation_runs", "audit_events",
    # Additional FORCE-RLS tables introduced by later R120/R205/R219/R221/R225 migrations.
    "customer_email_outbox", "customer_export_jobs",
    "research_continuous_portfolio_states",
    "customer_paper_sync_jobs", "customer_paper_worker_heartbeats",
    "customer_worker_heartbeats",
)


def _fail(message: str) -> None:
    raise SystemExit(message)


def main() -> int:
    raw_url = os.environ.get("TRADER_PRO_R120_VALIDATION_DATABASE_URL", "").strip()
    if not raw_url:
        _fail("Missing TRADER_PRO_R120_VALIDATION_DATABASE_URL")
    try:
        url = make_url(raw_url)
    except Exception:
        _fail("Validation DSN is invalid")

    dsn_checks = {
        "driver": url.drivername == "postgresql+psycopg",
        "sslmode": url.query.get("sslmode") in {"require", "verify-full"},
        "host": url.host == EXPECTED_HOST,
        "database": url.database == EXPECTED_DATABASE,
        "username_present": bool(url.username),
        "password_present": bool(url.password),
    }
    mismatches = [name for name, passed in dsn_checks.items() if not passed]
    if mismatches:
        # Report failed field names only. Never log DSN values, credentials or host input.
        _fail(
            "Refusing migration: pinned Neon DSN preflight mismatch ("
            + ", ".join(mismatches)
            + ")"
        )

    source_root = Path(os.environ.get("TRADER_PRO_SOURCE", Path.cwd())).resolve()
    required_source = (
        source_root / "alembic.ini",
        source_root / "alembic" / "env.py",
        source_root / "alembic" / "versions" / "4c120c2c2026_owner_scoped_research_families.py",
        source_root / "alembic" / "versions" / "9f120e3a2026_worker_runtime_and_export_jobs.py",
        source_root / "alembic" / "versions" / "a120c0ffee01_continuous_portfolio_state.py",
        source_root / "alembic" / "versions" / "c221d7e4c801_customer_paper_control_worker_role.py",
        source_root / "alembic" / "versions" / "d225e3a12026_email_worker_heartbeat_rls.py",
    )
    if not all(path.is_file() for path in required_source):
        _fail("TRADER_PRO_SOURCE must point to the reconstructed R120 source root")
    sys.path.insert(0, str(source_root))

    engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 10})
    try:
        with engine.connect() as db:
            pg_num = int(db.scalar(text("SHOW server_version_num")))
            pg_major = pg_num // 10000
            database = db.scalar(text("SELECT current_database()"))
            current_user = db.scalar(text("SELECT current_user"))
            revision = db.scalar(text("SELECT version_num FROM alembic_version"))
            table_count = int(db.scalar(text(
                "SELECT count(*) FROM information_schema.tables "
                "WHERE table_schema='public' AND table_type='BASE TABLE'"
            )))
            rls_count = int(db.scalar(text(
                "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='public' AND c.relkind='r' AND c.relrowsecurity"
            )))
        if (
            pg_major != EXPECTED_PG_MAJOR
            or database != EXPECTED_DATABASE
            or current_user != EXPECTED_ROLE
        ):
            _fail("Refusing migration: database identity, role or PostgreSQL version does not match the pinned validation target")

        # A previous successful run is a safe no-op only when the expected head
        # and every required FORCE-RLS table are still present. This makes CI
        # reruns idempotent without accepting a partially migrated database.
        if revision == EXPECTED_HEAD_REVISION:
            with engine.connect() as db:
                secured = db.execute(text(
                    "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity "
                    "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                    "WHERE n.nspname='public' AND c.relname = ANY(:names)"
                ), {"names": list(RLS_TABLES)}).all()
            if len(secured) != len(RLS_TABLES) or not all(
                row.relrowsecurity and row.relforcerowsecurity for row in secured
            ):
                _fail("R120 postflight failed: expected customer tables are not all FORCE RLS")
            print(
                "R120_NEON_VALIDATION_ALREADY_CURRENT "
                f"postgres_major={EXPECTED_PG_MAJOR} "
                f"revision={EXPECTED_HEAD_REVISION} "
                f"force_rls_tables={len(secured)}"
            )
            return 0

        if (
            revision != EXPECTED_START_REVISION
            or table_count != 17
            or rls_count != 0
        ):
            _fail("Refusing migration: isolated Neon branch preflight does not match the recorded baseline")

        # Alembic env.py reads DATABASE_URL and runs migrations online. This is
        # required: one data migration inspects and updates existing rows.
        os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
        config = Config(str(source_root / "alembic.ini"))
        command.upgrade(config, "head")

        with engine.connect() as db:
            revision = db.scalar(text("SELECT version_num FROM alembic_version"))
            secured = db.execute(text(
                "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity "
                "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='public' AND c.relname = ANY(:names)"
            ), {"names": list(RLS_TABLES)}).all()
        if revision != EXPECTED_HEAD_REVISION:
            _fail("Alembic did not reach the expected R120 head revision")
        if len(secured) != len(RLS_TABLES) or not all(
            row.relrowsecurity and row.relforcerowsecurity for row in secured
        ):
            _fail("R120 postflight failed: expected customer tables are not all FORCE RLS")
        print(
            "R120_NEON_VALIDATION_SUCCESS "
            f"postgres_major={EXPECTED_PG_MAJOR} "
            f"revision={EXPECTED_HEAD_REVISION} "
            f"force_rls_tables={len(secured)}"
        )
        return 0
    except SystemExit:
        raise
    except Exception as exc:
        # Keep DSNs, query parameters, customer data and provider values out of logs.
        _fail(f"R120 Neon migration failed ({type(exc).__name__}); recreate the isolated validation branch before retrying")
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
