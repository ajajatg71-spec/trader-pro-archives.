import base64
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers.operator import create_operator_router


class Repo:
    def reserve_operator_auth_attempt(self, key, *, now, limit, window_seconds):
        return True

    def consume_operator_totp_counter(self, counter):
        return True

    def get_system_safety_state(self):
        return {"status": "READY"}

    def transition_system_safety_state(self, **kwargs):
        return {"status": kwargs["status"]}


def test_failed_operator_auth_history_never_records_raw_client_ip():
    history = Mock()
    app = FastAPI()
    app.include_router(create_operator_router(
        repository=Repo(),
        operator_password="a-very-long-operator-secret-123",
        operator_totp_secret="JBSWY3DPEHPK3PXP",
        totp_verifier=lambda *_: False,
        totp_counter_verifier=lambda *_: None,
        history_writer=history,
        client_ip=lambda request: "198.51.100.77",
    ))
    client = TestClient(app, base_url="https://testserver")
    raw = base64.b64encode(b"operator:a-very-long-operator-secret-123").decode()
    response = client.get(
        "/api/operator/system-safety",
        headers={"Authorization": f"Basic {raw}", "x-operator-totp": "000000"},
    )

    assert response.status_code == 401
    history.assert_called_once_with("operator_auth", "Accès opérateur refusé")
    assert "198.51.100.77" not in repr(history.call_args)
