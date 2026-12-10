"""Shared image upload validation (MIME type, magic bytes, size limit, and decode verification)."""

from io import BytesIO

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings
from PIL import Image, UnidentifiedImageError

ALLOWED_IMAGE_TYPES = frozenset({"image/jpeg", "image/jpg", "image/png", "image/webp"})
_PIL_FORMAT_TO_MIME_EXT: dict[str, tuple[str, str]] = {
    "JPEG": ("image/jpeg", ".jpg"),
    "PNG": ("image/png", ".png"),
    "WEBP": ("image/webp", ".webp"),
}


async def read_limited_upload(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_size_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail="Upload exceeds the configured size limit.")
    return data


def detect_image_signature(data: bytes) -> tuple[str, str] | None:
    """Detect genuine JPEG, PNG, or WEBP format from file signature bytes."""
    if data.startswith(b"\xff\xd8\xff"):
        return ("image/jpeg", ".jpg")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ("image/png", ".png")
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ("image/webp", ".webp")
    return None


def validate_uploaded_image(
    raw_bytes: bytes,
    content_type: str | None,
    *,
    max_upload_size_mb: int,
    empty_detail: str = "Uploaded image file is empty.",
    too_large_detail: str | None = None,
) -> tuple[str, str]:
    """Validate uploaded image MIME type, size, signature bytes, and decodability.

    Returns the signature-verified (mime_type, file_extension).
    """
    if content_type:
        normalized_ct = content_type.split(";", 1)[0].strip().lower()
        if normalized_ct and normalized_ct not in ALLOWED_IMAGE_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported image content type '{content_type}'. Allowed: JPEG, PNG, WEBP.",
            )

    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=empty_detail)

    max_bytes = max_upload_size_mb * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=too_large_detail or f"Image exceeds max allowed size of {max_upload_size_mb} MB.",
        )

    detected = detect_image_signature(raw_bytes)
    if detected is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image file signature. Only genuine JPEG, PNG, and WEBP images are accepted.",
        )

    if content_type and normalized_ct.replace("image/jpg", "image/jpeg") != detected[0]:
        raise HTTPException(status_code=400, detail="Image MIME type does not match its signature.")

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            img_format = (img.format or "").upper()
            width, height = img.size
            img.verify()
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Corrupted or unreadable image file. Only genuine JPEG, PNG, and WEBP images are accepted.",
        ) from exc

    verified = _PIL_FORMAT_TO_MIME_EXT.get(img_format)
    if verified is None or verified != detected or width <= 0 or height <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Corrupted or mismatched image content. Only genuine JPEG, PNG, and WEBP images are accepted.",
        )

    return verified
