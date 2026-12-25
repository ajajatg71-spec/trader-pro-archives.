"""Verify the legacy RLS compatibility policy with a non-superuser NOINHERIT login."""
from __future__ import annotations

import os
import secrets
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

PROBE_ROLE = "r120_legacy_operator_probe"
LEGACY_ROLE = "trader_legacy_operator_runtime"
CUSTOMER_ROLE = "trader_customer_runtime"


def main() -> int:
    admin_url = os.environ.get("DATABASE_URL", "").strip()
    if not admin_url:
        raise SystemExit("DATABASE_URL is required")
    password = secrets.token_urlsafe(36)
    admin = create_engine(admin_url, pool_pre_ping=True)
    probe = None
    try:
        with admin.begin() as conn:
            migration_membership = conn.execute(text("""
                SELECT membership.inherit_option, membership.set_option
                FROM pg_auth_members AS membership
                JOIN pg_roles AS granted_role ON granted_role.oid = membership.roleid
                JOIN pg_roles AS member_role ON member_role.oid = membership.member
                WHERE granted_role.rolname = :legacy_role
                  AND member_role.rolname = current_user
            """), {"legacy_role": LEGACY_ROLE}).one_or_none()
            if migration_membership is None or not migration_membership.inherit_option or migration_membership.set_option:
                raise RuntimeError("Migration principal does not inherit the legacy RLS policy without SET ROLE")

            customer_is_legacy_member = conn.scalar(text(
                "SELECT pg_has_role(:customer_role, :legacy_role, 'MEMBER')"
            ), {"customer_role": CUSTOMER_ROLE, "legacy_role": LEGACY_ROLE})
            if customer_is_legacy_member:
                raise RuntimeError("Customer runtime must never be a member of the legacy operator role")

            # NOINHERIT deliberately simulates a restrictive application login;
            # the explicit per-membership INHERIT option must still apply.
            create_sql = conn.scalar(text("""
                SELECT 'CREATE ROLE ' || quote_ident(:role) ||
                       ' WITH LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD ' ||
                       quote_literal(:password)
            """), {"role": PROBE_ROLE, "password": password})
            conn.exec_driver_sql(create_sql)
            conn.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO "{PROBE_ROLE}"')
            conn.exec_driver_sql(f'GRANT SELECT ON TABLE public.orders TO "{PROBE_ROLE}"')
            conn.exec_driver_sql(
                f'GRANT {LEGACY_ROLE} TO "{PROBE_ROLE}" WITH INHERIT TRUE, SET FALSE'
            )

            membership = conn.execute(text("""
                SELECT membership.inherit_option, membership.set_option
                FROM pg_auth_members AS membership
                JOIN pg_roles AS granted_role ON granted_role.oid = membership.roleid
                JOIN pg_roles AS member_role ON member_role.oid = membership.member
                WHERE granted_role.rolname = :legacy_role
                  AND member_role.rolname = :probe_role
            """), {"legacy_role": LEGACY_ROLE, "probe_role": PROBE_ROLE}).one()
            if not membership.inherit_option or membership.set_option:
                raise RuntimeError("Probe membership options are not INHERIT TRUE / SET FALSE")
            database_name = conn.scalar(text("SELECT current_database()"))

        probe_url = make_url(admin_url).set(
            username=PROBE_ROLE,
            password=password,
            database=database_name,
        ).render_as_string(hide_password=False)
        probe = create_engine(probe_url, pool_pre_ping=True)
        with probe.connect() as conn:
            identity = conn.execute(text("""
                SELECT session_user, current_user, role.rolsuper, role.rolbypassrls,
                       role.rolinherit, role.rolcanlogin,
                       pg_has_role(current_user, :legacy_role, 'USAGE') AS inherits_policy,
                       pg_has_role(current_user, :legacy_role, 'SET') AS can_set_role
                FROM pg_roles AS role WHERE role.rolname = current_user
            """), {"legacy_role": LEGACY_ROLE}).mappings().one()
            if (
                identity["session_user"] != PROBE_ROLE
                or identity["current_user"] != PROBE_ROLE
                or identity["rolsuper"]
                or identity["rolbypassrls"]
                or identity["rolinherit"]
                or not identity["rolcanlogin"]
                or not identity["inherits_policy"]
                or identity["can_set_role"]
            ):
                raise RuntimeError("Probe login did not match the non-superuser inherited-policy test profile")
            visible = conn.scalar(text(
                "SELECT count(*) FROM public.orders WHERE client_order_id = 'r120-b2-legacy-order'"
            ))
            if visible != 1:
                raise RuntimeError("Legacy policy did not expose the expected row without SET ROLE")

        print("R120 legacy RLS compatibility verified with a NOINHERIT, non-superuser login; customer role remains separate.")
        return 0
    finally:
        if probe is not None:
            probe.dispose()
        with admin.begin() as conn:
            exists = conn.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": PROBE_ROLE})
            if exists:
                conn.exec_driver_sql(f'DROP OWNED BY "{PROBE_ROLE}"')
                conn.exec_driver_sql(f'DROP ROLE "{PROBE_ROLE}"')
        admin.dispose()


if __name__ == "__main__":
    sys.exit(main())
