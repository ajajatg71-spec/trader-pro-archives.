"""Two-tenant HTTP isolation test using real PostgreSQL customer RLS role."""
from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete

from customer_runtime import build_customer_runtime_session_factory
from customer_sessions import CUSTOMER_API_COOKIE
from db.models import HypothesisFamilyRecord, TradingAccountRecord, UserRecord, UserSessionRecord
from db.session import build_engine, build_session_factory
from customer_rls import set_customer_rls_context
from db.owned_hypothesis_registry import OwnedHypothesisRegistry
from routers.customer_api_v1 import create_customer_api_v1_router
from session_store import create_session


ORIGIN = "https://customer.example.test"


def main() -> int:
    admin_url = os.environ["DATABASE_URL"]
    customer_url = os.environ["TRADER_CUSTOMER_DATABASE_URL"]
    admin_engine = build_engine(admin_url)
    admin_factory = build_session_factory(admin_engine)
    customer_engine, customer_factory = build_customer_runtime_session_factory(customer_url)

    user_ids = [uuid.uuid4(), uuid.uuid4()]
    account_ids = [uuid.uuid4(), uuid.uuid4()]
    tokens: list[str] = []
    emails = [f"r120-tenant-{user_ids[0]}@example.test", f"r120-tenant-{user_ids[1]}@example.test"]

    try:
        with admin_factory.begin() as db:
            users = []
            for user_id, email in zip(user_ids, emails):
                user = UserRecord(
                    id=user_id,
                    email_normalized=email,
                    password_hash="test-only-not-used",
                    status="active",
                    email_verified_at=datetime.now(timezone.utc),
                )
                db.add(user)
                users.append(user)
            db.flush()

            for index, (user_id, account_id) in enumerate(zip(user_ids, account_ids), start=1):
                db.add(TradingAccountRecord(
                    id=account_id,
                    owner_user_id=user_id,
                    broker="alpaca",
                    environment="paper",
                    display_name=f"R120 Tenant {index}",
                    status="active",
                    is_default=True,
                ))
            db.flush()
            for user in users:
                tokens.append(create_session(db, user=user))

        registry = OwnedHypothesisRegistry(
            customer_factory,
            session_initializer=lambda db, owner_id: set_customer_rls_context(db, user_id=owner_id),
        )
        for index, user_id in enumerate(user_ids, start=1):
            registry.preregister(
                owner_user_id=user_id,
                study=f"r120-tenant-isolation-{index}-{user_id}",
                universe=["SPY"],
                hypotheses=[f"tenant-{index}-private-hypothesis"],
                protocol_version="r120-isolation-test-v1",
                metadata={"ci_test": True},
            )

        router = create_customer_api_v1_router(
            session_factory=customer_factory,
            auth_session_factory=admin_factory,
            customer_origin=ORIGIN,
            reserve_api_attempt=lambda *args, **kwargs: True,
            client_ip=lambda request: request.client.host if request.client else "127.0.0.1",
        )
        app = FastAPI()
        app.include_router(router)

        for index in range(2):
            own_account = str(account_ids[index])
            other_account = str(account_ids[1 - index])
            with TestClient(app, base_url=ORIGIN) as client:
                client.cookies.set(
                    CUSTOMER_API_COOKIE,
                    tokens[index],
                    domain="customer.example.test",
                    path="/api/customer",
                )

                listed = client.get("/api/customer/v1/accounts")
                if listed.status_code != 200:
                    raise RuntimeError(f"Tenant {index + 1} account list failed: HTTP {listed.status_code}")
                visible_ids = {row["id"] for row in listed.json()["items"]}
                if visible_ids != {own_account}:
                    raise RuntimeError(f"Tenant {index + 1} saw an unexpected account set: {visible_ids}")

                own_detail = client.get(f"/api/customer/v1/accounts/{own_account}")
                if own_detail.status_code != 200 or own_detail.json()["id"] != own_account:
                    raise RuntimeError(f"Tenant {index + 1} could not read its own account")

                cross_detail = client.get(f"/api/customer/v1/accounts/{other_account}")
                if cross_detail.status_code != 404:
                    raise RuntimeError(f"Tenant {index + 1} cross-tenant account probe returned HTTP {cross_detail.status_code}")

                own_orders = client.get(f"/api/customer/v1/accounts/{own_account}/orders")
                if own_orders.status_code != 200 or own_orders.json()["items"]:
                    raise RuntimeError(f"Tenant {index + 1} own order read failed")

                cross_orders = client.get(f"/api/customer/v1/accounts/{other_account}/orders")
                if cross_orders.status_code != 404:
                    raise RuntimeError(f"Tenant {index + 1} cross-tenant order probe returned HTTP {cross_orders.status_code}")

                research = client.get("/api/customer/v1/research/families")
                if research.status_code != 200:
                    raise RuntimeError(f"Tenant {index + 1} research list failed: HTTP {research.status_code}")
                studies = {item["study"] for item in research.json()["items"]}
                expected_study = f"r120-tenant-isolation-{index + 1}-{user_ids[index]}"
                if studies != {expected_study}:
                    raise RuntimeError(f"Tenant {index + 1} saw another tenant's research data: {studies}")

        print(
            "R120 two-tenant HTTP isolation passed: each authenticated tenant sees only its own "
            "Alpaca Paper account and research family; cross-tenant account/order IDs return 404."
        )
        return 0
    finally:
        try:
            with admin_factory.begin() as db:
                # Remove owner-scoped rows before users: the owner FK is RESTRICT by design.
                db.execute(delete(HypothesisFamilyRecord).where(HypothesisFamilyRecord.owner_user_id.in_(user_ids)))
                db.execute(delete(UserSessionRecord).where(UserSessionRecord.user_id.in_(user_ids)))
                db.execute(delete(TradingAccountRecord).where(TradingAccountRecord.id.in_(account_ids)))
                db.execute(delete(UserRecord).where(UserRecord.id.in_(user_ids)))
        finally:
            customer_engine.dispose()
            admin_engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
