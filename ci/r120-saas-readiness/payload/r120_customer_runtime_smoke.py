"""Exercise the opt-in deployment preflight, real customer SQL role and API router composition."""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from customer_deployment import get_customer_api_deployment_settings
from customer_runtime import build_customer_runtime_session_factory
from db.session import build_engine, build_session_factory
from fastapi import FastAPI
from fastapi.testclient import TestClient
from routers.customer_api_v1 import create_customer_api_v1_router


def main() -> int:
    settings = get_customer_api_deployment_settings(os.environ)
    if settings is None:
        raise SystemExit("The opt-in smoke test requires TRADER_CUSTOMER_API_ENABLED=true")

    engine, session_factory = build_customer_runtime_session_factory(settings.database_url)
    auth_engine = build_engine(os.environ["DATABASE_URL"])
    auth_session_factory = build_session_factory(auth_engine)
    try:
        router = create_customer_api_v1_router(
            session_factory=session_factory,
            auth_session_factory=auth_session_factory,
            customer_origin=settings.customer_origin,
            reserve_api_attempt=lambda *args, **kwargs: True,
            client_ip=lambda request: request.client.host if request.client else "127.0.0.1",
        )
        routes = {
            (route.path, method)
            for route in router.routes
            for method in (route.methods or ())
        }
        expected_routes = {
            ("/api/customer/v1/accounts", "GET"),
            ("/api/customer/v1/accounts/{account_id}", "GET"),
            ("/api/customer/v1/accounts/{account_id}/orders", "GET"),
            ("/api/customer/v1/accounts/{account_id}/positions", "GET"),
            ("/api/customer/v1/accounts/{account_id}/equity-history", "GET"),
            ("/api/customer/v1/research/families", "GET"),
            ("/api/customer/v1/research/families", "POST"),
        }
        if routes != expected_routes:
            raise RuntimeError(
                "Customer API routes differ from the read-only Paper + private research allowlist"
            )
        app = FastAPI()
        app.include_router(router)
        with TestClient(app, base_url=settings.customer_origin) as client:
            unauthenticated = client.get("/api/customer/v1/accounts")
        if unauthenticated.status_code != 401:
            raise RuntimeError("Customer HTTP boundary did not reject an unauthenticated request")
        print(
            "R120 opt-in smoke passed: real restricted PostgreSQL role, FORCE RLS/grants preflight, "
            "customer API router constructed, account routes read-only and HTTP authentication enforced."
        )
        return 0
    finally:
        auth_engine.dispose()
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
