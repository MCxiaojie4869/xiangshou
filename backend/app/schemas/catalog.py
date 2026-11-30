from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CatalogCandidateOut(BaseModel):
    """Standard OTC drug catalog candidate with matching score."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    aliases: list[str]
    barcode: str | None
    approval_number: str | None
    category: str
    target_group: str
    default_unit: str
    default_open_shelf_days: int | None
    source: str
    score: float
    match_type: str


class BarcodeLookupResponse(BaseModel):
    """Result of 3-tier 69-barcode lookup (FAMILY -> CATALOG -> API_CACHE -> NOT_FOUND)."""

    found: bool
    source: Literal["FAMILY", "CATALOG", "API_CACHE", "NOT_FOUND"]
    barcode: str
    matched_medicine_id: int | None = None
    name: str | None = None
    approval_number: str | None = None
    category: str | None = None
    location: str | None = None
    target_group: str | None = None
    min_stock: int | None = None
    default_unit: str | None = None
    default_open_shelf_days: int | None = None
    candidates: list[CatalogCandidateOut] = []


class BarcodeScanImageRequest(BaseModel):
    """Request payload for extracting a 13-digit 69-barcode from a medicine box photo."""

    image_base64: str = Field(..., min_length=20)
