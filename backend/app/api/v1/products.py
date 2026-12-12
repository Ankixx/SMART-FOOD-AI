"""FastAPI endpoints for product intelligence: barcode lookup, search, fusion, corrections, comparison, alternatives."""

import json
import logging
import re
from typing import Any
import uuid
from time import perf_counter

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.image_validation import read_limited_upload, validate_uploaded_image
from app.db.session import get_db
from app.ml.nutrition_parser import parse_nutrition_text
from app.ocr.engine import run_hybrid_ocr
from app.ocr.label_metadata import extract_label_metadata
from app.schemas.products import (
    CorrectionCreateRequest,
    CorrectionResponse,
    DataFusionRequest,
    ManualProductCreateRequest,
    ProductCompareRequest,
)
from app.services.barcode import validate_barcode
from app.services.data_fusion import fuse_product_sources
from app.services.gemini_vision import extract_label_with_gemini_vision
from app.services.openfoodfacts import (
    OpenFoodFactsError,
    lookup_product_by_barcode,
    search_products,
)
from app.services.product_intelligence import (
    compare_products_fairly,
    find_healthier_alternatives,
    get_product_by_id,
    list_product_corrections,
    save_manual_product,
    submit_product_correction,
)

router = APIRouter(prefix="/products", tags=["product-intelligence"])
logger = logging.getLogger(__name__)


def _build_ocr_record(
    ingredients_text: str,
    nutrition_text: str,
    name: str | None = None,
    brand: str | None = None,
    variant: str | None = None,
    quantity_text: str | None = None,
    confidence: float | None = None,
    source_tag: str = "ocr",
) -> dict[str, Any]:
    parsed_nutrition = parse_nutrition_text(
        nutrition_text or ingredients_text,
        source=source_tag,
        default_status="provisional_ocr",
        confidence=confidence,
    ).to_dict()
    return {
        "name": name,
        "brand": brand,
        "variant": variant,
        "quantity_text": quantity_text,
        "serving_size_g": parsed_nutrition["serving_size_g"],
        "nutrition_basis": parsed_nutrition["basis_detected"],
        "ingredients_text": ingredients_text or None,
        "nutrition": parsed_nutrition,
    }


def _extract_front_package_metadata(raw_text: str) -> dict[str, str | None]:
    """Extract only explicit, provisional front-pack text; do not infer brand or variant."""
    lines = [line.strip(" \t:|-") for line in raw_text.splitlines() if line.strip()]
    ignored = ("ingredients", "nutrition", "energy", "sugar", "protein", "fat", "sodium")
    title = next(
        (
            line[:120]
            for line in lines
            if 2 <= len(line) <= 120
            and not any(term in line.casefold() for term in ignored)
            and not line.casefold().startswith((
                "brand", "flavour", "flavor", "variant", "batch", "mfd",
                "manufactured", "expiry", "best before", "net weight",
            ))
            and not re.fullmatch(r"\d+(?:\.\d+)?\s*(?:kg|g|mg|ml|l)", line, re.IGNORECASE)
        ),
        None,
    )
    brand_match = re.search(r"(?im)^\s*brand\s*[:\-]\s*(.{2,80})$", raw_text)
    flavour_match = re.search(r"(?im)^\s*flavou?r\s*[:\-]\s*(.{2,80})$", raw_text)
    variant_match = re.search(r"(?im)^\s*variant\s*[:\-]\s*(.{2,80})$", raw_text)
    quantity_match = re.search(
        r"\b(\d+(?:\.\d+)?\s*(?:kg|g|mg|ml|l|litre|litres|liter|liters))\b",
        raw_text,
        re.IGNORECASE,
    )
    return {
        "product_name": title,
        "brand": brand_match.group(1).strip() if brand_match else None,
        "flavour": flavour_match.group(1).strip() if flavour_match else None,
        "variant": variant_match.group(1).strip() if variant_match else None,
        "quantity_text": quantity_match.group(1).strip() if quantity_match else None,
    }


@router.get("/barcode/{barcode}", summary="Validate barcode and retrieve product intelligence from cache or Open Food Facts")
def get_product_by_barcode(
    barcode: str,
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    validation = validate_barcode(barcode)
    if not validation.is_valid or not validation.normalized_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "invalid_barcode",
                "message": validation.error_reason,
                "barcode_format": validation.barcode_format,
            },
        )

    try:
        product = lookup_product_by_barcode(
            db=db,
            barcode=validation.normalized_code,
            force_refresh=force_refresh,
        )
    except OpenFoodFactsError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "open_food_facts_unavailable",
                "message": str(exc),
                "offer_label_scan": True,
            },
        ) from exc

    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": "product_not_found",
                "barcode": validation.normalized_code,
                "barcode_format": validation.barcode_format,
                "message": "Product not found in Open Food Facts. Please scan the food label or enter details manually.",
                "offer_label_scan": True,
            },
        )

    return {
        "barcode_validation": {
            "is_valid": validation.is_valid,
            "normalized_code": validation.normalized_code,
            "format": validation.barcode_format,
        },
        "product": product,
    }


@router.get("/search", summary="Search products by name, brand, or category across local cache and Open Food Facts")
def search_products_endpoint(
    q: str | None = Query(default=None, max_length=120),
    brand: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1, le=50),
    page_size: int = Query(default=15, ge=1, le=50),
    include_live_off: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not any((q, brand, category)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one search filter: q, brand, or category.",
        )
    return search_products(
        db=db,
        query=q,
        brand=brand,
        category=category,
        page=page,
        page_size=page_size,
        include_live_off=include_live_off,
    )


@router.post("/manual", summary="Save manually entered food product label data and run analysis")
def create_manual_product_endpoint(
    payload: ManualProductCreateRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.barcode:
        validation = validate_barcode(payload.barcode)
        if not validation.is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid barcode: {validation.error_reason}",
            )
    return save_manual_product(db, payload.model_dump())


@router.post("/fuse", summary="Fuse barcode DB, OCR text, and manual overrides with conflict detection")
def fuse_sources_endpoint(
    payload: DataFusionRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    barcode_record: dict[str, Any] | None = None
    warnings: list[str] = []

    if payload.barcode:
        validation = validate_barcode(payload.barcode)
        if not validation.is_valid or not validation.normalized_code:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid barcode: {validation.error_reason}",
            )
        try:
            barcode_record = lookup_product_by_barcode(
                db=db,
                barcode=validation.normalized_code,
                force_refresh=payload.force_refresh_barcode,
            )
            if barcode_record is None:
                warnings.append(
                    f"Barcode {validation.normalized_code} not found in Open Food Facts; proceeding with remaining sources."
                )
        except OpenFoodFactsError as exc:
            warnings.append(f"Open Food Facts lookup failed ({exc}); proceeding with remaining sources.")

    ocr_record = None
    if payload.ocr_source:
        ocr_record = _build_ocr_record(
            ingredients_text=payload.ocr_source.ingredients_text,
            nutrition_text=payload.ocr_source.nutrition_text,
            name=payload.ocr_source.name,
            brand=payload.ocr_source.brand,
            variant=payload.ocr_source.variant,
            quantity_text=payload.ocr_source.quantity_text,
            confidence=payload.ocr_source.confidence,
            source_tag="ocr",
        )

    overrides = payload.manual_overrides.model_dump(exclude_none=True) if payload.manual_overrides else None
    if not barcode_record and not ocr_record and not overrides:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No usable source available to fuse (barcode missing and no OCR/manual data supplied).",
        )

    result = fuse_product_sources(
        barcode_record=barcode_record,
        ocr_record=ocr_record,
        manual_overrides=overrides,
    )
    result["warnings"] = warnings + result["warnings"]
    return result


@router.post("/fuse-image", summary="Upload food label image + optional barcode for OCR, optional consented Gemini Vision, and validated fusion")
async def fuse_image_endpoint(
    file: UploadFile = File(...),
    barcode: str | None = Form(default=None),
    vision_consent: bool = Form(default=False),
    image_mode: str = Form(default="back_label"),
    manual_overrides_json: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if image_mode not in {"back_label", "front_packaging"}:
        raise HTTPException(status_code=400, detail="image_mode must be back_label or front_packaging.")
    settings = get_settings()
    raw_bytes = await read_limited_upload(file)
    detected_mime, _ = validate_uploaded_image(
        raw_bytes,
        file.content_type,
        max_upload_size_mb=settings.max_upload_size_mb,
        empty_detail="Uploaded image is empty.",
        too_large_detail="Uploaded image exceeds max allowed size.",
    )

    barcode_record: dict[str, Any] | None = None
    extra_warnings: list[str] = []
    if barcode:
        validation = validate_barcode(barcode)
        if not validation.is_valid or not validation.normalized_code:
            raise HTTPException(status_code=400, detail=f"Invalid barcode: {validation.error_reason}")
        try:
            barcode_record = lookup_product_by_barcode(db, validation.normalized_code)
            if barcode_record is None:
                extra_warnings.append("Barcode not found in Open Food Facts; analyzing uploaded label image directly.")
        except OpenFoodFactsError as exc:
            extra_warnings.append(f"Open Food Facts unavailable ({exc}); analyzing uploaded label image directly.")

    ocr_res = await run_in_threadpool(run_hybrid_ocr, raw_bytes)
    front_metadata = (
        _extract_front_package_metadata(ocr_res.text)
        if image_mode == "front_packaging"
        else None
    )
    ocr_record = _build_ocr_record(
        ingredients_text=ocr_res.text if image_mode == "back_label" else "",
        nutrition_text=ocr_res.text if image_mode == "back_label" else "",
        name=(front_metadata or {}).get("product_name"),
        brand=(front_metadata or {}).get("brand"),
        variant=(front_metadata or {}).get("variant"),
        quantity_text=(front_metadata or {}).get("quantity_text"),
        confidence=ocr_res.mean_confidence,
        source_tag=f"ocr:{ocr_res.selected_engine}",
    )

    vision_meta = extract_label_with_gemini_vision(
        raw_bytes,
        mime_type=detected_mime,
        user_consent=vision_consent,
    )
    vision_record = None
    if vision_meta["used"] and vision_meta.get("extracted"):
        ext = vision_meta["extracted"]
        if front_metadata is not None:
            front_metadata = {
                key: (ext.get(key) or front_metadata.get(key))
                for key in ("product_name", "brand", "flavour", "variant", "quantity_text")
            }
        vision_record = _build_ocr_record(
            ingredients_text=(ext.get("ingredients_text") or "") if image_mode == "back_label" else "",
            nutrition_text=(ext.get("nutrition_text") or "") if image_mode == "back_label" else "",
            name=ext.get("product_name"),
            brand=ext.get("brand"),
            variant=ext.get("variant") or ext.get("flavour"),
            quantity_text=ext.get("quantity_text"),
            confidence=0.85,
            source_tag="gemini_vision",
        )

    overrides = None
    if manual_overrides_json:
        try:
            overrides = json.loads(manual_overrides_json)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON in manual_overrides_json.") from exc

    fused = fuse_product_sources(
        barcode_record=barcode_record,
        ocr_record=ocr_record,
        vision_record=vision_record,
        manual_overrides=overrides,
    )
    fused["warnings"] = extra_warnings + ocr_res.warnings + fused["warnings"]
    fused["ocr_summary"] = {
        "selected_engine": ocr_res.selected_engine,
        "selected_variant": ocr_res.selected_variant,
        "mean_confidence": ocr_res.mean_confidence,
        "timings_ms": ocr_res.timings_ms,
        "raw_text": ocr_res.text,
    }
    label_meta = extract_label_metadata(ocr_res.text)
    fused["label_metadata"] = label_meta
    if label_meta.get("is_expired") is True:
        fused["warnings"].insert(
            0,
            f"EXPIRED PRODUCT WARNING: Expiry date ({label_meta.get('expiry_date')}) has passed.",
        )
    fused["gemini_vision"] = {
        "used": vision_meta["used"],
        "status": vision_meta["status"],
        "reason": vision_meta["reason"],
    }
    if front_metadata is not None:
        candidates: list[dict[str, Any]] = []
        search_warning = None
        if front_metadata.get("product_name") or front_metadata.get("brand"):
            search_started = perf_counter()
            matches = search_products(
                db=db,
                query=front_metadata.get("product_name"),
                brand=front_metadata.get("brand"),
                page=1,
                page_size=8,
                include_live_off=True,
            )
            logger.info(
                "Front-package catalog lookup completed total_ms=%d",
                round((perf_counter() - search_started) * 1000),
            )
            candidates = matches["products"]
            search_warning = matches.get("warning")
        fused["front_packaging"] = {
            "metadata": front_metadata,
            "metadata_status": "provisional_ocr",
            "candidate_selection_required": True,
            "candidates": candidates,
            "warning": search_warning,
            "next_step": (
                "Select the exact verified catalog match."
                if candidates
                else "No reliable catalog match was found. Scan the barcode or upload the back label."
            ),
        }
    return fused


@router.post("/{product_id}/corrections", response_model=CorrectionResponse, summary="Submit a manual nutrition or metadata correction")
def create_correction_endpoint(
    product_id: uuid.UUID,
    payload: CorrectionCreateRequest,
    db: Session = Depends(get_db),
) -> CorrectionResponse:
    try:
        corr = submit_product_correction(
            db=db,
            product_id=product_id,
            field_name=payload.field_name,
            new_value=payload.new_value,
            reason=payload.reason,
            apply_immediately=payload.apply_immediately,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return CorrectionResponse(
        id=corr.id,
        product_id=corr.product_id,
        field_name=corr.field_name,
        old_value=corr.old_value,
        new_value=corr.new_value,
        status=corr.status,
        reason=corr.reason,
        created_at=corr.created_at.isoformat(),
        reviewed_at=corr.reviewed_at.isoformat() if corr.reviewed_at else None,
    )


@router.get("/{product_id}/corrections", response_model=list[CorrectionResponse], summary="List manual corrections for a product")
def get_corrections_endpoint(
    product_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> list[CorrectionResponse]:
    rows = list_product_corrections(db, product_id)
    return [
        CorrectionResponse(
            id=r.id,
            product_id=r.product_id,
            field_name=r.field_name,
            old_value=r.old_value,
            new_value=r.new_value,
            status=r.status,
            reason=r.reason,
            created_at=r.created_at.isoformat(),
            reviewed_at=r.reviewed_at.isoformat() if r.reviewed_at else None,
        )
        for r in rows
    ]


@router.get("/{product_id}", summary="Retrieve a cached or manually entered product by ID")
def get_product_endpoint(
    product_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    product = get_product_by_id(db, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found.")
    return {"product": product}


@router.post("/compare", summary="Fairly compare 2-4 products across nutrients, additives, allergens, NOVA, and grade")
def compare_products_endpoint(
    payload: ProductCompareRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    resolved: list[dict[str, Any]] = []
    for pid in payload.product_ids:
        prod = get_product_by_id(db, pid)
        if prod is None:
            raise HTTPException(status_code=404, detail=f"Product '{pid}' not found.")
        resolved.append(prod)

    for code in payload.barcodes:
        val = validate_barcode(code)
        if not val.is_valid or not val.normalized_code:
            raise HTTPException(status_code=400, detail=f"Invalid barcode '{code}': {val.error_reason}")
        try:
            prod = lookup_product_by_barcode(db, val.normalized_code)
        except OpenFoodFactsError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        if prod is None:
            raise HTTPException(status_code=404, detail=f"Barcode '{val.normalized_code}' not found.")
        resolved.append(prod)

    resolved.extend(payload.inline_products)
    if len(resolved) < 2 or len(resolved) > 4:
        raise HTTPException(status_code=400, detail="Provide between 2 and 4 products to compare.")

    return compare_products_fairly(resolved)


@router.get("/{product_id}/alternatives", summary="Retrieve real comparable healthier alternatives for a cached/manual product")
def get_product_alternatives(
    product_id: uuid.UUID,
    limit: int = Query(default=5, ge=1, le=10),
    include_live_off: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prod = get_product_by_id(db, product_id)
    if prod is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found.")
    return find_healthier_alternatives(
        db=db,
        target_product=prod,
        limit=limit,
        include_live_off=include_live_off,
    )
