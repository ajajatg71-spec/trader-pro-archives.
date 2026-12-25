"""Provision the dedicated email worker login without exposing credentials."""
from __future__ import annotations

import os
import sys

from sqlalchemy import create_engine, text

ROLE = "trader_customer_email_worker"


def main() -> int:
    admin_url = os.getenv("DATABASE_URL", "").strip()
    password = os.getenv("TRADER_CUSTOMER_EMAIL_WORKER_DATABASE_PASSWORD", "")
    if not admin_url or len(password) < 32:
        raise SystemExit("DATABASE_URL and a 32+ character worker password are required")
    engine = create_engine(admin_url, pool_pre_ping=True)
    try:
        with engine.begin() as conn:
            exists = conn.scalar(
                text("SELECT 1 FROM pg_roles WHERE rolname = :role"),
                {"role": ROLE},
            )
            if not exists:
                raise RuntimeError("The R120 worker role migration has not run")
            ddl = conn.scalar(
                text("SELECT format('ALTER ROLE %I WITH LOGIN PASSWORD %L', CAST(:role AS text), CAST(:password AS text))"),
                {"role": ROLE, "password": password},
            )
            conn.exec_driver_sql(ddl)
            flags = conn.execute(
                text(
                    "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
                    "rolinherit, rolbypassrls FROM pg_roles WHERE rolname = :role"
                ),
                {"role": ROLE},
            ).one()
            if tuple(flags) != (True, False, False, False, False, False):
                raise RuntimeError("Worker role security attributes do not match the required policy")
        print("Dedicated customer email worker login provisioned; credential value withheld.")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
