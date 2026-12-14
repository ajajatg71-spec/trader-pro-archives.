"""Account-scoped, read-only Paper data ingestion for the customer frontend.

This path never calls the legacy global broker or any broker mutation endpoint.
Snapshots and order history are committed atomically only after every remote
response has passed validation and the persisted Paper account identity matches.
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select

from customer_broker_credentials import (
    CustomerAlpacaPaperReadOnlyBroker,
    CustomerBrokerCredentialError,
    CustomerBrokerCredentialService,
)
from db.models import (
    AccountSnapshotRecord,
    AuditEventRecord,
    OrderRecord,
    PositionSnapshotRecord,
    TradingAccountRecord,
    UserRecord,
)
from services.order_lifecycle import evaluate_transition


class CustomerPaperSyncError(RuntimeError):
    """Customer Paper data could not be read or committed safely."""


_ALLOWED_ORDER_STATUSES = frozenset({
    "accepted", "accepted_for_bidding", "new", "pending_new", "partially_filled",
    "filled", "done_for_day", "canceled", "cancelled", "expired", "replaced",
    "pending_cancel", "pending_replace", "stopped", "suspended", "calculated",
    "held", "rejected",
})


def _decimal(value: Any, *, field: str, positive: bool = False, nonnegative: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise CustomerPaperSyncError(f"Invalid Paper {field}") from None
    if not result.is_finite() or (positive and result <= 0) or (nonnegative and result < 0):
        raise CustomerPaperSyncError(f"Invalid Paper {field}")
    return result


def _aware_datetime(value: Any, *, field: str) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError, OverflowError):
        raise CustomerPaperSyncError(f"Invalid Paper {field}") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise CustomerPaperSyncError(f"Paper {field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _local_customer_order_id(account_id: uuid.UUID, provider_order_id: str) -> str:
    # The legacy table has a globally unique client_order_id. A deterministic,
    # account-namespaced opaque key avoids cross-tenant collisions without
    # persisting or exposing a broker-provided client_order_id.
    raw = account_id.bytes + b"\x00" + provider_order_id.encode("utf-8")
    return "customer-paper-" + hashlib.sha256(raw).hexdigest()


class CustomerPaperReadOnlySyncService:
    """Synchronize one explicitly identified customer Paper account."""

    def __init__(self, *, session_factory,
                 credential_service: CustomerBrokerCredentialService,
                 request_get=None, order_limit: int = 10000):
        if not isinstance(order_limit, int) or isinstance(order_limit, bool) or not 1 <= order_limit <= 10000:
            raise ValueError("Invalid customer Paper sync order limit")
        self.session_factory = session_factory
        self.credential_service = credential_service
        self.request_get = request_get
        self.order_limit = order_limit

    def sync_account(self, *, trading_account_id: uuid.UUID) -> dict[str, Any]:
        if not isinstance(trading_account_id, uuid.UUID):
            raise CustomerPaperSyncError("Customer account UUID required")
        try:
            credential = self.credential_service.resolve(trading_account_id=trading_account_id)
            broker = CustomerAlpacaPaperReadOnlyBroker(credential, request_get=self.request_get)
            remote_account = broker.account()
            positions = broker.positions()
            orders = broker.orders(status="all", limit=self.order_limit)
        except CustomerBrokerCredentialError:
            raise
        except Exception as exc:
            raise CustomerPaperSyncError(f"Customer Paper read failed ({type(exc).__name__})") from exc

        if len(orders) >= self.order_limit:
            raise CustomerPaperSyncError("Customer Paper order history may be truncated; no snapshot committed")
        if not isinstance(remote_account, dict) or not isinstance(positions, list) or not isinstance(orders, list):
            raise CustomerPaperSyncError("Customer Paper snapshot shape is invalid")
        provider_account_id = str(remote_account.get("id") or "").strip()
        if provider_account_id != credential.provider_account_id:
            raise CustomerPaperSyncError("Customer Paper provider account identity mismatch")

        captured_at = datetime.now(timezone.utc)
        equity = _decimal(remote_account.get("equity"), field="equity", nonnegative=True)
        cash = _decimal(remote_account.get("cash"), field="cash", nonnegative=True)
        bp_raw = remote_account.get("buying_power")
        buying_power = _decimal(bp_raw, field="buying_power", nonnegative=True) if bp_raw not in (None, "") else None

        normalized_positions: list[tuple[str, Decimal, Decimal, Decimal | None, Decimal | None]] = []
        for item in positions:
            if not isinstance(item, dict):
                raise CustomerPaperSyncError("Customer Paper position is malformed")
            symbol = str(item.get("symbol") or "").strip().upper()
            qty = _decimal(item.get("qty"), field="position quantity")
            market_value = _decimal(item.get("market_value"), field="position market value")
            avg = _decimal(item.get("avg_entry_price"), field="average entry price", positive=True) if item.get("avg_entry_price") not in (None, "") else None
            upl = _decimal(item.get("unrealized_pl"), field="unrealized P/L") if item.get("unrealized_pl") not in (None, "") else None
            if not symbol or len(symbol) > 16 or qty == 0:
                raise CustomerPaperSyncError("Customer Paper position identity/quantity is invalid")
            normalized_positions.append((symbol, qty, market_value, avg, upl))

        normalized_orders: list[dict[str, Any]] = []
        seen_provider_order_ids: set[str] = set()
        for item in orders:
            if not isinstance(item, dict):
                raise CustomerPaperSyncError("Customer Paper order is malformed")
            provider_order_id = str(item.get("id") or "").strip()
            symbol = str(item.get("symbol") or "").strip().upper()
            side = str(item.get("side") or "").strip().lower()
            status = str(item.get("status") or "").strip().lower()
            if (not provider_order_id or len(provider_order_id) > 128
                    or not symbol or len(symbol) > 16 or side not in {"buy", "sell"}
                    or status not in _ALLOWED_ORDER_STATUSES
                    or provider_order_id in seen_provider_order_ids):
                raise CustomerPaperSyncError("Customer Paper order identity/status is invalid")
            seen_provider_order_ids.add(provider_order_id)
            quantity_raw = item.get("qty")
            notional_raw = item.get("notional")
            quantity = _decimal(quantity_raw, field="order quantity", positive=True) if quantity_raw not in (None, "") else None
            notional = _decimal(notional_raw, field="order notional", positive=True) if notional_raw not in (None, "") else None
            if quantity is None and notional is None:
                raise CustomerPaperSyncError("Customer Paper order has neither quantity nor notional")
            submitted_at = _aware_datetime(item.get("submitted_at") or item.get("created_at"), field="order timestamp")
            normalized_orders.append({
                "provider_order_id": provider_order_id,
                "client_order_id": _local_customer_order_id(trading_account_id, provider_order_id),
                "symbol": symbol, "side": side, "status": "canceled" if status == "cancelled" else status,
                "quantity": quantity, "notional": notional, "submitted_at": submitted_at,
            })

        try:
            with self.session_factory.begin() as session:
                account = session.scalar(select(TradingAccountRecord).where(
                    TradingAccountRecord.id == trading_account_id).with_for_update())
                owner = session.get(UserRecord, account.owner_user_id) if account is not None else None
                if (account is None or account.status != "active" or account.broker != "alpaca"
                        or account.environment != "paper" or account.provider_account_id != provider_account_id
                        or owner is None or owner.status != "active" or owner.email_verified_at is None):
                    raise CustomerPaperSyncError("Customer Paper account changed during synchronization")

                # The account and position snapshots plus order projection form one transaction.
                session.add(AccountSnapshotRecord(
                    trading_account_id=trading_account_id, captured_at=captured_at,
                    equity=equity, cash=cash, buying_power=buying_power, source="paper"))
                for symbol, qty, market_value, avg, upl in normalized_positions:
                    session.add(PositionSnapshotRecord(
                        trading_account_id=trading_account_id, captured_at=captured_at,
                        symbol=symbol, quantity=qty, market_value=market_value,
                        average_entry_price=avg, unrealized_pl=upl, source="paper"))

                for incoming in normalized_orders:
                    # Broker order IDs are globally unique in the current schema. A
                    # pre-existing ID assigned to another tenant fails closed.
                    row = session.scalar(select(OrderRecord).where(
                        OrderRecord.broker_order_id == incoming["provider_order_id"]).with_for_update())
                    if row is not None and row.trading_account_id != trading_account_id:
                        raise CustomerPaperSyncError("Broker order ID is already bound to another customer account")
                    if row is None:
                        row = session.scalar(select(OrderRecord).where(
                            OrderRecord.client_order_id == incoming["client_order_id"]).with_for_update())
                    if row is None:
                        row = OrderRecord(
                            trading_account_id=trading_account_id,
                            client_order_id=incoming["client_order_id"],
                            broker_order_id=incoming["provider_order_id"],
                            symbol=incoming["symbol"], side=incoming["side"],
                            quantity=incoming["quantity"], notional=incoming["notional"],
                            status=incoming["status"], submitted_at=incoming["submitted_at"],
                        )
                        session.add(row)
                        continue
                    if row.trading_account_id != trading_account_id:
                        raise CustomerPaperSyncError("Customer order ownership mismatch")
                    if row.symbol != incoming["symbol"] or row.side != incoming["side"]:
                        raise CustomerPaperSyncError("Customer order immutable fields changed")
                    transition = evaluate_transition(row.status, incoming["status"])
                    if transition.allowed:
                        row.status = incoming["status"]
                    if row.broker_order_id and row.broker_order_id != incoming["provider_order_id"]:
                        raise CustomerPaperSyncError("Customer order provider identity changed")
                    row.broker_order_id = incoming["provider_order_id"]
                    if incoming["quantity"] is not None:
                        row.quantity = incoming["quantity"]
                    if incoming["notional"] is not None:
                        row.notional = incoming["notional"]
                    if row.submitted_at is None:
                        row.submitted_at = incoming["submitted_at"]

                session.add(AuditEventRecord(
                    trading_account_id=trading_account_id,
                    event_type="customer_paper_sync_completed",
                    message="Synchronisation Paper client en lecture seule terminée",
                    details={"source": "alpaca-paper", "provider_account_id_verified": True,
                             "positions_saved": len(normalized_positions),
                             "orders_seen": len(normalized_orders), "fills_synced": False},
                ))
        except CustomerPaperSyncError:
            raise
        except Exception as exc:
            raise CustomerPaperSyncError(f"Customer Paper snapshot transaction failed ({type(exc).__name__})") from exc

        return {
            "trading_account_id": str(trading_account_id),
            "captured_at": captured_at.isoformat(),
            "positions_saved": len(normalized_positions),
            "orders_seen": len(normalized_orders),
            "fills_synced": False,
            "status": "succeeded",
        }
