from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.family import Family
from app.models.user import User
from app.schemas.family import (
    FamilyDetailOut,
    FamilyMemberOut,
    JoinFamilyRequest,
    UpdateFamilyRequest,
)
from app.security import get_current_user

router = APIRouter(prefix="/api/family", tags=["Family"])


def _build_family_detail(db: Session, family_id: int) -> FamilyDetailOut:
    family = db.get(Family, family_id)
    if family is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="家庭空间不存在")

    members = db.scalars(
        select(User)
        .where(User.family_id == family_id)
        .order_by(case((User.role == "admin", 0), else_=1), User.id.asc())
    ).all()
    return FamilyDetailOut(
        id=family.id,
        name=family.name,
        invite_code=family.invite_code,
        created_at=family.created_at,
        members=[FamilyMemberOut.model_validate(m) for m in members],
    )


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

    current_user.family_id = target.id
    current_user.role = "member"
    db.commit()
    return _build_family_detail(db, target.id)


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
