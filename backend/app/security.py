from datetime import datetime, timedelta, timezone
import hashlib
import secrets

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.auth_security import RefreshToken
from app.models.family import Family
from app.models.user import User

JWT_ALGORITHM = "HS256"
INVITE_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
INVITE_CODE_LENGTH = 6

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    user_id: int,
    username: str,
    token_version: int = 1,
) -> str:
    """Create a signed JWT access token bound to the user's token_version."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "username": username,
        "tv": token_version,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def generate_refresh_token_raw() -> str:
    """Generate a high-entropy opaque refresh token string."""
    return secrets.token_urlsafe(48)


def hash_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest for storing refresh tokens safely."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_refresh_token(
    db: Session,
    user: User,
    device_info: str = "H5",
) -> str:
    """Persist a new refresh token row and return its raw token string."""
    raw = generate_refresh_token_raw()
    row = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw),
        device_info=(device_info or "H5")[:80],
        expires_at=datetime.now() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(row)
    return raw


def revoke_user_refresh_tokens(db: Session, user_id: int) -> None:
    """Revoke all active refresh tokens belonging to the given user."""
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked == False)  # noqa: E712
        .values(revoked=True)
    )


def mask_phone(phone: str | None) -> str | None:
    """Mask mainland phone number for display (e.g., 138****8000)."""
    if not phone:
        return None
    cleaned = phone.strip()
    if len(cleaned) >= 7:
        return f"{cleaned[:3]}****{cleaned[-4:]}"
    return "****"


def mask_email(email: str | None) -> str | None:
    """Mask email local part for display (e.g., ad***@example.com)."""
    if not email or "@" not in email:
        return None
    local, domain = email.strip().split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@{domain}"


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT token or raise 401."""
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录凭证无效或已过期",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency returning the authenticated User model."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="请先登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(credentials.credentials)
    sub = payload.get("sub")
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录凭证无效或已过期",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user_id = int(sub)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录凭证无效或已过期",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户不存在、已注销或凭证已失效",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token_version = payload.get("tv")
    if token_version is not None and token_version != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录凭证已失效，请重新登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def generate_invite_code(db: Session) -> str:
    """Generate a unique 6-character uppercase family invite code."""
    for _ in range(50):
        code = "".join(secrets.choice(INVITE_CODE_ALPHABET) for _ in range(INVITE_CODE_LENGTH))
        exists = db.scalar(select(Family.id).where(Family.invite_code == code))
        if exists is None:
            return code
    raise RuntimeError("Failed to generate a unique family invite code")
