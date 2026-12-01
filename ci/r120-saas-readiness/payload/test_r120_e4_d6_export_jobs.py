"""Schema contract tests for the D6 job ledger; PostgreSQL/RLS is verified in CI."""
from __future__ import annotations

from db.models import CustomerExportJobRecord
from uuid import uuid4

import pytest

from customer_export_archive import CustomerExportArchiveError, encrypt_customer_export_payload


def test_customer_export_job_ledger_has_only_opaque_storage_and_token_references():
    columns = set(CustomerExportJobRecord.__table__.columns.keys())
    required = {
        "id", "user_id", "status", "schema_version", "requested_at", "updated_at",
        "started_at", "completed_at", "expires_at", "revoked_at", "object_id",
        "encryption_key_version", "ciphertext_sha256", "ciphertext_size_bytes",
        "download_token_digest", "download_token_expires_at",
        "download_token_consumed_at", "attempt_count", "failure_code",
        "lease_owner", "lease_token", "lease_expires_at",
    }
    assert required <= columns
    assert not ({"plaintext", "payload", "file_path", "storage_path", "download_url", "raw_error"} & columns)


def test_customer_export_job_model_has_owner_and_state_constraints():
    table = CustomerExportJobRecord.__table__
    assert any(fk.target_fullname == "users.id" for fk in table.foreign_keys)
    names = {constraint.name for constraint in table.constraints}
    assert "ck_customer_export_jobs_status" in names
    assert "ck_customer_export_jobs_ready_artifact" in names
    assert "ck_customer_export_jobs_download_token_pair" in names
    assert "ck_customer_export_jobs_lease_state" in names
    assert "ck_customer_export_jobs_revoked_state" in names
    indexes = {index.name for index in table.indexes}
    assert "ix_customer_export_jobs_user_status_requested" in indexes
    assert "ix_customer_export_jobs_queue" in indexes
    assert "ix_customer_export_jobs_lease" in indexes
    assert "uq_customer_export_jobs_one_active_per_owner" in indexes

def _minimal_export_payload(user_id):
    return {
        "schema_version": "trader-pro-customer-export-v1",
        "generated_at": "2026-12-01T00:00:00+00:00",
        "customer": {
            "id": str(user_id), "email": "customer@example.invalid", "status": "active",
            "email_verified_at": None, "created_at": None, "updated_at": None,
        },
        "trading_accounts": [],
        "datasets": {"orders": []},
        "counts": {"orders": 0, "trading_accounts": 0},
        "excluded_security_material": ["password_hash", "broker_credentials"],
    }


@pytest.mark.parametrize(
    "field_name",
    [
        "apiKey", "API_KEY", "refreshToken", "refresh_token",
        "clientSecret", "privateKey", "authorization", "sessionCookie",
        "csrfToken", "totpSecret", "databaseUrl", "downloadTokenDigest",
    ],
)
def test_d6_archive_rejects_secret_fields_even_with_alternate_key_spelling(field_name):
    user_id = uuid4()
    payload = _minimal_export_payload(user_id)
    payload["datasets"]["orders"] = [{field_name: "must-not-export"}]
    payload["counts"]["orders"] = 1
    with pytest.raises(CustomerExportArchiveError, match="forbidden"):
        encrypt_customer_export_payload(
            payload, user_id=user_id, encryption_key=b"k" * 32, key_version="k1"
        )
