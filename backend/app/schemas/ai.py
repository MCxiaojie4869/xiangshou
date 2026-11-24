from typing import Literal

from pydantic import BaseModel, Field, field_validator


class AiChatMessage(BaseModel):
    """Single historical turn sent with an AI assistant request."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1200)


class AiChatRequest(BaseModel):
    """Natural-language question against the family's live cabinet and health profiles."""

    question: str = Field(min_length=1, max_length=600)
    patient_profile_id: int | None = Field(default=None, gt=0)
    history: list[AiChatMessage] = Field(default_factory=list, max_length=8)

    @field_validator("question", mode="before")
    @classmethod
    def strip_question(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value


class AiReferencedMedicine(BaseModel):
    """Verified non-expired family medicine matched inside AI chat output."""

    id: int
    name: str
    category: str
    location: str
    target_group: str
    available_qty: float
    unit: str | None = None
    nearest_expire_date: str | None = None
    status: str


class AiChatResponse(BaseModel):
    """Grounded AI assistant response with clickable cabinet medicine cards and disclaimer."""

    answer: str
    referenced_medicines: list[AiReferencedMedicine]
    safety_alerts: list[str]
    need_doctor: bool
    mode: str
    disclaimer: str


class AiSafetyCheckRequest(BaseModel):
    """Medication combination and allergy safety check request."""

    medicine_ids: list[int] = Field(min_length=1, max_length=6)
    patient_profile_id: int | None = Field(default=None, gt=0)


class AiSafetyFinding(BaseModel):
    """Individual clinical or inventory safety finding."""

    severity: Literal["danger", "warning", "info"]
    title: str
    detail: str


class AiSafetyCheckResponse(BaseModel):
    """Result of deterministic + AI medication compatibility and profile allergy check."""

    risk_level: Literal["safe", "caution", "danger"]
    summary: str
    findings: list[AiSafetyFinding]
    checked_medicines: list[str]
    patient_name: str | None = None
    mode: str
    disclaimer: str


class AiReadLeafletRequest(BaseModel):
    """Request to distill a drug leaflet image or OTC reference into 4 plain-Chinese cards."""

    image_base64: str | None = None
    medicine_id: int | None = Field(default=None, gt=0)
    medicine_name: str | None = Field(default=None, max_length=120)
    save_to_medicine: bool = False
    mock_sample: str | None = Field(default=None, max_length=40)

    @field_validator("medicine_name", "mock_sample", mode="before")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value


class AiLeafletStructured(BaseModel):
    """Plain-language 4-section leaflet summary."""

    indications: str
    dosage: str
    contraindications: str
    storage: str
    updated_at: str


class AiReadLeafletResponse(BaseModel):
    """Structured leaflet reading result with optional persistence status."""

    medicine_name: str
    raw_ocr_text: str
    summary: AiLeafletStructured
    saved_to_medicine: bool
    mode: str
    disclaimer: str


class AiCabinetReportResponse(BaseModel):
    """Periodic family cabinet health briefing and actionable recommendations."""

    health_score: int
    headline: str
    highlights: list[str]
    action_items: list[str]
    restock_suggestions: list[str]
    mode: str
    disclaimer: str
    generated_at: str
