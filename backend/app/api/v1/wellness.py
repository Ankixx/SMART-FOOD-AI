"""Medicine packaging, lab report, and medical document text extraction endpoints (strictly non-diagnostic)."""

from io import BytesIO
import re
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.core.config import get_settings
from app.core.image_validation import read_limited_upload, validate_uploaded_image
from app.db.models import User
from app.db.session import get_db
from app.ocr.engine import run_hybrid_ocr
from app.ocr.label_metadata import extract_label_metadata

router = APIRouter(prefix="/wellness", tags=["wellness-information"])

_LAB_MARKERS: list[tuple[str, list[str]]] = [
    ("Hemoglobin", [r"ha?emoglobin", r"\bhb\b"]),
    ("Blood Glucose", [r"(?:fasting\s+)?blood\s+(?:glucose|sugar)", r"\bfbs\b", r"glucose"]),
    ("HbA1c", [r"hba1c", r"glycated\s+ha?emoglobin"]),
    ("Total Cholesterol", [r"total\s+cholesterol", r"cholesterol"]),
    ("Triglycerides", [r"triglycerides?"]),
    ("Vitamin D", [r"vitamin\s*d(?:\s*25[-\s]*oh)?"]),
    ("Vitamin B12", [r"vitamin\s*b[-\s]*12"]),
    ("Creatinine", [r"serum\s+creatinine", r"creatinine"]),
]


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


def _extract_lab_markers(raw_text: str) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    for name, patterns in _LAB_MARKERS:
        for pat in patterns:
            m = re.search(
                rf"(?:{pat})[^\n\d]{{0,24}}(\d+(?:\.\d+)?)\s*(g/dL|mg/dL|ng/mL|pg/mL|%|mmol/L)?([^\n]{{0,50}})",
                raw_text,
                re.IGNORECASE,
            )
            if m:
                val = float(m.group(1))
                unit = m.group(2)
                tail = m.group(3) or ""
                ref_match = re.search(r"(\d+(?:\.\d+)?)\s*[-–to]+\s*(\d+(?:\.\d+)?)", tail)
                ref_low = float(ref_match.group(1)) if ref_match else None
                ref_high = float(ref_match.group(2)) if ref_match else None
                status_flag = "reference_unavailable"
                if ref_low is not None and ref_high is not None:
                    if val < ref_low:
                        status_flag = "below_printed_range"
                    elif val > ref_high:
                        status_flag = "above_printed_range"
                    else:
                        status_flag = "within_printed_range"
                results.append(
                    {
                        "test_name": name,
                        "value": val,
                        "unit": unit,
                        "reference_range": f"{ref_low} - {ref_high}" if ref_low is not None else None,
                        "status": status_flag,
                    }
                )
                break

    lab_match = re.search(r"\b(?:lab(?:oratory)?|diagnostic|diagnostics|pathology)\b[^\n]{0,60}", raw_text, re.IGNORECASE)
    date_match = re.search(r"\b(?:report\s+date|date)\b\s*[:\-]?\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4})", raw_text, re.IGNORECASE)

    return {
        "laboratory_name": lab_match.group(0).strip() if lab_match else None,
        "report_date": date_match.group(1).strip() if date_match else None,
        "markers": results,
    }


@router.post("/medicine-scan", summary="Extract medicine packaging text via OCR (educational only, non-diagnostic)")
async def scan_medicine_packaging(
    file: UploadFile = File(...),
    _current_user: User = Depends(get_current_user),
    _db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw_bytes = await read_limited_upload(file)
    _validate_image_upload(raw_bytes, file.content_type)
    ocr = run_hybrid_ocr(raw_bytes)
    extracted = _extract_medicine_fields(ocr.text)
    return {
        "source_type": "ocr_provisional",
        "ocr_engine": ocr.selected_engine,
        "ocr_confidence": ocr.mean_confidence,
        "raw_text": ocr.text,
        "extracted": extracted,
        "disclaimer": (
            "Educational packaging extraction only. SmartFood AI does not diagnose conditions, "
            "recommend prescription medicines, or determine dosage. Verify this package with a pharmacist or doctor."
        ),
    }


@router.post("/lab-report", summary="Extract lab report values & printed reference ranges (requires explicit consent)")
async def analyze_lab_report(
    consent_granted: bool = Form(default=False),
    manual_text: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    _current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    if not consent_granted:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit user consent is required before processing sensitive lab report data.",
        )

    raw_text = (manual_text or "").strip()
    ocr_engine = "manual_text"
    ocr_conf: float | None = None

    if file is not None:
        raw_bytes = await read_limited_upload(file)
        if (file.content_type or "").split(";")[0].strip().lower() == "application/pdf":
            if not raw_bytes.startswith(b"%PDF-"):
                raise HTTPException(400, "Invalid PDF signature.")
            try:
                reader = PdfReader(BytesIO(raw_bytes), strict=True)
                if reader.is_encrypted or len(reader.pages) > 30:
                    raise HTTPException(400, "Provide an unencrypted PDF with at most 30 pages.")
                raw_text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
            except (PyPdfError, ValueError, OSError) as exc:
                raise HTTPException(400, "Unreadable PDF document.") from exc
            if not raw_text:
                raise HTTPException(400, "No printed text could be extracted. Upload a report image instead.")
            ocr_engine = "pdf_text_extract"
        else:
            _validate_image_upload(raw_bytes, file.content_type)
            ocr = run_hybrid_ocr(raw_bytes)
            raw_text = ocr.text
            ocr_engine = ocr.selected_engine
            ocr_conf = ocr.mean_confidence

    if not raw_text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide a lab report image, PDF, or text.")

    parsed = _extract_lab_markers(raw_text)
    return {
        "source_type": "ocr_provisional" if ocr_conf is not None else ocr_engine,
        "ocr_engine": ocr_engine,
        "ocr_confidence": ocr_conf,
        "raw_text": raw_text,
        "extracted": parsed,
        "disclaimer": (
            "Informational extraction comparing values only against reference ranges printed on the report. "
            "Not a medical diagnosis. Consult a qualified physician to interpret laboratory results."
        ),
    }


@router.post("/medical-document", summary="Extract written radiology/medical report text (diagnostic imaging unavailable)")
async def extract_medical_document(
    consent_granted: bool = Form(default=False),
    file: UploadFile = File(...),
    _current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    if not consent_granted:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit user consent is required before processing medical documents.",
        )

    raw_bytes = await read_limited_upload(file)
    _validate_image_upload(raw_bytes, file.content_type)
    ocr = run_hybrid_ocr(raw_bytes)
    return {
        "diagnostic_imaging_supported": False,
        "ocr_engine": ocr.selected_engine,
        "ocr_confidence": ocr.mean_confidence,
        "extracted_text": ocr.text,
        "notice": (
            "Diagnostic medical-image analysis (X-ray, MRI, CT) is NOT supported without a separately validated "
            "clinical imaging model. Only written text extraction is provided here."
        ),
    }
