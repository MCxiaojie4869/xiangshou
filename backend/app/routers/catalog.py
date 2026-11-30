from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.catalog import BarcodeLookupResponse, BarcodeScanImageRequest, CatalogCandidateOut
from app.security import get_current_user
from app.services.ai_recognize import scan_barcode_from_image
from app.services.catalog_matcher import lookup_barcode, match_catalog_candidates

router = APIRouter(prefix="/api/catalog", tags=["Catalog"])


@router.get("/barcode/{code}", response_model=BarcodeLookupResponse)
def get_by_barcode(
    code: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BarcodeLookupResponse:
    """Lookup a 69-barcode via family medicines -> local DrugCatalog -> external API cache."""
    result = lookup_barcode(db=db, family_id=current_user.family_id, code=code)
    return BarcodeLookupResponse(**result)


@router.post("/barcode/scan-image", response_model=BarcodeLookupResponse)
async def scan_barcode_by_image(
    payload: BarcodeScanImageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BarcodeLookupResponse:
    """Extract a 13-digit 69-barcode from an uploaded box photo and run 3-tier lookup."""
    result = await scan_barcode_from_image(
        db=db,
        family_id=current_user.family_id,
        image_base64=payload.image_base64,
    )
    return BarcodeLookupResponse(**result)


@router.get("/search", response_model=list[CatalogCandidateOut])
def search_catalog(
    q: str = Query(..., min_length=1, max_length=100),
    limit: int = Query(default=10, ge=1, le=30),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CatalogCandidateOut]:
    """Fuzzy search the standard drug catalog by generic name or alias."""
    _ = current_user
    candidates = match_catalog_candidates(db=db, query_name=q, top_k=limit)
    return [CatalogCandidateOut(**item) for item in candidates]
