from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.batch import BatchCreate, BatchOut

VALID_TARGET_GROUPS = {"成人通用", "儿童专用", "老人慢病"}


def _strip_required_str(value: str) -> str:
    if isinstance(value, str):
        return value.strip()
    return value


def _strip_optional_str(value: str | None) -> str | None:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


class MedicineCreate(BaseModel):
    """Payload to create a medicine master record with optional initial batch."""

    name: str = Field(min_length=1, max_length=120)
    barcode: str | None = Field(default=None, max_length=32)
    approval_number: str | None = Field(default=None, max_length=64)
    category: str = Field(min_length=1, max_length=50)
    location: str = Field(min_length=1, max_length=50)
    target_group: str = Field(default="成人通用")
    min_stock: int = Field(default=1, ge=0)
    initial_batch: BatchCreate | None = None

    @field_validator("name", "category", "location", mode="before")
    @classmethod
    def strip_required_fields(cls, value: str) -> str:
        return _strip_required_str(value)

    @field_validator("barcode", "approval_number", mode="before")
    @classmethod
    def strip_optional_fields(cls, value: str | None) -> str | None:
        return _strip_optional_str(value)

    @field_validator("target_group")
    @classmethod
    def validate_target_group(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned not in VALID_TARGET_GROUPS:
            raise ValueError(f"适用人群必须是以下之一: {', '.join(sorted(VALID_TARGET_GROUPS))}")
        return cleaned


class MedicineUpdate(BaseModel):
    """Payload to update medicine master attributes."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    barcode: str | None = Field(default=None, max_length=32)
    approval_number: str | None = Field(default=None, max_length=64)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    location: str | None = Field(default=None, min_length=1, max_length=50)
    target_group: str | None = None
    min_stock: int | None = Field(default=None, ge=0)

    @field_validator("name", "category", "location", mode="before")
    @classmethod
    def strip_non_empty_optional(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("barcode", "approval_number", mode="before")
    @classmethod
    def strip_nullable_optional(cls, value: str | None) -> str | None:
        return _strip_optional_str(value)

    @field_validator("target_group")
    @classmethod
    def validate_target_group(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if cleaned not in VALID_TARGET_GROUPS:
            raise ValueError(f"适用人群必须是以下之一: {', '.join(sorted(VALID_TARGET_GROUPS))}")
        return cleaned


class MedicineListItem(BaseModel):
    """Aggregated medicine item displayed on home cabinet lists."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    family_id: int
    name: str
    barcode: str | None
    approval_number: str | None
    category: str
    location: str
    target_group: str
    min_stock: int
    created_at: datetime
    available_qty: float
    total_qty: float
    unit: str | None
    batch_count: int
    expired_batch_count: int
    nearest_expire_date: date | None
    nearest_remaining_days: int | None
    status: str
    is_low_stock: bool


class LeafletSummaryOut(BaseModel):
    """Saved plain-Chinese summary distilled from a drug leaflet."""

    indications: str
    dosage: str
    contraindications: str
    storage: str
    updated_at: str | None = None


class MedicineDetailOut(BaseModel):
    """Detailed medicine profile with sorted batch list."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    family_id: int
    name: str
    barcode: str | None
    approval_number: str | None
    category: str
    location: str
    target_group: str
    min_stock: int
    created_at: datetime
    available_qty: float
    total_qty: float
    unit: str | None
    is_low_stock: bool
    status: str
    leaflet_summary: LeafletSummaryOut | None = None
    batches: list[BatchOut]


class RestockItemOut(BaseModel):
    """Low-stock medicine item for family restocking."""

    id: int
    name: str
    category: str
    location: str
    target_group: str
    min_stock: int
    available_qty: float
    unit: str | None
    shortage: float
    expired_batch_count: int


class DashboardStatsOut(BaseModel):
    """Top-level dashboard aggregation metrics."""

    total_medicines: int
    active_batches: int
    safe_count: int
    warning_count: int
    urgent_count: int
    expired_count: int
    low_stock_count: int
    categories: list[str]
    locations: list[str]


class TakeMedicineRequest(BaseModel):
    """Request payload for FEFO consumption."""

    amount: float = Field(gt=0)
    note: str | None = Field(default=None, max_length=255)
    patient_profile_id: int | None = Field(default=None, gt=0)

    @field_validator("note", mode="before")
    @classmethod
    def strip_note(cls, value: str | None) -> str | None:
        return _strip_optional_str(value)


class TakeDeductionItem(BaseModel):
    """Single batch deduction entry from a FEFO take operation."""

    batch_id: int
    deducted: float
    remaining_qty: float
    unit: str
    expire_date: date
    effective_expire_date: date
    status: str


class TakeMedicineResponse(BaseModel):
    """Summary of a completed FEFO consumption transaction."""

    medicine_id: int
    medicine_name: str
    requested_amount: float
    total_deducted: float
    remaining_available_qty: float
    patient_name: str | None = None
    deductions: list[TakeDeductionItem]
