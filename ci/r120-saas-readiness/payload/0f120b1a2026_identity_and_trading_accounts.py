"""add customer identity and paper trading-account domain foundation"""
from alembic import op
import sqlalchemy as sa

revision = "0f120b1a2026"
down_revision = "d7e9b4a1c205"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("email_normalized", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending_verification"),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("credential_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("email_normalized", name="uq_users_email_normalized"),
        sa.CheckConstraint("status IN ('pending_verification','active','suspended','deletion_pending','deleted')", name="ck_users_status"),
        sa.CheckConstraint("length(password_hash) > 0", name="ck_users_password_hash_nonempty"),
        sa.CheckConstraint("credential_version >= 1", name="ck_users_credential_version_positive"),
    )
    op.create_table(
        "trading_accounts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("owner_user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("broker", sa.String(length=32), nullable=False, server_default="alpaca"),
        sa.Column("environment", sa.String(length=16), nullable=False, server_default="paper"),
        sa.Column("provider_account_id", sa.String(length=128), nullable=True),
        sa.Column("display_name", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending_verification"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("owner_user_id", "display_name", name="uq_trading_accounts_owner_display_name"),
        sa.UniqueConstraint("broker", "environment", "provider_account_id", name="uq_trading_accounts_provider_identity"),
        sa.CheckConstraint("broker = 'alpaca'", name="ck_trading_accounts_broker_alpaca_only"),
        sa.CheckConstraint("environment = 'paper'", name="ck_trading_accounts_paper_only"),
        sa.CheckConstraint("status IN ('pending_verification','active','suspended','disconnected','deleted')", name="ck_trading_accounts_status"),
    )
    op.create_index("ix_trading_accounts_owner_user_id", "trading_accounts", ["owner_user_id"])
    op.create_index("uq_trading_accounts_default_owner", "trading_accounts", ["owner_user_id"], unique=True, postgresql_where=sa.text("is_default = true"), sqlite_where=sa.text("is_default = 1"))
    op.create_table(
        "broker_credentials",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("trading_account_id", sa.Uuid(as_uuid=True), sa.ForeignKey("trading_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("algorithm", sa.String(length=32), nullable=False, server_default="AES-256-GCM"),
        sa.Column("ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("nonce", sa.LargeBinary(), nullable=False),
        sa.Column("wrapped_data_key", sa.LargeBinary(), nullable=False),
        sa.Column("key_version", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("trading_account_id", name="uq_broker_credentials_trading_account"),
        sa.CheckConstraint("algorithm = 'AES-256-GCM'", name="ck_broker_credentials_algorithm"),
        sa.CheckConstraint("length(nonce) = 12", name="ck_broker_credentials_nonce_length"),
    )
    op.create_index("ix_broker_credentials_trading_account_id", "broker_credentials", ["trading_account_id"])


def downgrade():
    op.drop_index("ix_broker_credentials_trading_account_id", table_name="broker_credentials")
    op.drop_table("broker_credentials")
    op.drop_index("uq_trading_accounts_default_owner", table_name="trading_accounts")
    op.drop_index("ix_trading_accounts_owner_user_id", table_name="trading_accounts")
    op.drop_table("trading_accounts")
    op.drop_table("users")
