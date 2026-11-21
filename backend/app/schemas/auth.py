import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class RegisterRequest(BaseModel):
    """User registration request payload."""

    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=100)
    nickname: str | None = Field(default=None, max_length=50)

    @field_validator("username", mode="before")
    @classmethod
    def strip_username(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("nickname", mode="before")
    @classmethod
    def strip_nickname(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class LoginRequest(BaseModel):
    """User login request payload."""

    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=100)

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
    family_id: int
    role: str
    created_at: datetime
    family: FamilyBrief


class TokenResponse(BaseModel):
    """JWT access token response returned on register/login."""

    access_token: str
    token_type: str = "bearer"
    user: UserOut


_PRESET_AVATAR_RE = re.compile(r"^/static/avatars/[a-zA-Z0-9_-]+\.(png|jpg|jpeg|webp)$")
_HTTP_AVATAR_RE = re.compile(r"^https?://\S+$")
_DATA_AVATAR_RE = re.compile(r"^data:image/(jpeg|jpg|png|webp);base64,[A-Za-z0-9+/=\s]+$")


class UpdateProfileRequest(BaseModel):
    """Request to update the current user's profile nickname or avatar."""

    nickname: str | None = Field(default=None, min_length=1, max_length=50)
    avatar_url: str | None = Field(default=None, max_length=300000)

    @field_validator("nickname", mode="before")
    @classmethod
    def strip_nickname(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip()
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
