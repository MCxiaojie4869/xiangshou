from datetime import datetime
import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.health_profile import HealthProfile
from app.models.user import User
from app.schemas.health_profile import (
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
