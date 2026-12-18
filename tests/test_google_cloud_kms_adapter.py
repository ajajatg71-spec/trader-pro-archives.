from __future__ import annotations

import sys
import types

import pytest

from services.google_cloud_kms import GoogleCloudKMSKeyManager, create_key_manager

KEY = "projects/trader-pro-ci/locations/europe-west1/keyRings/customer-paper/cryptoKeys/broker-credentials"
VERSION = KEY + "/cryptoKeyVersions/7"
CONTEXT = {
    "purpose": "trader-pro-customer-broker-credential-v1",
    "trading_account_id": "12345678-1234-5678-1234-567812345678",
    "broker": "alpaca",
    "environment": "paper",
}


class FakeKMSClient:
    def __init__(self):
        self.plaintext = None
        self.aad = None
        self.encrypt_calls = []
        self.decrypt_calls = []

    def encrypt(self, *, request):
        self.encrypt_calls.append(request)
        self.plaintext = bytes(request["plaintext"])
        self.aad = bytes(request["additional_authenticated_data"])
        return type("EncryptResponse", (), {
            "ciphertext": b"wrapped:" + self.plaintext,
            "name": VERSION,
        })()

    def decrypt(self, *, request):
        self.decrypt_calls.append(request)
        if bytes(request["additional_authenticated_data"]) != self.aad:
            raise ValueError("AAD mismatch")
        if bytes(request["ciphertext"]) != b"wrapped:" + self.plaintext:
            raise ValueError("ciphertext mismatch")
        return type("DecryptResponse", (), {"plaintext": self.plaintext})()


def test_google_kms_adapter_round_trips_32_byte_dek_with_context():
    client = FakeKMSClient()
    manager = GoogleCloudKMSKeyManager(key_name=KEY, client=client)
    plaintext, wrapped, version = manager.generate_data_key(encryption_context=CONTEXT)
    assert len(plaintext) == 32
    assert wrapped == b"wrapped:" + plaintext
    assert version == VERSION
    assert manager.decrypt_data_key(
        wrapped_data_key=wrapped, key_version=version, encryption_context=CONTEXT,
    ) == plaintext
    assert client.encrypt_calls[0]["name"] == KEY
    assert client.decrypt_calls[0]["name"] == KEY


def test_google_kms_adapter_rejects_altered_encryption_context():
    client = FakeKMSClient()
    manager = GoogleCloudKMSKeyManager(key_name=KEY, client=client)
    _, wrapped, version = manager.generate_data_key(encryption_context=CONTEXT)
    wrong = dict(CONTEXT, trading_account_id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    with pytest.raises(ValueError, match="AAD mismatch"):
        manager.decrypt_data_key(
            wrapped_data_key=wrapped, key_version=version, encryption_context=wrong,
        )


def test_google_kms_adapter_rejects_foreign_key_version():
    manager = GoogleCloudKMSKeyManager(key_name=KEY, client=FakeKMSClient())
    with pytest.raises(ValueError, match="does not belong"):
        manager.decrypt_data_key(
            wrapped_data_key=b"wrapped", key_version=VERSION.replace("trader-pro-ci", "other"),
            encryption_context=CONTEXT,
        )


@pytest.mark.parametrize("key_name", ["", "not-a-resource-name", "projects/p/cryptoKeys/k"])
def test_google_kms_adapter_rejects_invalid_key_resource(key_name):
    with pytest.raises(ValueError, match="fully qualified"):
        GoogleCloudKMSKeyManager(key_name=key_name, client=FakeKMSClient())


def test_factory_reads_only_explicit_gcp_key_name(monkeypatch):
    captured = {}
    class FactoryResult:
        pass
    def fake_manager(*, key_name):
        captured["key_name"] = key_name
        return FactoryResult()
    monkeypatch.setattr("services.google_cloud_kms.GoogleCloudKMSKeyManager", fake_manager)
    manager = create_key_manager(env={
        "TRADER_CUSTOMER_PAPER_KMS_GCP_KEY_NAME": KEY,
        "APCA_API_SECRET_KEY": "must-not-be-read",
        "DATABASE_URL": "must-not-be-read",
    })
    assert isinstance(manager, FactoryResult)
    assert captured == {"key_name": KEY}


def test_factory_fails_closed_when_key_name_missing():
    with pytest.raises(ValueError, match="fully qualified"):
        create_key_manager(env={})


def test_google_kms_adapter_enforces_combined_hsm_payload_limit():
    client = FakeKMSClient()
    manager = GoogleCloudKMSKeyManager(key_name=KEY, client=client)
    # 8,160-byte AAD + 32-byte DEK exactly reaches the documented 8 KiB HSM cap.
    fixed_json_overhead = len(b'{"x":""}')
    max_aad = 8192 - 32
    boundary_context = {"x": "a" * (max_aad - fixed_json_overhead)}
    manager.generate_data_key(encryption_context=boundary_context)
    assert len(client.encrypt_calls) == 1

    # One extra byte must fail before any provider call.
    oversized_context = {"x": boundary_context["x"] + "a"}
    with pytest.raises(ValueError, match="data key exceeds the HSM limit"):
        manager.generate_data_key(encryption_context=oversized_context)
    assert len(client.encrypt_calls) == 1


def _install_fake_google_modules(monkeypatch, *, credentials, service_account_credentials, kms_client):
    google_pkg = types.ModuleType("google")
    google_pkg.__path__ = []
    auth_module = types.ModuleType("google.auth")
    auth_module.default = lambda scopes: (credentials, "fake-project")
    oauth2_pkg = types.ModuleType("google.oauth2")
    oauth2_pkg.__path__ = []
    service_account_module = types.ModuleType("google.oauth2.service_account")
    service_account_module.Credentials = service_account_credentials
    cloud_pkg = types.ModuleType("google.cloud")
    cloud_pkg.__path__ = []
    kms_v1_module = types.ModuleType("google.cloud.kms_v1")
    kms_v1_module.KeyManagementServiceClient = lambda *, credentials: kms_client

    google_pkg.auth = auth_module
    google_pkg.oauth2 = oauth2_pkg
    google_pkg.cloud = cloud_pkg
    oauth2_pkg.service_account = service_account_module
    cloud_pkg.kms_v1 = kms_v1_module
    for name, module in {
        "google": google_pkg,
        "google.auth": auth_module,
        "google.oauth2": oauth2_pkg,
        "google.oauth2.service_account": service_account_module,
        "google.cloud": cloud_pkg,
        "google.cloud.kms_v1": kms_v1_module,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)


def test_adc_rejects_static_service_account_credentials(monkeypatch):
    static_credentials_type = type("StaticServiceAccountCredentials", (), {})
    credentials = static_credentials_type()
    _install_fake_google_modules(
        monkeypatch,
        credentials=credentials,
        service_account_credentials=static_credentials_type,
        kms_client=FakeKMSClient(),
    )
    with pytest.raises(RuntimeError, match="workload identity is unavailable or prohibited"):
        GoogleCloudKMSKeyManager(key_name=KEY)


def test_adc_accepts_federated_workload_credentials_and_uses_cloud_kms_client(monkeypatch):
    federated_credentials_type = type("ExternalAccountCredentials", (), {})
    static_credentials_type = type("StaticServiceAccountCredentials", (), {})
    credentials = federated_credentials_type()
    client = FakeKMSClient()
    observed = {}
    _install_fake_google_modules(
        monkeypatch,
        credentials=credentials,
        service_account_credentials=static_credentials_type,
        kms_client=client,
    )
    import google.auth
    original_default = google.auth.default

    def inspect_default(*, scopes):
        observed["scopes"] = scopes
        return original_default(scopes)

    monkeypatch.setattr(google.auth, "default", inspect_default)
    manager = GoogleCloudKMSKeyManager(key_name=KEY)
    assert manager._client is client
    assert observed["scopes"] == ["https://www.googleapis.com/auth/cloud-platform"]
