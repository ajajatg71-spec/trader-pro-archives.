"""Make the trusted legacy control-plane RLS policy explicitly inheritable.

Revision ID: 6f120b3a2026
Revises: 5e120b2e2026
"""
from alembic import op

revision = "6f120b3a2026"
down_revision = "5e120b2e2026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # PostgreSQL 16 stores INHERIT and SET as independent membership options.
    # The member role's NOINHERIT attribute must not silently disable the RLS
    # compatibility policy needed by the trusted control-plane login.
    op.execute(
        """
        DO $r120$
        BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM pg_roles WHERE rolname = 'trader_legacy_operator_runtime'
          ) THEN
            RAISE EXCEPTION 'R120 legacy operator RLS role is missing';
          END IF;
          EXECUTE format(
            'GRANT trader_legacy_operator_runtime TO %I WITH INHERIT TRUE, SET FALSE',
            current_user
          );
        END
        $r120$
        """
    )


def downgrade() -> None:
    # Remove the membership introduced by R120-B2-E, allowing that revision's
    # downgrade to remove the compatibility role and its policies cleanly.
    op.execute("REVOKE trader_legacy_operator_runtime FROM current_user")
