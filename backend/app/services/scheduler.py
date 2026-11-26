from datetime import date, datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import SessionLocal
from app.models.batch import Batch
from app.models.family import Family
from app.services.expiry_engine import (
    STATUS_EXPIRED,
    STATUS_SAFE,
    STATUS_URGENT,
    STATUS_WARNING,
    sync_batch_status,
)

JOB_ID = "daily_expiry_refresh"

_scheduler: BackgroundScheduler | None = None
_last_run_at: datetime | None = None


def scan_and_refresh_all_batches(
    db: Session | None = None,
    today: date | None = None,
) -> dict:
    """Scan every batch in the database and sync its expiration status."""
    global _last_run_at
    owns_session = db is None
    session = db or SessionLocal()

    scanned_batches = 0
    updated_batches = 0
    status_summary = {
        STATUS_SAFE: 0,
        STATUS_WARNING: 0,
        STATUS_URGENT: 0,
        STATUS_EXPIRED: 0,
    }

    try:
        family_thresholds = {
            f.id: int(f.warning_days or 90)
            for f in session.scalars(select(Family)).all()
        }
        batches = list(
            session.scalars(select(Batch).options(joinedload(Batch.medicine))).all()
        )
        for batch in batches:
            scanned_batches += 1
            warning_days = (
                family_thresholds.get(batch.medicine.family_id, 90)
                if batch.medicine is not None
                else 90
            )
            _, _, new_status, changed = sync_batch_status(
                batch, today=today, warning_days=warning_days
            )
            if changed:
                updated_batches += 1
            if new_status in status_summary:
                status_summary[new_status] += 1

        if updated_batches > 0:
            session.commit()

        refreshed_at = datetime.now()
        _last_run_at = refreshed_at
        return {
            "scanned_batches": scanned_batches,
            "updated_batches": updated_batches,
            "status_summary": status_summary,
            "refreshed_at": refreshed_at.isoformat(timespec="seconds"),
        }
    finally:
        if owns_session:
            session.close()


def _scheduled_expiry_job() -> None:
    scan_and_refresh_all_batches()


def start_scheduler() -> None:
    """Start APScheduler with a daily 00:05 cron job to refresh batch expiry statuses."""
    global _scheduler
    if not settings.ENABLE_SCHEDULER:
        return
    if _scheduler is not None and _scheduler.running:
        return

    scheduler = BackgroundScheduler()
    scheduler.add_job(
        _scheduled_expiry_job,
        trigger=CronTrigger(hour=0, minute=5),
        id=JOB_ID,
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    scheduler.start()
    _scheduler = scheduler


def stop_scheduler() -> None:
    """Shut down APScheduler cleanly if running."""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None


def get_scheduler_status() -> dict:
    """Return scheduler running state, cron schedule, and next/last execution timestamps."""
    running = bool(_scheduler is not None and _scheduler.running)
    next_run_time: str | None = None
    if running and _scheduler is not None:
        job = _scheduler.get_job(JOB_ID)
        if job is not None and job.next_run_time is not None:
            next_run_time = job.next_run_time.isoformat(timespec="seconds")

    return {
        "running": running,
        "schedule": "每日 00:05",
        "next_run_time": next_run_time,
        "last_run_at": _last_run_at.isoformat(timespec="seconds") if _last_run_at else None,
    }
