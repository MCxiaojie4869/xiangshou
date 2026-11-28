from datetime import date, datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PHONE_PATTERN = re.compile(r"^1[3-9]\d{9}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VALID_GENDERS = {"男", "女", "保密"}


def _clean_optional_phone(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("手机号格式无效")
    cleaned = value.strip()
    if not cleaned:
        return None
    if not PHONE_PATTERN.match(cleaned):
        raise ValueError("请输入正确的 11 位中国大陆手机号")
    return cleaned


def _clean_optional_email(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("邮箱格式无效")
    cleaned = value.strip().lower()
    if not cleaned:
        return None
    if not EMAIL_PATTERN.match(cleaned):
        raise ValueError("请输入正确的邮箱地址")
    return cleaned


class CaptchaResponse(BaseModel):
    """4-character alphanumeric graphic captcha image payload."""

    captcha_id: str
    image_base64: str
    expires_in: int = 300


class RegisterRequest(BaseModel):
    """User registration request payload (11-digit phone required)."""

    phone: str = Field(min_length=11, max_length=20)
    password: str = Field(min_length=6, max_length=100)
    username: str | None = Field(default=None, max_length=50)
    nickname: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=120)
    relation_label: str | None = Field(default=None, max_length=30)
    captcha_id: str | None = Field(default=None, max_length=64)
    captcha_code: str | None = Field(default=None, max_length=12)

    @field_validator("phone", mode="before")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("请输入正确的 11 位中国大陆手机号")
        cleaned = value.strip()
        if not PHONE_PATTERN.match(cleaned):
            raise ValueError("请输入正确的 11 位中国大陆手机号")
        return cleaned

    @field_validator("username", mode="before")
    @classmethod
    def strip_username(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("用户名格式无效")
        cleaned = value.strip()
        if not cleaned:
            return None
        if len(cleaned) < 3:
            raise ValueError("用户名至少需要 3 个字符")
        return cleaned

    @field_validator("nickname", "relation_label", mode="before")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("email", mode="before")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        return _clean_optional_email(value)


class LoginRequest(BaseModel):
    """User login request payload (supports phone, email, or legacy username)."""

    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=100)
    captcha_id: str | None = Field(default=None, max_length=64)
    captcha_code: str | None = Field(default=None, max_length=12)

    @field_validator("username", mode="before")
    @classmethod
    def strip_username(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value


class FamilyBrief(BaseModel):
    """Compact family summary embedded in user profile responses."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    invite_code: str


class UserOut(BaseModel):
    """Authenticated user profile response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    nickname: str
    avatar_url: str | None = None
    phone_masked: str | None = None
    email_masked: str | None = None
    phone_bound: bool = False
    email_bound: bool = False
    gender: str | None = None
    birth_date: date | None = None
    relation_label: str | None = None
    bio: str | None = None
    family_id: int
    role: str
    last_login_at: datetime | None = None
    created_at: datetime
    family: FamilyBrief


class TokenResponse(BaseModel):
    """Dual JWT access + refresh token response returned on auth endpoints."""

    access_token: str
    refresh_token: str
    expires_in: int
    token_type: str = "bearer"
    user: UserOut


class RefreshTokenRequest(BaseModel):
    """Request to exchange an active refresh token for a rotated token pair."""

    refresh_token: str = Field(min_length=10, max_length=255)


class LogoutRequest(BaseModel):
    """Optional refresh token payload sent during logout."""

    refresh_token: str | None = Field(default=None, max_length=255)


class SendCodeRequest(BaseModel):
    """Request to issue a 6-digit verification code for auth flows."""

    target: str = Field(min_length=3, max_length=120)
    purpose: Literal["login", "reset_password", "bind_contact"]
    captcha_id: str | None = Field(default=None, max_length=64)
    captcha_code: str | None = Field(default=None, max_length=12)

    @field_validator("target", mode="before")
    @classmethod
    def strip_target(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value


class SendCodeResponse(BaseModel):
    """Verification code issuance result (with dev_code exposed in dev mode)."""

    message: str
    target_masked: str
    expires_in: int
    dev_code: str | None = None


class LoginCodeRequest(BaseModel):
    """Verification-code login request."""

    target: str = Field(min_length=3, max_length=120)
    code: str = Field(min_length=4, max_length=10)

    @field_validator("target", "code", mode="before")
    @classmethod
    def strip_fields(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value


class ResetPasswordRequest(BaseModel):
    """Password reset request validated by verification code."""

    target: str = Field(min_length=3, max_length=120)
    code: str = Field(min_length=4, max_length=10)
    new_password: str = Field(min_length=6, max_length=100)

    @field_validator("target", "code", mode="before")
    @classmethod
    def strip_fields(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value


class BindContactRequest(BaseModel):
    """Bind or update a verified phone number or email address."""

    contact_type: Literal["phone", "email"]
    target: str = Field(min_length=3, max_length=120)
    code: str = Field(min_length=4, max_length=10)

    @field_validator("target", "code", mode="before")
    @classmethod
    def strip_fields(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value


class DeactivateAccountRequest(BaseModel):
    """Permanent account deactivation verification payload."""

    password: str = Field(min_length=1, max_length=100)


class LoginLogOut(BaseModel):
    """Authentication event record returned to the security center."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    login_method: str
    client_type: str
    ip_address: str | None = None
    success: bool
    detail: str | None = None
    created_at: datetime


_PRESET_AVATAR_RE = re.compile(r"^/static/avatars/[a-zA-Z0-9_-]+\.(png|jpg|jpeg|webp)$")
_HTTP_AVATAR_RE = re.compile(r"^https?://\S+$")
_DATA_AVATAR_RE = re.compile(r"^data:image/(jpeg|jpg|png|webp);base64,[A-Za-z0-9+/=\s]+$")


class UpdateProfileRequest(BaseModel):
    """Request to update the current user's extended personal profile."""

    nickname: str | None = Field(default=None, min_length=1, max_length=50)
    avatar_url: str | None = Field(default=None, max_length=300000)
    gender: str | None = Field(default=None, max_length=16)
    birth_date: date | None = None
    relation_label: str | None = Field(default=None, max_length=30)
    bio: str | None = Field(default=None, max_length=200)

    @field_validator("nickname", mode="before")
    @classmethod
    def strip_nickname(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("gender", mode="before")
    @classmethod
    def validate_gender(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned or cleaned == "未设置":
                return None
            if cleaned not in VALID_GENDERS:
                raise ValueError("性别仅支持：男、女、保密")
            return cleaned
        return value

    @field_validator("birth_date", mode="before")
    @classmethod
    def empty_birth_date_to_none(cls, value: date | str | None) -> date | str | None:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @field_validator("relation_label", "bio", mode="before")
    @classmethod
    def strip_optional_profile_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @field_validator("avatar_url", mode="before")
    @classmethod
    def validate_avatar_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("头像格式无效")
        cleaned = value.strip()
        if not cleaned:
            return None
        if (
            _PRESET_AVATAR_RE.match(cleaned)
            or _HTTP_AVATAR_RE.match(cleaned)
            or _DATA_AVATAR_RE.match(cleaned)
        ):
            return cleaned
        raise ValueError("头像格式不支持，请上传图片或选择内置头像")

    @model_validator(mode="after")
    def validate_non_null_nickname_if_provided(self) -> "UpdateProfileRequest":
        if "nickname" in self.model_fields_set and self.nickname is None:
            raise ValueError("昵称不能为空")
        return self


class ChangePasswordRequest(BaseModel):
    """Request to change the authenticated user's password."""

    old_password: str = Field(min_length=1, max_length=100)
    new_password: str = Field(min_length=6, max_length=100)
