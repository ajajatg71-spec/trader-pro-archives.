"""Google Cloud KMS envelope-encryption adapter for customer Paper credentials.

Authentication is intentionally delegated to Application Default Credentials.
Do not pass service-account key files or credential JSON through this module.
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping

_KEY_NAME_RE = re.compile(
    r"^projects/[a-z][a-z0-9-]{4,28}[a-z0-9]/locations/[a-z0-9-]+/"
    r"keyRings/[A-Za-z0-9_-]+/cryptoKeys/[A-Za-z0-9_-]+$"
)
_VERSION_RE = re.compile(r"^.+/cryptoKeyVersions/[1-9][0-9]*$")


def _serialize_encryption_context(context: Mapping[str, str]) -> bytes:
    if not isinstance(context, Mapping) or not context:
        raise ValueError("encryption context is required")
    normalized = {}
    for key, value in context.items():
        if not isinstance(key, str) or not key or not isinstance(value, str) or not value:
            raise ValueError("encryption context must contain non-empty strings")
        normalized[key] = value
    encoded = json.dumps(
        normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    ).encode("utf-8")
    # HSM limit is combined plaintext + AAD. A DEK is always 32 bytes.
    if len(encoded) + 32 > 8192:
        raise ValueError("encryption context plus data key exceeds the HSM limit")
    return encoded


class GoogleCloudKMSKeyManager:
    """Wrap random 256-bit DEKs with one configured Google Cloud KMS CryptoKey."""

    def __init__(self, *, key_name: str, client=None):
        if not isinstance(key_name, str) or not _KEY_NAME_RE.fullmatch(key_name):
            raise ValueError("a fully qualified Google Cloud KMS CryptoKey name is required")
        if client is None:
            try:
                from google.cloud import kms_v1
                import google.auth
                from google.oauth2 import service_account
                credentials, _ = google.auth.default(
                    scopes=["https://www.googleapis.com/auth/cloud-platform"],
                )
                # Reject long-lived service-account private-key JSON. Attached
                # workload identities and external-account federation remain valid.
                if isinstance(credentials, service_account.Credentials):
                    raise RuntimeError("static service-account credentials are prohibited")
                client = kms_v1.KeyManagementServiceClient(credentials=credentials)
            except Exception:
                raise RuntimeError("Google Cloud workload identity is unavailable or prohibited") from None
        self._key_name = key_name
        self._client = client

    def generate_data_key(self, *, encryption_context: Mapping[str, str]):
        import secrets

        plaintext = secrets.token_bytes(32)
        aad = _serialize_encryption_context(encryption_context)
        response = self._client.encrypt(request={
            "name": self._key_name,
            "plaintext": plaintext,
            "additional_authenticated_data": aad,
        })
        wrapped = bytes(response.ciphertext)
        version = str(response.name)
        if not wrapped or not _VERSION_RE.fullmatch(version):
            raise RuntimeError("Google Cloud KMS returned an invalid encryption response")
        if not version.startswith(self._key_name + "/cryptoKeyVersions/"):
            raise RuntimeError("Google Cloud KMS used an unexpected key version")
        return plaintext, wrapped, version

    def decrypt_data_key(
        self, *, wrapped_data_key: bytes, key_version: str,
        encryption_context: Mapping[str, str],
    ) -> bytes:
        if not isinstance(wrapped_data_key, bytes) or not wrapped_data_key:
            raise ValueError("wrapped data key is required")
        if (not isinstance(key_version, str)
                or not _VERSION_RE.fullmatch(key_version)
                or not key_version.startswith(self._key_name + "/cryptoKeyVersions/")):
            raise ValueError("key version does not belong to the configured CryptoKey")
        aad = _serialize_encryption_context(encryption_context)
        # Cloud KMS decrypt accepts the CryptoKey resource; it selects the
        # historical key version embedded in the ciphertext. key_version is
        # retained as provenance and checked against this configured key.
        response = self._client.decrypt(request={
            "name": self._key_name,
            "ciphertext": wrapped_data_key,
            "additional_authenticated_data": aad,
        })
        plaintext = bytes(response.plaintext)
        if len(plaintext) != 32:
            raise RuntimeError("Google Cloud KMS returned an invalid data-key length")
        return plaintext


def create_key_manager(*, env: Mapping[str, str]):
    """Factory referenced by TRADER_CUSTOMER_PAPER_KEY_MANAGER_FACTORY."""
    key_name = env.get("TRADER_CUSTOMER_PAPER_KMS_GCP_KEY_NAME", "")
    return GoogleCloudKMSKeyManager(key_name=key_name)
