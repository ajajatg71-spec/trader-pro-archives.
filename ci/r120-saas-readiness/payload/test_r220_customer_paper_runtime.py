from __future__ import annotations

import sys
import types

import pytest

from customer_broker_credentials import CustomerBrokerCredentialService
from customer_paper_runtime import (
    build_customer_paper_control_services,
    build_readonly_sync_service,
)
from customer_paper_sync import CustomerPaperReadOnlySyncService
from customer_paper_sync_queue import CustomerPaperSyncDispatcher


class FakeKeyManager:
    def generate_data_key(self, *, encryption_context):
        raise AssertionError("KMS operation must not run while constructing services")

    def decrypt_data_key(self, *, wrapped_data_key, key_version, encryption_context):
        raise AssertionError("KMS operation must not run while constructing services")


def install_factory(monkeypatch, *, result=None, failure=None):
    module = types.ModuleType("r220_test_kms_adapter")
    calls = []

    def create_key_manager(*, env):
        calls.append(env)
        if failure is not None:
            raise failure
        return FakeKeyManager() if result is None else result

    module.create_key_manager = create_key_manager
    monkeypatch.setitem(sys.modules, module.__name__, module)
    return calls


def test_control_services_require_explicit_kms_factory_even_with_legacy_alpaca_env():
    with pytest.raises(RuntimeError, match="KMS factory is not configured"):
        build_customer_paper_control_services(
            session_factory=object(),
            env={"APCA_API_KEY_ID": "legacy-paper-key", "APCA_API_SECRET_KEY": "legacy-paper-secret"},
        )


def test_control_services_build_only_with_valid_injected_kms(monkeypatch):
    env = {
        "TRADER_CUSTOMER_PAPER_KEY_MANAGER_FACTORY": "r220_test_kms_adapter:create_key_manager",
        "TRADER_CUSTOMER_PAPER_KMS_REGION": "eu-west-1",
        "APCA_API_KEY_ID": "must-not-cross-the-KMS-factory-boundary",
        "DATABASE_URL": "must-not-cross-the-KMS-factory-boundary",
    }
    calls = install_factory(monkeypatch)
    credential_service, dispatcher = build_customer_paper_control_services(
        session_factory=object(), env=env,
    )
    assert isinstance(credential_service, CustomerBrokerCredentialService)
    assert isinstance(dispatcher, CustomerPaperSyncDispatcher)
    assert credential_service.key_manager.__class__ is FakeKeyManager
    assert len(calls) == 1
    assert dict(calls[0]) == {"TRADER_CUSTOMER_PAPER_KMS_REGION": "eu-west-1"}
    with pytest.raises(TypeError):
        calls[0]["TRADER_CUSTOMER_PAPER_KMS_REGION"] = "changed"


def test_worker_factory_returns_read_only_sync_service(monkeypatch):
    env = {"TRADER_CUSTOMER_PAPER_KEY_MANAGER_FACTORY": "r220_test_kms_adapter:create_key_manager"}
    install_factory(monkeypatch)
    service = build_readonly_sync_service(control_session_factory=object(), env=env)
    assert isinstance(service, CustomerPaperReadOnlySyncService)
    assert isinstance(service.credential_service, CustomerBrokerCredentialService)
    assert service.credential_service.key_manager.__class__ is FakeKeyManager


@pytest.mark.parametrize("bad_spec", ["", "not-a-reference", "module.factory", "module:factory;evil"])
def test_invalid_kms_factory_reference_fails_closed(monkeypatch, bad_spec):
    with pytest.raises(RuntimeError, match="KMS factory is not configured"):
        build_readonly_sync_service(
            control_session_factory=object(),
            env={"TRADER_CUSTOMER_PAPER_KEY_MANAGER_FACTORY": bad_spec},
        )


def test_kms_factory_errors_are_redacted(monkeypatch):
    install_factory(monkeypatch, failure=RuntimeError("SECRET_MATERIAL_SHOULD_NOT_ESCAPE"))
    with pytest.raises(RuntimeError, match="KMS adapter is unavailable") as exc:
        build_readonly_sync_service(
            control_session_factory=object(),
            env={"TRADER_CUSTOMER_PAPER_KEY_MANAGER_FACTORY": "r220_test_kms_adapter:create_key_manager"},
        )
    assert "SECRET_MATERIAL_SHOULD_NOT_ESCAPE" not in str(exc.value)


class InvalidKeyManager:
    pass


def test_incompatible_kms_adapter_fails_closed(monkeypatch):
    install_factory(monkeypatch, result=InvalidKeyManager())
    with pytest.raises(RuntimeError, match="KMS adapter is unavailable"):
        build_customer_paper_control_services(
            session_factory=object(),
            env={"TRADER_CUSTOMER_PAPER_KEY_MANAGER_FACTORY": "r220_test_kms_adapter:create_key_manager"},
        )


def test_missing_session_factory_fails_closed_before_loading_kms(monkeypatch):
    with pytest.raises(ValueError, match="control-plane session factory"):
        build_readonly_sync_service(
            control_session_factory=None,
            env={},
        )


def test_app_paper_integration_is_opt_in_and_requires_isolated_customer_api():
    from pathlib import Path

    app_source = (Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8")
    assert 'os.getenv("TRADER_CUSTOMER_PAPER_SERVICES_ENABLED", "false")' in app_source
    assert "if CUSTOMER_PAPER_SERVICES_ENABLED and not CUSTOMER_API_ENABLED:" in app_source
    assert '"paper_credential_service": paper_credential_service' in app_source
    assert '"paper_sync_dispatcher": paper_sync_dispatcher' in app_source
    assert "**paper_service_kwargs" in app_source


def test_customer_compose_paper_services_default_disabled():
    from pathlib import Path

    compose = (Path(__file__).resolve().parents[1] / "compose.yaml").read_text(encoding="utf-8")
    customer_app = compose.split("  customer_app:\n", 1)[1].split("  customer_email_worker:\n", 1)[0]
    assert "TRADER_CUSTOMER_PAPER_SERVICES_ENABLED: ${TRADER_CUSTOMER_PAPER_SERVICES_ENABLED:-false}" in customer_app
    assert "TRADER_CUSTOMER_PAPER_KEY_MANAGER_FACTORY: ${TRADER_CUSTOMER_PAPER_KEY_MANAGER_FACTORY:-}" in customer_app
    # R221 adds a worker, but it must remain explicitly profile-gated and
    # isolated from the app/admin DSN and global Alpaca credentials.
    assert "  customer_paper_worker:\\n" in compose
    paper_worker = compose.split("  customer_paper_worker:\\n", 1)[1].split("\\n  customer_email_worker:\\n", 1)[0]
    assert "      - paper-sync-worker" in paper_worker
    assert 'command: ["python", "scripts/run_customer_paper_sync_worker.py"]' in paper_worker
    assert "TRADER_CUSTOMER_PAPER_WORKER_DATABASE_URL:" in paper_worker
    assert "TRADER_CUSTOMER_PAPER_CONTROL_DATABASE_URL:" in paper_worker
    assert "\\n      DATABASE_URL:" not in paper_worker
    assert "APCA_API_KEY_ID" not in paper_worker
    assert "APCA_API_SECRET_KEY" not in paper_worker
    assert "TRADER_CUSTOMER_PAPER_KEY_MANAGER_FACTORY:" in paper_worker
    assert "TRADER_CUSTOMER_PAPER_KMS_CONFIG_JSON:" in paper_worker
    assert "    read_only: true" in paper_worker
    assert "      - ALL" in paper_worker
    assert "no-new-privileges:true" in paper_worker
