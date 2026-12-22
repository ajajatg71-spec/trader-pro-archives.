"""Deterministic, broker-independent order lifecycle state transitions.

This module is deliberately pure: it performs no I/O and sends no broker requests.
Callers persist the returned immutable state in their own transaction.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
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


def new_order(client_order_id: str, quantity: float) -> OrderState:
    if not isinstance(client_order_id, str) or not client_order_id.strip():
        raise ValueError("client_order_id is required")
    if isinstance(quantity, bool) or not isinstance(quantity, (int, float)):
        raise ValueError("quantity must be finite and positive")
    if not isfinite(float(quantity)) or quantity <= 0:
        raise ValueError("quantity must be finite and positive")
    return OrderState(client_order_id=client_order_id, quantity=float(quantity))


def apply_order_event(state: OrderState, event: OrderEvent) -> OrderState:
    """Apply one event; duplicate event IDs are idempotent.

    A late fill after a cancel request is retained. An unknown submission
    outcome remains explicitly unknown until a broker event resolves it.
    """
    if not isinstance(event, OrderEvent) or not event.event_id:
        raise InvalidOrderTransition("event_id is required")
    if event.event_id in state.applied_event_ids:
        return state
    if state.status in TERMINAL:
        raise InvalidOrderTransition("terminal order cannot transition")

    status = state.status
    filled = state.filled_quantity
    average = state.average_fill_price
    executions = state.execution_ids

    if event.kind == "submitted":
        if status != OrderStatus.CREATED:
            raise InvalidOrderTransition("submitted requires created state")
        status = OrderStatus.SUBMITTED
    elif event.kind == "submission_unknown":
        if status not in {OrderStatus.SUBMITTED, OrderStatus.UNKNOWN}:
            raise InvalidOrderTransition("unknown outcome requires submitted state")
        status = OrderStatus.UNKNOWN
    elif event.kind == "accepted":
        if status not in {OrderStatus.SUBMITTED, OrderStatus.UNKNOWN,
                          OrderStatus.CANCEL_PENDING}:
            raise InvalidOrderTransition("accepted event is out of sequence")
        status = OrderStatus.CANCEL_PENDING if status == OrderStatus.CANCEL_PENDING else OrderStatus.ACCEPTED
    elif event.kind == "cancel_requested":
        if status not in {OrderStatus.SUBMITTED, OrderStatus.UNKNOWN,
                          OrderStatus.ACCEPTED, OrderStatus.PARTIALLY_FILLED}:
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
            return replace(state, applied_event_ids=state.applied_event_ids + (event.event_id,))
        new_filled = filled + float(q)
        if new_filled > state.quantity + 1e-12:
            raise InvalidOrderTransition("cumulative fills exceed order quantity")
        average = ((filled * average if average is not None else 0.0) +
                   float(q) * float(p)) / new_filled
        filled = new_filled
        executions = executions + (event.execution_id,)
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
                   applied_event_ids=state.applied_event_ids + (event.event_id,))
