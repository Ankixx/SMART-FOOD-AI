"""FastAPI endpoints for food label analysis, OCR diagnostics, KB lookup, and ML model registry."""

import json
import logging
from pathlib import Path
from time import perf_counter
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.image_validation import read_limited_upload, validate_uploaded_image
from app.ml.knowledge_base import load_knowledge_base
from app.ml.model_registry import load_registry
from app.ocr.engine import check_ocr_engines
from app.schemas.analysis import FoodAnalysisResponse, TextAnalysisRequest
from app.services.food_analyzer import analyze_label_image, analyze_label_text

router = APIRouter(prefix="/analysis", tags=["food-analysis"])
logger = logging.getLogger(__name__)


@router.post("/label-text", response_model=FoodAnalysisResponse, summary="Analyze label ingredients and nutrition text")
def analyze_text_endpoint(payload: TextAnalysisRequest) -> dict[str, Any]:
    return analyze_label_text(
        ingredients_text=payload.ingredients_text,
        nutrition_text=payload.nutrition_text,
        product_name=payload.product_name,
        source=payload.source,
        default_status=payload.default_status,
    )


@router.post("/label-image", response_model=FoodAnalysisResponse, summary="Run OpenCV + Hybrid OCR + ML analysis on label image")
async def analyze_image_endpoint(
    file: UploadFile = File(...),
    product_name: str | None = Form(default=None),
) -> dict[str, Any]:
    settings = get_settings()
    raw_bytes = await read_limited_upload(file)
    validate_uploaded_image(
        raw_bytes,
        file.content_type,
        max_upload_size_mb=settings.max_upload_size_mb,
    )

    started = perf_counter()
    try:
        result = await run_in_threadpool(
            analyze_label_image, raw_bytes, product_name=product_name
        )
        logger.info(
            "Food label analysis completed input_bytes=%d total_ms=%d",
            len(raw_bytes),
            round((perf_counter() - started) * 1000),
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/models", summary="Inspect registered ML models, metrics, dataset manifest, and OCR engine status")
def get_analysis_models_status() -> dict[str, Any]:
    settings = get_settings()
    artifacts_dir = Path(settings.ml_models_dir)
    if not artifacts_dir.is_absolute():
        artifacts_dir = Path(__file__).resolve().parents[3] / artifacts_dir
    registry = load_registry(artifacts_dir)
    manifest_path = artifacts_dir / "datasets" / "dataset_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else None
    return {
        "ocr_engines": check_ocr_engines(),
        "ml_registry": registry,
        "dataset_manifest": manifest,
    }


@router.get("/knowledge-base/lookup", summary="Search curated additives, allergens, and ingredients knowledge base")
def lookup_knowledge_base(q: str = Query(..., min_length=1, max_length=80)) -> dict[str, Any]:
    kb = load_knowledge_base()
    query = q.strip().lower()
    additives = [
        a
        for a in kb["additives"]
        if query in a["code"].lower()
        or query in (a.get("e_code") or "").lower()
        or query in a["name"].lower()
        or any(query in al.lower() for al in a.get("aliases", []))
    ]
    allergens = [
        al
        for al in kb["allergens"]
        if query in al["code"].lower()
        or query in al["name"].lower()
        or any(query in syn.lower() for syn in al.get("synonyms", []))
    ]
    ingredients = [
        ing
        for ing in kb["ingredients"]
        if query in ing["canonical_name"].lower()
        or any(query in al.lower() for al in ing.get("aliases", []))
    ]
    return {
        "query": q,
        "additives": additives[:20],
        "allergens": allergens[:20],
        "ingredients": ingredients[:20],
    }
