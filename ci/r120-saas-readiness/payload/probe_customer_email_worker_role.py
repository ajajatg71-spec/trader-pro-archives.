"""Verify the email worker SQL principal has only its intended privileges."""
from __future__ import annotations

import os
import sys

from sqlalchemy import create_engine, text


def main() -> int:
    url = os.getenv("TRADER_CUSTOMER_EMAIL_WORKER_DATABASE_URL", "").strip()
    if not url:
        raise SystemExit("TRADER_CUSTOMER_EMAIL_WORKER_DATABASE_URL is required")
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            role = conn.scalar(text("SELECT current_user"))
            if role != "trader_customer_email_worker":
                raise RuntimeError("Unexpected email worker database principal")
            checks = {
                "worker_role_login_only": conn.scalar(text(
                    "SELECT rolcanlogin AND NOT rolsuper AND NOT rolcreatedb "
                    "AND NOT rolcreaterole AND NOT rolinherit AND NOT rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )),
                "safe_user_select": conn.scalar(text(
                    "SELECT has_column_privilege(current_user, 'public.users', 'email_normalized', 'SELECT') "
                    "AND has_column_privilege(current_user, 'public.users', 'email_verified_at', 'SELECT') "
                    "AND has_column_privilege(current_user, 'public.users', 'status', 'SELECT') "
                    "AND has_column_privilege(current_user, 'public.users', 'id', 'SELECT')"
                )),
                "password_hash_denied": not conn.scalar(text(
                    "SELECT has_column_privilege(current_user, 'public.users', 'password_hash', 'SELECT')"
                )),
                "outbox_select": conn.scalar(text(
                    "SELECT has_table_privilege(current_user, 'public.customer_email_outbox', 'SELECT')"
                )),
                "outbox_update": conn.scalar(text(
                    "SELECT has_column_privilege(current_user, 'public.customer_email_outbox', 'status', 'UPDATE') "
                    "AND has_column_privilege(current_user, 'public.customer_email_outbox', 'lease_token', 'UPDATE') "
                    "AND NOT has_column_privilege(current_user, 'public.customer_email_outbox', 'user_id', 'UPDATE')"
                )),
                "heartbeat_select_insert_update": conn.scalar(text(
                    "SELECT has_table_privilege(current_user, 'public.customer_worker_heartbeats', 'SELECT') "
                    "AND has_table_privilege(current_user, 'public.customer_worker_heartbeats', 'INSERT') "
                    "AND has_table_privilege(current_user, 'public.customer_worker_heartbeats', 'UPDATE')"
                )),
                "action_tokens_denied": not conn.scalar(text(
                    "SELECT has_table_privilege(current_user, 'public.customer_action_tokens', 'SELECT')"
                )),
                "export_jobs_denied": not conn.scalar(text(
                    "SELECT has_table_privilege(current_user, 'public.customer_export_jobs', 'SELECT')"
                )),
                "legacy_operator_membership_denied": not conn.scalar(text(
                    "SELECT pg_has_role(current_user, 'trader_legacy_operator_runtime', 'MEMBER')"
                )),
            }
            failed = [name for name, passed in checks.items() if not passed]
            if failed:
                raise RuntimeError("Worker privilege probe failed: " + ", ".join(failed))
            print("Email worker least-privilege probe passed: " + ", ".join(checks))
            return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
