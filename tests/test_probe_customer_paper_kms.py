import uuid
import pytest

from scripts.probe_customer_paper_kms import probe_key_manager


class FakeKMS:
    def __init__(self):
        self.context = None
    def generate_data_key(self, *, encryption_context):
        self.context = dict(encryption_context)
        return b"x" * 32, b"wrapped-test-key", "kms-key-version-1"
    def decrypt_data_key(self, *, wrapped_data_key, key_version, encryption_context):
        if dict(encryption_context) != self.context:
            raise ValueError("encryption context mismatch")
        return b"x" * 32


def test_kms_probe_checks_roundtrip_and_rejects_wrong_context():
    result = probe_key_manager(FakeKMS(), trading_account_id=str(uuid.uuid4()))
    assert result == {
        "configured": True,
        "data_key_length_valid": True,
        "round_trip_valid": True,
        "wrong_context_rejected": True,
        "key_material_emitted": False,
    }


def test_kms_probe_rejects_invalid_probe_account_id():
    with pytest.raises(ValueError, match="UUID"):
        probe_key_manager(FakeKMS(), trading_account_id="not-a-uuid")


class WeakKMS(FakeKMS):
    def decrypt_data_key(self, *, wrapped_data_key, key_version, encryption_context):
        return b"x" * 32


def test_kms_probe_fails_if_wrong_context_is_accepted():
    with pytest.raises(RuntimeError, match="failed closed"):
        probe_key_manager(WeakKMS(), trading_account_id=str(uuid.uuid4()))
