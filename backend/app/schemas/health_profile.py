from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator

VALID_AGE_GROUPS = {"成人通用", "儿童专用", "老人慢病"}


def _clean_tag_list(value: list[str] | None) -> list[str]:
    if not value:
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in value:
        if not isinstance(raw, str):
            continue
        item = raw.strip()
        if not item or item in seen:
            continue
        seen.add(item)
        cleaned.append(item[:30])
        if len(cleaned) >= 12:
            break
    return cleaned


class HealthProfileOut(BaseModel):
    """Family member health profile with allergy and chronic condition metadata."""

    id: int
    family_id: int
    user_id: int | None = None
    name: str
    relation: str
    gender: str | None = None
    birth_date: date | None = None
    age_group: str
    allergies: list[str]
    chronic_conditions: list[str]
    special_status: str | None = None
    notes: str | None = None
    is_managed: bool
    created_at: datetime
    updated_at: datetime


class HealthProfileCreateRequest(BaseModel):
    """Create a managed family health profile (e.g., child or elderly dependent)."""

    name: str = Field(min_length=1, max_length=50)
    relation: str = Field(default="家人", min_length=1, max_length=30)
    gender: str | None = Field(default=None, max_length=16)
    birth_date: date | None = None
    age_group: str = Field(default="成人通用", max_length=20)
    allergies: list[str] = Field(default_factory=list)
    chronic_conditions: list[str] = Field(default_factory=list)
    special_status: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=255)

    @field_validator("name", "relation", mode="before")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("gender", "special_status", "notes", mode="before")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @field_validator("birth_date", mode="before")
    @classmethod
    def empty_birth_date(cls, value: date | str | None) -> date | str | None:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @field_validator("age_group")
    @classmethod
    def validate_age_group(cls, value: str) -> str:
        if value not in VALID_AGE_GROUPS:
            raise ValueError("适用人群仅支持：成人通用、儿童专用、老人慢病")
        return value

    @field_validator("allergies", "chronic_conditions", mode="before")
    @classmethod
    def normalize_lists(cls, value: list[str] | None) -> list[str]:
        return _clean_tag_list(value)


class HealthProfileUpdateRequest(BaseModel):
    """Update an existing personal or managed family health profile."""

    name: str | None = Field(default=None, min_length=1, max_length=50)
    relation: str | None = Field(default=None, min_length=1, max_length=30)
    gender: str | None = Field(default=None, max_length=16)
    birth_date: date | None = None
    age_group: str | None = Field(default=None, max_length=20)
    allergies: list[str] | None = None
    chronic_conditions: list[str] | None = None
    special_status: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=255)

    @field_validator("name", "relation", mode="before")
    @classmethod
    def strip_non_empty_optional(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("gender", "special_status", "notes", mode="before")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @field_validator("birth_date", mode="before")
    @classmethod
    def empty_birth_date(cls, value: date | str | None) -> date | str | None:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @field_validator("age_group")
    @classmethod
    def validate_age_group(cls, value: str | None) -> str | None:
        if value is not None and value not in VALID_AGE_GROUPS:
            raise ValueError("适用人群仅支持：成人通用、儿童专用、老人慢病")
        return value

    @field_validator("allergies", "chronic_conditions", mode="before")
    @classmethod
    def normalize_lists(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _clean_tag_list(value)


class EmergencyPlanItem(BaseModel):
    """Routine active medication plan entry formatted for emergency care."""

    plan_id: int
    med_id: int
    medicine_name: str
    category: str
    image_url: str | None = None
    dose_amount: float
    dose_unit: str
    time_slot: str
    frequency: str
    note: str | None = None
    checked_in_today: bool = False


class EmergencyRecentIntakeItem(BaseModel):
    """Recent 7-day actual medication intake entry for a member."""

    log_id: int
    med_id: int | None = None
    medicine_name: str
    category: str | None = None
    image_url: str | None = None
    amount: float
    unit: str
    note: str | None = None
    taken_at: datetime


class EmergencyCardOut(BaseModel):
    """One-tap emergency medical summary card combining allergies, chronic meds, and 7d intakes."""

    generated_at: datetime
    family_name: str
    profile: HealthProfileOut
    age_years: int | None = None
    active_plans: list[EmergencyPlanItem]
    recent_intakes_7d: list[EmergencyRecentIntakeItem]
    copy_text: str
