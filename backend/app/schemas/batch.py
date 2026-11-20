from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class BatchCreate(BaseModel):
    """Payload to create a new batch under a medicine."""

    qty: float = Field(gt=0)
    unit: str = Field(min_length=1, max_length=16)
    expire_date: date
    opened_at: date | None = None
    open_shelf_days: int | None = Field(default=None, gt=0)
    note: str | None = Field(default=None, max_length=255)

    @field_validator("unit", mode="before")
    @classmethod
    def strip_unit(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("note", mode="before")
    @classmethod
    def strip_note(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class BatchUpdate(BaseModel):
    """Payload to edit batch quantity, unit, or expiration metadata."""

    qty: float | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, min_length=1, max_length=16)
    expire_date: date | None = None
    opened_at: date | None = None
    open_shelf_days: int | None = Field(default=None, gt=0)

    @field_validator("unit", mode="before")
    @classmethod
    def strip_unit(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip()
        return value


class BatchOpenRequest(BaseModel):
    """Payload to mark a batch as opened and apply shelf-life conversion."""

    opened_at: date | None = None
    open_shelf_days: int = Field(gt=0)
    note: str | None = Field(default=None, max_length=255)

    @field_validator("note", mode="before")
    @classmethod
    def strip_note(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class BatchDiscardRequest(BaseModel):
    """Optional note when discarding an expired or damaged batch."""

    note: str | None = Field(default=None, max_length=255)

    @field_validator("note", mode="before")
    @classmethod
    def strip_note(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class BatchOut(BaseModel):
    """Batch response including computed effective expiration and remaining days."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    med_id: int
    qty: float
    unit: str
    expire_date: date
    opened_at: date | None
    open_shelf_days: int | None
    status: str
    effective_expire_date: date
    remaining_days: int
    created_at: datetime
