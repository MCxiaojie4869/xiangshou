from datetime import datetime, timedelta
import secrets

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import get_db
from app.models.auth_security import LoginLog, RefreshToken, VerificationCode
from app.models.family import Family
from app.models.user import User
from app.routers.family import promote_next_admin_if_needed
from app.routers.health_profiles import (
    ensure_user_health_profile,
    sync_user_to_health_profile,
)
from app.schemas.auth import (
    EMAIL_PATTERN,
    PHONE_PATTERN,
    BindContactRequest,
    CaptchaResponse,
    ChangePasswordRequest,
    DeactivateAccountRequest,
    FamilyBrief,
    LoginCodeRequest,
    LoginLogOut,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SendCodeRequest,
    SendCodeResponse,
    TokenResponse,
    UpdateProfileRequest,
    UserOut,
)
from app.services.captcha_service import (
    create_captcha,
    verify_and_consume_captcha,
)
from app.security import (
    create_access_token,
    generate_invite_code,
    get_current_user,
    hash_password,
    hash_token,
    issue_refresh_token,
    mask_email,
    mask_phone,
    revoke_user_refresh_tokens,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Auth"])


def _extract_client_type(request: Request) -> str:
    raw = (request.headers.get("X-Client-Type") or "H5").strip()
    return raw[:32] or "H5"


def _extract_client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    if request.client:
        return (request.client.host or "")[:64] or None
    return None


def _record_login_log(
    db: Session,
    *,
    user_id: int,
    login_method: str,
    request: Request,
    success: bool,
    detail: str | None = None,
) -> None:
    db.add(
        LoginLog(
            user_id=user_id,
            login_method=login_method,
            client_type=_extract_client_type(request),
            ip_address=_extract_client_ip(request),
            success=success,
            detail=detail,
        )
    )


def _build_user_out(user: User, family: Family) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        nickname=user.nickname,
        avatar_url=user.avatar_url,
        phone_masked=mask_phone(user.phone),
        email_masked=mask_email(user.email),
        phone_bound=bool(user.phone),
        email_bound=bool(user.email),
        gender=user.gender,
        birth_date=user.birth_date,
        relation_label=user.relation_label,
        bio=user.bio,
        family_id=user.family_id,
        role=user.role,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        family=FamilyBrief.model_validate(family),
    )


def _issue_session_tokens(
    db: Session,
    user: User,
    family: Family,
    client_type: str = "H5",
) -> TokenResponse:
    access_token = create_access_token(
        user_id=user.id,
        username=user.username,
        token_version=user.token_version,
    )
    refresh_token = issue_refresh_token(db, user, device_info=client_type)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=_build_user_out(user, family),
    )


def _verify_captcha_if_present(
    captcha_id: str | None,
    captcha_code: str | None,
) -> None:
    if captcha_id is not None or captcha_code is not None:
        if not verify_and_consume_captcha(captcha_id, captcha_code):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="图形验证码错误或已过期，请点击图片刷新重试",
            )


@router.get("/captcha", response_model=CaptchaResponse)
def get_graphic_captcha() -> CaptchaResponse:
    """Issue a 4-character alphanumeric graphic captcha PNG as base64 data URL."""
    captcha_id, _code, image_base64, expires_in = create_captcha()
    return CaptchaResponse(
        captcha_id=captcha_id,
        image_base64=image_base64,
        expires_in=expires_in,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Register a new user (11-digit phone required) and create default family cabinet."""
    _verify_captcha_if_present(payload.captcha_id, payload.captcha_code)

    dup_phone = db.scalar(
        select(User.id).where(User.phone == payload.phone, User.is_active == True)  # noqa: E712
    )
    if dup_phone is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该手机号已被注册")

    resolved_username = payload.username or payload.phone
    existing = db.scalar(select(User.id).where(User.username == resolved_username))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="用户名已存在",
        )
    if payload.email:
        dup_email = db.scalar(
            select(User.id).where(User.email == payload.email, User.is_active == True)  # noqa: E712
        )
        if dup_email is not None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该邮箱已被注册")

    nickname = payload.nickname or (
        payload.username if payload.username else f"用户{payload.phone[-4:]}"
    )
    family = Family(
        name=f"{nickname}的家庭药箱",
        invite_code=generate_invite_code(db),
    )
    db.add(family)
    db.flush()

    user = User(
        username=resolved_username,
        password_hash=hash_password(payload.password),
        nickname=nickname,
        phone=payload.phone,
        email=payload.email,
        relation_label=payload.relation_label or "本人",
        family_id=family.id,
        role="admin",
        last_login_at=datetime.now(),
        is_active=True,
    )
    db.add(user)
    db.flush()

    ensure_user_health_profile(db, user)
    _record_login_log(
        db,
        user_id=user.id,
        login_method="register",
        request=request,
        success=True,
        detail="注册并创建家庭药箱",
    )
    token_res = _issue_session_tokens(db, user, family, client_type=_extract_client_type(request))
    db.commit()
    return token_res


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate by phone/email/username + password with brute-force lockout protection."""
    _verify_captcha_if_present(payload.captcha_id, payload.captcha_code)
    ident = payload.username.strip()
    user = db.scalar(
        select(User)
        .options(joinedload(User.family))
        .where(
            or_(
                User.username == ident,
                User.phone == ident,
                User.email == ident.lower(),
            )
        )
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="该账号已注销",
        )

    now = datetime.now()
    if user.locked_until and user.locked_until > now:
        _record_login_log(
            db,
            user_id=user.id,
            login_method="password",
            request=request,
            success=False,
            detail="账号临时锁定拦截",
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"连续输错密码次数过多，账号已临时锁定，请 {settings.LOGIN_LOCK_MINUTES} 分钟后重试或通过验证码重置密码",
        )

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_count = (user.failed_login_count or 0) + 1
        if user.failed_login_count >= settings.LOGIN_MAX_FAILED_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=settings.LOGIN_LOCK_MINUTES)
            _record_login_log(
                db,
                user_id=user.id,
                login_method="password",
                request=request,
                success=False,
                detail="连续密码错误触发临时锁定",
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"连续输错密码 {settings.LOGIN_MAX_FAILED_ATTEMPTS} 次，账号已临时锁定 {settings.LOGIN_LOCK_MINUTES} 分钟",
            )
        remaining = settings.LOGIN_MAX_FAILED_ATTEMPTS - user.failed_login_count
        _record_login_log(
            db,
            user_id=user.id,
            login_method="password",
            request=request,
            success=False,
            detail=f"密码错误（剩余 {remaining} 次尝试机会）",
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"用户名或密码错误（再错 {remaining} 次将临时锁定）",
        )

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    ensure_user_health_profile(db, user)
    _record_login_log(
        db,
        user_id=user.id,
        login_method="password",
        request=request,
        success=True,
        detail="密码登录成功",
    )
    token_res = _issue_session_tokens(
        db,
        user,
        user.family,
        client_type=_extract_client_type(request),
    )
    db.commit()
    return token_res


@router.post("/refresh", response_model=TokenResponse)
def refresh_session(
    payload: RefreshTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Rotate an active refresh token and issue a fresh access + refresh token pair."""
    rt = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_token(payload.refresh_token),
            RefreshToken.revoked == False,  # noqa: E712
        )
    )
    if rt is None or rt.expires_at <= datetime.now():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录凭证已失效或已过期，请重新登录",
        )

    user = db.scalar(
        select(User).options(joinedload(User.family)).where(User.id == rt.user_id)
    )
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户不存在或已注销",
        )

    rt.revoked = True
    token_res = _issue_session_tokens(
        db,
        user,
        user.family,
        client_type=_extract_client_type(request),
    )
    db.commit()
    return token_res


@router.post("/logout")
def logout(
    payload: LogoutRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Revoke all active sessions for the current user by bumping token_version and revoking refresh tokens."""
    _ = payload
    current_user.token_version += 1
    revoke_user_refresh_tokens(db, current_user.id)
    db.commit()
    return {"message": "已安全退出登录"}


def _mask_target(target: str) -> str:
    if PHONE_PATTERN.match(target):
        return mask_phone(target) or "****"
    if EMAIL_PATTERN.match(target):
        return mask_email(target) or "***"
    prefix = target[:2] if len(target) >= 2 else target[:1]
    return f"{prefix}***"


@router.post("/send-code", response_model=SendCodeResponse)
def send_verification_code(
    payload: SendCodeRequest,
    db: Session = Depends(get_db),
) -> SendCodeResponse:
    """Generate a 5-minute 6-digit verification code for login, password reset, or contact binding."""
    _verify_captcha_if_present(payload.captcha_id, payload.captcha_code)
    raw = payload.target.strip()
    if PHONE_PATTERN.match(raw):
        kind = "phone"
        norm_target = raw
    elif EMAIL_PATTERN.match(raw):
        kind = "email"
        norm_target = raw.lower()
    elif payload.purpose == "reset_password" and len(raw) >= 3:
        kind = "username"
        norm_target = raw
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="请输入正确的 11 位手机号或邮箱地址",
        )

    if payload.purpose == "login":
        owner = db.scalar(
            select(User).where(
                User.is_active == True,  # noqa: E712
                (User.phone == norm_target) if kind == "phone" else (User.email == norm_target),
            )
        )
        if owner is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="该手机号或邮箱尚未绑定任何账号",
            )
    elif payload.purpose == "reset_password":
        if kind == "username":
            owner = db.scalar(
                select(User).where(User.username == norm_target, User.is_active == True)  # noqa: E712
            )
        else:
            owner = db.scalar(
                select(User).where(
                    User.is_active == True,  # noqa: E712
                    (User.phone == norm_target) if kind == "phone" else (User.email == norm_target),
                )
            )
        if owner is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="未找到匹配的账号或已绑定联系方式",
            )

    db.execute(
        update(VerificationCode)
        .where(
            VerificationCode.target == norm_target,
            VerificationCode.purpose == payload.purpose,
            VerificationCode.used == False,  # noqa: E712
        )
        .values(used=True)
    )

    code = f"{secrets.randbelow(900000) + 100000}"
    db.add(
        VerificationCode(
            target=norm_target,
            purpose=payload.purpose,
            code=code,
            expires_at=datetime.now() + timedelta(minutes=5),
        )
    )
    db.commit()

    return SendCodeResponse(
        message=(
            "验证码已生成（演示环境可在界面直接查看并使用）"
            if settings.EXPOSE_DEV_VERIFICATION_CODE
            else "验证码已发送，请查收"
        ),
        target_masked=_mask_target(norm_target),
        expires_in=300,
        dev_code=code if settings.EXPOSE_DEV_VERIFICATION_CODE else None,
    )


def _consume_verification_code(
    db: Session,
    *,
    target: str,
    purpose: str,
    code: str,
) -> None:
    row = db.scalar(
        select(VerificationCode)
        .where(
            VerificationCode.target == target,
            VerificationCode.purpose == purpose,
            VerificationCode.code == code,
            VerificationCode.used == False,  # noqa: E712
        )
        .order_by(VerificationCode.id.desc())
    )
    if row is None or row.expires_at <= datetime.now():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="验证码错误或已过期，请重新获取",
        )
    row.used = True


@router.post("/login-code", response_model=TokenResponse)
def login_with_code(
    payload: LoginCodeRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate a user via bound phone/email and 6-digit verification code."""
    raw = payload.target.strip()
    norm_target = raw.lower() if EMAIL_PATTERN.match(raw) else raw
    _consume_verification_code(db, target=norm_target, purpose="login", code=payload.code)

    user = db.scalar(
        select(User)
        .options(joinedload(User.family))
        .where(
            User.is_active == True,  # noqa: E712
            or_(User.phone == norm_target, User.email == norm_target),
        )
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到绑定该联系方式的账号",
        )

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = datetime.now()
    ensure_user_health_profile(db, user)
    _record_login_log(
        db,
        user_id=user.id,
        login_method="code",
        request=request,
        success=True,
        detail="验证码登录成功",
    )
    token_res = _issue_session_tokens(
        db,
        user,
        user.family,
        client_type=_extract_client_type(request),
    )
    db.commit()
    return token_res


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Verify code and reset account password, unlocking any brute-force lock and revoking old tokens."""
    raw = payload.target.strip()
    norm_target = raw.lower() if EMAIL_PATTERN.match(raw) else raw
    _consume_verification_code(
        db,
        target=norm_target,
        purpose="reset_password",
        code=payload.code,
    )

    user = db.scalar(
        select(User).where(
            User.is_active == True,  # noqa: E712
            or_(
                User.username == norm_target,
                User.phone == norm_target,
                User.email == norm_target,
            ),
        )
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到匹配的账号",
        )

    user.password_hash = hash_password(payload.new_password)
    user.failed_login_count = 0
    user.locked_until = None
    user.token_version += 1
    revoke_user_refresh_tokens(db, user.id)
    db.commit()
    return {"message": "密码重置成功，请使用新密码登录"}


@router.post("/bind-contact", response_model=UserOut)
def bind_contact(
    payload: BindContactRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    """Bind or update a verified phone number or email on the current account."""
    raw = payload.target.strip()
    if payload.contact_type == "phone":
        if not PHONE_PATTERN.match(raw):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="请输入正确的 11 位中国大陆手机号",
            )
        norm_target = raw
        dup = db.scalar(
            select(User.id).where(
                User.phone == norm_target,
                User.is_active == True,  # noqa: E712
                User.id != current_user.id,
            )
        )
    else:
        if not EMAIL_PATTERN.match(raw):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="请输入正确的邮箱地址",
            )
        norm_target = raw.lower()
        dup = db.scalar(
            select(User.id).where(
                User.email == norm_target,
                User.is_active == True,  # noqa: E712
                User.id != current_user.id,
            )
        )

    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该联系方式已被其他账号绑定",
        )

    _consume_verification_code(
        db,
        target=norm_target,
        purpose="bind_contact",
        code=payload.code,
    )

    if payload.contact_type == "phone":
        current_user.phone = norm_target
    else:
        current_user.email = norm_target

    db.commit()
    db.refresh(current_user)
    family = db.get(Family, current_user.family_id)
    return _build_user_out(current_user, family)


@router.get("/login-logs", response_model=list[LoginLogOut])
def get_login_logs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[LoginLogOut]:
    """Return recent 20 login audit logs for the authenticated user."""
    logs = db.scalars(
        select(LoginLog)
        .where(LoginLog.user_id == current_user.id)
        .order_by(LoginLog.created_at.desc(), LoginLog.id.desc())
        .limit(20)
    ).all()
    return [LoginLogOut.model_validate(item) for item in logs]


@router.get("/me", response_model=UserOut)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    """Return the authenticated user's profile and family summary."""
    family = db.get(Family, current_user.family_id)
    return _build_user_out(current_user, family)


@router.patch("/me", response_model=UserOut)
def update_profile(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    """Update the authenticated user's extended personal profile and sync their HealthProfile."""
    fields = payload.model_fields_set
    if "nickname" in fields and payload.nickname is not None:
        current_user.nickname = payload.nickname
    if "avatar_url" in fields:
        current_user.avatar_url = payload.avatar_url
    if "gender" in fields:
        current_user.gender = payload.gender
    if "birth_date" in fields:
        current_user.birth_date = payload.birth_date
    if "relation_label" in fields:
        current_user.relation_label = payload.relation_label
    if "bio" in fields:
        current_user.bio = payload.bio

    sync_user_to_health_profile(db, current_user)
    db.commit()
    db.refresh(current_user)
    family = db.get(Family, current_user.family_id)
    return _build_user_out(current_user, family)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Verify old password, update password, revoke old tokens, and return a fresh token pair."""
    if not verify_password(payload.old_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="原密码不正确",
        )
    if verify_password(payload.new_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="新密码不能与原密码相同",
        )

    current_user.password_hash = hash_password(payload.new_password)
    current_user.token_version += 1
    revoke_user_refresh_tokens(db, current_user.id)

    new_access = create_access_token(
        user_id=current_user.id,
        username=current_user.username,
        token_version=current_user.token_version,
    )
    new_refresh = issue_refresh_token(
        db,
        current_user,
        device_info=_extract_client_type(request),
    )
    db.commit()
    return {
        "message": "密码修改成功",
        "access_token": new_access,
        "refresh_token": new_refresh,
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    }


@router.post("/deactivate")
def deactivate_account(
    payload: DeactivateAccountRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Deactivate the authenticated account, transfer admin if needed, and revoke all tokens."""
    if not verify_password(payload.password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="密码验证失败，无法注销账号",
        )

    promote_next_admin_if_needed(db, current_user.family_id, current_user)
    current_user.is_active = False
    current_user.phone = None
    current_user.email = None
    current_user.token_version += 1
    revoke_user_refresh_tokens(db, current_user.id)
    db.commit()
    return {"message": "账号已安全注销"}
