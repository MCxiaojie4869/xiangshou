from datetime import date, datetime, timedelta
import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models.batch import Batch
from app.models.health_profile import HealthProfile
from app.models.medication_plan import MedicationCheckin, MedicationPlan
from app.models.medicine import Medicine
from app.models.usage_log import UsageLog
from app.models.user import User
from app.routers.batches import get_family_warning_days, serialize_batch
from app.schemas.medicine import (
    CabinetAnalyticsOut,
    CategoryStatItem,
    DailyAdherenceItem,
    DashboardStatsOut,
    ExpiryTimelineBucket,
    ExpiryTimelineItem,
    LeafletSummaryOut,
    LocationStatItem,
    MedicineCreate,
    MedicineDetailOut,
    MedicineListItem,
    MedicinePhotoUpdateRequest,
    MedicinePhotoUploadRequest,
    MedicinePhotoUploadResponse,
    MedicineUpdate,
    PhotoAnnotationItem,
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
from app.services.media_storage import (
    delete_medicine_image_file,
    save_medicine_image_base64,
)

router = APIRouter(prefix="/api/medicines", tags=["Medicines"])

QTY_EPSILON = 1e-9


def _load_family_medicines(
    db: Session,
    family_id: int,
    warning_days: int | None = None,
) -> list[Medicine]:
    resolved_warning = (
        warning_days
        if warning_days is not None
        else get_family_warning_days(db, family_id)
    )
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
        refresh_batches_status(
            db, all_batches, commit=True, warning_days=resolved_warning
        )
    return medicines


def _get_owned_medicine(
    db: Session,
    med_id: int,
    family_id: int,
    warning_days: int | None = None,
) -> Medicine:
    resolved_warning = (
        warning_days
        if warning_days is not None
        else get_family_warning_days(db, family_id)
    )
    medicine = db.scalar(
        select(Medicine)
        .options(selectinload(Medicine.batches))
        .where(Medicine.id == med_id, Medicine.family_id == family_id)
    )
    if medicine is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="药品不存在")
    if medicine.batches:
        refresh_batches_status(
            db, medicine.batches, commit=True, warning_days=resolved_warning
        )
    return medicine


def _summarize_medicine(
    medicine: Medicine,
    today: date | None = None,
    warning_days: int = 90,
) -> dict:
    ref_today = today or date.today()
    batches_out = [
        serialize_batch(batch, today=ref_today, warning_days=warning_days)
        for batch in medicine.batches
    ]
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


def parse_photo_annotations(raw: str | None) -> list[PhotoAnnotationItem]:
    if not raw:
        return []
    try:
        loaded = json.loads(raw)
        if isinstance(loaded, list):
            return [PhotoAnnotationItem(**item) for item in loaded if isinstance(item, dict)]
    except Exception:
        pass
    return []


def dump_photo_annotations(items: list[PhotoAnnotationItem] | None) -> str | None:
    if not items:
        return None
    return json.dumps([item.model_dump() for item in items], ensure_ascii=False)


def _cleanup_unreferenced_image(
    db: Session,
    image_url: str | None,
    exclude_med_id: int | None = None,
) -> None:
    if not image_url or not image_url.startswith("/uploads/medicines/"):
        return
    stmt = select(Medicine.id).where(Medicine.image_url == image_url)
    if exclude_med_id is not None:
        stmt = stmt.where(Medicine.id != exclude_med_id)
    if db.scalar(stmt.limit(1)) is None:
        delete_medicine_image_file(image_url)


def _to_medicine_detail(
    medicine: Medicine,
    today: date | None = None,
    warning_days: int = 90,
) -> MedicineDetailOut:
    summary = _summarize_medicine(medicine, today=today, warning_days=warning_days)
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
        image_url=medicine.image_url,
        photo_annotations=parse_photo_annotations(medicine.photo_annotations),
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
    warning_days = get_family_warning_days(db, current_user.family_id)
    medicines = _load_family_medicines(
        db, current_user.family_id, warning_days=warning_days
    )

    active_batches = 0
    safe_count = 0
    warning_count = 0
    urgent_count = 0
    expired_count = 0
    low_stock_count = 0

    for medicine in medicines:
        summary = _summarize_medicine(medicine, warning_days=warning_days)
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
    warning_days = get_family_warning_days(db, current_user.family_id)
    medicines = _load_family_medicines(
        db, current_user.family_id, warning_days=warning_days
    )
    restock_items: list[RestockItemOut] = []

    for medicine in medicines:
        summary = _summarize_medicine(medicine, warning_days=warning_days)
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
                    image_url=medicine.image_url,
                    photo_annotations=parse_photo_annotations(medicine.photo_annotations),
                )
            )

    restock_items.sort(key=lambda item: (item.available_qty, item.id))
    return restock_items


@router.get("/analytics", response_model=CabinetAnalyticsOut)
def get_cabinet_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CabinetAnalyticsOut:
    """Return 90-day expiry timeline, category/location distribution, and 7-day adherence."""
    today = date.today()
    warning_days = get_family_warning_days(db, current_user.family_id)
    medicines = _load_family_medicines(
        db, current_user.family_id, warning_days=warning_days
    )

    active_batches = 0
    safe_count = 0
    warning_count = 0
    urgent_count = 0
    expired_count = 0
    low_stock_count = 0
    opened_batch_count = 0
    photo_covered_count = 0

    timeline_candidates: list[ExpiryTimelineItem] = []
    cat_map: dict[str, dict[str, int]] = {}
    loc_map: dict[str, int] = {}

    for med in medicines:
        summary = _summarize_medicine(med, today=today, warning_days=warning_days)
        if summary["is_low_stock"]:
            low_stock_count += 1
        if med.image_url:
            photo_covered_count += 1

        cat_entry = cat_map.setdefault(
            med.category, {"medicine_count": 0, "available_batch_count": 0}
        )
        cat_entry["medicine_count"] += 1
        loc_map[med.location] = loc_map.get(med.location, 0) + 1

        for batch in summary["active_batches"]:
            active_batches += 1
            if batch.opened_at is not None:
                opened_batch_count += 1

            if batch.status == STATUS_SAFE:
                safe_count += 1
                cat_entry["available_batch_count"] += 1
            elif batch.status == STATUS_WARNING:
                warning_count += 1
                cat_entry["available_batch_count"] += 1
            elif batch.status == STATUS_URGENT:
                urgent_count += 1
                cat_entry["available_batch_count"] += 1
            elif batch.status == STATUS_EXPIRED:
                expired_count += 1

            if batch.remaining_days <= 90:
                timeline_candidates.append(
                    ExpiryTimelineItem(
                        batch_id=batch.id,
                        med_id=med.id,
                        medicine_name=med.name,
                        category=med.category,
                        location=med.location,
                        qty=batch.qty,
                        unit=batch.unit,
                        effective_expire_date=batch.effective_expire_date,
                        remaining_days=batch.remaining_days,
                        status=batch.status,
                        is_opened=batch.opened_at is not None,
                    )
                )

    if active_batches <= 0:
        health_score = 100
    else:
        weighted = safe_count * 1.0 + warning_count * 0.65 + urgent_count * 0.25
        health_score = max(0, min(100, round((weighted / active_batches) * 100)))

    timeline_candidates.sort(key=lambda item: (item.remaining_days, item.med_id, item.batch_id))
    bucket_specs = [
        ("expired", "已过期待清理", "expired", lambda d: d <= 0),
        ("within_30d", "30 天内紧急临期", "urgent", lambda d: 1 <= d <= 30),
        ("days_31_60", "31–60 天近期关注", "warning", lambda d: 31 <= d <= 60),
        ("days_61_90", "61–90 天提前备忘", "safe", lambda d: 61 <= d <= 90),
    ]
    timeline_buckets: list[ExpiryTimelineBucket] = []
    for key, title, tone, pred in bucket_specs:
        items = [it for it in timeline_candidates if pred(it.remaining_days)]
        timeline_buckets.append(
            ExpiryTimelineBucket(
                key=key,
                title=title,
                tone=tone,
                count=len(items),
                items=items,
            )
        )

    total_meds = len(medicines)
    category_stats = [
        CategoryStatItem(
            category=cat,
            medicine_count=vals["medicine_count"],
            available_batch_count=vals["available_batch_count"],
            share_pct=round((vals["medicine_count"] / total_meds) * 100) if total_meds > 0 else 0,
        )
        for cat, vals in sorted(
            cat_map.items(), key=lambda pair: (-pair[1]["medicine_count"], pair[0])
        )
    ]
    location_stats = [
        LocationStatItem(
            location=loc,
            medicine_count=cnt,
            share_pct=round((cnt / total_meds) * 100) if total_meds > 0 else 0,
        )
        for loc, cnt in sorted(loc_map.items(), key=lambda pair: (-pair[1], pair[0]))
    ]

    active_plans = list(
        db.scalars(
            select(MedicationPlan).where(
                MedicationPlan.family_id == current_user.family_id,
                MedicationPlan.is_active.is_(True),
            )
        ).all()
    )
    active_plan_ids = {p.id for p in active_plans}
    start_day = today - timedelta(days=6)
    checkins = (
        list(
            db.scalars(
                select(MedicationCheckin).where(
                    MedicationCheckin.family_id == current_user.family_id,
                    MedicationCheckin.plan_id.in_(active_plan_ids),
                    MedicationCheckin.checkin_date >= start_day,
                    MedicationCheckin.checkin_date <= today,
                )
            ).all()
        )
        if active_plan_ids
        else []
    )
    checkin_by_day: dict[date, set[int]] = {}
    for chk in checkins:
        checkin_by_day.setdefault(chk.checkin_date, set()).add(chk.plan_id)

    adherence_7d: list[DailyAdherenceItem] = []
    total_completed = 0
    total_scheduled = 0
    for offset in range(7):
        day_val = start_day + timedelta(days=offset)
        day_plan_ids = {p.id for p in active_plans if p.created_at.date() <= day_val}
        scheduled = len(day_plan_ids)
        completed = len(checkin_by_day.get(day_val, set()) & day_plan_ids)
        total_scheduled += scheduled
        total_completed += completed
        rate_pct = round((completed / scheduled) * 100) if scheduled > 0 else 0
        adherence_7d.append(
            DailyAdherenceItem(
                date_str=day_val.isoformat(),
                label="今天" if day_val == today else f"{day_val.month}/{day_val.day}",
                completed=completed,
                scheduled=scheduled,
                rate_pct=min(100, rate_pct),
            )
        )

    adherence_7d_rate = (
        min(100, round((total_completed / total_scheduled) * 100))
        if total_scheduled > 0
        else 0
    )

    return CabinetAnalyticsOut(
        generated_at=datetime.now(),
        health_score=health_score,
        total_medicines=total_meds,
        active_batches=active_batches,
        safe_count=safe_count,
        warning_count=warning_count,
        urgent_count=urgent_count,
        expired_count=expired_count,
        low_stock_count=low_stock_count,
        opened_batch_count=opened_batch_count,
        photo_covered_count=photo_covered_count,
        timeline_buckets=timeline_buckets,
        category_stats=category_stats,
        location_stats=location_stats,
        adherence_7d_rate=adherence_7d_rate,
        adherence_7d_completed=total_completed,
        adherence_7d_scheduled=total_scheduled,
        adherence_7d=adherence_7d,
    )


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
    warning_days = get_family_warning_days(db, current_user.family_id)
    medicines = _load_family_medicines(
        db, current_user.family_id, warning_days=warning_days
    )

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

        summary = _summarize_medicine(medicine, warning_days=warning_days)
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
            image_url=medicine.image_url,
            photo_annotations=parse_photo_annotations(medicine.photo_annotations),
            has_leaflet_summary=bool(_parse_leaflet_summary(medicine.leaflet_summary)),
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
        image_url=payload.image_url,
        photo_annotations=dump_photo_annotations(payload.photo_annotations),
    )
    db.add(medicine)
    db.flush()

    warning_days = get_family_warning_days(db, current_user.family_id)
    if payload.initial_batch is not None:
        init_batch = payload.initial_batch
        _, _, batch_status = compute_expiry_info(
            expire_date=init_batch.expire_date,
            opened_at=init_batch.opened_at,
            open_shelf_days=init_batch.open_shelf_days,
            warning_days=warning_days,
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
    loaded = _get_owned_medicine(
        db, medicine.id, current_user.family_id, warning_days=warning_days
    )
    return _to_medicine_detail(loaded, warning_days=warning_days)


@router.post("/upload-photo", response_model=MedicinePhotoUploadResponse)
def upload_medicine_photo(
    payload: MedicinePhotoUploadRequest,
    current_user: User = Depends(get_current_user),
) -> MedicinePhotoUploadResponse:
    """Persist a compressed medicine photo and return its static /uploads URL."""
    url = save_medicine_image_base64(payload.image_base64, current_user.family_id)
    return MedicinePhotoUploadResponse(image_url=url)


@router.get("/{med_id}", response_model=MedicineDetailOut)
def get_medicine_detail(
    med_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicineDetailOut:
    """Return medicine master profile and all batches sorted by effective expiration."""
    warning_days = get_family_warning_days(db, current_user.family_id)
    medicine = _get_owned_medicine(
        db, med_id, current_user.family_id, warning_days=warning_days
    )
    return _to_medicine_detail(medicine, warning_days=warning_days)


@router.put("/{med_id}", response_model=MedicineDetailOut)
def update_medicine(
    med_id: int,
    payload: MedicineUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicineDetailOut:
    """Update editable fields on a medicine master record."""
    warning_days = get_family_warning_days(db, current_user.family_id)
    medicine = _get_owned_medicine(
        db, med_id, current_user.family_id, warning_days=warning_days
    )
    fields = payload.model_fields_set
    old_image_url = medicine.image_url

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
    if "image_url" in fields:
        medicine.image_url = payload.image_url
    if "photo_annotations" in fields:
        medicine.photo_annotations = dump_photo_annotations(payload.photo_annotations)

    db.commit()
    if "image_url" in fields and old_image_url and old_image_url != medicine.image_url:
        _cleanup_unreferenced_image(db, old_image_url, exclude_med_id=medicine.id)
    loaded = _get_owned_medicine(
        db, med_id, current_user.family_id, warning_days=warning_days
    )
    return _to_medicine_detail(loaded, warning_days=warning_days)


@router.put("/{med_id}/photo", response_model=MedicineDetailOut)
def update_medicine_photo(
    med_id: int,
    payload: MedicinePhotoUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicineDetailOut:
    """Upload/replace/clear a medicine's physical photo and update pin annotations."""
    warning_days = get_family_warning_days(db, current_user.family_id)
    medicine = _get_owned_medicine(
        db, med_id, current_user.family_id, warning_days=warning_days
    )
    fields = payload.model_fields_set
    old_image_url = medicine.image_url

    if payload.clear_photo:
        medicine.image_url = None
        medicine.photo_annotations = None
    else:
        if payload.image_base64 and payload.image_base64.strip():
            medicine.image_url = save_medicine_image_base64(
                payload.image_base64,
                current_user.family_id,
            )
        elif "image_url" in fields:
            medicine.image_url = payload.image_url

        if "photo_annotations" in fields:
            medicine.photo_annotations = dump_photo_annotations(payload.photo_annotations)

    db.commit()
    if old_image_url and old_image_url != medicine.image_url:
        _cleanup_unreferenced_image(db, old_image_url, exclude_med_id=medicine.id)
    loaded = _get_owned_medicine(
        db, med_id, current_user.family_id, warning_days=warning_days
    )
    return _to_medicine_detail(loaded, warning_days=warning_days)


@router.delete("/{med_id}")
def delete_medicine(
    med_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a medicine and cascade delete its batches while retaining usage logs."""
    medicine = _get_owned_medicine(db, med_id, current_user.family_id)
    old_image_url = medicine.image_url
    deleted_med_id = medicine.id
    db.delete(medicine)
    db.commit()
    _cleanup_unreferenced_image(db, old_image_url, exclude_med_id=deleted_med_id)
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
