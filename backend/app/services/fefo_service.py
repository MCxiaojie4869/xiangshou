from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.batch import Batch
from app.models.health_profile import HealthProfile
from app.models.medicine import Medicine
from app.models.usage_log import UsageLog
from app.models.user import User
from app.services.expiry_engine import STATUS_EXPIRED, sync_batch_status

QTY_EPSILON = 1e-9


def execute_fefo_take(
    db: Session,
    medicine: Medicine,
    user: User,
    amount: float,
    note: str | None = None,
    patient_profile: HealthProfile | None = None,
    today: date | None = None,
) -> dict:
    """Deduct stock across non-expired batches in FEFO order inside a single transaction."""
    if amount <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="取用数量必须大于 0",
        )

    batches = db.scalars(select(Batch).where(Batch.med_id == medicine.id)).all()

    any_status_changed = False
    eligible: list[tuple[Batch, date]] = []
    for batch in batches:
        eff_date, _, current_status, changed = sync_batch_status(batch, today=today)
        if changed:
            any_status_changed = True
        if current_status != STATUS_EXPIRED and batch.qty > QTY_EPSILON:
            eligible.append((batch, eff_date))

    eligible.sort(key=lambda item: (item[1], item[0].id))

    total_available = round(sum(batch.qty for batch, _ in eligible), 4)
    if total_available + QTY_EPSILON < amount:
        if any_status_changed:
            db.commit()
        else:
            db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"可用余量不足：当前未过期可用余量 {total_available:g}，请求取用 {amount:g}",
        )

    remaining_to_take = round(amount, 4)
    deductions: list[dict] = []
    patient_name = patient_profile.name if patient_profile is not None else None

    try:
        for batch, eff_date in eligible:
            if remaining_to_take <= QTY_EPSILON:
                break
            deduct = round(min(batch.qty, remaining_to_take), 4)
            new_qty = round(batch.qty - deduct, 4)
            batch.qty = 0.0 if new_qty <= QTY_EPSILON else new_qty
            remaining_to_take = round(remaining_to_take - deduct, 4)

            log = UsageLog(
                family_id=medicine.family_id,
                batch_id=batch.id,
                user_id=user.id,
                patient_profile_id=patient_profile.id if patient_profile is not None else None,
                patient_name=patient_name,
                action_type="OUT_FEFO",
                delta=-deduct,
                note=note or f"FEFO 取用 {medicine.name}",
            )
            db.add(log)
            deductions.append(
                {
                    "batch_id": batch.id,
                    "deducted": deduct,
                    "remaining_qty": batch.qty,
                    "unit": batch.unit,
                    "expire_date": batch.expire_date,
                    "effective_expire_date": eff_date,
                    "status": batch.status,
                }
            )
        db.commit()
    except Exception:
        db.rollback()
        raise

    remaining_available_qty = round(total_available - amount, 4)
    if remaining_available_qty <= QTY_EPSILON:
        remaining_available_qty = 0.0

    return {
        "medicine_id": medicine.id,
        "medicine_name": medicine.name,
        "requested_amount": round(amount, 4),
        "total_deducted": round(sum(item["deducted"] for item in deductions), 4),
        "remaining_available_qty": remaining_available_qty,
        "patient_name": patient_name,
        "deductions": deductions,
    }
