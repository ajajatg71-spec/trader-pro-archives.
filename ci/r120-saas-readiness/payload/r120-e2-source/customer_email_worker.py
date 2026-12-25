"""Provider-neutral R120-D4 email outbox worker with lease fencing.

The provider must enforce the supplied idempotency key. Delivery is at-least-once
because a worker can lose its lease after a provider accepts a message.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Protocol
import logging
import uuid

from sqlalchemy import select

from customer_email_outbox import (
    claim_customer_emails,
    decrypt_customer_email_payload,
    mark_customer_email_failed,
    mark_customer_email_sent,
)
from db.models import CustomerEmailOutboxRecord, UserRecord

_LOGGER = logging.getLogger("trader_pro.customer_email_worker")


class CustomerEmailProvider(Protocol):
    def send(self, *, to: str, subject: str, text_body: str, idempotency_key: str) -> None: ...


@dataclass(frozen=True)
class _Claim:
    id: uuid.UUID
    user_id: uuid.UUID
    purpose: str
    idempotency_key: str
    payload_ciphertext: bytes
    payload_nonce: bytes
    payload_key_version: str
    payload_fingerprint: str
    lease_token: uuid.UUID


def process_customer_email_batch(
    *,
    session_factory,
    provider: CustomerEmailProvider,
    worker_id: str,
    encryption_keys: Mapping[str, bytes],
    limit: int = 10,
    lease_seconds: int = 120,
    max_attempts: int = 8,
) -> dict[str, int]:
    """Claim and deliver a batch; return counts only, never message data."""
    with session_factory.begin() as db:
        rows = claim_customer_emails(db, worker_id=worker_id, limit=limit, lease_seconds=lease_seconds)
        claims = [
            _Claim(
                id=row.id, user_id=row.user_id, purpose=row.purpose,
                idempotency_key=row.idempotency_key,
                payload_ciphertext=row.payload_ciphertext, payload_nonce=row.payload_nonce,
                payload_key_version=row.payload_key_version, payload_fingerprint=row.payload_fingerprint,
                lease_token=row.lease_token,
            )
            for row in rows
        ]

    counts = {"claimed": len(claims), "sent": 0, "retry": 0, "dead_letter": 0, "lease_lost": 0}
    for claim in claims:
        try:
            with session_factory() as db:
                user = db.get(UserRecord, claim.user_id)
                eligible = user is not None and (
                    (claim.purpose == "email_verification" and user.status == "pending_verification")
                    or (claim.purpose == "password_reset" and user.status == "active" and user.email_verified_at is not None)
                )
                recipient = user.email_normalized if user is not None else None
            if not eligible or not recipient:
                with session_factory.begin() as db:
                    mark_customer_email_failed(
                        db, message_id=claim.id, worker_id=worker_id, lease_token=claim.lease_token,
                        error_code="account_not_eligible", retryable=False, max_attempts=max_attempts,
                    )
                counts["dead_letter"] += 1
                continue

            row_snapshot = CustomerEmailOutboxRecord(
                id=claim.id, user_id=claim.user_id, purpose=claim.purpose,
                idempotency_key=claim.idempotency_key,
                payload_ciphertext=claim.payload_ciphertext, payload_nonce=claim.payload_nonce,
                payload_key_version=claim.payload_key_version, payload_fingerprint=claim.payload_fingerprint,
            )
            try:
                payload = decrypt_customer_email_payload(row_snapshot, keys=encryption_keys)
                if (
                    set(payload) != {"to", "subject", "text_body"}
                    or payload.get("to") != recipient
                    or not isinstance(payload.get("subject"), str)
                    or not 1 <= len(payload["subject"]) <= 200
                    or not isinstance(payload.get("text_body"), str)
                    or not 1 <= len(payload["text_body"]) <= 12000
                ):
                    raise ValueError("Invalid customer email payload")
            except Exception:
                with session_factory.begin() as db:
                    mark_customer_email_failed(
                        db, message_id=claim.id, worker_id=worker_id, lease_token=claim.lease_token,
                        error_code="invalid_payload", retryable=False, max_attempts=max_attempts,
                    )
                counts["dead_letter"] += 1
                continue

            try:
                provider.send(
                    to=payload["to"], subject=payload["subject"], text_body=payload["text_body"],
                    idempotency_key=claim.idempotency_key,
                )
            except Exception:
                with session_factory.begin() as db:
                    status = mark_customer_email_failed(
                        db, message_id=claim.id, worker_id=worker_id, lease_token=claim.lease_token,
                        error_code="provider_error", retryable=True, max_attempts=max_attempts,
                    )
                counts["retry" if status == "pending" else "dead_letter"] += 1
                continue

            with session_factory.begin() as db:
                mark_customer_email_sent(
                    db, message_id=claim.id, worker_id=worker_id, lease_token=claim.lease_token,
                )
            counts["sent"] += 1
        except Exception as exc:
            # Do not log or return provider/database exception details. A stale
            # lease means another worker owns the state transition now.
            if type(exc).__name__ == "OutboxLeaseLost":
                counts["lease_lost"] += 1
            else:
                counts["lease_lost"] += 1
    # Structured fields are safe counters only; no recipient, message, token,
    # provider response, exception text or credential enters operational logs.
    _LOGGER.info(
        "customer_email_batch_complete claimed=%d sent=%d retry=%d dead_letter=%d lease_lost=%d",
        counts["claimed"], counts["sent"], counts["retry"], counts["dead_letter"], counts["lease_lost"],
        extra={"event_name": "customer_email_batch_complete", **counts},
    )
    return counts
