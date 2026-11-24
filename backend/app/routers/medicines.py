from datetime import date
import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models.batch import Batch
from app.models.health_profile import HealthProfile
from app.models.medicine import Medicine
from app.models.usage_log import UsageLog
from app.models.user import User
from app.routers.batches import serialize_batch
from app.schemas.medicine import (
    DashboardStatsOut,
    LeafletSummaryOut,
    MedicineCreate,
    MedicineDetailOut,
    MedicineListItem,
    MedicineUpdate,
    RestockItemOut,
    TakeMedicineRequest,
    TakeMedicineResponse,
)
from app.security import get_current_user
from app.services.expiry_engine import (
    STATUS_EMPTY,
    STATUS_EXPIRED,
    STATUS_SAFE,
    STATUS_SEVERITY,
    STATUS_URGENT,
    STATUS_WARNING,
    compute_expiry_info,
    refresh_batches_status,
)
from app.services.fefo_service import execute_fefo_take

router = APIRouter(prefix="/api/medicines", tags=["Medicines"])

QTY_EPSILON = 1e-9


def _load_family_medicines(db: Session, family_id: int) -> list[Medicine]:
    medicines = list(
        db.scalars(
            select(Medicine)
            .options(selectinload(Medicine.batches))
            .where(Medicine.family_id == family_id)
            .order_by(Medicine.id.desc())
        ).all()
    )
    all_batches = [batch for med in medicines for batch in med.batches]
    if all_batches:
        refresh_batches_status(db, all_batches, commit=True)
    return medicines


def _get_owned_medicine(db: Session, med_id: int, family_id: int) -> Medicine:
    medicine = db.scalar(
        select(Medicine)
        .options(selectinload(Medicine.batches))
        .where(Medicine.id == med_id, Medicine.family_id == family_id)
    )
    if medicine is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="药品不存在")
    if medicine.batches:
        refresh_batches_status(db, medicine.batches, commit=True)
    return medicine


def _summarize_medicine(medicine: Medicine, today: date | None = None) -> dict:
    ref_today = today or date.today()
    batches_out = [serialize_batch(batch, today=ref_today) for batch in medicine.batches]
    batches_out.sort(key=lambda item: (item.effective_expire_date, item.id))

    active_batches = [item for item in batches_out if item.qty > QTY_EPSILON]
    available_batches = [item for item in active_batches if item.status != STATUS_EXPIRED]

    total_qty = round(sum(item.qty for item in batches_out), 4)
    available_qty = round(sum(item.qty for item in available_batches), 4)
    if total_qty <= QTY_EPSILON:
        total_qty = 0.0
    if available_qty <= QTY_EPSILON:
        available_qty = 0.0

    expired_batch_count = sum(1 for item in active_batches if item.status == STATUS_EXPIRED)
    is_low_stock = available_qty <= float(medicine.min_stock) + QTY_EPSILON

    if active_batches:
        unit = active_batches[0].unit
        nearest_expire_date = active_batches[0].effective_expire_date
        nearest_remaining_days = active_batches[0].remaining_days
        agg_status = max(active_batches, key=lambda item: STATUS_SEVERITY.get(item.status, 0)).status
    else:
        unit = batches_out[0].unit if batches_out else None
        nearest_expire_date = None
        nearest_remaining_days = None
        agg_status = STATUS_EMPTY

    return {
        "batches_out": batches_out,
        "active_batches": active_batches,
        "total_qty": total_qty,
        "available_qty": available_qty,
        "unit": unit,
        "batch_count": len(active_batches),
        "expired_batch_count": expired_batch_count,
        "nearest_expire_date": nearest_expire_date,
        "nearest_remaining_days": nearest_remaining_days,
        "status": agg_status,
        "is_low_stock": is_low_stock,
    }


def _parse_leaflet_summary(raw: str | None) -> LeafletSummaryOut | None:
    if not raw:
        return None
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return LeafletSummaryOut(
                indications=str(data.get("indications") or ""),
                dosage=str(data.get("dosage") or ""),
                contraindications=str(data.get("contraindications") or ""),
                storage=str(data.get("storage") or ""),
                updated_at=data.get("updated_at"),
            )
    except Exception:
        pass
    return None


def _to_medicine_detail(medicine: Medicine, today: date | None = None) -> MedicineDetailOut:
    summary = _summarize_medicine(medicine, today=today)
    return MedicineDetailOut(
        id=medicine.id,
        family_id=medicine.family_id,
        name=medicine.name,
        barcode=medicine.barcode,
        approval_number=medicine.approval_number,
        category=medicine.category,
        location=medicine.location,
        target_group=medicine.target_group,
        min_stock=medicine.min_stock,
        created_at=medicine.created_at,
        available_qty=summary["available_qty"],
        total_qty=summary["total_qty"],
        unit=summary["unit"],
        is_low_stock=summary["is_low_stock"],
        status=summary["status"],
        leaflet_summary=_parse_leaflet_summary(medicine.leaflet_summary),
        batches=summary["batches_out"],
    )


@router.get("/dashboard", response_model=DashboardStatsOut)
def get_dashboard_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardStatsOut:
    """Return aggregated dashboard counts and distinct category/location filters."""
    medicines = _load_family_medicines(db, current_user.family_id)

    active_batches = 0
    safe_count = 0
    warning_count = 0
    urgent_count = 0
    expired_count = 0
    low_stock_count = 0

    for medicine in medicines:
        summary = _summarize_medicine(medicine)
        if summary["is_low_stock"]:
            low_stock_count += 1
        for batch in summary["active_batches"]:
            active_batches += 1
            if batch.status == STATUS_SAFE:
                safe_count += 1
            elif batch.status == STATUS_WARNING:
                warning_count += 1
            elif batch.status == STATUS_URGENT:
                urgent_count += 1
            elif batch.status == STATUS_EXPIRED:
                expired_count += 1

    categories = sorted({med.category for med in medicines if med.category})
    locations = sorted({med.location for med in medicines if med.location})

    return DashboardStatsOut(
        total_medicines=len(medicines),
        active_batches=active_batches,
        safe_count=safe_count,
        warning_count=warning_count,
        urgent_count=urgent_count,
        expired_count=expired_count,
        low_stock_count=low_stock_count,
        categories=categories,
        locations=locations,
    )


@router.get("/restock", response_model=list[RestockItemOut])
def get_restock_list(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RestockItemOut]:
    """Return medicines whose non-expired available quantity is at or below min_stock."""
    medicines = _load_family_medicines(db, current_user.family_id)
    restock_items: list[RestockItemOut] = []

    for medicine in medicines:
        summary = _summarize_medicine(medicine)
        if summary["is_low_stock"]:
            shortage = max(0.0, round(float(medicine.min_stock) - summary["available_qty"], 4))
            restock_items.append(
                RestockItemOut(
                    id=medicine.id,
                    name=medicine.name,
                    category=medicine.category,
                    location=medicine.location,
                    target_group=medicine.target_group,
                    min_stock=medicine.min_stock,
                    available_qty=summary["available_qty"],
                    unit=summary["unit"],
                    shortage=shortage,
                    expired_batch_count=summary["expired_batch_count"],
                )
            )

    restock_items.sort(key=lambda item: (item.available_qty, item.id))
    return restock_items


@router.get("", response_model=list[MedicineListItem])
def list_medicines(
    keyword: str | None = Query(default=None),
    category: str | None = Query(default=None),
    location: str | None = Query(default=None),
    target_group: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MedicineListItem]:
    """List family medicines with multi-dimensional filters and urgency sorting."""
    medicines = _load_family_medicines(db, current_user.family_id)

    kw = keyword.strip().lower() if keyword and keyword.strip() else None
    cat = category.strip() if category and category.strip() else None
    loc = location.strip() if location and location.strip() else None
    tg = target_group.strip() if target_group and target_group.strip() else None
    st = status_filter.strip().upper() if status_filter and status_filter.strip() else None

    results: list[tuple[tuple, MedicineListItem]] = []
    for medicine in medicines:
        if cat and medicine.category != cat:
            continue
        if loc and medicine.location != loc:
            continue
        if tg and medicine.target_group != tg:
            continue
        if kw:
            haystack = " ".join(
                filter(
                    None,
                    [
                        medicine.name,
                        medicine.barcode,
                        medicine.approval_number,
                        medicine.category,
                        medicine.location,
                    ],
                )
            ).lower()
            if kw not in haystack:
                continue

        summary = _summarize_medicine(medicine)
        if st:
            if st == "LOW_STOCK":
                if not summary["is_low_stock"]:
                    continue
            elif st in {STATUS_SAFE, STATUS_WARNING, STATUS_URGENT, STATUS_EXPIRED}:
                has_batch_status = any(b.status == st for b in summary["active_batches"])
                if summary["status"] != st and not has_batch_status:
                    continue
            elif st == STATUS_EMPTY:
                if summary["status"] != STATUS_EMPTY:
                    continue

        item = MedicineListItem(
            id=medicine.id,
            family_id=medicine.family_id,
            name=medicine.name,
            barcode=medicine.barcode,
            approval_number=medicine.approval_number,
            category=medicine.category,
            location=medicine.location,
            target_group=medicine.target_group,
            min_stock=medicine.min_stock,
            created_at=medicine.created_at,
            available_qty=summary["available_qty"],
            total_qty=summary["total_qty"],
            unit=summary["unit"],
            batch_count=summary["batch_count"],
            expired_batch_count=summary["expired_batch_count"],
            nearest_expire_date=summary["nearest_expire_date"],
            nearest_remaining_days=summary["nearest_remaining_days"],
            status=summary["status"],
            is_low_stock=summary["is_low_stock"],
        )
        sort_key = (
            -STATUS_SEVERITY.get(item.status, 0),
            item.nearest_expire_date is None,
            item.nearest_expire_date or date.max,
            -item.id,
        )
        results.append((sort_key, item))

    results.sort(key=lambda pair: pair[0])
    return [pair[1] for pair in results]


@router.post("", response_model=MedicineDetailOut, status_code=status.HTTP_201_CREATED)
def create_medicine(
    payload: MedicineCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicineDetailOut:
    """Create a medicine master record and optionally ingest an initial batch."""
    medicine = Medicine(
        family_id=current_user.family_id,
        name=payload.name,
        barcode=payload.barcode,
        approval_number=payload.approval_number,
        category=payload.category,
        location=payload.location,
        target_group=payload.target_group,
        min_stock=payload.min_stock,
    )
    db.add(medicine)
    db.flush()

    if payload.initial_batch is not None:
        init_batch = payload.initial_batch
        _, _, batch_status = compute_expiry_info(
            expire_date=init_batch.expire_date,
            opened_at=init_batch.opened_at,
            open_shelf_days=init_batch.open_shelf_days,
        )
        qty = round(init_batch.qty, 4)
        batch = Batch(
            med_id=medicine.id,
            qty=qty,
            unit=init_batch.unit,
            expire_date=init_batch.expire_date,
            opened_at=init_batch.opened_at,
            open_shelf_days=init_batch.open_shelf_days,
            status=batch_status,
        )
        db.add(batch)
        db.flush()

        log = UsageLog(
            family_id=current_user.family_id,
            batch_id=batch.id,
            user_id=current_user.id,
            action_type="IN",
            delta=qty,
            note=init_batch.note or f"首次入库：{medicine.name}",
        )
        db.add(log)

    db.commit()
    loaded = _get_owned_medicine(db, medicine.id, current_user.family_id)
    return _to_medicine_detail(loaded)


@router.get("/{med_id}", response_model=MedicineDetailOut)
def get_medicine_detail(
    med_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicineDetailOut:
    """Return medicine master profile and all batches sorted by effective expiration."""
    medicine = _get_owned_medicine(db, med_id, current_user.family_id)
    return _to_medicine_detail(medicine)


@router.put("/{med_id}", response_model=MedicineDetailOut)
def update_medicine(
    med_id: int,
    payload: MedicineUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicineDetailOut:
    """Update editable fields on a medicine master record."""
    medicine = _get_owned_medicine(db, med_id, current_user.family_id)
    fields = payload.model_fields_set

    if "name" in fields and payload.name is not None:
        medicine.name = payload.name
    if "barcode" in fields:
        medicine.barcode = payload.barcode
    if "approval_number" in fields:
        medicine.approval_number = payload.approval_number
    if "category" in fields and payload.category is not None:
        medicine.category = payload.category
    if "location" in fields and payload.location is not None:
        medicine.location = payload.location
    if "target_group" in fields and payload.target_group is not None:
        medicine.target_group = payload.target_group
    if "min_stock" in fields and payload.min_stock is not None:
        medicine.min_stock = payload.min_stock

    db.commit()
    loaded = _get_owned_medicine(db, med_id, current_user.family_id)
    return _to_medicine_detail(loaded)


@router.delete("/{med_id}")
def delete_medicine(
    med_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a medicine and cascade delete its batches while retaining usage logs."""
    medicine = _get_owned_medicine(db, med_id, current_user.family_id)
    db.delete(medicine)
    db.commit()
    return {"message": "药品已删除"}


@router.post("/{med_id}/take", response_model=TakeMedicineResponse)
def take_medicine(
    med_id: int,
    payload: TakeMedicineRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TakeMedicineResponse:
    """Take stock using FEFO ordering across non-expired batches."""
    medicine = _get_owned_medicine(db, med_id, current_user.family_id)
    patient_profile = None
    if payload.patient_profile_id is not None:
        patient_profile = db.scalar(
            select(HealthProfile).where(
                HealthProfile.id == payload.patient_profile_id,
                HealthProfile.family_id == current_user.family_id,
            )
        )
        if patient_profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定的用药人健康档案不存在",
            )
    result = execute_fefo_take(
        db=db,
        medicine=medicine,
        user=current_user,
        amount=payload.amount,
        note=payload.note,
        patient_profile=patient_profile,
    )
    return TakeMedicineResponse(**result)
