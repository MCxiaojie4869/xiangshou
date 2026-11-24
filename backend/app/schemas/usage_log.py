from datetime import datetime

from pydantic import BaseModel


class UsageLogOut(BaseModel):
    """Inventory operation log item."""

    id: int
    family_id: int
    batch_id: int | None
    med_id: int | None
    medicine_name: str | None
    unit: str | None
    user_id: int
    user_nickname: str
    patient_name: str | None = None
    action_type: str
    delta: float
    note: str | None
    created_at: datetime


class UsageLogListResponse(BaseModel):
    """Paginated list of usage logs."""

    total: int
    items: list[UsageLogOut]
