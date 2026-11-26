from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.batch import Batch
from app.models.family import Family
from app.models.medicine import Medicine
from app.models.usage_log import UsageLog
from app.models.user import User
from app.schemas.batch import (
    BatchBulkDiscardRequest,
    BatchBulkDiscardResponse,
    BatchCreate,
    BatchDiscardRequest,
    BatchOpenRequest,
    BatchOut,
    BatchUpdate,
    ExpiredBatchItemOut,
)
from app.security import get_current_user
from app.services.expiry_engine import (
    STATUS_EXPIRED,
    compute_expiry_info,
    sync_batch_status,
)
from app.services.scheduler import get_scheduler_status, scan_and_refresh_all_batches

router = APIRouter(prefix="/api", tags=["Batches"])

QTY_EPSILON = 1e-9


def get_family_warning_days(db: Session, family_id: int) -> int:
    """Fetch family-configured expiry warning window in days (default 90)."""
    val = db.scalar(select(Family.warning_days).where(Family.id == family_id))
    return int(val or 90)


def serialize_batch(
    batch: Batch,
    today: date | None = None,
    warning_days: int = 90,
) -> BatchOut:
    """Build a BatchOut response with computed effective expiration and remaining days."""
    eff_date, remaining_days, computed_status = compute_expiry_info(
        expire_date=batch.expire_date,
        opened_at=batch.opened_at,
        open_shelf_days=batch.open_shelf_days,
        today=today,
        warning_days=warning_days,
    )
    return BatchOut(
        id=batch.id,
        med_id=batch.med_id,
        qty=batch.qty,
        unit=batch.unit,
        expire_date=batch.expire_date,
        opened_at=batch.opened_at,
        open_shelf_days=batch.open_shelf_days,
        status=computed_status,
        effective_expire_date=eff_date,
        remaining_days=remaining_days,
        created_at=batch.created_at,
    )


def _get_owned_batch(db: Session, batch_id: int, family_id: int) -> Batch:
    batch = db.scalar(
        select(Batch)
        .options(joinedload(Batch.medicine))
        .where(Batch.id == batch_id)
    )
    if batch is None or batch.medicine is None or batch.medicine.family_id != family_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="批次不存在")
    return batch


@router.post(
    "/medicines/{med_id}/batches",
    response_model=BatchOut,
    status_code=status.HTTP_201_CREATED,
)
def add_batch(
    med_id: int,
    payload: BatchCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BatchOut:
    """Add a new batch lot to an existing medicine and record an IN usage log."""
    medicine = db.scalar(
        select(Medicine).where(Medicine.id == med_id, Medicine.family_id == current_user.family_id)
    )
    if medicine is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="药品不存在")

    warning_days = get_family_warning_days(db, current_user.family_id)
    _, _, initial_status = compute_expiry_info(
        expire_date=payload.expire_date,
        opened_at=payload.opened_at,
        open_shelf_days=payload.open_shelf_days,
        warning_days=warning_days,
    )
    qty = round(payload.qty, 4)
    batch = Batch(
        med_id=medicine.id,
        qty=qty,
        unit=payload.unit,
        expire_date=payload.expire_date,
        opened_at=payload.opened_at,
        open_shelf_days=payload.open_shelf_days,
        status=initial_status,
    )
    db.add(batch)
    db.flush()

    log = UsageLog(
        family_id=current_user.family_id,
        batch_id=batch.id,
        user_id=current_user.id,
        action_type="IN",
        delta=qty,
        note=payload.note or f"新增批次入库：{medicine.name}",
    )
    db.add(log)
    db.commit()
    db.refresh(batch)
    return serialize_batch(batch, warning_days=warning_days)


@router.get("/batches/expired", response_model=list[ExpiredBatchItemOut])
def list_expired_batches(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ExpiredBatchItemOut]:
    """List all in-stock expired batches in the current family for one-click bulk cleanup."""
    today = date.today()
    warning_days = get_family_warning_days(db, current_user.family_id)
    batches = list(
        db.scalars(
            select(Batch)
            .join(Batch.medicine)
            .options(joinedload(Batch.medicine))
            .where(
                Medicine.family_id == current_user.family_id,
                Batch.qty > QTY_EPSILON,
            )
        ).all()
    )

    items: list[ExpiredBatchItemOut] = []
    any_changed = False
    for batch in batches:
        eff_date, remaining_days, batch_status, changed = sync_batch_status(
            batch, today=today, warning_days=warning_days
        )
        if changed:
            any_changed = True
        if batch_status == STATUS_EXPIRED and batch.medicine is not None:
            items.append(
                ExpiredBatchItemOut(
                    batch_id=batch.id,
                    med_id=batch.med_id,
                    medicine_name=batch.medicine.name,
                    category=batch.medicine.category,
                    location=batch.medicine.location,
                    image_url=batch.medicine.image_url,
                    qty=round(batch.qty, 4),
                    unit=batch.unit,
                    effective_expire_date=eff_date,
                    expired_days=max(0, -remaining_days),
                    is_opened=batch.opened_at is not None,
                )
            )
    if any_changed:
        db.commit()

    items.sort(key=lambda item: (item.effective_expire_date, item.batch_id))
    return items


@router.post("/batches/batch-discard", response_model=BatchBulkDiscardResponse)
def bulk_discard_batches(
    payload: BatchBulkDiscardRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BatchBulkDiscardResponse:
    """Zero out multiple family-owned batches and write DISCARD logs atomically."""
    unique_ids = list(dict.fromkeys(payload.batch_ids))
    owned_batches = list(
        db.scalars(
            select(Batch)
            .join(Batch.medicine)
            .options(joinedload(Batch.medicine))
            .where(
                Batch.id.in_(unique_ids),
                Medicine.family_id == current_user.family_id,
            )
        ).all()
    )
    by_id = {b.id: b for b in owned_batches}

    discarded_ids: list[int] = []
    skipped_count = 0
    note_text = payload.note or "一键批量过期清理"

    for bid in unique_ids:
        batch = by_id.get(bid)
        if batch is None or batch.qty <= QTY_EPSILON:
            skipped_count += 1
            continue
        discarded = round(batch.qty, 4)
        batch.qty = 0.0
        sync_batch_status(batch)
        db.add(
            UsageLog(
                family_id=current_user.family_id,
                batch_id=batch.id,
                user_id=current_user.id,
                action_type="DISCARD",
                delta=-discarded,
                note=note_text,
            )
        )
        discarded_ids.append(batch.id)

    db.commit()
    return BatchBulkDiscardResponse(
        discarded_count=len(discarded_ids),
        discarded_batch_ids=discarded_ids,
        skipped_count=skipped_count,
        message=f"已清理 {len(discarded_ids)} 个过期批次并写入操作流水",
    )


@router.get("/batches/scheduler-status")
def read_scheduler_status(
    current_user: User = Depends(get_current_user),
) -> dict:
    """Return APScheduler daily expiry refresh job status."""
    _ = current_user
    return get_scheduler_status()


@router.post("/batches/refresh-status")
def trigger_expiry_refresh(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Manually trigger full-database batch expiry scan and status refresh."""
    _ = current_user
    result = scan_and_refresh_all_batches(db=db)
    result["next_run_time"] = get_scheduler_status()["next_run_time"]
    return result


@router.put("/batches/{batch_id}", response_model=BatchOut)
def update_batch(
    batch_id: int,
    payload: BatchUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BatchOut:
    """Update batch fields and recalculate its expiration status."""
    batch = _get_owned_batch(db, batch_id, current_user.family_id)
    warning_days = get_family_warning_days(db, current_user.family_id)
    fields = payload.model_fields_set

    if "qty" in fields and payload.qty is not None:
        rounded_qty = round(payload.qty, 4)
        batch.qty = 0.0 if rounded_qty <= QTY_EPSILON else rounded_qty
    if "unit" in fields and payload.unit is not None:
        batch.unit = payload.unit
    if "expire_date" in fields and payload.expire_date is not None:
        batch.expire_date = payload.expire_date
    if "opened_at" in fields:
        batch.opened_at = payload.opened_at
    if "open_shelf_days" in fields:
        batch.open_shelf_days = payload.open_shelf_days

    sync_batch_status(batch, warning_days=warning_days)
    db.commit()
    db.refresh(batch)
    return serialize_batch(batch, warning_days=warning_days)


@router.post("/batches/{batch_id}/open", response_model=BatchOut)
def open_batch(
    batch_id: int,
    payload: BatchOpenRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BatchOut:
    """Mark a non-expired in-stock batch as opened and recalculate its shelf life."""
    batch = _get_owned_batch(db, batch_id, current_user.family_id)
    warning_days = get_family_warning_days(db, current_user.family_id)
    _, _, current_status, status_changed = sync_batch_status(
        batch, warning_days=warning_days
    )

    if batch.qty <= QTY_EPSILON:
        if status_changed:
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该批次库存已为 0，无法标记开封",
        )
    if current_status == STATUS_EXPIRED:
        if status_changed:
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该批次已过期，禁止开封取用，请执行过期清理",
        )

    batch.opened_at = payload.opened_at or date.today()
    batch.open_shelf_days = payload.open_shelf_days
    sync_batch_status(batch, warning_days=warning_days)

    log = UsageLog(
        family_id=current_user.family_id,
        batch_id=batch.id,
        user_id=current_user.id,
        action_type="OPEN",
        delta=0.0,
        note=payload.note or f"标记开封，开封后有效 {payload.open_shelf_days} 天",
    )
    db.add(log)
    db.commit()
    db.refresh(batch)
    return serialize_batch(batch, warning_days=warning_days)


@router.post("/batches/{batch_id}/discard", response_model=BatchOut)
def discard_batch(
    batch_id: int,
    payload: BatchDiscardRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BatchOut:
    """Zero out batch quantity and write a DISCARD ledger entry."""
    batch = _get_owned_batch(db, batch_id, current_user.family_id)
    warning_days = get_family_warning_days(db, current_user.family_id)
    _, _, current_status, status_changed = sync_batch_status(
        batch, warning_days=warning_days
    )

    if batch.qty <= QTY_EPSILON:
        if status_changed:
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该批次库存已为 0，无需重复清理",
        )

    discarded = round(batch.qty, 4)
    batch.qty = 0.0
    custom_note = payload.note if payload is not None else None
    default_note = "过期清理" if current_status == STATUS_EXPIRED else "废弃清理"

    log = UsageLog(
        family_id=current_user.family_id,
        batch_id=batch.id,
        user_id=current_user.id,
        action_type="DISCARD",
        delta=-discarded,
        note=custom_note or default_note,
    )
    db.add(log)
    db.commit()
    db.refresh(batch)
    return serialize_batch(batch, warning_days=warning_days)
