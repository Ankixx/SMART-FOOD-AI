"""Unit and integration tests for Phase 2 food analysis, OCR, KB, parser, and ML inference."""

import cv2
import numpy as np
import pytest

from app.ml.knowledge_base import analyze_ingredients_and_allergens
from app.ml.model_registry import (
    activate_model_version,
    get_active_model_entry,
    predict_nova,
    predict_nutrition_grade,
    register_model_version,
)
from app.ml.nutrition_parser import parse_nutrition_text


def test_allergen_deduplication_and_precautionary_separation():
    text = (
        "Ingredients: Refined Wheat Flour (Maida), Sugar, Palm Oil, Milk Solids, "
        "Whey Powder, Butter, Soy Lecithin (INS 322), Raising Agents [500(ii), 503(ii)]. "
        "Contains: Wheat, Milk, Soy. "
        "May contain traces of peanuts and tree nuts (almonds)."
    )
    res = analyze_ingredients_and_allergens(text)

    explicit_codes = [a["code"] for a in res.explicit_allergens]
    precautionary_codes = [a["code"] for a in res.precautionary_allergens]

    # Milk solids + whey powder + butter must deduplicate to a single MILK allergen
    assert explicit_codes.count("MILK") == 1
    assert "GLUTEN_WHEAT" in explicit_codes
    assert "SOY" in explicit_codes
    assert "PEANUT" not in explicit_codes
    assert "TREE_NUTS" not in explicit_codes

    assert "PEANUT" in precautionary_codes
    assert "TREE_NUTS" in precautionary_codes

    additive_codes = {a["code"] for a in res.additives_detected}
    assert "INS 322" in additive_codes
    assert "INS 500" in additive_codes
    assert "INS 503" in additive_codes
    for add in res.additives_detected:
        assert add["purpose_explanation"]

    assert res.dietary_screening["vegetarian_status"] == "likely_vegetarian"
    assert res.dietary_screening["vegan_status"] == "non_vegan"


def test_non_vegetarian_detection_and_uncertain_vegan_additives():
    text = "Ingredients: Sugar, Glucose Syrup, Gelatin, Carmine (E120), Citric Acid (E330)."
    res = analyze_ingredients_and_allergens(text)
    assert res.dietary_screening["vegetarian_status"] == "non_vegetarian"
    assert res.dietary_screening["vegan_status"] == "non_vegan"
    assert any(a["code"] == "INS 120" for a in res.additives_detected)


def test_nutrition_parser_preserves_missing_as_null_and_flags_corruption():
    text = """
    Nutrition Information Per 100g
    Energy: 2020 kJ / 483 kcal
    Protein: 6.5 g
    Total Carbohydrate: 68.0 g
    Total Sugars: 29.5 g
    Total Fat: 20.1 g
    Saturated Fat: 9.8 g
    Sodium: 320 mg
    """
    parsed = parse_nutrition_text(text)
    assert parsed.basis_detected == "per_100g"
    assert parsed.nutrients["energy_kcal"].value == 483.0
    assert parsed.nutrients["protein_g"].value == 6.5
    assert parsed.nutrients["total_sugars_g"].value == 29.5
    assert parsed.nutrients["sodium_mg"].value == 320.0
    # Derived salt marked calculated
    assert parsed.nutrients["salt_g"].status == "calculated"
    assert parsed.nutrients["salt_g"].value == pytest.approx(0.8, abs=0.01)
    # Missing nutrients must remain None and unavailable (never 0)
    assert parsed.nutrients["trans_fat_g"].value is None
    assert parsed.nutrients["trans_fat_g"].status == "unavailable"
    assert parsed.nutrients["fibre_g"].value is None
    assert parsed.nutrients["fibre_g"].status == "unavailable"

    # Corrupted OCR > 100g per 100g must be rejected, not kept silently
    bad = parse_nutrition_text("Nutrition Per 100g\nTotal Sugars: 450 g\nCarbohydrates: 50 g")
    assert bad.nutrients["total_sugars_g"].value is None
    assert bad.nutrients["total_sugars_g"].status == "unavailable"
    assert any("Implausible" in w for w in bad.warnings)


def test_nutrition_parser_per_100ml_and_per_serving():
    drink = parse_nutrition_text("Nutrition Per 100 ml\nEnergy: 42 kcal\nTotal Sugars: 10.2 g\nSodium: 15 mg")
    assert drink.basis_detected == "per_100ml"
    assert drink.nutrients["energy_kcal"].value == 42.0

    snack = parse_nutrition_text("Serving size: 30g\nPer Serving\nEnergy: 155 kcal\nTotal Fat: 9.0 g")
    assert snack.basis_detected == "per_serving"
    assert snack.serving_size_g == 30.0
    assert snack.nutrients["energy_kcal"].value == 155.0


@pytest.mark.parametrize(
    "category,product_name,ingredients,nutrition",
    [
        (
            "biscuits",
            "Chocolate Cream Biscuit",
            "Ingredients: Refined Wheat Flour (Maida), Sugar, Palm Oil, Cocoa Solids, Milk Solids, INS 322, INS 500(ii).",
            "Per 100g: Energy 485 kcal, Protein 6.2g, Carbohydrates 69.0g, Total Sugars 31.0g, Total Fat 20.5g, Saturated Fat 10.2g, Dietary Fibre 2.4g, Sodium 290mg",
        ),
        (
            "noodles",
            "Instant Masala Noodles",
            "Ingredients: Refined Wheat Flour, Palm Oil, Salt, Guar Gum (INS 412), INS 451(i), INS 501(i), INS 635, Spices.",
            "Per 100g: Energy 440 kcal, Protein 8.5g, Carbohydrates 62.0g, Total Sugars 2.1g, Total Fat 17.5g, Saturated Fat 8.2g, Dietary Fibre 3.0g, Sodium 1120mg",
        ),
        (
            "beverages",
            "Cola Carbonated Drink",
            "Ingredients: Carbonated Water, Sugar, Caramel Colour (INS 150d), Phosphoric Acid (INS 338), Caffeine.",
            "Per 100ml: Energy 42 kcal, Protein 0g, Carbohydrates 10.6g, Total Sugars 10.6g, Total Fat 0g, Sodium 12mg",
        ),
        (
            "dairy",
            "Plain Greek Yogurt",
            "Ingredients: Pasteurized Milk, Milk Solids, Live Active Cultures.",
            "Per 100g: Energy 95 kcal, Protein 8.8g, Carbohydrates 4.5g, Total Sugars 4.2g, Total Fat 4.5g, Saturated Fat 2.9g, Sodium 48mg",
        ),
        (
            "snacks",
            "Salted Potato Chips",
            "Ingredients: Potatoes, Sunflower Oil, Iodized Salt, Silicon Dioxide (INS 551).",
            "Per 100g: Energy 535 kcal, Protein 6.8g, Carbohydrates 51.0g, Total Sugars 0.8g, Total Fat 33.5g, Saturated Fat 3.6g, Dietary Fibre 4.1g, Sodium 520mg",
        ),
        (
            "sweets",
            "Fruit Jelly Candy",
            "Ingredients: Sugar, Liquid Glucose, Gelatin, Citric Acid (INS 330), Tartrazine (E102), Allura Red (E129).",
            "Per 100g: Energy 340 kcal, Protein 4.2g, Carbohydrates 81.0g, Total Sugars 62.0g, Total Fat 0g, Sodium 35mg",
        ),
    ],
)
def test_analysis_text_endpoint_across_six_food_categories(client, category, product_name, ingredients, nutrition):
    resp = client.post(
        "/api/v1/analysis/label-text",
        json={
            "product_name": product_name,
            "ingredients_text": ingredients,
            "nutrition_text": nutrition,
            "source": "manual_entry",
            "default_status": "verified",
        },
    )
    assert resp.status_code == 200, f"Failed for {category}"
    data = resp.json()
    assert data["product_name"] == product_name
    assert len(data["ingredients_extracted"]) >= 3
    assert data["nutrition"]["completeness_ratio"] > 0.4
    assert data["ml_predictions"]["nova"]["is_official_certification"] is False
    assert data["ml_predictions"]["nutrition_grade"]["is_official_certification"] is False
    # Trained artifacts exist in backend/ml_artifacts; predictions either succeed or abstain cleanly on low confidence
    nova_pred = data["ml_predictions"]["nova"]
    assert nova_pred["status"] in ("predicted", "low_confidence")
    if nova_pred["status"] == "predicted":
        assert nova_pred["nova_class"] in (1, 2, 3, 4)
    else:
        assert nova_pred["nova_class"] is None
    if data["nutrition"]["basis_detected"] != "per_serving":
        grade_pred = data["ml_predictions"]["nutrition_grade"]
        assert grade_pred["status"] in ("predicted", "low_confidence")
        if grade_pred["status"] == "predicted":
            assert grade_pred["grade"] in ("A", "B", "C", "D", "E")
        else:
            assert grade_pred["grade"] is None


def test_analysis_image_endpoint_and_upload_validation(client):
    # 1. Reject non-image payload disguised with image MIME
    bad_resp = client.post(
        "/api/v1/analysis/label-image",
        files={"file": ("evil.png", b"not-a-real-png-binary", "image/png")},
    )
    assert bad_resp.status_code == 400

    # 2. Valid synthetic label PNG runs OpenCV + Hybrid OCR end-to-end
    img = np.full((240, 820, 3), 255, dtype=np.uint8)
    cv2.putText(
        img,
        "INGREDIENTS: Wheat Flour, Sugar, Milk Solids, INS 322",
        (20, 85),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (0, 0, 0),
        2,
    )
    cv2.putText(
        img,
        "NUTRITION PER 100g: Energy 460 kcal, Total Sugars 25 g, Sodium 210 mg",
        (20, 155),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (0, 0, 0),
        2,
    )
    ok, buf = cv2.imencode(".png", img)
    assert ok

    resp = client.post(
        "/api/v1/analysis/label-image",
        data={"product_name": "Synthetic Label Cookie"},
        files={"file": ("label.png", buf.tobytes(), "image/png")},
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["ocr_summary"]["selected_engine"] in ("rapidocr_paddle_ppocrv4", "tesseract")
    assert payload["ocr_summary"]["mean_confidence"] > 0.7
    assert any(a["code"] == "INS 322" for a in payload["additives_detected"])
    assert any(al["code"] == "MILK" for al in payload["explicit_allergens"])
    assert payload["nutrition"]["nutrients"]["energy_kcal"]["value"] == 460.0


def test_model_registry_activation_and_rollback(tmp_path):
    register_model_version(
        artifacts_dir=tmp_path,
        model_name="nova_tfidf_logreg",
        version_tag="v1.0.0",
        artifact_path="m1.joblib",
        dataset_source="OFF",
        metrics={"accuracy": 0.8},
        activate=True,
    )
    register_model_version(
        artifacts_dir=tmp_path,
        model_name="nova_tfidf_logreg",
        version_tag="v1.1.0",
        artifact_path="m2.joblib",
        dataset_source="OFF",
        metrics={"accuracy": 0.85},
        activate=True,
    )
    assert get_active_model_entry("nova_tfidf_logreg", tmp_path)["version_tag"] == "v1.1.0"

    # Rollback to v1.0.0
    activate_model_version("nova_tfidf_logreg", "v1.0.0", tmp_path)
    assert get_active_model_entry("nova_tfidf_logreg", tmp_path)["version_tag"] == "v1.0.0"


def test_knowledge_base_lookup_and_models_status_endpoints(client):
    kb_resp = client.get("/api/v1/analysis/knowledge-base/lookup?q=322")
    assert kb_resp.status_code == 200
    assert any(a["code"] == "INS 322" for a in kb_resp.json()["additives"])

    models_resp = client.get("/api/v1/analysis/models")
    assert models_resp.status_code == 200
    body = models_resp.json()
    assert "ocr_engines" in body
    assert "ml_registry" in body
    assert any(m["is_active"] for m in body["ml_registry"]["models"]["nova_tfidf_logreg"])
    assert any(m["is_active"] for m in body["ml_registry"]["models"]["nutrition_rf"])
    assert body["dataset_manifest"]["license"] == "Open Database License (ODbL v1.0)"
