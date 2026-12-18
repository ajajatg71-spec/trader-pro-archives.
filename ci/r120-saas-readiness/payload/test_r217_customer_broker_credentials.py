"""Tests for fail-closed, account-bound Alpaca Paper credential envelopes."""
from __future__ import annotations

from datetime import datetime, timezone
import os
import tempfile
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select, func

from db.base import Base
from db.models import (
    AuditEventRecord, BrokerCredentialRecord, TradingAccountRecord, UserRecord,
)
from db.session import build_session_factory
from customer_broker_credentials import (
    AlpacaPaperCredentialVerifier,
    CustomerBrokerCredentialError,
    CustomerBrokerCredentialService,
)


class FakeKMS:
    def __init__(self):
        self.keys = {}

    def generate_data_key(self, *, encryption_context):
        key = os.urandom(32)
        wrapped = os.urandom(32)
        version = "kms-test-v1"
        self.keys[wrapped] = (key, dict(encryption_context), version)
        return key, wrapped, version

    def decrypt_data_key(self, *, wrapped_data_key, key_version, encryption_context):
        key, context, version = self.keys[wrapped_data_key]
        if context != dict(encryption_context) or version != key_version:
            raise ValueError("context mismatch")
        return key


class FakeVerifier:
    def __init__(self, *, result=True, actual_provider_id="paper-provider-001"):
        self.result = result
        self.actual_provider_id = actual_provider_id
        self.calls = []

    def verify_paper_account(self, *, api_key_id, api_secret_key, expected_provider_account_id):
        self.calls.append((api_key_id, api_secret_key, expected_provider_account_id))
        if self.result is not True or expected_provider_account_id != self.actual_provider_id:
            raise CustomerBrokerCredentialError("Paper account verification failed")
        return True


@pytest.fixture()
def fixture():
    tmp = tempfile.TemporaryDirectory()
    engine = create_engine(f"sqlite:///{Path(tmp.name) / 'r217-credentials.db'}")
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    owner_id, account_id = uuid.uuid4(), uuid.uuid4()
    with sessions.begin() as db:
        db.add(UserRecord(
            id=owner_id, email_normalized=f"{owner_id}@example.test",
            password_hash="test-only-password-hash", status="active",
            email_verified_at=datetime.now(timezone.utc),
        ))
        db.add(TradingAccountRecord(
            id=account_id, owner_user_id=owner_id, broker="alpaca",
            environment="paper", display_name="Paper test account",
            status="pending_verification",
        ))
    kms, verifier = FakeKMS(), FakeVerifier()
    service = CustomerBrokerCredentialService(sessions, key_manager=kms, paper_verifier=verifier)
    try:
        yield service, sessions, kms, verifier, owner_id, account_id
    finally:
        engine.dispose()
        tmp.cleanup()


def provision(service, owner_id, account_id, *, provider_id="paper-provider-001",
              api_key="PKTEST-API-KEY-001", api_secret="TEST-SECRET-KEY-001"):
    return service.provision_paper_credentials(
        owner_user_id=owner_id, trading_account_id=account_id,
        provider_account_id=provider_id, api_key_id=api_key,
        api_secret_key=api_secret,
    )


def test_provision_and_resolve_stores_only_account_bound_envelope(fixture):
    service, sessions, kms, verifier, owner_id, account_id = fixture
    result = provision(service, owner_id, account_id)
    resolved = service.resolve(trading_account_id=account_id,
                               expected_provider_account_id="paper-provider-001")
    assert result["status"] == "active"
    assert resolved.api_key_id == "PKTEST-API-KEY-001"
    assert resolved.api_secret_key == "TEST-SECRET-KEY-001"
    assert "TEST-SECRET-KEY-001" not in repr(resolved)
    assert verifier.calls == [("PKTEST-API-KEY-001", "TEST-SECRET-KEY-001", "paper-provider-001")]
    with sessions() as db:
        account = db.get(TradingAccountRecord, account_id)
        envelope = db.scalar(select(BrokerCredentialRecord).where(
            BrokerCredentialRecord.trading_account_id == account_id))
        audit = db.scalar(select(AuditEventRecord).where(
            AuditEventRecord.event_type == "broker_credential_provisioned"))
        assert account.status == "active"
        assert account.provider_account_id == "paper-provider-001"
        assert envelope.algorithm == "AES-256-GCM" and len(envelope.nonce) == 12
        assert envelope.wrapped_data_key and envelope.key_version == "kms-test-v1"
        assert b"TEST-SECRET-KEY-001" not in envelope.ciphertext
        assert b"PKTEST-API-KEY-001" not in envelope.ciphertext
        assert audit.trading_account_id == account_id
        assert "api_secret_key" not in str(audit.details)


def test_missing_kms_fails_closed_without_environment_fallback(fixture):
    _, sessions, _, verifier, owner_id, account_id = fixture
    service = CustomerBrokerCredentialService(sessions, key_manager=None, paper_verifier=verifier)
    with pytest.raises(CustomerBrokerCredentialError, match="KMS is not configured"):
        provision(service, owner_id, account_id)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(BrokerCredentialRecord)) == 0
        assert db.get(TradingAccountRecord, account_id).status == "pending_verification"


def test_wrong_owner_or_unverified_user_cannot_provision(fixture):
    service, sessions, _, _, owner_id, account_id = fixture
    with pytest.raises(CustomerBrokerCredentialError):
        provision(service, uuid.uuid4(), account_id)
    with sessions.begin() as db:
        db.get(UserRecord, owner_id).email_verified_at = None
    with pytest.raises(CustomerBrokerCredentialError):
        provision(service, owner_id, account_id)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(BrokerCredentialRecord)) == 0


def test_provider_identity_mismatch_never_activates_account(fixture):
    service, sessions, _, verifier, owner_id, account_id = fixture
    verifier.actual_provider_id = "paper-provider-001"
    with pytest.raises(CustomerBrokerCredentialError):
        provision(service, owner_id, account_id, provider_id="wrong-provider-id")
    with sessions() as db:
        assert db.get(TradingAccountRecord, account_id).status == "pending_verification"
        assert db.scalar(select(func.count()).select_from(BrokerCredentialRecord)) == 0


def test_failed_remote_paper_verification_never_persists_credentials(fixture):
    service, sessions, _, verifier, owner_id, account_id = fixture
    verifier.result = False
    with pytest.raises(CustomerBrokerCredentialError):
        provision(service, owner_id, account_id)
    with sessions() as db:
        assert db.get(TradingAccountRecord, account_id).status == "pending_verification"
        assert db.scalar(select(func.count()).select_from(BrokerCredentialRecord)) == 0


def test_resolver_rejects_ciphertext_tampering_and_cross_account_replay(fixture):
    service, sessions, _, _, owner_id, account_id = fixture
    provision(service, owner_id, account_id)
    second_account_id = uuid.uuid4()
    with sessions.begin() as db:
        db.add(TradingAccountRecord(
            id=second_account_id, owner_user_id=owner_id, broker="alpaca",
            environment="paper", provider_account_id="paper-provider-002",
            display_name="Second Paper test account", status="active",
        ))
        row = db.scalar(select(BrokerCredentialRecord).where(
            BrokerCredentialRecord.trading_account_id == account_id))
        # Simulate a database-level envelope move. AES-GCM AAD and KMS context
        # both bind the original account UUID, so account two cannot unwrap it.
        row.trading_account_id = second_account_id
    with pytest.raises(CustomerBrokerCredentialError):
        service.resolve(trading_account_id=second_account_id)


def test_resolver_rejects_deactivated_owner(fixture):
    service, sessions, _, _, owner_id, account_id = fixture
    provision(service, owner_id, account_id)
    with sessions.begin() as db:
        db.get(UserRecord, owner_id).status = "suspended"
    with pytest.raises(CustomerBrokerCredentialError):
        service.resolve(trading_account_id=account_id)


def test_revocation_removes_envelope_and_disables_resolution(fixture):
    service, sessions, _, _, owner_id, account_id = fixture
    provision(service, owner_id, account_id)
    service.revoke(owner_user_id=owner_id, trading_account_id=account_id)
    with pytest.raises(CustomerBrokerCredentialError):
        service.resolve(trading_account_id=account_id)
    with sessions() as db:
        assert db.scalar(select(BrokerCredentialRecord).where(
            BrokerCredentialRecord.trading_account_id == account_id)) is None
        assert db.get(TradingAccountRecord, account_id).status == "disconnected"


def test_credential_rotation_replaces_single_envelope_and_audits(fixture):
    service, sessions, _, _, owner_id, account_id = fixture
    first = provision(service, owner_id, account_id)
    second = provision(service, owner_id, account_id, api_key="PKTEST-API-KEY-002",
                       api_secret="TEST-SECRET-KEY-002")
    resolved = service.resolve(trading_account_id=account_id)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(BrokerCredentialRecord)) == 1
        assert db.scalar(select(func.count()).select_from(AuditEventRecord).where(
            AuditEventRecord.event_type == "broker_credential_rotated")) == 1
    assert first["credential_state"] == "provisioned"
    assert second["credential_state"] == "rotated"
    assert resolved.api_secret_key == "TEST-SECRET-KEY-002"


def test_alpaca_verifier_uses_fixed_paper_endpoint_and_denies_redirects():
    calls = []
    def fake_get(url, *, headers, timeout, allow_redirects):
        calls.append((url, headers, timeout, allow_redirects))
        return SimpleNamespace(status_code=200, json=lambda: {
            "id": "paper-provider-001", "status": "ACTIVE",
            "account_blocked": False, "trading_blocked": False,
            "trade_suspended_by_user": False,
        })
    verifier = AlpacaPaperCredentialVerifier(request_get=fake_get)
    assert verifier.verify_paper_account(
        api_key_id="PKTEST-API-KEY-001", api_secret_key="TEST-SECRET-KEY-001",
        expected_provider_account_id="paper-provider-001") is True
    assert calls[0][0] == "https://paper-api.alpaca.markets/v2/account"
    assert calls[0][3] is False


def test_alpaca_verifier_rejects_redirects_inactive_accounts_and_identity_mismatch():
    for status, payload in (
        (302, {}),
        (200, {"id": "paper-provider-001", "status": "INACTIVE",
               "account_blocked": False, "trading_blocked": False, "trade_suspended_by_user": False}),
        (200, {"id": "other-provider", "status": "ACTIVE",
               "account_blocked": False, "trading_blocked": False, "trade_suspended_by_user": False}),
        (200, {"id": "paper-provider-001", "status": "ACTIVE",
               "account_blocked": True, "trading_blocked": False, "trade_suspended_by_user": False}),
    ):
        verifier = AlpacaPaperCredentialVerifier(request_get=lambda *a, **k: SimpleNamespace(
            status_code=status, json=lambda: payload))
        with pytest.raises(CustomerBrokerCredentialError):
            verifier.verify_paper_account(
                api_key_id="PKTEST-API-KEY-001", api_secret_key="TEST-SECRET-KEY-001",
                expected_provider_account_id="paper-provider-001")


def _resolved_credential():
    from customer_broker_credentials import ResolvedAlpacaPaperCredential
    return ResolvedAlpacaPaperCredential(
        trading_account_id=uuid.uuid4(),
        provider_account_id="paper-provider-001",
        api_key_id="PKTEST-API-KEY-001",
        api_secret_key="TEST-SECRET-KEY-001",
    )


def test_read_only_adapter_pins_paper_origin_and_has_no_mutation_methods():
    from customer_broker_credentials import CustomerAlpacaPaperReadOnlyBroker
    calls = []
    def fake_get(url, *, headers, params, timeout, allow_redirects):
        calls.append((url, headers, params, timeout, allow_redirects))
        payload = {
            "id": "paper-provider-001", "status": "ACTIVE",
            "account_blocked": False, "trading_blocked": False,
            "trade_suspended_by_user": False, "equity": "10000", "cash": "5000",
        }
        return SimpleNamespace(status_code=200, json=lambda: payload)
    broker = CustomerAlpacaPaperReadOnlyBroker(_resolved_credential(), request_get=fake_get)
    assert broker.account()["id"] == "paper-provider-001"
    assert calls[0][0] == "https://paper-api.alpaca.markets/v2/account"
    assert calls[0][1]["APCA-API-KEY-ID"] == "PKTEST-API-KEY-001"
    assert calls[0][4] is False
    assert not hasattr(broker, "submit_order")
    assert not hasattr(broker, "cancel_order")
    assert not hasattr(broker, "replace_order")


def test_read_only_adapter_rejects_account_identity_change_and_redirect():
    from customer_broker_credentials import CustomerAlpacaPaperReadOnlyBroker
    for status, payload in (
        (200, {"id": "another-account", "status": "ACTIVE",
               "account_blocked": False, "trading_blocked": False, "trade_suspended_by_user": False}),
        (302, {}),
    ):
        broker = CustomerAlpacaPaperReadOnlyBroker(
            _resolved_credential(), request_get=lambda *a, **k: SimpleNamespace(
                status_code=status, json=lambda: payload))
        with pytest.raises(CustomerBrokerCredentialError):
            broker.account()


def test_read_only_adapter_paginates_orders_with_account_scoped_headers():
    from customer_broker_credentials import CustomerAlpacaPaperReadOnlyBroker
    calls = []
    def fake_get(url, *, headers, params, timeout, allow_redirects):
        calls.append((url, params))
        if params.get("page_token") is None:
            page = [{"id": f"order-{i}"} for i in range(500)]
        else:
            page = [{"id": "order-500"}]
        return SimpleNamespace(status_code=200, json=lambda: page)
    broker = CustomerAlpacaPaperReadOnlyBroker(_resolved_credential(), request_get=fake_get)
    orders = broker.orders(limit=501)
    assert len(orders) == 501
    assert calls[0][1]["limit"] == 500
    assert calls[1][1]["page_token"] == "order-499"


def test_read_only_adapter_rejects_malformed_fills_and_nonprogressing_pages():
    from customer_broker_credentials import CustomerAlpacaPaperReadOnlyBroker
    broker = CustomerAlpacaPaperReadOnlyBroker(
        _resolved_credential(), request_get=lambda *a, **k: SimpleNamespace(
            status_code=200, json=lambda: [{"id": "fill-1"}]))
    with pytest.raises(CustomerBrokerCredentialError):
        broker.fills(pages=1)
    broker = CustomerAlpacaPaperReadOnlyBroker(
        _resolved_credential(), request_get=lambda *a, **k: SimpleNamespace(
            status_code=200, json=lambda: [{
                "id": "fill-1", "order_id": "order-1", "symbol": "AAPL",
                "side": "buy", "qty": "1", "price": "100", "transaction_time": "2026-12-14T20:00:00Z"
            }]))
    fills = broker.fills(pages=10)
    assert fills[0]["id"] == "fill-1"
    assert fills[0]["time"] == "2026-12-14T20:00:00Z"


def test_read_only_adapter_paginates_fills_with_last_activity_id_as_page_token():
    from customer_broker_credentials import CustomerAlpacaPaperReadOnlyBroker

    calls = []

    def activity(index):
        return {
            "id": f"20261214200100000::{index:08d}",
            "order_id": "order-1", "symbol": "AAPL", "side": "buy",
            "qty": "1", "price": "100.00",
            "transaction_time": "2026-12-14T20:01:00Z",
        }

    first_page = [activity(i) for i in range(100)]
    second_page = [activity(100)]

    def fake_get(url, *, headers, params, timeout, allow_redirects):
        calls.append((url, params, allow_redirects))
        page = first_page if params.get("page_token") is None else second_page
        return SimpleNamespace(status_code=200, json=lambda: page)

    broker = CustomerAlpacaPaperReadOnlyBroker(_resolved_credential(), request_get=fake_get)
    fills = broker.fills(pages=3)
    assert len(fills) == 101
    assert fills[0]["id"] == first_page[0]["id"]
    assert fills[-1]["id"] == second_page[0]["id"]
    assert calls[0][0] == "https://paper-api.alpaca.markets/v2/account/activities/FILL"
    assert calls[0][1] == {"direction": "desc", "page_size": 100}
    assert calls[1][1]["page_token"] == first_page[-1]["id"]
    assert calls[0][2] is False and calls[1][2] is False


class RotatingFakeKMS:
    """Offline KMS contract double retaining old wrapped-key versions."""

    def __init__(self):
        self.active_version = "kms-test-v1"
        self.keys = {}
        self.decrypt_versions = []
        self.fail_generate = False
        self.fail_decrypt = False

    def generate_data_key(self, *, encryption_context):
        if self.fail_generate:
            raise RuntimeError("provider-internal-secret-detail")
        key = os.urandom(32)
        wrapped = os.urandom(32)
        version = self.active_version
        self.keys[wrapped] = (key, dict(encryption_context), version)
        return key, wrapped, version

    def decrypt_data_key(self, *, wrapped_data_key, key_version, encryption_context):
        self.decrypt_versions.append(key_version)
        if self.fail_decrypt:
            raise RuntimeError("provider-internal-secret-detail")
        key, context, version = self.keys[wrapped_data_key]
        if context != dict(encryption_context) or version != key_version:
            raise ValueError("context or key version mismatch")
        return key


def test_kms_key_version_rotation_reads_legacy_envelope_and_writes_new_version(fixture):
    _, sessions, _, verifier, owner_id, account_id = fixture
    kms = RotatingFakeKMS()
    service = CustomerBrokerCredentialService(sessions, key_manager=kms, paper_verifier=verifier)

    first = provision(service, owner_id, account_id)
    assert first["credential_state"] == "provisioned"

    # Change the active KMS version. Existing envelopes remain readable
    # because each record carries the exact wrapped-key version.
    kms.active_version = "kms-test-v2"
    legacy = service.resolve(trading_account_id=account_id)
    assert legacy.api_secret_key == "TEST-SECRET-KEY-001"
    assert kms.decrypt_versions[-1] == "kms-test-v1"

    second = provision(
        service, owner_id, account_id,
        api_key="PKTEST-API-KEY-002", api_secret="TEST-SECRET-KEY-002",
    )
    current = service.resolve(trading_account_id=account_id)
    assert second["credential_state"] == "rotated"
    assert current.api_secret_key == "TEST-SECRET-KEY-002"
    assert kms.decrypt_versions[-1] == "kms-test-v2"

    with sessions() as db:
        row = db.scalar(select(BrokerCredentialRecord).where(
            BrokerCredentialRecord.trading_account_id == account_id))
        assert row.key_version == "kms-test-v2"
        assert db.scalar(select(func.count()).select_from(BrokerCredentialRecord)) == 1


def test_kms_generate_failure_is_redacted_and_never_persists_envelope(fixture):
    _, sessions, _, verifier, owner_id, account_id = fixture
    kms = RotatingFakeKMS()
    kms.fail_generate = True
    service = CustomerBrokerCredentialService(sessions, key_manager=kms, paper_verifier=verifier)

    with pytest.raises(CustomerBrokerCredentialError) as exc:
        provision(service, owner_id, account_id)
    assert "provider-internal-secret-detail" not in str(exc.value)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(BrokerCredentialRecord)) == 0
        assert db.get(TradingAccountRecord, account_id).status == "pending_verification"


def test_kms_decrypt_failure_is_redacted_and_fails_closed(fixture):
    _, sessions, _, verifier, owner_id, account_id = fixture
    kms = RotatingFakeKMS()
    service = CustomerBrokerCredentialService(sessions, key_manager=kms, paper_verifier=verifier)
    provision(service, owner_id, account_id)
    kms.fail_decrypt = True

    with pytest.raises(CustomerBrokerCredentialError) as exc:
        service.resolve(trading_account_id=account_id)
    assert "provider-internal-secret-detail" not in str(exc.value)
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(BrokerCredentialRecord)) == 1
        assert db.get(TradingAccountRecord, account_id).status == "active"
