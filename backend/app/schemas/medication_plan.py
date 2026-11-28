from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.medicine import PhotoAnnotationItem, TakeDeductionItem


def _strip_opt(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class MedicationPlanCreate(BaseModel):
    """Request payload for creating a daily medication plan."""

    med_id: int = Field(gt=0)
    patient_profile_id: int | None = Field(default=None, gt=0)
    title: str | None = Field(default=None, max_length=100)
    dose_amount: float = Field(default=1.0, gt=0)
    dose_unit: str | None = Field(default=None, max_length=20)
    time_slot: str = Field(default="08:00", max_length=20)
    frequency: str = Field(default="每日一次", max_length=30)
    note: str | None = Field(default=None, max_length=200)

    @field_validator("title", "dose_unit", "note", mode="before")
    @classmethod
    def strip_optionals(cls, value: str | None) -> str | None:
        return _strip_opt(value)

    @field_validator("time_slot", "frequency", mode="before")
    @classmethod
    def strip_required_defaults(cls, value: str | None, info) -> str:
        cleaned = _strip_opt(value)
        if cleaned is not None:
            return cleaned
        return "08:00" if info.field_name == "time_slot" else "每日一次"


class MedicationPlanUpdate(BaseModel):
    """Partial update payload for a medication plan."""

    title: str | None = Field(default=None, max_length=100)
    patient_profile_id: int | None = Field(default=None, gt=0)
    dose_amount: float | None = Field(default=None, gt=0)
    dose_unit: str | None = Field(default=None, max_length=20)
    time_slot: str | None = Field(default=None, max_length=20)
    frequency: str | None = Field(default=None, max_length=30)
    note: str | None = Field(default=None, max_length=200)
    is_active: bool | None = None

    @field_validator("title", "dose_unit", "time_slot", "frequency", "note", mode="before")
    @classmethod
    def strip_optionals(cls, value: str | None) -> str | None:
        return _strip_opt(value)


class MedicationPlanOut(BaseModel):
    """Serialized medication plan with live stock and today check-in status."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    family_id: int
    med_id: int
    medicine_name: str
    medicine_category: str = ""
    medicine_location: str
    medicine_available_qty: float
    medicine_unit: str | None = None
    medicine_image_url: str | None = None
    medicine_photo_annotations: list[PhotoAnnotationItem] = Field(default_factory=list)
    patient_profile_id: int | None = None
    patient_name: str | None = None
    title: str
    dose_amount: float
    dose_unit: str
    time_slot: str
    frequency: str
    note: str | None = None
    is_active: bool
    ownership_type: str = "unassigned"
    can_checkin: bool = True
    can_manage: bool = True
    checkin_hint: str | None = None
    checked_in_today: bool
    checked_in_at: datetime | None = None
    checked_in_by_name: str | None = None
    streak_days: int
    created_at: datetime


class MedicationPlanCheckinRequest(BaseModel):
    """Request payload when checking in a medication plan for today."""

    deduct_stock: bool = True
    note: str | None = Field(default=None, max_length=200)

    @field_validator("note", mode="before")
    @classmethod
    def strip_note(cls, value: str | None) -> str | None:
        return _strip_opt(value)


class MedicationPlanCheckinResponse(BaseModel):
    """Result after checking in a medication plan for today."""

    plan: MedicationPlanOut
    checkin_date: date
    deducted_amount: float
    remaining_available_qty: float | None = None
    deductions: list[TakeDeductionItem] = Field(default_factory=list)
    message: str


class TodayPlansSummaryOut(BaseModel):
    """Daily dashboard summary and list of family medication plans."""

    today: date
    total_active: int
    completed_count: int
    pending_count: int
    actionable_total: int = 0
    actionable_completed: int = 0
    actionable_pending: int = 0
    plans: list[MedicationPlanOut]
