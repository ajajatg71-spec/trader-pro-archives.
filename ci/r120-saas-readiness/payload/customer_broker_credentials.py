"""R217 customer Alpaca Paper credential provisioning and resolution.

This module is intentionally not wired to the legacy process-global broker.
A deployment must inject an approved KMS key manager and a Paper verifier;
missing dependencies fail closed and never fall back to APCA_* environment keys.
"""
from __future__ import annotations

import json
import re
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select

from db.models import (
    AuditEventRecord,
    BrokerCredentialRecord,
    TradingAccountRecord,
    UserRecord,
)


class CustomerBrokerCredentialError(RuntimeError):
    """Credential provisioning or resolution failed without revealing secrets."""


class EnvelopeKeyManager(Protocol):
    """Adapter contract for a cloud KMS or approved secret manager."""

    def generate_data_key(self, *, encryption_context: Mapping[str, str]) -> tuple[bytes, bytes, str]:
        """Return (plaintext_32_byte_key, wrapped_key, version)."""

    def decrypt_data_key(
        self, *, wrapped_data_key: bytes, key_version: str,
        encryption_context: Mapping[str, str],
    ) -> bytes:
        """Unwrap a data key only when the exact encryption context matches."""


class PaperAccountVerifier(Protocol):
    def verify_paper_account(
        self, *, api_key_id: str, api_secret_key: str,
        expected_provider_account_id: str,
    ) -> bool:
        """Authenticate against Alpaca Paper and verify exact account identity."""


class AlpacaPaperCredentialVerifier:
    """One-purpose read-only verifier; endpoint and redirects are fixed/denied."""

    ENDPOINT = "https://paper-api.alpaca.markets/v2/account"

    def __init__(self, *, request_get=None, timeout_seconds: int = 10):
        if not isinstance(timeout_seconds, int) or isinstance(timeout_seconds, bool) or not 1 <= timeout_seconds <= 30:
            raise ValueError("Invalid Paper verifier timeout")
        if request_get is None:
            import requests
            request_get = requests.get
        self._request_get = request_get
        self._timeout_seconds = timeout_seconds

    def verify_paper_account(
        self, *, api_key_id: str, api_secret_key: str,
        expected_provider_account_id: str,
    ) -> bool:
        if not api_key_id or not api_secret_key or not expected_provider_account_id:
            raise CustomerBrokerCredentialError("Paper credential verification failed")
        try:
            response = self._request_get(
                self.ENDPOINT,
                headers={
                    "APCA-API-KEY-ID": api_key_id,
                    "APCA-API-SECRET-KEY": api_secret_key,
                    "Accept": "application/json",
                },
                timeout=self._timeout_seconds,
                allow_redirects=False,
            )
            status_code = int(getattr(response, "status_code", 0))
            if status_code != 200:
                raise CustomerBrokerCredentialError("Paper credential verification failed")
            payload = response.json()
        except CustomerBrokerCredentialError:
            raise
        except Exception:
            raise CustomerBrokerCredentialError("Paper credential verification failed") from None
        if not isinstance(payload, dict):
            raise CustomerBrokerCredentialError("Paper credential verification failed")
        remote_id = str(payload.get("id") or "").strip()
        account_status = str(payload.get("status") or "").strip().upper()
        flags = (payload.get("account_blocked"), payload.get("trading_blocked"),
                 payload.get("trade_suspended_by_user"))
        if (remote_id != expected_provider_account_id or account_status != "ACTIVE"
                or any(not isinstance(flag, bool) for flag in flags) or any(flags)):
            raise CustomerBrokerCredentialError("Paper account is not eligible or account identity differs")
        return True


@dataclass(frozen=True)
class ResolvedAlpacaPaperCredential:
    trading_account_id: uuid.UUID
    provider_account_id: str
    api_key_id: str = field(repr=False, compare=False)
    api_secret_key: str = field(repr=False, compare=False)


def _key_version_valid(value: Any) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", value))


def _encryption_context(trading_account_id: uuid.UUID) -> dict[str, str]:
    return {
        "purpose": "trader-pro-customer-broker-credential-v1",
        "trading_account_id": str(trading_account_id),
        "broker": "alpaca",
        "environment": "paper",
    }


def _associated_data(trading_account_id: uuid.UUID, key_version: str) -> bytes:
    if not isinstance(trading_account_id, uuid.UUID) or not _key_version_valid(key_version):
        raise CustomerBrokerCredentialError("Credential envelope context is invalid")
    return (
        b"trader-pro/customer-broker-credential/v1\x00"
        + trading_account_id.bytes + b"\x00alpaca\x00paper\x00"
        + key_version.encode("ascii")
    )


def _validate_plain_credentials(api_key_id: Any, api_secret_key: Any) -> tuple[str, str]:
    if (not isinstance(api_key_id, str) or not isinstance(api_secret_key, str)
            or not 8 <= len(api_key_id.strip()) <= 256
            or not 8 <= len(api_secret_key.strip()) <= 512
            or api_key_id != api_key_id.strip()
            or api_secret_key != api_secret_key.strip()):
        raise CustomerBrokerCredentialError("Invalid Alpaca Paper credential input")
    return api_key_id, api_secret_key


def _canonical_payload(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"),
        ensure_ascii=True, allow_nan=False,
    ).encode("utf-8")


class CustomerBrokerCredentialService:
    """Trusted control-plane service; never call from the restricted customer SQL role."""

    def __init__(self, session_factory, *, key_manager: EnvelopeKeyManager | None,
                 paper_verifier: PaperAccountVerifier):
        self.session_factory = session_factory
        self.key_manager = key_manager
        self.paper_verifier = paper_verifier

    def provision_paper_credentials(
        self, *, owner_user_id: uuid.UUID, trading_account_id: uuid.UUID,
        provider_account_id: str, api_key_id: str, api_secret_key: str,
    ) -> dict[str, str]:
        """Verify remote Paper identity, envelope-encrypt credentials and activate account."""
        if self.key_manager is None:
            raise CustomerBrokerCredentialError("Customer broker KMS is not configured")
        if not isinstance(owner_user_id, uuid.UUID) or not isinstance(trading_account_id, uuid.UUID):
            raise CustomerBrokerCredentialError("Customer/account identity is invalid")
        if (not isinstance(provider_account_id, str) or not 1 <= len(provider_account_id.strip()) <= 128
                or provider_account_id != provider_account_id.strip()):
            raise CustomerBrokerCredentialError("Provider account identity is invalid")
        api_key_id, api_secret_key = _validate_plain_credentials(api_key_id, api_secret_key)

        # First resolve the owner/account boundary without holding a DB lock during network I/O.
        with self.session_factory() as session:
            user = session.get(UserRecord, owner_user_id)
            account = session.scalar(select(TradingAccountRecord).where(
                TradingAccountRecord.id == trading_account_id))
            if (user is None or user.status != "active" or user.email_verified_at is None
                    or account is None or account.owner_user_id != owner_user_id
                    or account.broker != "alpaca" or account.environment != "paper"
                    or account.status not in {"pending_verification", "active", "disconnected"}
                    or (account.provider_account_id and account.provider_account_id != provider_account_id)):
                raise CustomerBrokerCredentialError("Customer account is not eligible for Paper provisioning")

        # This is a read-only GET to the fixed Paper endpoint, never the trading mutation API.
        try:
            verified = self.paper_verifier.verify_paper_account(
                api_key_id=api_key_id, api_secret_key=api_secret_key,
                expected_provider_account_id=provider_account_id,
            )
        except CustomerBrokerCredentialError:
            raise
        except Exception:
            raise CustomerBrokerCredentialError("Paper account verification failed") from None
        if verified is not True:
            raise CustomerBrokerCredentialError("Paper account verification failed")

        context = _encryption_context(trading_account_id)
        data_key = wrapped_data_key = None
        plaintext = None
        now = datetime.now(timezone.utc)
        try:
            raw_data_key, wrapped_data_key, key_version = self.key_manager.generate_data_key(
                encryption_context=context)
            if (not isinstance(raw_data_key, bytes) or len(raw_data_key) != 32
                    or not isinstance(wrapped_data_key, bytes) or not 1 <= len(wrapped_data_key) <= 8192
                    or not _key_version_valid(key_version)):
                raise CustomerBrokerCredentialError("Customer broker KMS returned an invalid envelope")
            data_key = bytearray(raw_data_key)
            del raw_data_key
            payload = {
                "schema_version": 1,
                "broker": "alpaca",
                "environment": "paper",
                "provider_account_id": provider_account_id,
                "api_key_id": api_key_id,
                "api_secret_key": api_secret_key,
            }
            plaintext = bytearray(_canonical_payload(payload))
            nonce = secrets.token_bytes(12)
            ciphertext = AESGCM(bytes(data_key)).encrypt(
                nonce, bytes(plaintext), _associated_data(trading_account_id, key_version))
            with self.session_factory.begin() as session:
                user = session.get(UserRecord, owner_user_id)
                account = session.scalar(select(TradingAccountRecord).where(
                    TradingAccountRecord.id == trading_account_id).with_for_update())
                if (user is None or user.status != "active" or user.email_verified_at is None
                        or account is None or account.owner_user_id != owner_user_id
                        or account.broker != "alpaca" or account.environment != "paper"
                        or account.status not in {"pending_verification", "active", "disconnected"}
                        or (account.provider_account_id and account.provider_account_id != provider_account_id)):
                    raise CustomerBrokerCredentialError("Customer account changed during Paper provisioning")
                credential = session.scalar(select(BrokerCredentialRecord).where(
                    BrokerCredentialRecord.trading_account_id == trading_account_id).with_for_update())
                rotated = credential is not None
                if credential is None:
                    credential = BrokerCredentialRecord(trading_account_id=trading_account_id)
                    session.add(credential)
                else:
                    credential.rotated_at = now
                credential.algorithm = "AES-256-GCM"
                credential.ciphertext = ciphertext
                credential.nonce = nonce
                credential.wrapped_data_key = wrapped_data_key
                credential.key_version = key_version
                account.provider_account_id = provider_account_id
                account.status = "active"
                session.add(AuditEventRecord(
                    actor_user_id=owner_user_id, trading_account_id=trading_account_id,
                    event_type="broker_credential_rotated" if rotated else "broker_credential_provisioned",
                    message="Credentials Alpaca Paper client provisionnées" if not rotated else "Credentials Alpaca Paper client renouvelées",
                    details={"broker": "alpaca", "environment": "paper",
                             "provider_account_id_verified": True, "key_version": key_version,
                             "algorithm": "AES-256-GCM"},
                ))
        except CustomerBrokerCredentialError:
            raise
        except Exception:
            raise CustomerBrokerCredentialError("Customer broker credential provisioning failed") from None
        finally:
            if isinstance(plaintext, bytearray):
                plaintext[:] = b"\x00" * len(plaintext)
            if isinstance(data_key, bytearray):
                data_key[:] = b"\x00" * len(data_key)
        return {
            "trading_account_id": str(trading_account_id),
            "provider_account_id": provider_account_id,
            "status": "active",
            "credential_state": "rotated" if rotated else "provisioned",
        }

    def resolve(self, *, trading_account_id: uuid.UUID,
                expected_provider_account_id: str | None = None) -> ResolvedAlpacaPaperCredential:
        """Resolve one active account's envelope; missing KMS/credentials fail closed."""
        if self.key_manager is None:
            raise CustomerBrokerCredentialError("Customer broker KMS is not configured")
        if not isinstance(trading_account_id, uuid.UUID):
            raise CustomerBrokerCredentialError("Customer account identity is invalid")
        with self.session_factory() as session:
            account = session.scalar(select(TradingAccountRecord).where(
                TradingAccountRecord.id == trading_account_id))
            credential = session.scalar(select(BrokerCredentialRecord).where(
                BrokerCredentialRecord.trading_account_id == trading_account_id))
            user = session.get(UserRecord, account.owner_user_id) if account is not None else None
            if (account is None or account.status != "active" or account.broker != "alpaca"
                    or account.environment != "paper" or not account.provider_account_id
                    or user is None or user.status != "active" or user.email_verified_at is None
                    or credential is None):
                raise CustomerBrokerCredentialError("Active customer Paper credentials not found")
            provider_account_id = account.provider_account_id
            algorithm = credential.algorithm
            ciphertext = bytes(credential.ciphertext)
            nonce = bytes(credential.nonce)
            wrapped_data_key = bytes(credential.wrapped_data_key)
            key_version = credential.key_version
        if expected_provider_account_id is not None and expected_provider_account_id != provider_account_id:
            raise CustomerBrokerCredentialError("Customer Paper provider identity mismatch")
        if (algorithm != "AES-256-GCM" or len(nonce) != 12
                or not wrapped_data_key or not _key_version_valid(key_version)):
            raise CustomerBrokerCredentialError("Customer broker credential envelope is invalid")
        data_key = None
        plaintext = None
        try:
            raw_data_key = self.key_manager.decrypt_data_key(
                wrapped_data_key=wrapped_data_key, key_version=key_version,
                encryption_context=_encryption_context(trading_account_id))
            if not isinstance(raw_data_key, bytes) or len(raw_data_key) != 32:
                raise CustomerBrokerCredentialError("Customer broker KMS returned an invalid key")
            data_key = bytearray(raw_data_key)
            del raw_data_key
            plaintext = bytearray(AESGCM(bytes(data_key)).decrypt(
                nonce, ciphertext, _associated_data(trading_account_id, key_version)))
            payload = json.loads(bytes(plaintext).decode("utf-8"))
            if (not isinstance(payload, dict)
                    or set(payload) != {"schema_version", "broker", "environment", "provider_account_id", "api_key_id", "api_secret_key"}
                    or payload.get("schema_version") != 1
                    or payload.get("broker") != "alpaca"
                    or payload.get("environment") != "paper"
                    or payload.get("provider_account_id") != provider_account_id):
                raise CustomerBrokerCredentialError("Customer credential payload does not match account")
            api_key_id, api_secret_key = _validate_plain_credentials(
                payload.get("api_key_id"), payload.get("api_secret_key"))
            return ResolvedAlpacaPaperCredential(
                trading_account_id=trading_account_id,
                provider_account_id=provider_account_id,
                api_key_id=api_key_id,
                api_secret_key=api_secret_key,
            )
        except CustomerBrokerCredentialError:
            raise
        except Exception:
            raise CustomerBrokerCredentialError("Customer broker credential envelope authentication failed") from None
        finally:
            if isinstance(plaintext, bytearray):
                plaintext[:] = b"\x00" * len(plaintext)
            if isinstance(data_key, bytearray):
                data_key[:] = b"\x00" * len(data_key)

    def revoke(self, *, owner_user_id: uuid.UUID, trading_account_id: uuid.UUID) -> None:
        """Delete the account's encrypted credential and disconnect the account."""
        if not isinstance(owner_user_id, uuid.UUID) or not isinstance(trading_account_id, uuid.UUID):
            raise CustomerBrokerCredentialError("Customer/account identity is invalid")
        try:
            with self.session_factory.begin() as session:
                account = session.scalar(select(TradingAccountRecord).where(
                    TradingAccountRecord.id == trading_account_id).with_for_update())
                if account is None or account.owner_user_id != owner_user_id:
                    raise CustomerBrokerCredentialError("Customer account not found")
                credential = session.scalar(select(BrokerCredentialRecord).where(
                    BrokerCredentialRecord.trading_account_id == trading_account_id).with_for_update())
                if credential is not None:
                    session.delete(credential)
                if account.status != "deleted":
                    account.status = "disconnected"
                session.add(AuditEventRecord(
                    actor_user_id=owner_user_id, trading_account_id=trading_account_id,
                    event_type="broker_credential_revoked",
                    message="Credentials Alpaca Paper client révoquées",
                    details={"broker": "alpaca", "environment": "paper", "credential_deleted": credential is not None},
                ))
        except CustomerBrokerCredentialError:
            raise
        except Exception:
            raise CustomerBrokerCredentialError("Customer broker credential revocation failed") from None


class CustomerAlpacaPaperReadOnlyBroker:
    """Explicit-credential, GET-only Alpaca Paper adapter for one customer account.

    This class intentionally has no submit/cancel/replace methods. The ordinary
    single-account broker module continues to serve the legacy Paper worker only.
    """

    API_ROOT = "https://paper-api.alpaca.markets"
    _READ_ONLY_PATHS = frozenset({
        "/v2/account", "/v2/positions", "/v2/orders",
        "/v2/account/activities/FILL",
    })

    def __init__(self, credential: ResolvedAlpacaPaperCredential, *, request_get=None,
                 timeout_seconds: int = 15):
        if not isinstance(credential, ResolvedAlpacaPaperCredential):
            raise CustomerBrokerCredentialError("Resolved customer Paper credential required")
        if not isinstance(timeout_seconds, int) or isinstance(timeout_seconds, bool) or not 1 <= timeout_seconds <= 30:
            raise ValueError("Invalid customer Paper adapter timeout")
        self._credential = credential
        self._timeout_seconds = timeout_seconds
        if request_get is None:
            import requests
            request_get = requests.get
        self._request_get = request_get

    def _get(self, path: str, *, params: dict[str, Any] | None = None):
        if path not in self._READ_ONLY_PATHS:
            raise CustomerBrokerCredentialError("Customer broker route is not read-only")
        try:
            response = self._request_get(
                self.API_ROOT + path,
                headers={
                    "APCA-API-KEY-ID": self._credential.api_key_id,
                    "APCA-API-SECRET-KEY": self._credential.api_secret_key,
                    "Accept": "application/json",
                },
                params=params,
                timeout=self._timeout_seconds,
                allow_redirects=False,
            )
            if int(getattr(response, "status_code", 0)) != 200:
                raise CustomerBrokerCredentialError("Customer Alpaca Paper read request failed")
            return response.json()
        except CustomerBrokerCredentialError:
            raise
        except Exception:
            raise CustomerBrokerCredentialError("Customer Alpaca Paper read request failed") from None

    def account(self) -> dict[str, Any]:
        payload = self._get("/v2/account")
        if not isinstance(payload, dict):
            raise CustomerBrokerCredentialError("Customer Alpaca Paper account response is invalid")
        flags = (payload.get("account_blocked"), payload.get("trading_blocked"),
                 payload.get("trade_suspended_by_user"))
        if (str(payload.get("id") or "").strip() != self._credential.provider_account_id
                or str(payload.get("status") or "").strip().upper() != "ACTIVE"
                or any(not isinstance(flag, bool) for flag in flags) or any(flags)):
            raise CustomerBrokerCredentialError("Customer Alpaca Paper account identity/status changed")
        return payload

    def positions(self) -> list[dict[str, Any]]:
        payload = self._get("/v2/positions")
        if not isinstance(payload, list) or any(not isinstance(row, dict) for row in payload):
            raise CustomerBrokerCredentialError("Customer Alpaca Paper positions response is invalid")
        return payload

    def orders(self, status: str = "all", limit: int = 10000) -> list[dict[str, Any]]:
        if status not in {"all", "open", "closed"}:
            raise CustomerBrokerCredentialError("Customer Alpaca Paper order filter is invalid")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 10000:
            raise CustomerBrokerCredentialError("Customer Alpaca Paper order limit is invalid")
        output: list[dict[str, Any]] = []
        page_token = None
        seen_ids: set[str] = set()
        for _ in range(20):
            remaining = limit - len(output)
            if remaining <= 0:
                return output
            size = min(500, remaining)
            params: dict[str, Any] = {"status": status, "limit": size, "direction": "desc"}
            if page_token:
                params["page_token"] = page_token
            page = self._get("/v2/orders", params=params)
            if not isinstance(page, list) or len(page) > size:
                raise CustomerBrokerCredentialError("Customer Alpaca Paper orders page is invalid")
            for item in page:
                if not isinstance(item, dict) or not item.get("id"):
                    raise CustomerBrokerCredentialError("Customer Alpaca Paper order identity is missing")
                item_id = str(item["id"])
                if item_id in seen_ids:
                    raise CustomerBrokerCredentialError("Customer Alpaca Paper orders pagination repeated an ID")
                seen_ids.add(item_id)
                output.append(item)
            if len(page) < size or len(output) >= limit:
                return output
            next_token = str(page[-1]["id"])
            if not next_token or next_token == page_token:
                raise CustomerBrokerCredentialError("Customer Alpaca Paper orders pagination did not advance")
            page_token = next_token
        raise CustomerBrokerCredentialError("Customer Alpaca Paper orders pagination reached its safety limit")

    def fills(self, pages: int = 10) -> list[dict[str, Any]]:
        if not isinstance(pages, int) or isinstance(pages, bool) or not 1 <= pages <= 100:
            raise CustomerBrokerCredentialError("Customer Alpaca Paper fills page limit is invalid")
        output: list[dict[str, Any]] = []
        page_token = None
        seen_ids: set[str] = set()
        seen_tokens: set[str] = set()
        for page_number in range(pages):
            params: dict[str, Any] = {"direction": "desc", "page_size": 100}
            if page_token:
                params["page_token"] = page_token
            page = self._get("/v2/account/activities/FILL", params=params)
            if not isinstance(page, list) or len(page) > 100:
                raise CustomerBrokerCredentialError("Customer Alpaca Paper fills page is invalid")
            for activity in page:
                if not isinstance(activity, dict):
                    raise CustomerBrokerCredentialError("Customer Alpaca Paper fill is malformed")
                required = ("id", "order_id", "symbol", "side", "qty", "price", "transaction_time")
                if any(activity.get(key) in (None, "") for key in required):
                    raise CustomerBrokerCredentialError("Customer Alpaca Paper fill is incomplete")
                if activity["side"] not in {"buy", "sell"}:
                    raise CustomerBrokerCredentialError("Customer Alpaca Paper fill side is invalid")
                activity_id = str(activity["id"])
                if activity_id in seen_ids:
                    raise CustomerBrokerCredentialError("Customer Alpaca Paper fills pagination repeated an ID")
                seen_ids.add(activity_id)
                output.append({
                    "id": activity_id, "order_id": str(activity["order_id"]),
                    "symbol": str(activity["symbol"]), "side": activity["side"],
                    "qty": activity["qty"], "price": activity["price"],
                    "time": activity["transaction_time"], "fee": activity.get("fee", 0),
                })
            if len(page) < 100:
                return output
            next_token = str(page[-1]["id"])
            if not next_token or next_token == page_token or next_token in seen_tokens:
                raise CustomerBrokerCredentialError("Customer Alpaca Paper fills pagination did not advance")
            seen_tokens.add(next_token)
            page_token = next_token
            if page_number == pages - 1:
                raise CustomerBrokerCredentialError("Customer Alpaca Paper fills reached the page safety limit")
        return output
