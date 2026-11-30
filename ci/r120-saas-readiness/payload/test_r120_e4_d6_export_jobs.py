"""Schema contract tests for the D6 job ledger; PostgreSQL/RLS is verified in CI."""
from __future__ import annotations

from db.models import CustomerExportJobRecord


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
