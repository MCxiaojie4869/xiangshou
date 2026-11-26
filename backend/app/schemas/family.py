from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class FamilyMemberOut(BaseModel):
    """Family member display item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    nickname: str
    avatar_url: str | None = None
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


class LeaveFamilyRequest(BaseModel):
    """Optional custom name for the new personal family created upon leaving."""

    new_family_name: str | None = Field(default=None, max_length=100)

    @field_validator("new_family_name", mode="before")
    @classmethod
    def strip_new_family_name(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class TransferAdminRequest(BaseModel):
    """Request to transfer family administrator privileges to another member."""

    target_user_id: int = Field(gt=0)


VALID_WARNING_DAYS = {30, 60, 90, 120}


class FamilyPreferencesUpdateRequest(BaseModel):
    """Request to update family-level expiry warning threshold."""

    warning_days: int

    @field_validator("warning_days")
    @classmethod
    def validate_warning_days(cls, value: int) -> int:
        if value not in VALID_WARNING_DAYS:
            raise ValueError("效期预警天数仅支持 30 / 60 / 90 / 120 天")
        return value


class SystemStatusOut(BaseModel):
    """Live system control-center telemetry for AI pipeline, catalog, scheduler, and preferences."""

    warning_days: int
    urgent_days: int
    ai_mode: str
    ai_pipeline_label: str
    vision_model: str
    reasoning_model: str
    catalog_count: int
    family_medicine_count: int
    family_photo_count: int
    scheduler_running: bool
    scheduler_schedule: str
    scheduler_next_run_time: str | None = None
    scheduler_last_run_at: str | None = None
    app_version: str = "0.5.0"


class LocationPhotoOut(BaseModel):
    """Stored scene photo and finding tip for a medicine storage location."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    location_name: str
    image_url: str
    note: str | None = None
    updated_at: datetime


class LocationPhotoUpsertRequest(BaseModel):
    """Payload to upload/replace a storage location scene photo or update its note."""

    location_name: str = Field(min_length=1, max_length=50)
    image_base64: str | None = None
    note: str | None = Field(default=None, max_length=120)

    @field_validator("location_name", mode="before")
    @classmethod
    def strip_location_name(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("note", mode="before")
    @classmethod
    def strip_location_note(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value
