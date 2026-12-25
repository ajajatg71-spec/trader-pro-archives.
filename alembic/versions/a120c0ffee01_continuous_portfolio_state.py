"""durable continuous portfolio checkpoints"""
from alembic import op
import sqlalchemy as sa

revision = "a120c0ffee01"
down_revision = "9f120e3a2026"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "research_continuous_portfolio_states",
        sa.Column("owner_user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("trading_account_id", sa.Uuid(as_uuid=True), sa.ForeignKey("trading_accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("portfolio_id", sa.String(length=160), primary_key=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("last_index", sa.Integer(), nullable=False),
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("revision >= 1", name="ck_research_continuous_state_revision"),
        sa.CheckConstraint("last_index >= -1", name="ck_research_continuous_state_index"),
    )
    op.create_index("ix_research_continuous_portfolio_account", "research_continuous_portfolio_states", ["owner_user_id", "trading_account_id"])
    op.execute("ALTER TABLE research_continuous_portfolio_states ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE research_continuous_portfolio_states FORCE ROW LEVEL SECURITY")
    op.execute("""
      CREATE POLICY r120_continuous_portfolio_legacy_operator
      ON research_continuous_portfolio_states FOR ALL TO trader_legacy_operator_runtime
      USING (true) WITH CHECK (true)
    """)
    op.execute("""
      CREATE POLICY r120_continuous_portfolio_customer_scope
      ON research_continuous_portfolio_states FOR ALL TO trader_customer_runtime
      USING (
        owner_user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
        AND trading_account_id = NULLIF(current_setting('app.trading_account_id', true), '')::uuid
        AND EXISTS (
          SELECT 1 FROM trading_accounts AS allowed_account
          WHERE allowed_account.id = trading_account_id
            AND allowed_account.owner_user_id = owner_user_id
            AND allowed_account.status = 'active'
        )
      )
      WITH CHECK (
        owner_user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
        AND trading_account_id = NULLIF(current_setting('app.trading_account_id', true), '')::uuid
        AND EXISTS (
          SELECT 1 FROM trading_accounts AS allowed_account
          WHERE allowed_account.id = trading_account_id
            AND allowed_account.owner_user_id = owner_user_id
            AND allowed_account.status = 'active'
        )
      )
    """)
    op.execute("GRANT SELECT, INSERT, UPDATE ON research_continuous_portfolio_states TO trader_customer_runtime")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON research_continuous_portfolio_states TO trader_legacy_operator_runtime")


def downgrade():
    op.execute("DROP POLICY IF EXISTS r120_continuous_portfolio_customer_scope ON research_continuous_portfolio_states")
    op.execute("DROP POLICY IF EXISTS r120_continuous_portfolio_legacy_operator ON research_continuous_portfolio_states")
    op.drop_index("ix_research_continuous_portfolio_account", table_name="research_continuous_portfolio_states")
    op.drop_table("research_continuous_portfolio_states")
