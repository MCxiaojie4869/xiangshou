from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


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
    family_id: int
    role: str
    created_at: datetime
    family: FamilyBrief


class TokenResponse(BaseModel):
    """JWT access token response returned on register/login."""

    access_token: str
    token_type: str = "bearer"
    user: UserOut
