"""Local static storage helpers for uploaded medicine physical photos."""

import base64
import binascii
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, status

UPLOADS_ROOT = Path(__file__).resolve().parents[2] / "uploads"
MEDICINE_UPLOADS_DIR = UPLOADS_ROOT / "medicines"
LOCATION_UPLOADS_DIR = UPLOADS_ROOT / "locations"
MAX_IMAGE_BYTES = 2_500_000


def ensure_upload_dirs() -> None:
    """Create local upload directories if missing."""
    MEDICINE_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    LOCATION_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


def _detect_image_extension(raw_bytes: bytes) -> str | None:
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        return "webp"
    return None


def _save_validated_image(
    image_base64: str,
    family_id: int,
    dest_dir: Path,
    url_prefix: str,
) -> str:
    cleaned = (image_base64 or "").strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请上传有效的 JPG/PNG/WEBP 图片",
        )

    header = ""
    payload = cleaned
    if cleaned.startswith("data:"):
        if "," not in cleaned:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="请上传有效的 JPG/PNG/WEBP 图片",
            )
        header, payload = cleaned.split(",", 1)
        lower_header = header.lower()
        if "svg+xml" in lower_header or ";base64" not in lower_header:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="请上传有效的 JPG/PNG/WEBP 图片",
            )

    try:
        raw_bytes = base64.b64decode(payload.strip(), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请上传有效的 JPG/PNG/WEBP 图片",
        ) from exc

    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="图片体积过大，请压缩至 2.5MB 以内",
        )

    ext = _detect_image_extension(raw_bytes)
    if ext is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请上传有效的 JPG/PNG/WEBP 图片",
        )

    ensure_upload_dirs()
    filename = f"f{family_id}_{uuid4().hex[:12]}.{ext}"
    dest = dest_dir / filename
    dest.write_bytes(raw_bytes)
    return f"{url_prefix}{filename}"


def _delete_managed_image(
    image_url: str | None,
    dest_dir: Path,
    url_prefix: str,
) -> None:
    if not image_url or not isinstance(image_url, str):
        return
    if not image_url.startswith(url_prefix):
        return
    rel = image_url[len(url_prefix) :].strip()
    if not rel or "/" in rel or "\\" in rel or ".." in rel:
        return
    try:
        base_dir = dest_dir.resolve()
        candidate = (dest_dir / rel).resolve()
        if candidate.parent == base_dir and candidate != base_dir:
            candidate.unlink(missing_ok=True)
    except OSError:
        pass


def save_medicine_image_base64(image_base64: str, family_id: int) -> str:
    """Validate and persist a base64 medicine photo, returning its static URL path."""
    return _save_validated_image(
        image_base64, family_id, MEDICINE_UPLOADS_DIR, "/uploads/medicines/"
    )


def delete_medicine_image_file(image_url: str | None) -> None:
    """Safely remove a stored medicine photo file if it lives under MEDICINE_UPLOADS_DIR."""
    _delete_managed_image(image_url, MEDICINE_UPLOADS_DIR, "/uploads/medicines/")


def save_location_image_base64(image_base64: str, family_id: int) -> str:
    """Validate and persist a base64 storage location scene photo, returning its static URL path."""
    return _save_validated_image(
        image_base64, family_id, LOCATION_UPLOADS_DIR, "/uploads/locations/"
    )


def delete_location_image_file(image_url: str | None) -> None:
    """Safely remove a stored location photo file if it lives under LOCATION_UPLOADS_DIR."""
    _delete_managed_image(image_url, LOCATION_UPLOADS_DIR, "/uploads/locations/")
