"""Add nullable customer ownership keys to legacy trading and research rows.

Revision ID: 3a120b2a2026
Revises: 2d120c2a2026

Existing rows intentionally remain NULL and stay in the legacy/operator trust
 domain. No implicit customer/account backfill is performed. Batch DDL keeps
 the migration executable on both PostgreSQL and the SQLite dev database.
"""
from alembic import op
import sqlalchemy as sa

revision = "3a120b2a2026"
down_revision = "2d120c2a2026"
branch_labels = None
depends_on = None

_ACCOUNT_TABLES = (
    "strategy_configs",
    "orders",
    "fills",
    "account_snapshots",
    "audit_events",
    "risk_events",
    "strategy_proposals",
    "position_snapshots",
    "broker_event_inbox",
    "reconciliation_runs",
)


def _add_account_key(table: str) -> None:
    with op.batch_alter_table(table) as batch:
        batch.add_column(sa.Column("trading_account_id", sa.Uuid(as_uuid=True), nullable=True))
        batch.create_foreign_key(
            f"fk_{table}_trading_account_id_trading_accounts",
            "trading_accounts",
            ["trading_account_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def upgrade():
    for table in _ACCOUNT_TABLES:
        if table == "audit_events":
            with op.batch_alter_table(table) as batch:
                batch.add_column(sa.Column("trading_account_id", sa.Uuid(as_uuid=True), nullable=True))
                batch.add_column(sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True))
                batch.create_foreign_key(
                    "fk_audit_events_trading_account_id_trading_accounts",
                    "trading_accounts", ["trading_account_id"], ["id"], ondelete="RESTRICT"
                )
                batch.create_foreign_key(
                    "fk_audit_events_actor_user_id_users",
                    "users", ["actor_user_id"], ["id"], ondelete="SET NULL"
                )
        elif table == "fills":
            with op.batch_alter_table(table) as batch:
                batch.add_column(sa.Column("trading_account_id", sa.Uuid(as_uuid=True), nullable=True))
                batch.create_foreign_key(
                    "fk_fills_trading_account_id_trading_accounts",
                    "trading_accounts", ["trading_account_id"], ["id"], ondelete="RESTRICT"
                )
                batch.create_foreign_key(
                    "fk_fills_account_order",
                    "orders",
                    ["trading_account_id", "order_id"],
                    ["trading_account_id", "id"],
                    ondelete="RESTRICT",
                )
        elif table == "orders":
            with op.batch_alter_table(table) as batch:
                batch.add_column(sa.Column("trading_account_id", sa.Uuid(as_uuid=True), nullable=True))
                batch.create_foreign_key(
                    "fk_orders_trading_account_id_trading_accounts",
                    "trading_accounts", ["trading_account_id"], ["id"], ondelete="RESTRICT"
                )
                batch.create_unique_constraint(
                    "uq_orders_trading_account_id", ["trading_account_id", "id"]
                )
        else:
            _add_account_key(table)

    with op.batch_alter_table("research_hypothesis_families") as batch:
        batch.add_column(sa.Column("owner_user_id", sa.Uuid(as_uuid=True), nullable=True))
        batch.create_foreign_key(
            "fk_research_hypothesis_families_owner_user_id_users",
            "users", ["owner_user_id"], ["id"], ondelete="SET NULL"
        )

    indexes = (
        ("ix_strategy_configs_account_name", "strategy_configs", ["trading_account_id", "name"]),
        ("ix_orders_account_status", "orders", ["trading_account_id", "status"]),
        ("ix_fills_account_order", "fills", ["trading_account_id", "order_id"]),
        ("ix_account_snapshots_account_captured", "account_snapshots", ["trading_account_id", "captured_at"]),
        ("ix_audit_events_account_occurred", "audit_events", ["trading_account_id", "occurred_at"]),
        ("ix_audit_events_actor_occurred", "audit_events", ["actor_user_id", "occurred_at"]),
        ("ix_risk_events_account_occurred", "risk_events", ["trading_account_id", "occurred_at"]),
        ("ix_strategy_proposals_account_status", "strategy_proposals", ["trading_account_id", "status"]),
        ("ix_position_snapshots_account_time_symbol", "position_snapshots", ["trading_account_id", "captured_at", "symbol"]),
        ("ix_broker_event_account_status", "broker_event_inbox", ["trading_account_id", "status"]),
        ("ix_reconciliation_runs_account_started", "reconciliation_runs", ["trading_account_id", "started_at"]),
        ("ix_research_hypothesis_families_owner_created", "research_hypothesis_families", ["owner_user_id", "created_at"]),
    )
    for name, table, columns in indexes:
        op.create_index(name, table, columns, unique=False)


def downgrade():
    indexes = (
        ("ix_research_hypothesis_families_owner_created", "research_hypothesis_families"),
        ("ix_reconciliation_runs_account_started", "reconciliation_runs"),
        ("ix_broker_event_account_status", "broker_event_inbox"),
        ("ix_position_snapshots_account_time_symbol", "position_snapshots"),
        ("ix_strategy_proposals_account_status", "strategy_proposals"),
        ("ix_risk_events_account_occurred", "risk_events"),
        ("ix_audit_events_actor_occurred", "audit_events"),
        ("ix_audit_events_account_occurred", "audit_events"),
        ("ix_account_snapshots_account_captured", "account_snapshots"),
        ("ix_fills_account_order", "fills"),
        ("ix_orders_account_status", "orders"),
        ("ix_strategy_configs_account_name", "strategy_configs"),
    )
    for name, table in indexes:
        op.drop_index(name, table_name=table)

    with op.batch_alter_table("research_hypothesis_families") as batch:
        batch.drop_constraint("fk_research_hypothesis_families_owner_user_id_users", type_="foreignkey")
        batch.drop_column("owner_user_id")
    with op.batch_alter_table("fills") as batch:
        batch.drop_constraint("fk_fills_account_order", type_="foreignkey")
        batch.drop_constraint("fk_fills_trading_account_id_trading_accounts", type_="foreignkey")
        batch.drop_column("trading_account_id")
    with op.batch_alter_table("orders") as batch:
        batch.drop_constraint("uq_orders_trading_account_id", type_="unique")
        batch.drop_constraint("fk_orders_trading_account_id_trading_accounts", type_="foreignkey")
        batch.drop_column("trading_account_id")
    with op.batch_alter_table("audit_events") as batch:
        batch.drop_constraint("fk_audit_events_actor_user_id_users", type_="foreignkey")
        batch.drop_constraint("fk_audit_events_trading_account_id_trading_accounts", type_="foreignkey")
        batch.drop_column("actor_user_id")
        batch.drop_column("trading_account_id")

    for table in reversed(_ACCOUNT_TABLES):
        if table in {"fills", "orders", "audit_events"}:
            continue
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(
                f"fk_{table}_trading_account_id_trading_accounts", type_="foreignkey"
            )
            batch.drop_column("trading_account_id")
