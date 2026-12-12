"""Medicine packaging extraction and limited medicine-name lookup."""

import re
import logging
from time import perf_counter
from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.v1.deps import get_current_user
from app.core.config import get_settings
from app.core.image_validation import read_limited_upload, validate_uploaded_image
from app.db.models import User
from app.db.session import get_db
from app.ocr.engine import run_hybrid_ocr
from app.ocr.label_metadata import extract_label_metadata

router = APIRouter(prefix="/wellness", tags=["wellness-information"])
logger = logging.getLogger(__name__)

def _validate_image_upload(raw_bytes: bytes, content_type: str | None) -> None:
    settings = get_settings()
    validate_uploaded_image(
        raw_bytes,
        content_type,
        max_upload_size_mb=settings.max_upload_size_mb,
        empty_detail="Uploaded file is empty.",
        too_large_detail=f"File exceeds max allowed size of {settings.max_upload_size_mb} MB.",
    )


def _extract_medicine_fields(raw_text: str) -> dict[str, Any]:
    lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]
    meta = extract_label_metadata(raw_text)

    strength_match = re.search(r"\b(\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|IU|%)(?:\s*/\s*\d+(?:\.\d+)?\s*(?:ml|g))?)\b", raw_text, re.IGNORECASE)
    batch_match = re.search(r"\b(?:batch|b\.?\s*no\.?|lot)\b\s*[:\-]?\s*([A-Z0-9\-]{3,24})", raw_text, re.IGNORECASE)
    mfg_by_match = re.search(r"\b(?:mfd\.?\s*by|manufactured\s+by|marketed\s+by)\b\s*[:\-]?\s*([^\n]{3,80})", raw_text, re.IGNORECASE)
    storage_match = re.search(r"\b(?:store|storage)\b\s*[:\-]?\s*([^\n]{5,120})", raw_text, re.IGNORECASE)
    comp_match = re.search(r"\b(?:composition|active\s+ingredients?|each\s+(?:tablet|capsule|ml)\s+contains)\b\s*[:\-]?\s*([^\n]{4,180})", raw_text, re.IGNORECASE)
    warning_lines = [
        ln for ln in lines
        if any(kw in ln.lower() for kw in ("warning", "caution", "keep out of reach", "schedule", "prescription"))
    ]

    return {
        "medicine_name": lines[0][:120] if lines else None,
        "active_ingredients": comp_match.group(1).strip() if comp_match else None,
        "strength": strength_match.group(1).strip() if strength_match else None,
        "batch_number": batch_match.group(1).strip() if batch_match else None,
        "manufacturer": mfg_by_match.group(1).strip() if mfg_by_match else None,
        "storage_instructions": storage_match.group(1).strip() if storage_match else None,
        "printed_warnings": warning_lines[:5],
        "mfg_date": meta.get("mfg_date"),
        "expiry_date": meta.get("expiry_date"),
        "is_expired": meta.get("is_expired"),
    }


@router.post("/medicine-scan", summary="Extract medicine packaging text via OCR (educational only, non-diagnostic)")
async def scan_medicine_packaging(
    file: UploadFile = File(...),
    _current_user: User = Depends(get_current_user),
    _db: Session = Depends(get_db),
) -> dict[str, Any]:
    started = perf_counter()
    raw_bytes = await read_limited_upload(file)
    _validate_image_upload(raw_bytes, file.content_type)
    ocr = await run_in_threadpool(run_hybrid_ocr, raw_bytes)
    extracted = _extract_medicine_fields(ocr.text)
    logger.info(
        "Medicine packaging scan completed input_bytes=%d total_ms=%d",
        len(raw_bytes),
        round((perf_counter() - started) * 1000),
    )
    return {
        "source_type": "ocr_provisional",
        "ocr_engine": ocr.selected_engine,
        "ocr_confidence": ocr.mean_confidence,
        "ocr_timings_ms": ocr.timings_ms,
        "raw_text": ocr.text,
        "extracted": extracted,
        "disclaimer": (
            "Educational packaging extraction only. SmartFood AI does not diagnose conditions, "
            "recommend prescription medicines, or determine dosage. Verify this package with a pharmacist or doctor."
        ),
    }


@router.get("/medicine-search", summary="Search medicine names in NLM RxNorm with explicit external-query consent")
def search_medicine_name(
    q: str = Query(..., min_length=2, max_length=120),
    external_lookup_consent: bool = Query(default=False),
    _current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    if not external_lookup_consent:
        return {
            "status": "consent_required",
            "matches": [],
            "message": "Your medicine name was not sent to an external source. Consent is required to search NLM RxNorm.",
        }

    source_url = "https://rxnav.nlm.nih.gov/REST/drugs.json"
    try:
        response = httpx.get(source_url, params={"name": q.strip()}, timeout=8.0)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail="NLM RxNorm medicine-name lookup is temporarily unavailable.",
        ) from exc

    matches: list[dict[str, str]] = []
    groups = ((payload.get("drugGroup") or {}).get("conceptGroup") or [])
    for group in groups:
        for item in group.get("conceptProperties") or []:
            if item.get("name") and item.get("rxcui"):
                matches.append({
                    "name": item["name"],
                    "rxcui": item["rxcui"],
                    "term_type": item.get("tty") or "unavailable",
                })
            if len(matches) >= 10:
                break
        if len(matches) >= 10:
            break
    return {
        "status": "matches_found" if matches else "no_match",
        "matches": matches,
        "source": "NLM RxNorm",
        "source_url": source_url,
        "limitations": (
            "RxNorm supports medicine-name terminology only; it does not confirm an Indian product's identity, "
            "registration, strength, approved uses, interactions, or safety. Product-specific medical details "
            "remain unavailable unless verified from a suitable Indian-authoritative source."
        ),
        "medical_information": {
            "approved_uses": None,
            "contraindications": None,
            "side_effects": None,
            "interactions": None,
            "pregnancy_and_age_precautions": None,
            "expiry_and_storage": None,
            "status": "unavailable",
        },
        "disclaimer": "Do not use a terminology match to identify or assess a medicine. Confirm the exact product and strength with a pharmacist or doctor.",
    }
