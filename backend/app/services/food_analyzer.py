"""Reusable food analysis orchestration service combining OCR, KB, parser, and ML inference."""

from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.ml.knowledge_base import analyze_ingredients_and_allergens
from app.ml.model_registry import predict_nova, predict_nutrition_grade
from app.ml.nutrition_parser import parse_nutrition_text
from app.ocr.engine import run_hybrid_ocr


def _artifacts_dir() -> Path:
    settings = get_settings()
    path = Path(settings.ml_models_dir)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[2] / path
    return path


def analyze_label_text(
    ingredients_text: str,
    nutrition_text: str,
    product_name: str | None = None,
    source: str = "manual_entry",
    default_status: str = "provisional_ocr",
    ocr_confidence: float | None = None,
    ocr_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run deterministic KB/nutrition parsing + ML inference on label text."""
    combined_for_kb = "\n".join(part for part in (ingredients_text, nutrition_text) if part)
    kb_result = analyze_ingredients_and_allergens(ingredients_text or combined_for_kb)

    nutrition_source_text = nutrition_text or ingredients_text
    nutrition_result = parse_nutrition_text(
        nutrition_source_text,
        source=source,
        default_status=default_status,
        confidence=ocr_confidence,
    )
    nutrition_dict = nutrition_result.to_dict()

    nova_pred = predict_nova(
        ", ".join(kb_result.ingredients_extracted) or ingredients_text,
        artifacts_dir=_artifacts_dir(),
    )
    grade_pred = predict_nutrition_grade(
        nutrition_dict["nutrients"],
        basis=nutrition_dict["basis_detected"],
        artifacts_dir=_artifacts_dir(),
    )

    warnings: list[str] = list(nutrition_result.warnings)
    if ocr_summary and ocr_summary.get("warnings"):
        warnings = list(ocr_summary["warnings"]) + warnings

    return {
        "product_name": product_name,
        "ocr_summary": ocr_summary,
        "ingredients_extracted": kb_result.ingredients_extracted,
        "matched_ingredients": kb_result.matched_ingredients,
        "additives_detected": kb_result.additives_detected,
        "explicit_allergens": kb_result.explicit_allergens,
        "precautionary_allergens": kb_result.precautionary_allergens,
        "dietary_screening": kb_result.dietary_screening,
        "nutrition": nutrition_dict,
        "ml_predictions": {
            "nova": nova_pred,
            "nutrition_grade": grade_pred,
        },
        "warnings": warnings,
        "disclaimers": [
            "ML predictions and additive explanations are prototype screening aids, not official food-safety or medical certifications.",
            "Missing nutrient fields remain unavailable (null) and are never substituted with zero.",
        ],
    }


def analyze_label_image(image_bytes: bytes, product_name: str | None = None) -> dict[str, Any]:
    """Run OpenCV preprocessing, hybrid OCR, and full food label analysis on an uploaded image."""
    ocr_res = run_hybrid_ocr(image_bytes)
    ocr_summary = {
        "selected_engine": ocr_res.selected_engine,
        "selected_variant": ocr_res.selected_variant,
        "mean_confidence": ocr_res.mean_confidence,
        "evidence_score": ocr_res.evidence_score,
        "engine_availability": ocr_res.engine_availability,
        "candidates_evaluated": ocr_res.candidates_evaluated,
        "preprocessing_meta": ocr_res.preprocessing_meta,
        "raw_text": ocr_res.text,
        "warnings": ocr_res.warnings,
    }
    return analyze_label_text(
        ingredients_text=ocr_res.text,
        nutrition_text=ocr_res.text,
        product_name=product_name,
        source=f"ocr:{ocr_res.selected_engine}",
        default_status="provisional_ocr",
        ocr_confidence=ocr_res.mean_confidence,
        ocr_summary=ocr_summary,
    )
