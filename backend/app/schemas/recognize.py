from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.catalog import CatalogCandidateOut

ConfidenceLevel = Literal["high", "medium", "low"]


class RecognizeBoxRequest(BaseModel):
    """Payload to recognize medicine box attributes from a compressed image."""

    image_base64: str = Field(min_length=10)
    filename: str | None = None
    mock_sample: str | None = None


class RecognizeFieldOut(BaseModel):
    """Single recognized field with confidence level and catalog verification marker."""

    value: Any = None
    confidence: ConfidenceLevel
    verified_by_catalog: bool = False


class RecognizeFieldsOut(BaseModel):
    """Structured recognition result across medicine master and batch fields."""

    name: RecognizeFieldOut
    barcode: RecognizeFieldOut
    approval_number: RecognizeFieldOut
    category: RecognizeFieldOut
    target_group: RecognizeFieldOut
    unit: RecognizeFieldOut
    open_shelf_days: RecognizeFieldOut
    expire_date: RecognizeFieldOut
    qty: RecognizeFieldOut


class RecognizeBoxResponse(BaseModel):
    """Full AI recognition response including Top-3 catalog candidates and warnings."""

    mode: str
    stages: list[str]
    raw_ocr_text: str
    matched_family_medicine_id: int | None = None
    matched_family_location: str | None = None
    matched_family_min_stock: int | None = None
    fields: RecognizeFieldsOut
    candidates: list[CatalogCandidateOut] = []
    warnings: list[str] = []


class RecognizeConfigOut(BaseModel):
    """Runtime recognition mode and external integration configuration status."""

    mode: str
    qwen_configured: bool
    deepseek_configured: bool
    barcode_api_configured: bool
