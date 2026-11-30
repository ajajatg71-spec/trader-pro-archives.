"""PostgreSQL integration probe proving the email worker sees only active outbox owners."""
from __future__ import annotations

import hashlib
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def main() -> int:
    admin_url = os.getenv("DATABASE_URL", "").strip()
    worker_url = os.getenv("TRADER_CUSTOMER_EMAIL_WORKER_DATABASE_URL", "").strip()
    if not admin_url or not worker_url:
        raise SystemExit("DATABASE_URL and worker-specific URL are required")

    admin_engine = create_engine(admin_url, pool_pre_ping=True)
    worker_engine = create_engine(worker_url, pool_pre_ping=True)
    user_with_claim = uuid.uuid4()
    user_without_claim = uuid.uuid4()
    outbox_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    payload_fingerprint = hashlib.sha256(b"synthetic-r165-worker-rls-probe").hexdigest()
    lease_token = uuid.uuid4()
    emails = (
        f"r165-worker-{user_with_claim.hex}@example.invalid",
        f"r165-worker-{user_without_claim.hex}@example.invalid",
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
                {"id1": user_with_claim, "email1": emails[0], "id2": user_without_claim, "email2": emails[1]},
            )
            conn.execute(
                text("""
                    INSERT INTO public.customer_email_outbox (
                      id, user_id, purpose, idempotency_key,
                      payload_ciphertext, payload_nonce, payload_key_version,
                      payload_fingerprint, status, attempt_count, available_at,
                      created_at, updated_at, lease_owner, lease_token, lease_expires_at
                    ) VALUES (
                      :id, :user_id, 'email_verification', :idempotency_key,
                      :ciphertext, :nonce, 'test-r165', :fingerprint, 'in_progress',
                      1, :now, :now, :now, 'r165-worker-rls-probe', :lease_token, :lease_expires_at
                    )
                """),
                {
                    "id": outbox_id,
                    "user_id": user_with_claim,
                    "idempotency_key": f"r165-worker-rls-{outbox_id.hex}",
                    "ciphertext": b"synthetic-ciphertext",
                    "nonce": b"123456789012",
                    "fingerprint": payload_fingerprint,
                    "now": now,
                    "lease_token": lease_token,
                    "lease_expires_at": now + timedelta(minutes=2),
                },
            )

        with worker_engine.connect() as conn:
            rows = conn.execute(
                text("""
                    SELECT id, email_normalized, status, email_verified_at
                    FROM public.users
                    WHERE id IN (:id1, :id2)
                    ORDER BY id
                """),
                {"id1": user_with_claim, "id2": user_without_claim},
            ).all()
            visible_ids = {row.id for row in rows}
            if visible_ids != {user_with_claim}:
                raise RuntimeError("Email worker RLS did not scope user visibility to in-progress outbox owners")
            if not conn.scalar(text(
                "SELECT NOT has_column_privilege(current_user, 'public.users', 'password_hash', 'SELECT')"
            )):
                raise RuntimeError("Email worker unexpectedly has password-hash access")
            if conn.scalar(text(
                "SELECT NOT has_table_privilege(current_user, 'public.customer_action_tokens', 'SELECT')"
            )) is not True:
                raise RuntimeError("Email worker unexpectedly has action-token access")

        print("Email worker RLS probe passed: only in-progress outbox owner visible; password hashes and action tokens denied.")
        return 0
    finally:
        try:
            with admin_engine.begin() as conn:
                conn.execute(text("DELETE FROM public.customer_email_outbox WHERE id = :id"), {"id": outbox_id})
                conn.execute(
                    text("DELETE FROM public.users WHERE id IN (:id1, :id2)"),
                    {"id1": user_with_claim, "id2": user_without_claim},
                )
        finally:
            worker_engine.dispose()
            admin_engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
