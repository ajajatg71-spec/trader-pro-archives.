"""Deterministic, broker-independent order lifecycle state transitions.

This module is deliberately pure: it performs no I/O and sends no broker requests.
Callers persist the returned immutable state in their own transaction.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from math import isfinite


class OrderStatus(StrEnum):
    CREATED = "created"
    SUBMITTED = "submitted"
    UNKNOWN = "unknown"
    ACCEPTED = "accepted"
    PARTIALLY_FILLED = "partially_filled"
    CANCEL_PENDING = "cancel_pending"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    EXPIRED = "expired"


TERMINAL = {OrderStatus.FILLED, OrderStatus.CANCELLED,
            OrderStatus.REJECTED, OrderStatus.EXPIRED}


@dataclass(frozen=True, slots=True)
class OrderState:
    client_order_id: str
    quantity: float
    status: OrderStatus = OrderStatus.CREATED
    filled_quantity: float = 0.0
    average_fill_price: float | None = None
    applied_event_ids: tuple[str, ...] = ()
    execution_ids: tuple[str, ...] = ()
    execution_fingerprints: tuple[tuple[str, float, float], ...] = ()
    event_fingerprints: tuple[tuple[object, ...], ...] = ()
    broker_order_id: str | None = None
    last_event_time: str | None = None
    last_receive_time: str | None = None


@dataclass(frozen=True, slots=True)
class OrderEvent:
    event_id: str
    kind: str
    event_time: str
    receive_time: str
    broker_order_id: str | None = None
    execution_id: str | None = None
    quantity: float | None = None
    price: float | None = None


class InvalidOrderTransition(ValueError):
    """The event is invalid for the current order state."""


class LateOrderEvent(InvalidOrderTransition):
    """A terminal-order event must be quarantined for broker reconciliation."""


def _validate_timestamp(value: str, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise InvalidOrderTransition(f"{field} must be a timezone-aware ISO timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise InvalidOrderTransition(f"{field} must be a timezone-aware ISO timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise InvalidOrderTransition(f"{field} must be timezone-aware")
    return parsed


def new_order(client_order_id: str, quantity: float) -> OrderState:
    if not isinstance(client_order_id, str) or not client_order_id.strip():
        raise ValueError("client_order_id is required")
    if isinstance(quantity, bool) or not isinstance(quantity, (int, float)):
        raise ValueError("quantity must be finite and positive")
    if not isfinite(float(quantity)) or quantity <= 0:
        raise ValueError("quantity must be finite and positive")
    return OrderState(client_order_id=client_order_id, quantity=float(quantity))


def apply_order_event(state: OrderState, event: OrderEvent) -> OrderState:
    """Apply one event; duplicate event and execution IDs are idempotent.

    A fill after a cancel request is retained. An event received after a
    terminal confirmation raises LateOrderEvent so callers can quarantine it.
    """
    if not isinstance(event, OrderEvent) or not isinstance(event.event_id, str) or not event.event_id.strip():
        raise InvalidOrderTransition("event_id is required")
    event_dt = _validate_timestamp(event.event_time, "event_time")
    receive_dt = _validate_timestamp(event.receive_time, "receive_time")
    event_fingerprint = (
        event.event_id, event.kind, event.event_time, event.receive_time,
        event.broker_order_id, event.execution_id,
        float(event.quantity) if isinstance(event.quantity, (int, float)) and not isinstance(event.quantity, bool) else event.quantity,
        float(event.price) if isinstance(event.price, (int, float)) and not isinstance(event.price, bool) else event.price,
    )
    if event.event_id in state.applied_event_ids:
        if event_fingerprint not in state.event_fingerprints:
            raise InvalidOrderTransition("event_id reused with different event data")
        return state
    if state.last_receive_time is not None:
        previous_receive = _validate_timestamp(state.last_receive_time, "last_receive_time")
        if receive_dt < previous_receive:
            raise InvalidOrderTransition("event receive time moved backwards; quarantine out-of-order event")
    if event.broker_order_id is not None:
        if not isinstance(event.broker_order_id, str) or not event.broker_order_id.strip():
            raise InvalidOrderTransition("broker_order_id cannot be blank")
        if state.broker_order_id and state.broker_order_id != event.broker_order_id:
            raise InvalidOrderTransition("broker_order_id mismatch")
    broker_order_id = state.broker_order_id or event.broker_order_id

    # A repeated execution remains an idempotent observation even if the order
    # has since become terminal. Validate its payload, but never count it twice.
    if event.kind == "fill" and event.execution_id in state.execution_ids:
        q, p = event.quantity, event.price
        if (isinstance(q, bool) or not isinstance(q, (int, float)) or
                isinstance(p, bool) or not isinstance(p, (int, float)) or
                not isfinite(float(q)) or not isfinite(float(p)) or q <= 0 or p <= 0):
            raise InvalidOrderTransition("fill quantity and price must be finite and positive")
        fingerprint = (event.execution_id, float(q), float(p))
        if fingerprint not in state.execution_fingerprints:
            raise InvalidOrderTransition("execution_id reused with different fill data")
        return replace(
            state,
            broker_order_id=broker_order_id,
            last_receive_time=event.receive_time,
            applied_event_ids=state.applied_event_ids + (event.event_id,),
            event_fingerprints=state.event_fingerprints + (event_fingerprint,),
        )
    if state.status in TERMINAL:
        raise LateOrderEvent("terminal order event requires reconciliation quarantine")

    status = state.status
    filled = state.filled_quantity
    average = state.average_fill_price
    executions = state.execution_ids
    execution_fingerprints = state.execution_fingerprints

    if event.kind == "submitted":
        if status != OrderStatus.CREATED:
            raise InvalidOrderTransition("submitted requires created state")
        status = OrderStatus.SUBMITTED
    elif event.kind == "submission_unknown":
        if status not in {OrderStatus.SUBMITTED, OrderStatus.UNKNOWN}:
            raise InvalidOrderTransition("unknown outcome requires submitted state")
        status = OrderStatus.UNKNOWN
    elif event.kind == "accepted":
        if status not in {OrderStatus.SUBMITTED, OrderStatus.UNKNOWN, OrderStatus.CANCEL_PENDING}:
            raise InvalidOrderTransition("accepted event is out of sequence")
        status = OrderStatus.CANCEL_PENDING if status == OrderStatus.CANCEL_PENDING else OrderStatus.ACCEPTED
    elif event.kind == "cancel_requested":
        if status not in {OrderStatus.SUBMITTED, OrderStatus.UNKNOWN, OrderStatus.ACCEPTED, OrderStatus.PARTIALLY_FILLED}:
            raise InvalidOrderTransition("cancel request is not valid in this state")
        status = OrderStatus.CANCEL_PENDING
    elif event.kind == "fill":
        q, p = event.quantity, event.price
        if (isinstance(q, bool) or not isinstance(q, (int, float)) or
                isinstance(p, bool) or not isinstance(p, (int, float)) or
                not isfinite(float(q)) or not isfinite(float(p)) or q <= 0 or p <= 0):
            raise InvalidOrderTransition("fill quantity and price must be finite and positive")
        if not event.execution_id:
            raise InvalidOrderTransition("execution_id is required for a fill")
        if event.execution_id in executions:
            # A duplicate broker execution is not applied twice, but it is still
            # a newly received observation. Advance the receive watermark and
            # bind the broker ID without changing fills or the original event time.
            return replace(
                state,
                broker_order_id=broker_order_id,
                last_receive_time=event.receive_time,
                applied_event_ids=state.applied_event_ids + (event.event_id,),
            )
        new_filled = filled + float(q)
        if new_filled > state.quantity + 1e-12:
            raise InvalidOrderTransition("cumulative fills exceed order quantity")
        average = ((filled * average if average is not None else 0.0) + float(q) * float(p)) / new_filled
        filled = new_filled
        executions = executions + (event.execution_id,)
        execution_fingerprints = execution_fingerprints + ((event.execution_id, float(q), float(p)),)
        status = OrderStatus.FILLED if abs(filled - state.quantity) <= 1e-12 else OrderStatus.PARTIALLY_FILLED
    elif event.kind == "cancelled":
        if status != OrderStatus.CANCEL_PENDING:
            raise InvalidOrderTransition("cancelled requires cancel_pending state")
        status = OrderStatus.CANCELLED
    elif event.kind == "rejected":
        if status not in {OrderStatus.SUBMITTED, OrderStatus.UNKNOWN, OrderStatus.ACCEPTED}:
            raise InvalidOrderTransition("rejected event is out of sequence")
        status = OrderStatus.REJECTED
    elif event.kind == "expired":
        if status not in {OrderStatus.SUBMITTED, OrderStatus.UNKNOWN, OrderStatus.ACCEPTED,
                          OrderStatus.PARTIALLY_FILLED, OrderStatus.CANCEL_PENDING}:
            raise InvalidOrderTransition("expired event is out of sequence")
        status = OrderStatus.EXPIRED
    else:
        raise InvalidOrderTransition("unsupported order event kind")

    return replace(state, status=status, filled_quantity=filled,
                   average_fill_price=average, execution_ids=executions,
                   execution_fingerprints=execution_fingerprints,
                   broker_order_id=broker_order_id,
                   last_event_time=event.event_time,
                   last_receive_time=event.receive_time,
                   applied_event_ids=state.applied_event_ids + (event.event_id,),
                   event_fingerprints=state.event_fingerprints + (event_fingerprint,))
