from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.family import Family
from app.models.health_profile import HealthProfile
from app.models.user import User
from app.schemas.family import (
    FamilyDetailOut,
    FamilyMemberOut,
    JoinFamilyRequest,
    LeaveFamilyRequest,
    TransferAdminRequest,
    UpdateFamilyRequest,
)
from app.security import generate_invite_code, get_current_user

router = APIRouter(prefix="/api/family", tags=["Family"])


def _build_family_detail(db: Session, family_id: int) -> FamilyDetailOut:
    family = db.get(Family, family_id)
    if family is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="家庭空间不存在")

    members = db.scalars(
        select(User)
        .where(User.family_id == family_id, User.is_active == True)  # noqa: E712
        .order_by(case((User.role == "admin", 0), else_=1), User.id.asc())
    ).all()
    return FamilyDetailOut(
        id=family.id,
        name=family.name,
        invite_code=family.invite_code,
        created_at=family.created_at,
        members=[FamilyMemberOut.model_validate(m) for m in members],
    )


def promote_next_admin_if_needed(
    db: Session,
    family_id: int,
    leaving_user: User,
) -> None:
    """Promote the earliest remaining active member to admin if the sole admin is leaving."""
    if leaving_user.role != "admin":
        return

    remaining = list(
        db.scalars(
            select(User)
            .where(
                User.family_id == family_id,
                User.id != leaving_user.id,
                User.is_active == True,  # noqa: E712
            )
            .order_by(User.id.asc())
        ).all()
    )
    if remaining and not any(member.role == "admin" for member in remaining):
        remaining[0].role = "admin"


def _move_user_health_profile(db: Session, user_id: int, target_family_id: int) -> None:
    profile = db.scalar(select(HealthProfile).where(HealthProfile.user_id == user_id))
    if profile is not None:
        profile.family_id = target_family_id


@router.get("", response_model=FamilyDetailOut)
def get_family_detail(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyDetailOut:
    """Return the current user's family info, invite code, and members."""
    return _build_family_detail(db, current_user.family_id)


@router.post("/join", response_model=FamilyDetailOut)
def join_family(
    payload: JoinFamilyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyDetailOut:
    """Switch current user into the target family identified by invite code."""
    target = db.scalar(select(Family).where(Family.invite_code == payload.invite_code))
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="邀请码无效，未找到对应家庭",
        )
    if target.id == current_user.family_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="您当前已在该家庭空间中",
        )

    promote_next_admin_if_needed(db, current_user.family_id, current_user)
    current_user.family_id = target.id
    current_user.role = "member"
    _move_user_health_profile(db, current_user.id, target.id)
    db.commit()
    return _build_family_detail(db, target.id)


@router.post("/leave", response_model=FamilyDetailOut)
def leave_family(
    payload: LeaveFamilyRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyDetailOut:
    """Leave a shared family and create a fresh personal family cabinet as admin."""
    member_count = (
        db.scalar(
            select(func.count(User.id)).where(
                User.family_id == current_user.family_id,
                User.is_active == True,  # noqa: E712
            )
        )
        or 0
    )
    if member_count <= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="当前家庭仅您一人，无需退出；如需更换家庭请直接输入目标邀请码加入",
        )

    promote_next_admin_if_needed(db, current_user.family_id, current_user)

    new_name = (
        payload.new_family_name
        if payload is not None and payload.new_family_name
        else f"{current_user.nickname}的家庭药箱"
    )
    new_family = Family(
        name=new_name,
        invite_code=generate_invite_code(db),
    )
    db.add(new_family)
    db.flush()

    current_user.family_id = new_family.id
    current_user.role = "admin"
    _move_user_health_profile(db, current_user.id, new_family.id)
    db.commit()
    return _build_family_detail(db, new_family.id)


@router.post("/reset-invite-code", response_model=FamilyDetailOut)
def reset_invite_code(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyDetailOut:
    """Allow an administrator to regenerate the 6-character family invite code."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅家庭管理员可重置邀请码",
        )
    family = db.get(Family, current_user.family_id)
    if family is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="家庭空间不存在")

    family.invite_code = generate_invite_code(db)
    db.commit()
    return _build_family_detail(db, family.id)


@router.post("/transfer-admin", response_model=FamilyDetailOut)
def transfer_admin(
    payload: TransferAdminRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyDetailOut:
    """Transfer administrator privileges to another member in the same family."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅家庭管理员可转让管理权限",
        )
    if payload.target_user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="您当前已是管理员",
        )

    target_user = db.scalar(
        select(User).where(
            User.id == payload.target_user_id,
            User.family_id == current_user.family_id,
            User.is_active == True,  # noqa: E712
        )
    )
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未在当前家庭中找到该成员",
        )

    target_user.role = "admin"
    current_user.role = "member"
    db.commit()
    return _build_family_detail(db, current_user.family_id)


@router.delete("/members/{user_id}", response_model=FamilyDetailOut)
def remove_family_member(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyDetailOut:
    """Allow an administrator to remove another member into a fresh personal cabinet."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅家庭管理员可移出成员",
        )
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="不能移出自己，如需离开请点击退出当前家庭",
        )

    target_user = db.scalar(
        select(User).where(
            User.id == user_id,
            User.family_id == current_user.family_id,
            User.is_active == True,  # noqa: E712
        )
    )
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未在当前家庭中找到该成员",
        )

    personal_family = Family(
        name=f"{target_user.nickname}的家庭药箱",
        invite_code=generate_invite_code(db),
    )
    db.add(personal_family)
    db.flush()

    target_user.family_id = personal_family.id
    target_user.role = "admin"
    _move_user_health_profile(db, target_user.id, personal_family.id)
    db.commit()
    return _build_family_detail(db, current_user.family_id)


@router.patch("", response_model=FamilyDetailOut)
def update_family(
    payload: UpdateFamilyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyDetailOut:
    """Allow a family administrator to rename the family cabinet."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅家庭管理员可修改家庭名称",
        )
    family = db.get(Family, current_user.family_id)
    if family is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="家庭空间不存在")

    family.name = payload.name
    db.commit()
    return _build_family_detail(db, family.id)
