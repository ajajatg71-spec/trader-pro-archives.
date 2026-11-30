"""add opaque PostgreSQL-backed customer sessions"""
from alembic import op
import sqlalchemy as sa

revision = "1c120c1a2026"
down_revision = "0f120b1a2026"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("credential_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idle_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("absolute_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoke_reason", sa.String(length=48), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_user_sessions_token_hash"),
        sa.CheckConstraint("length(token_hash) = 64", name="ck_user_sessions_token_hash_length"),
        sa.CheckConstraint("credential_version >= 1", name="ck_user_sessions_credential_version_positive"),
        sa.CheckConstraint("idle_expires_at <= absolute_expires_at", name="ck_user_sessions_idle_before_absolute"),
    )
    op.create_index("ix_user_sessions_user_revoked", "user_sessions", ["user_id", "revoked_at"])
    op.create_index("ix_user_sessions_absolute_expiry", "user_sessions", ["absolute_expires_at"])


def downgrade():
    op.drop_index("ix_user_sessions_absolute_expiry", table_name="user_sessions")
    op.drop_index("ix_user_sessions_user_revoked", table_name="user_sessions")
    op.drop_table("user_sessions")
