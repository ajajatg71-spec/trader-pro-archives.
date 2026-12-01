"""PostgreSQL probe: worker may resolve only the owner of its own live outbox lease."""
from __future__ import annotations

import hashlib
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError


def main() -> int:
    admin_url = os.getenv("DATABASE_URL", "").strip()
    worker_url = os.getenv("TRADER_CUSTOMER_EMAIL_WORKER_DATABASE_URL", "").strip()
    if not admin_url or not worker_url:
        raise SystemExit("DATABASE_URL and worker-specific URL are required")

    admin_engine = create_engine(admin_url, pool_pre_ping=True)
    worker_engine = create_engine(worker_url, pool_pre_ping=True)
    user_with_claim = uuid.uuid4()
    user_with_other_worker_claim = uuid.uuid4()
    owned_outbox_id = uuid.uuid4()
    foreign_outbox_id = uuid.uuid4()
    pending_outbox_id = uuid.uuid4()
    valid_transition_outbox_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    fingerprint = hashlib.sha256(b"synthetic-r165-worker-rls-probe").hexdigest()
    lease_token_1 = uuid.uuid4()
    lease_token_2 = uuid.uuid4()
    worker_id = "r165-worker-rls-probe"
    emails = (
        f"r165-worker-{user_with_claim.hex}@example.invalid",
        f"r165-worker-{user_with_other_worker_claim.hex}@example.invalid",
    )
    try:
        with admin_engine.begin() as conn:
            conn.execute(
                text("""
                    INSERT INTO public.users (id, email_normalized, password_hash, status)
                    VALUES
                      (:id1, :email1, 'synthetic-hash-1', 'pending_verification'),
                      (:id2, :email2, 'synthetic-hash-2', 'pending_verification')
                """),
                {"id1": user_with_claim, "email1": emails[0], "id2": user_with_other_worker_claim, "email2": emails[1]},
            )
            for outbox_id, owner_id, lease_owner, lease_token, last_worker_id in (
                (owned_outbox_id, user_with_claim, worker_id, lease_token_1, None),
                (foreign_outbox_id, user_with_other_worker_claim, "different-worker-instance", lease_token_2, "different-worker-instance"),
            ):
                conn.execute(
                    text("""
                        INSERT INTO public.customer_email_outbox (
                          id, user_id, purpose, idempotency_key,
                          payload_ciphertext, payload_nonce, payload_key_version,
                          payload_fingerprint, status, attempt_count, available_at,
                          created_at, updated_at, lease_owner, lease_token, lease_expires_at,
                          last_worker_id
                        ) VALUES (
                          :id, :user_id, 'email_verification', :idempotency_key,
                          :ciphertext, :nonce, 'test-r165', :fingerprint, 'in_progress',
                          1, :now, :now, :now, :lease_owner, :lease_token, :lease_expires_at,
                          :last_worker_id
                        )
                    """),
                    {
                        "id": outbox_id,
                        "user_id": owner_id,
                        "idempotency_key": f"r165-worker-rls-{outbox_id.hex}",
                        "ciphertext": b"synthetic-ciphertext",
                        "nonce": b"123456789012",
                        "fingerprint": fingerprint,
                        "now": now,
                        "lease_owner": lease_owner,
                        "lease_token": lease_token,
                        "lease_expires_at": now + timedelta(minutes=2),
                        "last_worker_id": last_worker_id,
                    },
                )
            conn.execute(
                text("""
                    INSERT INTO public.customer_email_outbox (
                      id, user_id, purpose, idempotency_key,
                      payload_ciphertext, payload_nonce, payload_key_version,
                      payload_fingerprint, status, attempt_count, available_at,
                      created_at, updated_at
                    ) VALUES (
                      :id, :user_id, 'email_verification', :idempotency_key,
                      :ciphertext, :nonce, 'test-r165', :fingerprint, 'pending',
                      0, :available_at, :now, :now
                    )
                """),
                {
                    "id": pending_outbox_id,
                    "user_id": user_with_claim,
                    "idempotency_key": f"r165-worker-pending-{pending_outbox_id.hex}",
                    "ciphertext": b"synthetic-ciphertext",
                    "nonce": b"123456789012",
                    "fingerprint": fingerprint,
                    "available_at": now - timedelta(minutes=1),
                    "now": now,
                },
            )
            conn.execute(
                text("""
                    INSERT INTO public.customer_email_outbox (
                      id, user_id, purpose, idempotency_key,
                      payload_ciphertext, payload_nonce, payload_key_version,
                      payload_fingerprint, status, attempt_count, available_at,
                      created_at, updated_at
                    ) VALUES (
                      :id, :user_id, 'email_verification', :idempotency_key,
                      :ciphertext, :nonce, 'test-r165', :fingerprint, 'pending',
                      0, :available_at, :now, :now
                    )
                """),
                {
                    "id": valid_transition_outbox_id,
                    "user_id": user_with_claim,
                    "idempotency_key": f"r165-worker-valid-{valid_transition_outbox_id.hex}",
                    "ciphertext": b"synthetic-ciphertext",
                    "nonce": b"123456789012",
                    "fingerprint": fingerprint,
                    "available_at": now - timedelta(minutes=1),
                    "now": now,
                },
            )

        with admin_engine.connect() as diagnostic_conn:
            policy_rows = diagnostic_conn.execute(text("""
                SELECT policyname, permissive, roles, cmd, qual, with_check
                FROM pg_policies
                WHERE schemaname = 'public' AND tablename = 'customer_email_outbox'
                ORDER BY policyname
            """)).mappings().all()
            print("R165_OUTBOX_POLICY_DIAGNOSTIC", [dict(row) for row in policy_rows])

        with worker_engine.connect() as conn:
            with conn.begin():
                conn.execute(
                    text("SELECT set_config('app.worker_id', :worker_id, true)"),
                    {"worker_id": worker_id},
                )
                visible_outbox_ids = set(conn.execute(
                    text("""
                        SELECT id FROM public.customer_email_outbox
                        WHERE id IN (:id1, :id2)
                    """),
                    {"id1": owned_outbox_id, "id2": foreign_outbox_id},
                ).scalars().all())
                if visible_outbox_ids != {owned_outbox_id}:
                    raise RuntimeError("Email worker RLS leaked another worker's active outbox lease")
                rows = conn.execute(
                    text("""
                        SELECT id, email_normalized, status, email_verified_at
                        FROM public.users
                        WHERE id IN (:id1, :id2)
                        ORDER BY id
                    """),
                    {"id1": user_with_claim, "id2": user_with_other_worker_claim},
                ).all()
                denied_direct_transition = False
                try:
                    with conn.begin_nested():
                        conn.execute(
                            text("""
                                UPDATE public.customer_email_outbox
                                SET status = 'sent', sent_at = :now, updated_at = :now
                                WHERE id = :pending_id
                            """),
                            {"now": now, "pending_id": pending_outbox_id},
                        )
                except DBAPIError:
                    denied_direct_transition = True
                if not denied_direct_transition:
                    raise RuntimeError("Email worker directly transitioned a pending row to sent without a lease")

                valid_lease_token = uuid.uuid4()
                claimed = conn.execute(
                    text("""
                        UPDATE public.customer_email_outbox
                        SET status = 'in_progress',
                            attempt_count = attempt_count + 1,
                            lease_owner = :worker_id,
                            lease_token = :lease_token,
                            lease_expires_at = :lease_expires_at,
                            updated_at = :now
                        WHERE id = :message_id AND status = 'pending'
                        RETURNING id
                    """),
                    {
                        "worker_id": worker_id,
                        "lease_token": valid_lease_token,
                        "lease_expires_at": now + timedelta(minutes=2),
                        "now": now,
                        "message_id": valid_transition_outbox_id,
                    },
                ).scalar_one_or_none()
                if claimed != valid_transition_outbox_id:
                    raise RuntimeError("Worker could not claim its own due pending message")
                sent = conn.execute(
                    text("""
                        UPDATE public.customer_email_outbox
                        SET status = 'sent', sent_at = :now, updated_at = :now,
                            lease_owner = NULL, lease_token = NULL, lease_expires_at = NULL
                        WHERE id = :message_id
                          AND status = 'in_progress'
                          AND lease_owner = :worker_id
                          AND lease_token = :lease_token
                          AND lease_expires_at > :now
                    """),
                    {
                        "now": now,
                        "message_id": valid_transition_outbox_id,
                        "worker_id": worker_id,
                        "lease_token": valid_lease_token,
                    },
                )
                if sent.rowcount != 1:
                    raise RuntimeError("Worker could not complete its own active lease")
                completed_row = conn.execute(
                    text("""
                        SELECT status, last_worker_id
                        FROM public.customer_email_outbox
                        WHERE id = :message_id
                    """),
                    {"message_id": valid_transition_outbox_id},
                ).one_or_none()
                if completed_row is None or completed_row.status != "sent" or completed_row.last_worker_id != worker_id:
                    raise RuntimeError("Worker cannot read only its own completed outbox result")
                completed_visible_ids = set(conn.execute(
                    text("""
                        SELECT id FROM public.customer_email_outbox
                        WHERE id IN (:own_id, :foreign_id)
                    """),
                    {"own_id": valid_transition_outbox_id, "foreign_id": foreign_outbox_id},
                ).scalars().all())
                if completed_visible_ids != {valid_transition_outbox_id}:
                    raise RuntimeError("Email worker can see another worker's outbox result")

                visible_ids = {row.id for row in rows}
                if visible_ids != {user_with_claim}:
                    raise RuntimeError("Email worker RLS leaked a non-owned or non-live outbox owner's user row")
                if conn.scalar(text(
                    "SELECT NOT has_column_privilege(current_user, 'public.users', 'password_hash', 'SELECT')"
                )) is not True:
                    raise RuntimeError("Email worker unexpectedly has password-hash access")
                if conn.scalar(text(
                    "SELECT NOT has_table_privilege(current_user, 'public.customer_action_tokens', 'SELECT')"
                )) is not True:
                    raise RuntimeError("Email worker unexpectedly has action-token access")

        # The worker intentionally cannot SELECT completed rows. Verify the
        # persisted terminal state with the isolated administrative test role.
        with admin_engine.connect() as verify_conn:
            final_status = verify_conn.scalar(
                text("SELECT status FROM public.customer_email_outbox WHERE id = :id"),
                {"id": valid_transition_outbox_id},
            )
            if final_status != "sent":
                raise RuntimeError("Valid worker completion did not persist sent status")

        print("Email worker RLS probe passed: own live lease and own completed result only; invalid direct transition denied; valid claim-to-sent accepted; password hashes and action tokens denied.")
        return 0
    finally:
        try:
            with admin_engine.begin() as conn:
                conn.execute(
                    text("DELETE FROM public.customer_email_outbox WHERE id IN (:id1, :id2, :id3, :id4)"),
                    {"id1": owned_outbox_id, "id2": foreign_outbox_id, "id3": pending_outbox_id, "id4": valid_transition_outbox_id},
                )
                conn.execute(
                    text("DELETE FROM public.users WHERE id IN (:id1, :id2)"),
                    {"id1": user_with_claim, "id2": user_with_other_worker_claim},
                )
        finally:
            worker_engine.dispose()
            admin_engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
