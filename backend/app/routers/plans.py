from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import (
    HealthProfile,
    MedicationCheckin,
    MedicationPlan,
    Medicine,
    User,
)
from app.schemas import (
    MedicationPlanCheckinRequest,
    MedicationPlanCheckinResponse,
    MedicationPlanCreate,
    MedicationPlanOut,
    MedicationPlanUpdate,
    TakeDeductionItem,
    TodayPlansSummaryOut,
)
from app.security import get_current_user
from app.routers.medicines import parse_photo_annotations
from app.services.expiry_engine import STATUS_EXPIRED, compute_expiry_info
from app.services.fefo_service import execute_fefo_take

router = APIRouter(prefix="/api/plans", tags=["MedicationPlans"])

QTY_EPSILON = 1e-9


def _compute_plan_access(
    plan: MedicationPlan,
    current_user: User,
) -> tuple[str, bool, bool, str | None]:
    """Return (ownership_type, can_checkin, can_manage, checkin_hint) for current_user."""
    is_admin = current_user.role == "admin"
    profile = plan.patient_profile

    if profile is not None:
        if profile.user_id is not None and not profile.is_managed:
            if profile.user_id == current_user.id:
                return "self", True, True, None
            owner_name = profile.name or plan.patient_name or "该成员"
            return "other_member", False, is_admin, f"仅限 {owner_name} 本人打卡"

        target_name = profile.name or plan.patient_name or "家人"
        return (
            "managed",
            True,
            is_admin or plan.created_by == current_user.id,
            f"代管成员 · 可协助 {target_name} 打卡",
        )

    if plan.created_by == current_user.id or is_admin:
        return "unassigned", True, True, None
    return "other_member", False, False, "仅限计划创建者或管理员打卡"


def _serialize_plan(
    plan: MedicationPlan,
    current_user: User,
    today: date | None = None,
) -> MedicationPlanOut:
    ref_today = today or date.today()
    med = plan.medicine

    available_qty = 0.0
    unit: str | None = None
    for batch in med.batches:
        _, _, b_status = compute_expiry_info(
            batch.expire_date,
            batch.opened_at,
            batch.open_shelf_days,
            today=ref_today,
        )
        if batch.qty > QTY_EPSILON:
            if unit is None:
                unit = batch.unit
            if b_status != STATUS_EXPIRED:
                available_qty += batch.qty
    if unit is None and med.batches:
        unit = med.batches[0].unit
    available_qty = round(available_qty, 4)
    if available_qty <= QTY_EPSILON:
        available_qty = 0.0

    checkin_by_date = {c.checkin_date: c for c in plan.checkins}
    today_checkin = checkin_by_date.get(ref_today)
    checked_in_today = today_checkin is not None
    checked_in_at: datetime | None = (
        today_checkin.created_at if today_checkin is not None else None
    )
    checked_in_by_name: str | None = (
        today_checkin.user.nickname
        if today_checkin is not None and today_checkin.user is not None
        else None
    )

    cursor = ref_today if checked_in_today else (ref_today - timedelta(days=1))
    streak = 0
    while cursor in checkin_by_date:
        streak += 1
        cursor -= timedelta(days=1)

    ownership_type, can_checkin, can_manage, checkin_hint = _compute_plan_access(
        plan,
        current_user,
    )

    return MedicationPlanOut(
        id=plan.id,
        family_id=plan.family_id,
        med_id=plan.med_id,
        medicine_name=med.name,
        medicine_category=med.category or "",
        medicine_location=med.location,
        medicine_available_qty=available_qty,
        medicine_unit=unit,
        medicine_image_url=med.image_url,
        medicine_photo_annotations=parse_photo_annotations(med.photo_annotations),
        patient_profile_id=plan.patient_profile_id,
        patient_name=plan.patient_name,
        title=plan.title,
        dose_amount=plan.dose_amount,
        dose_unit=plan.dose_unit,
        time_slot=plan.time_slot,
        frequency=plan.frequency,
        note=plan.note,
        is_active=plan.is_active,
        ownership_type=ownership_type,
        can_checkin=can_checkin,
        can_manage=can_manage,
        checkin_hint=checkin_hint,
        checked_in_today=checked_in_today,
        checked_in_at=checked_in_at,
        checked_in_by_name=checked_in_by_name,
        streak_days=streak,
        created_at=plan.created_at,
    )


def _get_owned_plan(db: Session, plan_id: int, family_id: int) -> MedicationPlan:
    plan = db.scalar(
        select(MedicationPlan)
        .options(
            selectinload(MedicationPlan.medicine).selectinload(Medicine.batches),
            selectinload(MedicationPlan.patient_profile),
            selectinload(MedicationPlan.checkins).selectinload(MedicationCheckin.user),
        )
        .where(MedicationPlan.id == plan_id, MedicationPlan.family_id == family_id)
    )
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用药计划不存在")
    return plan


def _resolve_patient_profile(
    db: Session,
    family_id: int,
    patient_profile_id: int | None,
) -> HealthProfile | None:
    if patient_profile_id is None:
        return None
    profile = db.scalar(
        select(HealthProfile).where(
            HealthProfile.id == patient_profile_id,
            HealthProfile.family_id == family_id,
        )
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定的用药人健康档案不存在",
        )
    return profile


def _ensure_can_assign_profile(
    current_user: User,
    profile: HealthProfile | None,
) -> None:
    if profile is None or current_user.role == "admin":
        return
    if profile.user_id is not None and not profile.is_managed and profile.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="普通成员只能为本人或代管老人/儿童创建用药计划",
        )


@router.get("/today", response_model=TodayPlansSummaryOut)
def list_today_plans(
    include_inactive: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TodayPlansSummaryOut:
    """List today's medication plans and check-in summary for the current family."""
    today = date.today()
    rows = db.scalars(
        select(MedicationPlan)
        .options(
            selectinload(MedicationPlan.medicine).selectinload(Medicine.batches),
            selectinload(MedicationPlan.patient_profile),
            selectinload(MedicationPlan.checkins).selectinload(MedicationCheckin.user),
        )
        .where(MedicationPlan.family_id == current_user.family_id)
    ).all()

    serialized = [_serialize_plan(row, current_user, today=today) for row in rows]
    active_items = [item for item in serialized if item.is_active]
    completed_count = sum(1 for item in active_items if item.checked_in_today)
    total_active = len(active_items)

    actionable_items = [item for item in active_items if item.can_checkin]
    actionable_total = len(actionable_items)
    actionable_completed = sum(1 for item in actionable_items if item.checked_in_today)

    visible = [item for item in serialized if include_inactive or item.is_active]
    visible.sort(
        key=lambda item: (
            not item.is_active,
            not item.can_checkin,
            item.checked_in_today,
            item.time_slot,
            item.id,
        )
    )

    return TodayPlansSummaryOut(
        today=today,
        total_active=total_active,
        completed_count=completed_count,
        pending_count=max(0, total_active - completed_count),
        actionable_total=actionable_total,
        actionable_completed=actionable_completed,
        actionable_pending=max(0, actionable_total - actionable_completed),
        plans=visible,
    )


@router.post("", response_model=MedicationPlanOut, status_code=status.HTTP_201_CREATED)
def create_plan(
    payload: MedicationPlanCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicationPlanOut:
    """Create a recurring daily medication plan linked to a family medicine."""
    medicine = db.scalar(
        select(Medicine)
        .options(selectinload(Medicine.batches))
        .where(
            Medicine.id == payload.med_id,
            Medicine.family_id == current_user.family_id,
        )
    )
    if medicine is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="关联药品不存在")

    patient_profile = _resolve_patient_profile(
        db,
        current_user.family_id,
        payload.patient_profile_id,
    )
    _ensure_can_assign_profile(current_user, patient_profile)
    default_unit = medicine.batches[0].unit if medicine.batches else "份"

    plan = MedicationPlan(
        family_id=current_user.family_id,
        med_id=medicine.id,
        patient_profile_id=patient_profile.id if patient_profile else None,
        patient_name=patient_profile.name if patient_profile else None,
        title=payload.title or f"每日服用 {medicine.name}",
        dose_amount=round(payload.dose_amount, 4),
        dose_unit=payload.dose_unit or default_unit,
        time_slot=payload.time_slot,
        frequency=payload.frequency,
        note=payload.note,
        is_active=True,
        created_by=current_user.id,
    )
    db.add(plan)
    db.commit()
    loaded = _get_owned_plan(db, plan.id, current_user.family_id)
    return _serialize_plan(loaded, current_user)


@router.patch("/{plan_id}", response_model=MedicationPlanOut)
def update_plan(
    plan_id: int,
    payload: MedicationPlanUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicationPlanOut:
    """Update fields or pause/resume an existing family medication plan."""
    plan = _get_owned_plan(db, plan_id, current_user.family_id)
    _, _, can_manage, _ = _compute_plan_access(plan, current_user)
    if not can_manage:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权修改或删除他人的个人用药计划",
        )

    fields = payload.model_fields_set

    if "patient_profile_id" in fields:
        patient_profile = _resolve_patient_profile(
            db,
            current_user.family_id,
            payload.patient_profile_id,
        )
        _ensure_can_assign_profile(current_user, patient_profile)
        plan.patient_profile_id = patient_profile.id if patient_profile else None
        plan.patient_name = patient_profile.name if patient_profile else None

    if "title" in fields and payload.title is not None:
        plan.title = payload.title
    if "dose_amount" in fields and payload.dose_amount is not None:
        plan.dose_amount = round(payload.dose_amount, 4)
    if "dose_unit" in fields and payload.dose_unit is not None:
        plan.dose_unit = payload.dose_unit
    if "time_slot" in fields and payload.time_slot is not None:
        plan.time_slot = payload.time_slot
    if "frequency" in fields and payload.frequency is not None:
        plan.frequency = payload.frequency
    if "note" in fields:
        plan.note = payload.note
    if "is_active" in fields and payload.is_active is not None:
        plan.is_active = payload.is_active

    db.commit()
    loaded = _get_owned_plan(db, plan.id, current_user.family_id)
    return _serialize_plan(loaded, current_user)


@router.delete("/{plan_id}")
def delete_plan(
    plan_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a medication plan and its check-in history."""
    plan = _get_owned_plan(db, plan_id, current_user.family_id)
    _, _, can_manage, _ = _compute_plan_access(plan, current_user)
    if not can_manage:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权修改或删除他人的个人用药计划",
        )
    db.delete(plan)
    db.commit()
    return {"message": "已删除用药计划"}


@router.post("/{plan_id}/checkin", response_model=MedicationPlanCheckinResponse)
def checkin_plan(
    plan_id: int,
    payload: MedicationPlanCheckinRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicationPlanCheckinResponse:
    """Record today's check-in for a plan and optionally deduct FEFO stock."""
    today = date.today()
    plan = _get_owned_plan(db, plan_id, current_user.family_id)
    _, can_checkin, _, checkin_hint = _compute_plan_access(plan, current_user)
    if not can_checkin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"{checkin_hint or '无权为该计划打卡'}，不能替其他独立账号成员代点打卡",
        )

    if not plan.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该用药计划已暂停，请先启用后再打卡",
        )

    existing = db.scalar(
        select(MedicationCheckin).where(
            MedicationCheckin.plan_id == plan.id,
            MedicationCheckin.checkin_date == today,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="今日已完成该用药打卡，无需重复扣减库存",
        )

    patient_profile = _resolve_patient_profile(
        db,
        current_user.family_id,
        plan.patient_profile_id,
    )

    deducted_amount = 0.0
    remaining_available_qty: float | None = None
    deductions: list[TakeDeductionItem] = []

    if payload.deduct_stock:
        take_result = execute_fefo_take(
            db=db,
            medicine=plan.medicine,
            user=current_user,
            amount=plan.dose_amount,
            note=payload.note or f"用药打卡：{plan.title}",
            patient_profile=patient_profile,
            today=today,
        )
        deducted_amount = float(take_result["total_deducted"])
        remaining_available_qty = float(take_result["remaining_available_qty"])
        deductions = [TakeDeductionItem(**item) for item in take_result["deductions"]]

    checkin = MedicationCheckin(
        plan_id=plan.id,
        family_id=current_user.family_id,
        user_id=current_user.id,
        checkin_date=today,
        deducted_amount=deducted_amount,
        note=payload.note,
    )
    db.add(checkin)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="今日已完成该用药打卡，无需重复扣减库存",
        ) from exc

    loaded = _get_owned_plan(db, plan.id, current_user.family_id)
    serialized = _serialize_plan(loaded, current_user, today=today)
    if remaining_available_qty is None:
        remaining_available_qty = serialized.medicine_available_qty

    msg = (
        f"已完成「{plan.title}」用药打卡，并扣减 {deducted_amount:g} {plan.dose_unit}库存"
        if payload.deduct_stock
        else f"已记录「{plan.title}」今日用药打卡（未扣减库存）"
    )
    return MedicationPlanCheckinResponse(
        plan=serialized,
        checkin_date=today,
        deducted_amount=deducted_amount,
        remaining_available_qty=remaining_available_qty,
        deductions=deductions,
        message=msg,
    )
