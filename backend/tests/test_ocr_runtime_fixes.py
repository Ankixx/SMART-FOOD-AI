"""Focused regression tests for OCR metadata, nutrition token reuse, and expiry priority."""

from datetime import date
from types import SimpleNamespace

import numpy as np

from app.ocr.label_metadata import extract_label_metadata
from app.ocr import engine as ocr_engine
from app.ml.nutrition_parser import parse_nutrition_text
from app.recommendations.engine import evaluate_purchase_recommendation


def test_tesseract_reconstructs_lines_from_one_data_pass(monkeypatch):
    calls = []
    data = {
        "text": ["Ingredients", "Wheat", "flour", "Sugar"],
        "conf": ["90", "80", "70", "60"],
        "block_num": [1, 1, 1, 1],
        "par_num": [1, 1, 1, 1],
        "line_num": [1, 2, 2, 3],
        "word_num": [1, 1, 2, 1],
    }

    def fake_image_to_data(*_args, **_kwargs):
        calls.append(True)
        return data

    monkeypatch.setattr(ocr_engine.pytesseract, "image_to_data", fake_image_to_data)
    monkeypatch.setattr(
        ocr_engine.pytesseract,
        "image_to_string",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("Tesseract text must be reconstructed from image_to_data.")
        ),
    )

    text, confidence, line_count = ocr_engine._run_tesseract(
        np.zeros((8, 8, 3), dtype=np.uint8)
    )

    assert calls == [True]
    assert text == "Ingredients\nWheat flour\nSugar"
    assert confidence == 0.75
    assert line_count == 3


def test_hybrid_ocr_uses_primary_variants_and_reports_stage_timings(monkeypatch):
    image = np.zeros((8, 8, 3), dtype=np.uint8)
    variants = SimpleNamespace(
        region_crops=[],
        deskew_angle_deg=0.0,
        perspective_corrected=False,
        original_shape=(8, 8),
        processed_shape=(8, 8),
    )
    monkeypatch.setattr(
        ocr_engine,
        "check_ocr_engines",
        lambda: {
            "rapidocr_paddle_ppocrv4": True,
            "tesseract_binary": True,
        },
    )
    monkeypatch.setattr(ocr_engine, "preprocess_label_image", lambda _bytes: variants)
    monkeypatch.setattr(
        ocr_engine,
        "build_ocr_candidate_images",
        lambda _variants: {
            "resized_bgr": image,
            "clahe_enhanced": image,
            "denoised_binary": image,
        },
    )
    rapid_calls = []
    tesseract_calls = []
    monkeypatch.setattr(
        ocr_engine,
        "_run_rapidocr",
        lambda candidate: (
            rapid_calls.append(candidate)
            or ("Ingredients\nNutrition facts\nEnergy 120 kcal", 0.95, 3)
        ),
    )
    monkeypatch.setattr(
        ocr_engine,
        "_run_tesseract",
        lambda candidate: (
            tesseract_calls.append(candidate)
            or ("Ingredients\nNutrition facts\nEnergy 120 kcal", 0.9, 3)
        ),
    )

    result = ocr_engine.run_hybrid_ocr(b"image-bytes")

    assert len(rapid_calls) == 2
    assert len(tesseract_calls) == 1
    assert result.timings_ms["total"] >= result.timings_ms["recognition"]
    assert result.timings_ms["preprocessing"] >= 0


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
