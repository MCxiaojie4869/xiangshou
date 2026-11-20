from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class FamilyMemberOut(BaseModel):
    """Family member display item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    nickname: str
    role: str
    created_at: datetime


class FamilyDetailOut(BaseModel):
    """Family workspace details and members list."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    invite_code: str
    created_at: datetime
    members: list[FamilyMemberOut]


class JoinFamilyRequest(BaseModel):
    """Request to join another family using its 6-character invite code."""

    invite_code: str = Field(min_length=6, max_length=6)

    @field_validator("invite_code", mode="before")
    @classmethod
    def normalize_invite_code(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip().upper()
        return value


class UpdateFamilyRequest(BaseModel):
    """Request to update family workspace name."""

    name: str = Field(min_length=1, max_length=100)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value
