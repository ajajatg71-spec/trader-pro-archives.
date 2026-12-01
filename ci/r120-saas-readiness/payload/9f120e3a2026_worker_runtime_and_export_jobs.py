"""Provision the email worker trust boundary and D6 export-job control ledger."""
from alembic import op
import sqlalchemy as sa

revision = "9f120e3a2026"
down_revision = "8e120e3a2026"
branch_labels = None
depends_on = None

WORKER_ROLE = "trader_customer_email_worker"


def upgrade() -> None:
    # A dedicated SQL principal is used for email delivery. Credentials are
    # injected by the deployment secret manager; no password is stored here.
    op.execute(
        """
        DO $r120$
        BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM pg_roles WHERE rolname = 'trader_customer_email_worker'
          ) THEN
            EXECUTE 'CREATE ROLE trader_customer_email_worker NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS';
          END IF;
        END
        $r120$
        """
    )
    op.execute(
        "ALTER ROLE trader_customer_email_worker NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS"
    )
    op.execute("GRANT USAGE ON SCHEMA public TO trader_customer_email_worker")

    # Remember which worker instance last handled the row. This lets that
    # instance read its own terminal result without exposing other workers'
    # completed rows through the SELECT policy.
    op.add_column(
        "customer_email_outbox",
        sa.Column("last_worker_id", sa.String(length=128), nullable=True),
    )
    op.create_check_constraint(
        "ck_customer_email_outbox_last_worker_id",
        "customer_email_outbox",
        "last_worker_id IS NULL OR length(last_worker_id) BETWEEN 1 AND 128",
    )
    op.create_index(
        "ix_customer_email_outbox_last_worker_status",
        "customer_email_outbox", ["last_worker_id", "status", "available_at"],
    )

    # The worker may resolve only the user row owning its currently leased,
    # non-expired outbox record. The setting is transaction-local.
    op.execute(
        """
        CREATE POLICY r120_customer_email_worker_user_read ON public.users
          FOR SELECT TO trader_customer_email_worker
          USING (
            EXISTS (
              SELECT 1
              FROM public.customer_email_outbox AS worker_outbox
              WHERE worker_outbox.user_id = users.id
                AND worker_outbox.status = 'in_progress'
                AND worker_outbox.lease_owner = NULLIF(current_setting('app.worker_id', true), '')
                AND worker_outbox.lease_expires_at > now()
            )
            OR last_worker_id = NULLIF(current_setting('app.worker_id', true), '')
          )
        """
    )
    op.execute(
        "GRANT SELECT (id, status, email_normalized, email_verified_at) ON public.users TO trader_customer_email_worker"
    )

    # The outbox payload is ciphertext only. The worker has no action-token
    # privileges and may mutate only lease/delivery metadata.
    op.execute("GRANT SELECT ON public.customer_email_outbox TO trader_customer_email_worker")
    op.execute(
        """
        GRANT UPDATE (
          status, attempt_count, available_at, updated_at, sent_at,
          lease_owner, lease_token, lease_expires_at, last_error_code
        ) ON public.customer_email_outbox TO trader_customer_email_worker
        """
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON public.customer_worker_heartbeats TO trader_customer_email_worker"
    )

    op.create_check_constraint(
        "ck_customer_email_outbox_last_error_code",
        "customer_email_outbox",
        "last_error_code IS NULL OR last_error_code IN ('provider_timeout','account_not_eligible','invalid_payload','provider_error','account_transition_cancelled')",
    )

    op.execute("ALTER TABLE public.customer_email_outbox ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.customer_email_outbox FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY r120_legacy_operator_compat ON public.customer_email_outbox
          FOR ALL TO trader_legacy_operator_runtime
          USING (true) WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY r120_customer_email_worker_select ON public.customer_email_outbox
          FOR SELECT TO trader_customer_email_worker
          USING (
            (status = 'pending' AND available_at <= now())
            OR (
              status = 'in_progress'
              AND (
                lease_expires_at <= now()
                OR lease_owner = NULLIF(current_setting('app.worker_id', true), '')
              )
            )
            OR last_worker_id = NULLIF(current_setting('app.worker_id', true), '')
          )
        """
    )
    op.execute(
        """
        CREATE POLICY r120_customer_email_worker_update ON public.customer_email_outbox
          FOR UPDATE TO trader_customer_email_worker
          USING (
            (status = 'pending' AND available_at <= now())
            OR (
              status = 'in_progress'
              AND (
                lease_expires_at <= now()
                OR lease_owner = NULLIF(current_setting('app.worker_id', true), '')
              )
            )
          )
          -- The BEFORE UPDATE trigger below is the transition authority.
          -- Column grants and USING constrain what can be targeted; the trigger
          -- validates every new state and immutable payload field.
          WITH CHECK (true)
        """
    )
    op.execute(
        "REVOKE ALL PRIVILEGES ON TABLE public.customer_action_tokens FROM trader_customer_email_worker"
    )

    # Defense in depth: even a direct SQL UPDATE must obey the worker lease
    # state machine. This is intentionally scoped to the dedicated worker role.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.r120_guard_customer_email_outbox_worker_update()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, public
        AS $r120$
        DECLARE
            v_worker_id text;
        BEGIN
            IF current_user <> 'trader_customer_email_worker' THEN
                RETURN NEW;
            END IF;

            v_worker_id := NULLIF(current_setting('app.worker_id', true), '');
            IF v_worker_id IS NULL THEN
                RAISE EXCEPTION 'worker instance context is required';
            END IF;

            -- Ownership and encrypted payload are immutable to the worker.
            IF NEW.id IS DISTINCT FROM OLD.id
               OR NEW.user_id IS DISTINCT FROM OLD.user_id
               OR NEW.purpose IS DISTINCT FROM OLD.purpose
               OR NEW.idempotency_key IS DISTINCT FROM OLD.idempotency_key
               OR NEW.payload_ciphertext IS DISTINCT FROM OLD.payload_ciphertext
               OR NEW.payload_nonce IS DISTINCT FROM OLD.payload_nonce
               OR NEW.payload_key_version IS DISTINCT FROM OLD.payload_key_version
               OR NEW.payload_fingerprint IS DISTINCT FROM OLD.payload_fingerprint
               OR NEW.created_at IS DISTINCT FROM OLD.created_at
               OR NEW.updated_at < OLD.updated_at THEN
                RAISE EXCEPTION 'worker cannot alter outbox identity or encrypted payload';
            END IF;

            -- Claim a due pending row or reclaim an expired lease. A claim
            -- must create a new fencing token and increment attempts exactly once.
            IF OLD.status = 'pending'
               OR (OLD.status = 'in_progress' AND OLD.lease_expires_at <= clock_timestamp()) THEN
                IF NEW.status <> 'in_progress'
                   OR NEW.lease_owner IS DISTINCT FROM v_worker_id
                   OR NEW.lease_token IS NULL
                   OR NEW.lease_token IS NOT DISTINCT FROM OLD.lease_token
                   OR NEW.lease_expires_at IS NULL
                   OR NEW.lease_expires_at <= clock_timestamp()
                   OR NEW.attempt_count <> OLD.attempt_count + 1
                   OR NEW.available_at IS DISTINCT FROM OLD.available_at
                   OR NEW.sent_at IS DISTINCT FROM OLD.sent_at
                   OR NEW.last_error_code IS DISTINCT FROM OLD.last_error_code THEN
                    RAISE EXCEPTION 'invalid worker claim transition';
                END IF;
                NEW.last_worker_id := v_worker_id;
                RETURN NEW;
            END IF;

            -- Only the current, unexpired lease owner may complete a claimed row.
            IF OLD.status = 'in_progress'
               AND OLD.lease_owner = v_worker_id
               AND OLD.lease_expires_at > clock_timestamp() THEN
                IF NEW.status NOT IN ('pending', 'sent', 'dead_letter')
                   OR NEW.lease_owner IS NOT NULL
                   OR NEW.lease_token IS NOT NULL
                   OR NEW.lease_expires_at IS NOT NULL
                   OR NEW.attempt_count <> OLD.attempt_count
                   OR (NEW.status = 'sent' AND (NEW.sent_at IS NULL OR NEW.last_error_code IS NOT NULL))
                   OR (NEW.status <> 'sent' AND NEW.sent_at IS NOT NULL)
                   OR (NEW.status IN ('pending', 'dead_letter') AND NEW.last_error_code IS NULL) THEN
                    RAISE EXCEPTION 'invalid worker completion transition';
                END IF;
                NEW.last_worker_id := v_worker_id;
                RETURN NEW;
            END IF;

            RAISE EXCEPTION 'worker may only mutate its due or currently leased outbox rows';
        END
        $r120$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_r120_customer_email_outbox_worker_transition
        BEFORE UPDATE ON public.customer_email_outbox
        FOR EACH ROW
        EXECUTE FUNCTION public.r120_guard_customer_email_outbox_worker_update()
        """
    )

    # D6 remains a control-plane ledger only. No application role gets access
    # until the owner-authenticated export runtime, KMS and download flow exist.
    op.create_table(
        "customer_export_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="queued"),
        sa.Column("schema_version", sa.String(length=64), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("object_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("encryption_key_version", sa.String(length=64), nullable=True),
        sa.Column("ciphertext_sha256", sa.String(length=64), nullable=True),
        sa.Column("ciphertext_size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("download_token_digest", sa.String(length=64), nullable=True),
        sa.Column("download_token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("download_token_consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_owner", sa.String(length=128), nullable=True),
        sa.Column("lease_token", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failure_code", sa.String(length=48), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"],
            name="fk_customer_export_jobs_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "status IN ('queued','running','ready','failed','revoked','expired')",
            name="ck_customer_export_jobs_status",
        ),
        sa.CheckConstraint(
            "attempt_count BETWEEN 0 AND 20",
            name="ck_customer_export_jobs_attempt_count",
        ),
        sa.CheckConstraint(
            "(status = 'running' AND lease_owner IS NOT NULL AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL) "
            "OR (status <> 'running' AND lease_owner IS NULL AND lease_token IS NULL AND lease_expires_at IS NULL)",
            name="ck_customer_export_jobs_lease_state",
        ),
        sa.CheckConstraint(
            "length(schema_version) BETWEEN 1 AND 64",
            name="ck_customer_export_jobs_schema_version",
        ),
        sa.CheckConstraint(
            "encryption_key_version IS NULL OR length(encryption_key_version) BETWEEN 1 AND 64",
            name="ck_customer_export_jobs_key_version",
        ),
        sa.CheckConstraint(
            "ciphertext_sha256 IS NULL OR length(ciphertext_sha256) = 64",
            name="ck_customer_export_jobs_ciphertext_hash",
        ),
        sa.CheckConstraint(
            "ciphertext_size_bytes IS NULL OR ciphertext_size_bytes > 0",
            name="ck_customer_export_jobs_ciphertext_size",
        ),
        sa.CheckConstraint(
            "download_token_digest IS NULL OR length(download_token_digest) = 64",
            name="ck_customer_export_jobs_download_digest",
        ),
        sa.CheckConstraint(
            "(download_token_digest IS NULL AND download_token_expires_at IS NULL AND download_token_consumed_at IS NULL) "
            "OR (download_token_digest IS NOT NULL AND download_token_expires_at IS NOT NULL)",
            name="ck_customer_export_jobs_download_token_pair",
        ),
        sa.CheckConstraint(
            "status <> 'ready' OR (object_id IS NOT NULL AND encryption_key_version IS NOT NULL "
            "AND ciphertext_sha256 IS NOT NULL AND ciphertext_size_bytes > 0 "
            "AND completed_at IS NOT NULL AND expires_at IS NOT NULL)",
            name="ck_customer_export_jobs_ready_artifact",
        ),
        sa.CheckConstraint(
            "failure_code IS NULL OR (status = 'failed' AND failure_code IN "
            "('source_unavailable','export_too_large','encryption_failed','storage_unavailable','worker_failed'))",
            name="ck_customer_export_jobs_failure_code",
        ),
        sa.CheckConstraint(
            "(status = 'revoked' AND revoked_at IS NOT NULL) OR (status <> 'revoked' AND revoked_at IS NULL)",
            name="ck_customer_export_jobs_revoked_state",
        ),
    )
    op.create_index(
        "ix_customer_export_jobs_user_status_requested",
        "customer_export_jobs", ["user_id", "status", "requested_at"],
    )
    op.create_index(
        "ix_customer_export_jobs_queue",
        "customer_export_jobs", ["status", "requested_at"],
    )
    op.create_index(
        "ix_customer_export_jobs_lease",
        "customer_export_jobs", ["status", "lease_expires_at"],
    )
    op.create_index(
        "uq_customer_export_jobs_one_active_per_owner",
        "customer_export_jobs", ["user_id"], unique=True,
        postgresql_where=sa.text("status IN ('queued','running')"),
        sqlite_where=sa.text("status IN ('queued','running')"),
    )

    op.execute("ALTER TABLE public.customer_export_jobs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.customer_export_jobs FORCE ROW LEVEL SECURITY")
    op.execute(
        "REVOKE ALL PRIVILEGES ON TABLE public.customer_export_jobs FROM PUBLIC, trader_customer_runtime, trader_customer_email_worker"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE ALL PRIVILEGES ON TABLE public.customer_export_jobs FROM trader_customer_runtime, trader_customer_email_worker"
    )
    op.execute(
        "REVOKE ALL PRIVILEGES ON TABLE public.customer_email_outbox, public.customer_worker_heartbeats, public.users FROM trader_customer_email_worker"
    )
    op.execute("DROP TRIGGER IF EXISTS trg_r120_customer_email_outbox_worker_transition ON public.customer_email_outbox")
    op.execute("DROP FUNCTION IF EXISTS public.r120_guard_customer_email_outbox_worker_update()")
    op.drop_constraint("ck_customer_email_outbox_last_error_code", "customer_email_outbox", type_="check")
    op.drop_index("ix_customer_email_outbox_last_worker_status", table_name="customer_email_outbox")
    op.drop_constraint("ck_customer_email_outbox_last_worker_id", "customer_email_outbox", type_="check")
    op.drop_column("customer_email_outbox", "last_worker_id")
    op.execute("DROP POLICY IF EXISTS r120_customer_email_worker_user_read ON public.users")
    op.execute("DROP POLICY IF EXISTS r120_customer_email_worker_select ON public.customer_email_outbox")
    op.execute("DROP POLICY IF EXISTS r120_customer_email_worker_update ON public.customer_email_outbox")
    op.execute("DROP POLICY IF EXISTS r120_legacy_operator_compat ON public.customer_email_outbox")
    op.execute("ALTER TABLE public.customer_email_outbox NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.customer_email_outbox DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.customer_export_jobs NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.customer_export_jobs DISABLE ROW LEVEL SECURITY")
    op.drop_index("uq_customer_export_jobs_one_active_per_owner", table_name="customer_export_jobs")
    op.drop_index("ix_customer_export_jobs_lease", table_name="customer_export_jobs")
    op.drop_index("ix_customer_export_jobs_queue", table_name="customer_export_jobs")
    op.drop_index("ix_customer_export_jobs_user_status_requested", table_name="customer_export_jobs")
    op.drop_table("customer_export_jobs")
    op.execute("ALTER ROLE trader_customer_email_worker NOLOGIN")
