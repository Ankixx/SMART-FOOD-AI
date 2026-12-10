"""Focused regression tests for OCR metadata, nutrition token reuse, and expiry priority."""

from datetime import date

from app.ocr.label_metadata import extract_label_metadata
from app.ml.nutrition_parser import parse_nutrition_text
from app.recommendations.engine import evaluate_purchase_recommendation


def test_expiry_rejects_licence_and_product_text():
    noisy = "Ideal ICECREAM\nExpected quality\nLicence No.. ICECREAM\nFSSAI 11216312000409"
    meta = extract_label_metadata(noisy, reference_today=date(2026, 12, 9))
    assert meta["expiry_date"] is None
    assert meta["expiry_raw"] is None
    assert meta["expiry_date_ambiguous"] is False
    assert meta["is_expired"] is None


def test_nutrition_prevents_token_reuse_and_sugar_inference():
    partial = (
        "Nutrition Information per 100 ml / 53 g\n"
        "Energy 113 kcal\n"
        "Fat 6.4 g\n"
        "Carbohydrates 10.9 g\n"
        "Added Sugar 10.0 g\n"
        "Protein\n"
    )
    parsed = parse_nutrition_text(partial)
    assert parsed.nutrients["energy_kcal"].value == 113.0
    assert parsed.nutrients["total_fat_g"].value == 6.4
    assert parsed.nutrients["carbs_g"].value == 10.9
    assert parsed.nutrients["added_sugars_g"].value == 10.0
    assert parsed.nutrients["total_sugars_g"].value is None
    assert parsed.nutrients["protein_g"].value is None


def test_manual_correction_expiry_overrides_and_triggers_avoid_buying():
    meta = extract_label_metadata("100 ml / 53 g\nEXP: 11SEP2022", reference_today=date(2026, 12, 9))
    assert meta["expiry_date"] == "2022-09-11"
    assert meta["is_expired"] is True

    rec = evaluate_purchase_recommendation(
        {
            "product_name": "Ideal Vanilla Ice Cream",
            "label_metadata": meta,
            "nutrition": parse_nutrition_text("100 ml / 53 g\nEnergy 113 kcal\nFat 6.4 g\nProtein 3.0 g").to_dict(),
            "ml_predictions": {
                "nova": {"status": "low_confidence", "nova_class": None, "confidence": 0.34},
                "nutrition_grade": {"status": "low_confidence", "grade": None, "confidence": 0.28},
            },
        }
    )
    assert rec["verdict"] == "AVOID BUYING"
    assert any("EXPIRED PRODUCT" in r for r in rec["main_reasons"])
