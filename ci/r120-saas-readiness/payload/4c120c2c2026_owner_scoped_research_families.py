"""Give research families a surrogate PK and owner-scoped family identity.

Legacy rows retain owner_user_id=NULL and their canonical family_id. New owner
rows may reuse the same canonical family_id in separate customer namespaces.
The owner FK is RESTRICT so user deletion cannot turn distinct private rows
into conflicting legacy NULL rows.
"""
from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "4c120c2c2026"
down_revision = "3a120b2a2026"
branch_labels = None
depends_on = None

TABLE = "research_hypothesis_families"
OWNER_FK = "fk_research_hypothesis_families_owner_user_id_users"


def upgrade():
    op.add_column(TABLE, sa.Column("id", sa.Uuid(as_uuid=True), nullable=True))
    bind = op.get_bind()
    ids = bind.execute(sa.text(f"SELECT family_id FROM {TABLE}")).scalars().all()
    for family_id in ids:
        bind.execute(
            sa.text(f"UPDATE {TABLE} SET id = :id WHERE family_id = :family_id").bindparams(
                sa.bindparam("id", type_=sa.Uuid(as_uuid=True))
            ),
            {"id": uuid4(), "family_id": family_id},
        )

    inspector = sa.inspect(bind)
    pk_name = inspector.get_pk_constraint(TABLE).get("name") or f"pk_{TABLE}"
    with op.batch_alter_table(
        TABLE,
        naming_convention={"pk": "pk_%(table_name)s"},
    ) as batch:
        batch.drop_constraint(pk_name, type_="primary")
        batch.alter_column("id", existing_type=sa.Uuid(as_uuid=True), nullable=False)
        batch.create_primary_key(f"pk_{TABLE}", ["id"])
        batch.drop_constraint(OWNER_FK, type_="foreignkey")
        batch.create_foreign_key(
            OWNER_FK, "users", ["owner_user_id"], ["id"], ondelete="RESTRICT"
        )

    op.create_index(
        "uq_research_hypothesis_families_owner_family",
        TABLE, ["owner_user_id", "family_id"], unique=True,
        postgresql_where=sa.text("owner_user_id IS NOT NULL"),
        sqlite_where=sa.text("owner_user_id IS NOT NULL"),
    )
    op.create_index(
        "uq_research_hypothesis_families_legacy_family",
        TABLE, ["family_id"], unique=True,
        postgresql_where=sa.text("owner_user_id IS NULL"),
        sqlite_where=sa.text("owner_user_id IS NULL"),
    )


def downgrade():
    bind = op.get_bind()
    duplicates = bind.execute(sa.text(
        f"SELECT family_id FROM {TABLE} GROUP BY family_id HAVING COUNT(*) > 1 LIMIT 1"
    )).first()
    if duplicates:
        raise RuntimeError(
            "Cannot downgrade B2-C: owner namespaces contain duplicate canonical family IDs"
        )
    op.drop_index("uq_research_hypothesis_families_legacy_family", table_name=TABLE)
    op.drop_index("uq_research_hypothesis_families_owner_family", table_name=TABLE)
    inspector = sa.inspect(bind)
    pk_name = inspector.get_pk_constraint(TABLE).get("name") or f"pk_{TABLE}"
    with op.batch_alter_table(
        TABLE,
        naming_convention={"pk": "pk_%(table_name)s"},
    ) as batch:
        batch.drop_constraint(pk_name, type_="primary")
        batch.alter_column("family_id", existing_type=sa.String(64), nullable=False)
        batch.create_primary_key(f"pk_{TABLE}", ["family_id"])
        batch.drop_constraint(OWNER_FK, type_="foreignkey")
        batch.create_foreign_key(
            OWNER_FK, "users", ["owner_user_id"], ["id"], ondelete="SET NULL"
        )
        batch.drop_column("id")
