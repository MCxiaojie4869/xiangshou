import base64

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.user import User
from app.schemas.recognize import (
    RecognizeBoxRequest,
    RecognizeBoxResponse,
    RecognizeConfigOut,
)
from app.security import get_current_user
from app.services.ai_recognize import VALID_MODES, recognize_medicine_box

router = APIRouter(prefix="/api/recognize", tags=["Recognize"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@router.get("/config", response_model=RecognizeConfigOut)
def get_recognize_config(
    current_user: User = Depends(get_current_user),
) -> RecognizeConfigOut:
    """Return active AI recognition mode and configured key flags."""
    _ = current_user
    mode = settings.AI_RECOGNIZE_MODE.strip().lower()
    if mode not in VALID_MODES:
        mode = "mock"
    return RecognizeConfigOut(
        mode=mode,
        qwen_configured=bool(settings.QWEN_API_KEY.strip()),
        deepseek_configured=bool(settings.DEEPSEEK_API_KEY.strip()),
        barcode_api_configured=bool(settings.BARCODE_API_URL.strip()),
    )


@router.post("/box", response_model=RecognizeBoxResponse)
async def recognize_box(
    payload: RecognizeBoxRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecognizeBoxResponse:
    """Recognize medicine box information from 1-3 compressed base64 images."""
    return await recognize_medicine_box(
        db=db,
        family_id=current_user.family_id,
        images_base64=payload.resolved_images,
        filename=payload.filename,
        mock_sample=payload.mock_sample,
    )


@router.post("/box/upload", response_model=RecognizeBoxResponse)
async def recognize_box_upload(
    file: UploadFile = File(...),
    mock_sample: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecognizeBoxResponse:
    """Recognize medicine box information from an uploaded multipart image file."""
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="上传图片为空",
        )
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="图片体积超过 10MB 上限，请压缩后再上传",
        )

    mime = file.content_type if file.content_type and file.content_type.startswith("image/") else "image/jpeg"
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    data_url = f"data:{mime};base64,{encoded}"

    return await recognize_medicine_box(
        db=db,
        family_id=current_user.family_id,
        images_base64=[data_url],
        filename=file.filename,
        mock_sample=mock_sample,
    )
