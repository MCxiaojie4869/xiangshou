from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.family import Family
from app.models.user import User
from app.schemas.auth import (
    FamilyBrief,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)
from app.security import (
    create_access_token,
    generate_invite_code,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Auth"])


def _build_token_response(user: User, family: Family) -> TokenResponse:
    token = create_access_token(user_id=user.id, username=user.username)
    user_out = UserOut(
        id=user.id,
        username=user.username,
        nickname=user.nickname,
        family_id=user.family_id,
        role=user.role,
        created_at=user.created_at,
        family=FamilyBrief.model_validate(family),
    )
    return TokenResponse(access_token=token, user=user_out)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Register a new user and automatically create a default family cabinet."""
    existing = db.scalar(select(User.id).where(User.username == payload.username))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="用户名已存在",
        )

    nickname = payload.nickname or payload.username
    family = Family(
        name=f"{nickname}的家庭药箱",
        invite_code=generate_invite_code(db),
    )
    db.add(family)
    db.flush()

    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        nickname=nickname,
        family_id=family.id,
        role="admin",
    )
    db.add(user)
    db.commit()
    db.refresh(family)
    db.refresh(user)
    return _build_token_response(user, family)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate by username/password and return a JWT token."""
    user = db.scalar(
        select(User).options(joinedload(User.family)).where(User.username == payload.username)
    )
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
        )
    return _build_token_response(user, user.family)


@router.get("/me", response_model=UserOut)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    """Return the authenticated user's profile and family summary."""
    family = db.get(Family, current_user.family_id)
    return UserOut(
        id=current_user.id,
        username=current_user.username,
        nickname=current_user.nickname,
        family_id=current_user.family_id,
        role=current_user.role,
        created_at=current_user.created_at,
        family=FamilyBrief.model_validate(family),
    )
