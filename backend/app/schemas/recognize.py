from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.catalog import CatalogCandidateOut

ConfidenceLevel = Literal["high", "medium", "low"]


class RecognizeBoxRequest(BaseModel):
    """Payload to recognize medicine box attributes from 1-3 compressed images."""

    image_base64: str | None = None
    images_base64: list[str] | None = Field(default=None, max_length=3)
    filename: str | None = None
    mock_sample: str | None = None

    @model_validator(mode="after")
    def validate_images(self) -> "RecognizeBoxRequest":
        imgs = self.resolved_images
        if not imgs:
            raise ValueError("请至少上传 1 张药盒照片（支持最多 3 张）")
        if len(imgs) > 3:
            raise ValueError("单次最多支持同时上传 3 张药盒照片")
        for idx, item in enumerate(imgs, start=1):
            if len(item) < 10:
                raise ValueError(f"第 {idx} 张图片数据无效或过短")
        return self

    @property
    def resolved_images(self) -> list[str]:
        items: list[str] = []
        seen: set[str] = set()
        if self.images_base64:
            for raw in self.images_base64:
                cleaned = raw.strip()
                if cleaned and cleaned not in seen:
                    seen.add(cleaned)
                    items.append(cleaned)
        if self.image_base64:
            cleaned = self.image_base64.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                items.append(cleaned)
        return items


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
