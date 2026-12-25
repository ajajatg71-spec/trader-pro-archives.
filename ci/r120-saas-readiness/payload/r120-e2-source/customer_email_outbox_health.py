"""PII-free operational counters for the encrypted customer email outbox (R120-E2)."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select

from db.models import CustomerEmailOutboxRecord


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def get_customer_email_outbox_health(
    db,
    *,
    now: datetime | None = None,
    pending_sla_seconds: int = 300,
) -> dict[str, int | bool | list[str]]:
    """Return aggregate queue health only; never return users, ids or payloads."""
    if not isinstance(pending_sla_seconds, int) or isinstance(pending_sla_seconds, bool) or not 30 <= pending_sla_seconds <= 86400:
        raise ValueError("Invalid pending outbox SLA")
    instant = _utc(now or datetime.now(timezone.utc))
    grouped = db.execute(
        select(CustomerEmailOutboxRecord.status, func.count())
        .group_by(CustomerEmailOutboxRecord.status)
    ).all()
    counts = {"pending": 0, "in_progress": 0, "sent": 0, "dead_letter": 0}
    for status, count in grouped:
        if status in counts:
            counts[status] = int(count)
    due_pending_filter = (
        CustomerEmailOutboxRecord.status == "pending",
        CustomerEmailOutboxRecord.available_at <= instant,
    )
    due_pending_count = int(db.scalar(
        select(func.count()).select_from(CustomerEmailOutboxRecord).where(*due_pending_filter)
    ) or 0)
    oldest_due_pending = db.scalar(
        select(func.min(CustomerEmailOutboxRecord.created_at)).where(*due_pending_filter)
    )
    oldest_due_age = 0
    if oldest_due_pending is not None:
        oldest_due_age = max(0, int((instant - _utc(oldest_due_pending)).total_seconds()))
    expired_leases = int(db.scalar(
        select(func.count()).select_from(CustomerEmailOutboxRecord).where(
            CustomerEmailOutboxRecord.status == "in_progress",
            CustomerEmailOutboxRecord.lease_expires_at <= instant,
        )
    ) or 0)
    pending_over_sla = bool(due_pending_count and oldest_due_age > pending_sla_seconds)
    alerts = []
    if pending_over_sla:
        alerts.append("pending_backlog_sla_breached")
    if expired_leases:
        alerts.append("expired_worker_lease")
    if counts["dead_letter"]:
        alerts.append("dead_letter_present")
    return {
        "pending_count": counts["pending"],
        "due_pending_count": due_pending_count,
        "in_progress_count": counts["in_progress"],
        "sent_count": counts["sent"],
        "dead_letter_count": counts["dead_letter"],
        "oldest_due_pending_age_seconds": oldest_due_age,
        "expired_lease_count": expired_leases,
        "pending_sla_seconds": pending_sla_seconds,
        "pending_over_sla": pending_over_sla,
        "alert_codes": alerts,
    }
