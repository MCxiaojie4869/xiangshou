from collections.abc import Iterable
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models.batch import Batch

STATUS_SAFE = "SAFE"
STATUS_WARNING = "WARNING"
STATUS_URGENT = "URGENT"
STATUS_EXPIRED = "EXPIRED"
STATUS_EMPTY = "EMPTY"

STATUS_SEVERITY: dict[str, int] = {
    STATUS_EXPIRED: 4,
    STATUS_URGENT: 3,
    STATUS_WARNING: 2,
    STATUS_SAFE: 1,
    STATUS_EMPTY: 0,
}


def resolve_expiry_thresholds(warning_days: int = 90) -> tuple[int, int]:
    """Resolve (urgent_days, warning_days) thresholds from family warning preference."""
    effective_warning = max(30, min(180, int(warning_days or 90)))
    effective_urgent = 15 if effective_warning <= 30 else 30
    return effective_urgent, effective_warning


def compute_effective_expire_date(
    expire_date: date,
    opened_at: date | None = None,
    open_shelf_days: int | None = None,
) -> date:
    """Compute effective expiration date after optional opened shelf-life conversion."""
    if opened_at is not None and open_shelf_days is not None and open_shelf_days > 0:
        opened_deadline = opened_at + timedelta(days=open_shelf_days)
        return min(expire_date, opened_deadline)
    return expire_date


def compute_expiry_info(
    expire_date: date,
    opened_at: date | None = None,
    open_shelf_days: int | None = None,
    today: date | None = None,
    warning_days: int = 90,
) -> tuple[date, int, str]:
    """Return (effective_expire_date, remaining_days, status) using local date rules."""
    ref_today = today or date.today()
    effective = compute_effective_expire_date(expire_date, opened_at, open_shelf_days)
    remaining_days = (effective - ref_today).days
    urgent_days, effective_warning = resolve_expiry_thresholds(warning_days)

    if remaining_days <= 0:
        status = STATUS_EXPIRED
    elif remaining_days <= urgent_days:
        status = STATUS_URGENT
    elif remaining_days <= effective_warning:
        status = STATUS_WARNING
    else:
        status = STATUS_SAFE

    return effective, remaining_days, status


def sync_batch_status(
    batch: Batch,
    today: date | None = None,
    warning_days: int = 90,
) -> tuple[date, int, str, bool]:
    """Recalculate batch status in memory and report whether status changed."""
    effective, remaining_days, status = compute_expiry_info(
        expire_date=batch.expire_date,
        opened_at=batch.opened_at,
        open_shelf_days=batch.open_shelf_days,
        today=today,
        warning_days=warning_days,
    )
    changed = batch.status != status
    if changed:
        batch.status = status
    return effective, remaining_days, status, changed


def refresh_batches_status(
    db: Session,
    batches: Iterable[Batch],
    today: date | None = None,
    commit: bool = True,
    warning_days: int = 90,
) -> bool:
    """Synchronize statuses across batches and optionally commit if any changed."""
    any_changed = False
    for batch in batches:
        _, _, _, changed = sync_batch_status(
            batch, today=today, warning_days=warning_days
        )
        if changed:
            any_changed = True
    if any_changed and commit:
        db.commit()
    return any_changed
