import pytest

from research_v1.execution.order_lifecycle import (
    InvalidOrderTransition, LateOrderEvent, OrderEvent, OrderStatus, apply_order_event, new_order,
)


def ev(event_id, kind, **kwargs):
    return OrderEvent(event_id=event_id, kind=kind, event_time="2026-12-22T10:00:00Z",
                      receive_time=f"2026-12-22T10:00:{int(event_id):02d}Z", **kwargs)


def test_duplicate_event_is_idempotent():
    state = apply_order_event(new_order("c1", 10), ev("1", "submitted"))
    assert apply_order_event(state, ev("1", "submitted")) == state


def test_partial_fills_aggregate_weighted_average_and_complete():
    state = new_order("c1", 10)
    state = apply_order_event(state, ev("1", "submitted"))
    state = apply_order_event(state, ev("2", "accepted"))
    state = apply_order_event(state, ev("3", "fill", execution_id="x1", quantity=4, price=100))
    assert state.status == OrderStatus.PARTIALLY_FILLED
    state = apply_order_event(state, ev("4", "fill", execution_id="x2", quantity=6, price=102))
    assert state.status == OrderStatus.FILLED
    assert state.average_fill_price == pytest.approx(101.2)


def test_late_fill_after_cancel_request_is_preserved():
    state = new_order("c1", 10)
    for event in (ev("1", "submitted"), ev("2", "accepted"), ev("3", "cancel_requested")):
        state = apply_order_event(state, event)
    state = apply_order_event(state, ev("4", "fill", execution_id="x1", quantity=3, price=100))
    assert state.status == OrderStatus.PARTIALLY_FILLED
    assert state.filled_quantity == 3


def test_unknown_submission_outcome_is_not_rejected_or_filled():
    state = apply_order_event(new_order("c1", 10), ev("1", "submitted"))
    state = apply_order_event(state, ev("2", "submission_unknown"))
    assert state.status == OrderStatus.UNKNOWN
    assert state.filled_quantity == 0


def test_overfill_is_rejected_without_mutating_previous_state():
    state = apply_order_event(new_order("c1", 5), ev("1", "submitted"))
    state = apply_order_event(state, ev("2", "accepted"))
    with pytest.raises(InvalidOrderTransition, match="exceed"):
        apply_order_event(state, ev("3", "fill", execution_id="x1", quantity=6, price=10))
    assert state.filled_quantity == 0


def test_duplicate_execution_id_does_not_double_count():
    state = new_order("c1", 10)
    state = apply_order_event(state, ev("1", "submitted"))
    state = apply_order_event(state, ev("2", "accepted"))
    state = apply_order_event(state, ev("3", "fill", execution_id="x1", quantity=2, price=10))
    again = apply_order_event(state, ev("4", "fill", execution_id="x1", quantity=2, price=10))
    assert again.filled_quantity == 2
    assert "4" in again.applied_event_ids


def test_cancel_confirmation_requires_pending_state():
    state = apply_order_event(new_order("c1", 1), ev("1", "submitted"))
    with pytest.raises(InvalidOrderTransition, match="cancel_pending"):
        apply_order_event(state, ev("2", "cancelled"))


def test_fill_after_cancel_confirmation_is_quarantinable():
    state = new_order("c1", 10)
    for event in (ev("1", "submitted"), ev("2", "accepted"),
                  ev("3", "cancel_requested"), ev("4", "cancelled")):
        state = apply_order_event(state, event)
    with pytest.raises(LateOrderEvent, match="quarantine"):
        apply_order_event(state, ev("5", "fill", execution_id="late-x1", quantity=1, price=100))
    assert state.status == OrderStatus.CANCELLED
    assert state.filled_quantity == 0


def test_broker_order_id_is_bound_and_cannot_change():
    state = apply_order_event(new_order("c1", 2), ev("1", "submitted", broker_order_id="b-1"))
    state = apply_order_event(state, ev("2", "accepted", broker_order_id="b-1"))
    assert state.broker_order_id == "b-1"
    with pytest.raises(InvalidOrderTransition, match="mismatch"):
        apply_order_event(state, ev("3", "fill", broker_order_id="b-2",
                                    execution_id="x1", quantity=1, price=10))


def test_timezone_naive_timestamps_are_rejected():
    state = new_order("c1", 1)
    event = OrderEvent("1", "submitted", "2026-12-22T10:00:00",
                       "2026-12-22T10:00:01Z")
    with pytest.raises(InvalidOrderTransition, match="timezone-aware"):
        apply_order_event(state, event)


def test_receive_time_must_not_move_backwards():
    state = apply_order_event(new_order("c1", 1), ev("2", "submitted"))
    with pytest.raises(InvalidOrderTransition, match="backwards"):
        apply_order_event(state, ev("1", "accepted"))


def test_duplicate_execution_advances_receive_watermark_without_double_counting():
    state = new_order("c1", 10)
    state = apply_order_event(state, ev("1", "submitted"))
    state = apply_order_event(state, ev("2", "accepted"))
    state = apply_order_event(state, ev("3", "fill", execution_id="x1", quantity=2, price=10))
    duplicate = OrderEvent(
        event_id="4", kind="fill", event_time="2026-12-22T10:00:00Z",
        receive_time="2026-12-22T10:00:04Z", broker_order_id="broker-1",
        execution_id="x1", quantity=2, price=10,
    )
    state = apply_order_event(state, duplicate)
    assert state.filled_quantity == 2
    assert state.broker_order_id == "broker-1"
    assert state.last_receive_time == "2026-12-22T10:00:04Z"
    assert state.last_event_time == "2026-12-22T10:00:00Z"
    with pytest.raises(InvalidOrderTransition, match="backwards"):
        apply_order_event(state, OrderEvent(
            event_id="5", kind="accepted", event_time="2026-12-22T10:00:00Z",
            receive_time="2026-12-22T10:00:03Z",
        ))


def test_duplicate_execution_after_terminal_is_idempotent():
    state = new_order("c1", 2)
    state = apply_order_event(state, ev("1", "submitted"))
    state = apply_order_event(state, ev("2", "accepted"))
    state = apply_order_event(state, ev("3", "fill", execution_id="x1", quantity=2, price=10))
    assert state.status == OrderStatus.FILLED
    duplicate = OrderEvent(
        event_id="4", kind="fill", event_time="2026-12-22T10:00:00Z",
        receive_time="2026-12-22T10:00:04Z", broker_order_id="broker-1",
        execution_id="x1", quantity=2, price=10,
    )
    updated = apply_order_event(state, duplicate)
    assert updated.status == OrderStatus.FILLED
    assert updated.filled_quantity == 2
    assert updated.execution_ids == ("x1",)
    assert updated.last_receive_time == duplicate.receive_time
    assert "4" in updated.applied_event_ids


def test_duplicate_execution_after_terminal_rejects_broker_identity_mismatch():
    state = new_order("c1", 2)
    state = apply_order_event(state, ev("1", "submitted", broker_order_id="broker-1"))
    state = apply_order_event(state, ev("2", "accepted", broker_order_id="broker-1"))
    state = apply_order_event(state, ev("3", "fill", broker_order_id="broker-1",
                                         execution_id="x1", quantity=2, price=10))
    with pytest.raises(InvalidOrderTransition, match="mismatch"):
        apply_order_event(state, OrderEvent(
            event_id="4", kind="fill", event_time="2026-12-22T10:00:00Z",
            receive_time="2026-12-22T10:00:04Z", broker_order_id="broker-2",
            execution_id="x1", quantity=2, price=10,
        ))


def test_duplicate_execution_id_with_changed_quantity_or_price_is_rejected():
    state = new_order("c1", 10)
    state = apply_order_event(state, ev("1", "submitted"))
    state = apply_order_event(state, ev("2", "accepted"))
    state = apply_order_event(state, ev("3", "fill", execution_id="x1", quantity=2, price=10))
    with pytest.raises(InvalidOrderTransition, match="reused with different fill data"):
        apply_order_event(state, ev("4", "fill", execution_id="x1", quantity=3, price=10))
    with pytest.raises(InvalidOrderTransition, match="reused with different fill data"):
        apply_order_event(state, ev("5", "fill", execution_id="x1", quantity=2, price=11))
    assert state.filled_quantity == 2
    assert state.average_fill_price == 10


def test_duplicate_event_id_with_changed_payload_is_rejected():
    state = apply_order_event(new_order("c1", 10), ev("1", "submitted"))
    with pytest.raises(InvalidOrderTransition, match="event_id reused with different event data"):
        apply_order_event(state, OrderEvent(
            event_id="1", kind="rejected", event_time="2026-12-22T10:00:01Z",
            receive_time="2026-12-22T10:00:01Z",
        ))
    with pytest.raises(InvalidOrderTransition, match="event_id reused with different event data"):
        apply_order_event(state, OrderEvent(
            event_id="1", kind="submitted", event_time="2026-12-22T10:00:00Z",
            receive_time="2026-12-22T10:00:02Z",
        ))
    assert state.status == OrderStatus.SUBMITTED
