from datetime import date, datetime, timedelta
import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import case, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.database import get_db
from app.models.batch import Batch
from app.models.family import Family
from app.models.health_profile import HealthProfile
from app.models.medication_plan import MedicationCheckin, MedicationPlan
from app.models.usage_log import UsageLog
from app.models.user import User
from app.schemas.health_profile import (
    EmergencyCardOut,
    EmergencyPlanItem,
    EmergencyRecentIntakeItem,
    HealthProfileCreateRequest,
    HealthProfileOut,
    HealthProfileUpdateRequest,
)
from app.security import get_current_user

router = APIRouter(prefix="/api/health-profiles", tags=["HealthProfiles"])


def _parse_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(item) for item in parsed if str(item).strip()]
    except Exception:
        pass
    return []


def serialize_health_profile(profile: HealthProfile) -> HealthProfileOut:
    """Convert HealthProfile ORM row into response schema with parsed tag lists."""
    return HealthProfileOut(
        id=profile.id,
        family_id=profile.family_id,
        user_id=profile.user_id,
        name=profile.name,
        relation=profile.relation,
        gender=profile.gender,
        birth_date=profile.birth_date,
        age_group=profile.age_group,
        allergies=_parse_json_list(profile.allergies),
        chronic_conditions=_parse_json_list(profile.chronic_conditions),
        special_status=profile.special_status,
        notes=profile.notes,
        is_managed=profile.is_managed,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


def ensure_user_health_profile(db: Session, user: User) -> HealthProfile:
    """Return or lazily create the default health profile linked to a registered user."""
    profile = db.scalar(select(HealthProfile).where(HealthProfile.user_id == user.id))
    if profile is None:
        profile = HealthProfile(
            family_id=user.family_id,
            user_id=user.id,
            name=user.nickname,
            relation=user.relation_label or "本人",
            gender=user.gender,
            birth_date=user.birth_date,
            age_group="成人通用",
            allergies="[]",
            chronic_conditions="[]",
            is_managed=False,
        )
        db.add(profile)
        db.flush()
    return profile


def sync_user_to_health_profile(db: Session, user: User) -> HealthProfile:
    """Synchronize user's display name, relation, gender, and birth_date into their profile."""
    profile = ensure_user_health_profile(db, user)
    profile.family_id = user.family_id
    profile.name = user.nickname
    if user.relation_label:
        profile.relation = user.relation_label
    profile.gender = user.gender
    profile.birth_date = user.birth_date
    profile.updated_at = datetime.now()
    return profile


@router.get("", response_model=list[HealthProfileOut])
def list_family_health_profiles(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[HealthProfileOut]:
    """List all health profiles in the current family (self first, then members, then managed)."""
    before_count = len(
        db.scalars(select(HealthProfile.id).where(HealthProfile.user_id == current_user.id)).all()
    )
    ensure_user_health_profile(db, current_user)
    if before_count == 0:
        db.commit()

    profiles = db.scalars(
        select(HealthProfile)
        .where(HealthProfile.family_id == current_user.family_id)
        .order_by(
            case((HealthProfile.user_id == current_user.id, 0), else_=1),
            case((HealthProfile.is_managed == False, 0), else_=1),  # noqa: E712
            HealthProfile.id.asc(),
        )
    ).all()
    return [serialize_health_profile(p) for p in profiles]


@router.post("", response_model=HealthProfileOut, status_code=status.HTTP_201_CREATED)
def create_managed_health_profile(
    payload: HealthProfileCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HealthProfileOut:
    """Create a managed family dependent health profile (elder, child, etc.)."""
    profile = HealthProfile(
        family_id=current_user.family_id,
        user_id=None,
        name=payload.name,
        relation=payload.relation,
        gender=payload.gender,
        birth_date=payload.birth_date,
        age_group=payload.age_group,
        allergies=json.dumps(payload.allergies, ensure_ascii=False),
        chronic_conditions=json.dumps(payload.chronic_conditions, ensure_ascii=False),
        special_status=payload.special_status,
        notes=payload.notes,
        is_managed=True,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return serialize_health_profile(profile)


@router.patch("/{profile_id}", response_model=HealthProfileOut)
def update_health_profile(
    profile_id: int,
    payload: HealthProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HealthProfileOut:
    """Update health details on own profile, managed dependent, or (if admin) any family profile."""
    profile = db.scalar(
        select(HealthProfile).where(
            HealthProfile.id == profile_id,
            HealthProfile.family_id == current_user.family_id,
        )
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="健康档案不存在")

    if (
        not profile.is_managed
        and profile.user_id != current_user.id
        and current_user.role != "admin"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅本人或家庭管理员可修改其他成员的个人健康档案",
        )

    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        profile.name = payload.name
    if "relation" in fields and payload.relation is not None:
        profile.relation = payload.relation
    if "gender" in fields:
        profile.gender = payload.gender
    if "birth_date" in fields:
        profile.birth_date = payload.birth_date
    if "age_group" in fields and payload.age_group is not None:
        profile.age_group = payload.age_group
    if "allergies" in fields and payload.allergies is not None:
        profile.allergies = json.dumps(payload.allergies, ensure_ascii=False)
    if "chronic_conditions" in fields and payload.chronic_conditions is not None:
        profile.chronic_conditions = json.dumps(payload.chronic_conditions, ensure_ascii=False)
    if "special_status" in fields:
        profile.special_status = payload.special_status
    if "notes" in fields:
        profile.notes = payload.notes

    profile.updated_at = datetime.now()
    db.commit()
    db.refresh(profile)
    return serialize_health_profile(profile)


@router.delete("/{profile_id}")
def delete_managed_health_profile(
    profile_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a managed dependent profile; registered users' own profiles cannot be deleted."""
    profile = db.scalar(
        select(HealthProfile).where(
            HealthProfile.id == profile_id,
            HealthProfile.family_id == current_user.family_id,
        )
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="健康档案不存在")
    if not profile.is_managed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="已注册家庭成员的个人健康档案不可直接删除",
        )
    db.delete(profile)
    db.commit()
    return {"message": "健康档案已删除"}


def _compute_age_years(birth_date: date | None, ref_today: date) -> int | None:
    if birth_date is None or birth_date > ref_today:
        return None
    years = ref_today.year - birth_date.year
    if (ref_today.month, ref_today.day) < (birth_date.month, birth_date.day):
        years -= 1
    return max(0, years)


def _format_qty(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return f"{value:g}"


@router.get("/{profile_id}/emergency-card", response_model=EmergencyCardOut)
def get_emergency_card(
    profile_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmergencyCardOut:
    """Aggregate allergies, chronic conditions, routine plans, and 7-day intakes for ER visits."""
    profile = db.scalar(
        select(HealthProfile).where(
            HealthProfile.id == profile_id,
            HealthProfile.family_id == current_user.family_id,
        )
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="健康档案不存在")

    family = db.get(Family, current_user.family_id)
    family_name = family.name if family is not None else "家庭药箱"
    now_dt = datetime.now()
    today = now_dt.date()
    profile_out = serialize_health_profile(profile)
    age_years = _compute_age_years(profile.birth_date, today)

    plan_match = [
        MedicationPlan.patient_profile_id == profile.id,
        (MedicationPlan.patient_profile_id.is_(None))
        & (MedicationPlan.patient_name == profile.name),
    ]
    if profile.user_id is not None:
        plan_match.append(
            (MedicationPlan.patient_profile_id.is_(None))
            & (MedicationPlan.patient_name.is_(None))
            & (MedicationPlan.created_by == profile.user_id)
        )

    plans = list(
        db.scalars(
            select(MedicationPlan)
            .options(selectinload(MedicationPlan.medicine))
            .where(
                MedicationPlan.family_id == current_user.family_id,
                MedicationPlan.is_active.is_(True),
                or_(*plan_match),
            )
            .order_by(MedicationPlan.time_slot.asc(), MedicationPlan.id.asc())
        ).all()
    )

    plan_ids = [p.id for p in plans]
    checked_today_ids: set[int] = set()
    if plan_ids:
        checked_today_ids = set(
            db.scalars(
                select(MedicationCheckin.plan_id).where(
                    MedicationCheckin.plan_id.in_(plan_ids),
                    MedicationCheckin.checkin_date == today,
                )
            ).all()
        )

    active_plans = [
        EmergencyPlanItem(
            plan_id=p.id,
            med_id=p.med_id,
            medicine_name=p.medicine.name if p.medicine is not None else p.title,
            category=p.medicine.category if p.medicine is not None else "常规用药",
            image_url=p.medicine.image_url if p.medicine is not None else None,
            dose_amount=p.dose_amount,
            dose_unit=p.dose_unit,
            time_slot=p.time_slot,
            frequency=p.frequency,
            note=p.note,
            checked_in_today=p.id in checked_today_ids,
        )
        for p in plans
    ]

    log_match = [
        UsageLog.patient_profile_id == profile.id,
        (UsageLog.patient_profile_id.is_(None)) & (UsageLog.patient_name == profile.name),
    ]
    if profile.user_id is not None:
        log_match.append(
            (UsageLog.patient_profile_id.is_(None))
            & (UsageLog.patient_name.is_(None))
            & (UsageLog.user_id == profile.user_id)
        )

    cutoff = now_dt - timedelta(days=7)
    logs = list(
        db.scalars(
            select(UsageLog)
            .options(joinedload(UsageLog.batch).joinedload(Batch.medicine))
            .where(
                UsageLog.family_id == current_user.family_id,
                UsageLog.action_type == "OUT_FEFO",
                UsageLog.created_at >= cutoff,
                or_(*log_match),
            )
            .order_by(UsageLog.created_at.desc(), UsageLog.id.desc())
            .limit(20)
        ).all()
    )

    recent_intakes: list[EmergencyRecentIntakeItem] = []
    for log in logs:
        batch = log.batch
        med = batch.medicine if batch is not None else None
        recent_intakes.append(
            EmergencyRecentIntakeItem(
                log_id=log.id,
                med_id=med.id if med is not None else None,
                medicine_name=med.name if med is not None else "已删除药品",
                category=med.category if med is not None else None,
                image_url=med.image_url if med is not None else None,
                amount=round(abs(log.delta), 4),
                unit=batch.unit if batch is not None else "份",
                note=log.note,
                taken_at=log.created_at,
            )
        )

    info_parts = [f"{profile_out.name}（{profile_out.relation}·{profile_out.age_group}"]
    if profile_out.gender:
        info_parts[0] += f"·{profile_out.gender}"
    if age_years is not None:
        info_parts[0] += f"·{age_years}岁"
    info_parts[0] += "）"

    allergy_line = (
        "、".join(profile_out.allergies) if profile_out.allergies else "无已知记录"
    )
    chronic_parts: list[str] = []
    if profile_out.chronic_conditions:
        chronic_parts.append("、".join(profile_out.chronic_conditions))
    if profile_out.special_status and profile_out.special_status != "无特殊":
        chronic_parts.append(f"特殊提醒：{profile_out.special_status}")
    if profile_out.notes:
        chronic_parts.append(f"备注：{profile_out.notes}")
    chronic_line = "；".join(chronic_parts) if chronic_parts else "暂无记录"

    plan_lines = (
        [
            f"- {p.time_slot} {p.medicine_name}（每次{_format_qty(p.dose_amount)}{p.dose_unit}，{p.frequency}{'，今日已服' if p.checked_in_today else ''}）"
            for p in active_plans
        ]
        if active_plans
        else ["- 暂无常规在服计划"]
    )
    intake_lines = (
        [
            f"- {item.taken_at.strftime('%m-%d %H:%M')} {item.medicine_name} {_format_qty(item.amount)}{item.unit}{f'（{item.note}）' if item.note else ''}"
            for item in recent_intakes
        ]
        if recent_intakes
        else ["- 近 7 天无出库服药记录"]
    )

    copy_lines = [
        f"【箱守 · 就医速览急救卡】（{now_dt.strftime('%Y-%m-%d %H:%M')}）",
        f"患者：{info_parts[0]} | 家庭：{family_name}",
        f"【重点！药物过敏史】：{allergy_line}",
        f"【慢病 / 特殊状况】：{chronic_line}",
        "【常规在服药计划】：",
        *plan_lines,
        "【近 7 天实际服药记录】：",
        *intake_lines,
        "（以上由箱守家庭智能药箱自动汇总，仅供参考，请向接诊医师核实）",
    ]

    return EmergencyCardOut(
        generated_at=now_dt,
        family_name=family_name,
        profile=profile_out,
        age_years=age_years,
        active_plans=active_plans,
        recent_intakes_7d=recent_intakes,
        copy_text="\n".join(copy_lines),
    )
