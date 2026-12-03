"""Transactional SQLAlchemy persistence for restartable research portfolio state."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from uuid import UUID
from sqlalchemy import (JSON, DateTime, Integer, MetaData, String, Table, Column, Uuid,
                        select, insert, update)
from sqlalchemy.exc import IntegrityError

metadata = MetaData()
continuous_portfolio_states = Table(
    "research_continuous_portfolio_states", metadata,
    Column("owner_user_id", Uuid(as_uuid=True), primary_key=True),
    Column("trading_account_id", Uuid(as_uuid=True), primary_key=True),
    Column("portfolio_id", String(160), primary_key=True),
    Column("revision", Integer, nullable=False),
    Column("last_index", Integer, nullable=False),
    Column("state_hash", String(64), nullable=False),
    Column("payload", JSON, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)


class CheckpointConflict(RuntimeError):
    pass


class ContinuousPortfolioRepository:
    """Atomic compare-and-swap state store; no database is opened implicitly."""
    def __init__(self, engine):
        self.engine = engine

    @staticmethod
    def _canonical(payload):
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return raw, sha256(raw.encode("utf-8")).hexdigest()

    def create_schema_for_tests(self):
        """Explicit test helper only; production schema is installed by Alembic."""
        metadata.create_all(self.engine)

    @staticmethod
    def _tenant_ids(owner_user_id, trading_account_id):
        try:
            return UUID(str(owner_user_id)), UUID(str(trading_account_id))
        except (TypeError, ValueError, AttributeError) as exc:
            raise ValueError("owner_user_id and trading_account_id must be UUIDs") from exc

    def load(self, owner_user_id: str, trading_account_id: str, portfolio_id: str):
        owner_id, account_id = self._tenant_ids(owner_user_id, trading_account_id)
        with self.engine.connect() as conn:
            row = conn.execute(select(continuous_portfolio_states).where(
                continuous_portfolio_states.c.owner_user_id == owner_id,
                continuous_portfolio_states.c.trading_account_id == account_id,
                continuous_portfolio_states.c.portfolio_id == portfolio_id)).mappings().first()
        if row is None:
            return None
        return {"owner_user_id": str(row["owner_user_id"]), "trading_account_id": str(row["trading_account_id"]),
                "portfolio_id": row["portfolio_id"], "revision": row["revision"],
                "last_index": row["last_index"], "state_hash": row["state_hash"],
                "payload": row["payload"], "updated_at": row["updated_at"]}

    def save(self, owner_user_id: str, trading_account_id: str, portfolio_id: str,
             payload: dict, *, expected_revision: int | None = None):
        owner_id, account_id = self._tenant_ids(owner_user_id, trading_account_id)
        if not isinstance(portfolio_id, str) or not portfolio_id.strip() or len(portfolio_id) > 160:
            raise ValueError("portfolio_id must be a non-empty string <= 160 chars")
        if not isinstance(payload, dict) or payload.get("schema") != "trader-pro-continuous-engine/v1":
            raise ValueError("unsupported engine checkpoint payload")
        ledger = payload.get("ledger")
        if not isinstance(ledger, dict) or isinstance(ledger.get("last_index"), bool) or not isinstance(ledger.get("last_index"), int):
            raise ValueError("checkpoint ledger cursor is invalid")
        _, digest = self._canonical(payload)
        now = datetime.now(timezone.utc)
        table = continuous_portfolio_states
        with self.engine.begin() as conn:
            stmt = select(table).where(table.c.owner_user_id == owner_id,
                table.c.trading_account_id == account_id, table.c.portfolio_id == portfolio_id)
            if conn.dialect.name == "postgresql":
                stmt = stmt.with_for_update()
            current = conn.execute(stmt).mappings().first()
            if current is None:
                if expected_revision not in (None, 0):
                    raise CheckpointConflict("checkpoint does not exist at expected revision")
                try:
                    conn.execute(insert(table).values(owner_user_id=owner_id, trading_account_id=account_id,
                        portfolio_id=portfolio_id, revision=1,
                        last_index=ledger["last_index"], state_hash=digest, payload=payload, updated_at=now))
                except IntegrityError as exc:
                    raise CheckpointConflict("concurrent checkpoint creation") from exc
                return {"revision": 1, "last_index": ledger["last_index"], "state_hash": digest, "idempotent": False}
            if expected_revision is not None and current["revision"] != expected_revision:
                raise CheckpointConflict("checkpoint revision changed concurrently")
            if digest == current["state_hash"]:
                return {"revision": current["revision"], "last_index": current["last_index"],
                        "state_hash": digest, "idempotent": True}
            if ledger["last_index"] < current["last_index"]:
                raise CheckpointConflict("checkpoint cursor cannot move backwards")
            if ledger["last_index"] == current["last_index"]:
                raise CheckpointConflict("different state cannot replace the same decision cursor")
            revision = current["revision"] + 1
            result = conn.execute(update(table).where(
                table.c.owner_user_id == owner_id,
                table.c.trading_account_id == account_id,
                table.c.portfolio_id == portfolio_id,
                table.c.revision == current["revision"],
            ).values(revision=revision, last_index=ledger["last_index"], state_hash=digest,
                     payload=payload, updated_at=now))
            if result.rowcount != 1:
                raise CheckpointConflict("checkpoint compare-and-swap failed")
            return {"revision": revision, "last_index": ledger["last_index"],
                    "state_hash": digest, "idempotent": False}
