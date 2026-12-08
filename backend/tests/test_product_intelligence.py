"""Unit, mocked integration, and live Open Food Facts tests for Phase 3 Product Intelligence."""

import cv2
import numpy as np
import pytest

from app.services.barcode import validate_barcode
from app.services.data_fusion import fuse_product_sources
from app.services.gemini_vision import extract_label_with_gemini_vision
from app.services.openfoodfacts import OpenFoodFactsError, clear_memory_cache


@pytest.fixture(autouse=True)
def _reset_off_cache():
    clear_memory_cache()
    yield
    clear_memory_cache()


def test_barcode_format_and_gs1_checksum_validation():
    assert validate_barcode("3017620422003").is_valid is True
    assert validate_barcode("3017620422003").barcode_format == "EAN-13"
    assert validate_barcode("96385074").barcode_format == "EAN-8"
    assert validate_barcode("036000291452").barcode_format == "UPC-A"
    assert validate_barcode("04252614").barcode_format == "UPC-E"

    # Bad check digit, wrong length, non-numeric, empty
    bad_check = validate_barcode("3017620422004")
    assert bad_check.is_valid is False
    assert "check digit" in (bad_check.error_reason or "").lower()

    assert validate_barcode("12345").is_valid is False
    assert validate_barcode("89010ABC51536").is_valid is False
    assert validate_barcode("").is_valid is False


def test_barcode_lookup_valid_cache_missing_and_api_failure(client, monkeypatch):
    sample_off_payload = {
        "status": 1,
        "product": {
            "code": "3017620422003",
            "product_name": "Hazelnut Cocoa Spread Classic",
            "brands": "SampleBrand",
            "quantity": "350 g",
            "serving_size": "15 g",
            "serving_quantity": 15,
            "categories_tags": ["en:spreads", "en:chocolate-spreads"],
            "ingredients_text": "Sugar, Palm Oil, Hazelnuts (13%), Skimmed Milk Powder, Fat-Reduced Cocoa, Soy Lecithin (INS 322).",
            "additives_tags": ["en:e322"],
            "allergens_tags": ["en:milk", "en:nuts", "en:soybeans"],
            "traces_tags": [],
            "nova_group": 4,
            "nutriscore_grade": "e",
            "image_front_url": "https://example.org/front.jpg",
            "nutriments": {
                "energy-kj_100g": 2252,  # Missing energy-kcal_100g -> must convert kJ as calculated
                "proteins_100g": 6.3,
                "carbohydrates_100g": 57.5,
                "sugars_100g": 56.3,
                "fat_100g": 30.9,
                "saturated-fat_100g": 10.6,
                "salt_100g": 0.107,
            },
        },
    }

    calls = {"count": 0}

    def fake_request(url, params=None, max_attempts=3, timeout_s=12.0):
        calls["count"] += 1
        if "9999999999994" in url:
            return {"status": 0, "product": None}
        if "8901063151536" in url:
            raise OpenFoodFactsError("Open Food Facts timed out", status_code=503)
        return sample_off_payload

    monkeypatch.setattr("app.services.openfoodfacts._request_with_retry", fake_request)

    # 1. Invalid barcode -> 400
    bad_resp = client.get("/api/v1/products/barcode/3017620422009")
    assert bad_resp.status_code == 400

    # 2. Valid lookup -> normalizes, converts kJ to kcal as 'calculated', preserves missing trans_fat as null
    ok_resp = client.get("/api/v1/products/barcode/3017620422003")
    assert ok_resp.status_code == 200
    body = ok_resp.json()["product"]
    assert body["name"] == "Hazelnut Cocoa Spread Classic"
    assert body["serving_size_g"] == 15.0
    assert body["nutrition"]["nutrients"]["energy_kcal"]["status"] == "calculated"
    assert body["nutrition"]["nutrients"]["energy_kcal"]["value"] == pytest.approx(538.24, abs=0.5)
    assert body["nutrition"]["nutrients"]["trans_fat_g"]["value"] is None
    assert body["nutrition"]["nutrients"]["trans_fat_g"]["status"] == "unavailable"
    assert any(a["code"] == "INS 322" for a in body["additives_detected"])
    assert any(al["code"] == "MILK" for al in body["explicit_allergens"])
    assert calls["count"] == 1

    # 3. Second lookup hits cache (no extra OFF HTTP call)
    cached_resp = client.get("/api/v1/products/barcode/3017620422003")
    assert cached_resp.status_code == 200
    assert cached_resp.json()["product"]["source_metadata"]["cache_hit"] is True
    assert calls["count"] == 1

    # 4. Missing product -> 404 offering label scan
    miss_resp = client.get("/api/v1/products/barcode/9999999999994")
    assert miss_resp.status_code == 404
    assert miss_resp.json()["detail"]["offer_label_scan"] is True

    # 5. API failure -> 503 offering label scan
    err_resp = client.get("/api/v1/products/barcode/8901063151536")
    assert err_resp.status_code == 503
    assert err_resp.json()["detail"]["offer_label_scan"] is True


def test_incomplete_db_record_and_manual_corrections(client):
    create_resp = client.post(
        "/api/v1/products/manual",
        json={
            "name": "Artisanal Wholegrain Crackers",
            "brand": "LocalBake",
            "category": "Snacks",
            "quantity_text": "120 g",
            "nutrition_basis": "per_100g",
            "ingredients_text": "Whole Wheat Flour (Atta), Sunflower Oil, Sea Salt.",
            "nutrients": {
                "energy_kcal": 410.0,
                "protein_g": 11.0,
            },
        },
    )
    assert create_resp.status_code == 200
    prod = create_resp.json()
    pid = prod["product_id"]
    assert prod["nutrition"]["nutrients"]["total_sugars_g"]["value"] is None
    assert prod["nutrition"]["nutrients"]["total_sugars_g"]["status"] == "unavailable"
    assert any("Missing nutrition fields" in w for w in prod["nutrition"]["warnings"])

    # Submit and apply a verified user correction
    corr_resp = client.post(
        f"/api/v1/products/{pid}/corrections",
        json={
            "field_name": "total_sugars_g",
            "new_value": "2.4",
            "reason": "Verified from back label table",
            "apply_immediately": True,
        },
    )
    assert corr_resp.status_code == 200
    assert corr_resp.json()["status"] == "approved"

    list_resp = client.get(f"/api/v1/products/{pid}/corrections")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1


def test_data_fusion_success_conflict_detection_and_variant_mismatch():
    barcode_rec = {
        "barcode": "3017620422003",
        "name": "Sparkling Cola Classic",
        "brand": "FizzCo",
        "variant": "Classic | 330 ml",
        "quantity_text": "330 ml",
        "nutrition_basis": "per_100ml",
        "ingredients_text": "Carbonated Water, Sugar, Caramel Colour (INS 150d), Phosphoric Acid (INS 338).",
        "nutrition": {
            "nutrients": {
                "energy_kcal": {"value": 42.0, "unit": "kcal", "basis": "per_100ml", "status": "verified", "source": "open_food_facts", "confidence": 0.9},
                "total_sugars_g": {"value": 10.6, "unit": "g", "basis": "per_100ml", "status": "verified", "source": "open_food_facts", "confidence": 0.9},
                "sodium_mg": {"value": None, "unit": "mg", "basis": "per_100ml", "status": "unavailable", "source": "open_food_facts", "confidence": None},
            }
        },
    }

    # 1. Successful fusion: matching identity + OCR fills missing sodium + flags sugar discrepancy
    ocr_matching = {
        "name": "Sparkling Cola Classic",
        "brand": "FizzCo",
        "variant": "Classic | 330 ml",
        "quantity_text": "330 ml",
        "nutrition_basis": "per_100ml",
        "ingredients_text": "Carbonated Water, Sugar, Caramel Colour (INS 150d), Phosphoric Acid (INS 338).",
        "nutrition": {
            "nutrients": {
                "energy_kcal": {"value": 42.0, "unit": "kcal", "basis": "per_100ml", "status": "provisional_ocr", "source": "ocr", "confidence": 0.9},
                "total_sugars_g": {"value": 24.0, "unit": "g", "basis": "per_100ml", "status": "provisional_ocr", "source": "ocr", "confidence": 0.9},
                "sodium_mg": {"value": 15.0, "unit": "mg", "basis": "per_100ml", "status": "provisional_ocr", "source": "ocr", "confidence": 0.9},
            }
        },
    }
    fused = fuse_product_sources(barcode_record=barcode_rec, ocr_record=ocr_matching)
    assert fused["identity_verified"] is True
    assert fused["product"]["nutrition"]["nutrients"]["sodium_mg"]["value"] == 15.0
    assert fused["provenance_map"]["nutrient.sodium_mg"]["source"] == "ocr"
    assert any(c["nutrient_key"] == "total_sugars_g" for c in fused["nutrient_conflicts"])

    # 2. Variant mismatch: Classic vs Zero Sugar -> MUST block merge
    ocr_mismatch = {
        "name": "Sparkling Cola Zero Sugar",
        "brand": "FizzCo",
        "variant": "Zero Sugar | 330 ml",
        "quantity_text": "330 ml",
        "nutrition_basis": "per_100ml",
        "ingredients_text": "Carbonated Water, Aspartame (INS 951).",
        "nutrition": {"nutrients": {}},
    }
    blocked = fuse_product_sources(barcode_record=barcode_rec, ocr_record=ocr_mismatch)
    assert blocked["identity_verified"] is False
    assert "ocr" in blocked["merge_blocked_sources"]
    assert any(c["field"] == "variant_formulation" for c in blocked["identity_conflicts"])


def test_gemini_vision_consent_and_image_fusion(client):
    # Direct unit test: consent not granted
    no_consent = extract_label_with_gemini_vision(b"fake", user_consent=False)
    assert no_consent["used"] is False
    assert no_consent["status"] == "consent_not_granted"

    # Consented but unconfigured backend key -> safe fallback
    unconfigured = extract_label_with_gemini_vision(b"fake", user_consent=True)
    assert unconfigured["used"] is False
    assert unconfigured["status"] == "not_configured"

    # End-to-end /products/fuse-image without consent uses local hybrid OCR cleanly
    img = np.full((220, 760, 3), 255, dtype=np.uint8)
    cv2.putText(img, "INGREDIENTS: Oats, Honey, Almonds", (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
    cv2.putText(img, "PER 100g: Energy 390 kcal, Total Sugars 14 g, Sodium 80 mg", (20, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)
    ok, buf = cv2.imencode(".png", img)
    assert ok

    resp = client.post(
        "/api/v1/products/fuse-image",
        data={"vision_consent": "false"},
        files={"file": ("label.png", buf.tobytes(), "image/png")},
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["gemini_vision"]["used"] is False
    assert payload["gemini_vision"]["status"] == "consent_not_granted"
    assert payload["product"]["nutrition"]["nutrients"]["energy_kcal"]["value"] == 390.0


def test_product_comparison_fairness_and_healthier_alternatives(client):
    # Seed 2 comparable products + 1 incompatible-basis product
    p1 = client.post(
        "/api/v1/products/manual",
        json={
            "name": "Sweet Oat Biscuit",
            "brand": "BrandA",
            "category": "Biscuits",
            "nutrition_basis": "per_100g",
            "ingredients_text": "Wheat Flour, Sugar, Palm Oil, Milk Solids, INS 322.",
            "nutrients": {
                "energy_kcal": 490.0,
                "protein_g": 6.0,
                "carbs_g": 68.0,
                "total_sugars_g": 30.0,
                "total_fat_g": 21.0,
                "saturated_fat_g": 10.0,
                "fibre_g": 2.0,
                "sodium_mg": 300.0,
            },
        },
    ).json()

    p2 = client.post(
        "/api/v1/products/manual",
        json={
            "name": "High Fibre Digestive Biscuit",
            "brand": "BrandB",
            "category": "Biscuits",
            "nutrition_basis": "per_100g",
            "ingredients_text": "Whole Wheat Flour, Oats, Sunflower Oil, Sugar, Baking Soda (INS 500).",
            "nutrients": {
                "energy_kcal": 430.0,
                "protein_g": 8.5,
                "carbs_g": 62.0,
                "total_sugars_g": 12.0,
                "total_fat_g": 14.0,
                "saturated_fat_g": 2.5,
                "fibre_g": 7.5,
                "sodium_mg": 180.0,
            },
        },
    ).json()

    p3_serving = client.post(
        "/api/v1/products/manual",
        json={
            "name": "Single Pack Cookie",
            "brand": "BrandC",
            "category": "Biscuits",
            "nutrition_basis": "per_serving",
            "serving_size_g": 25.0,
            "ingredients_text": "Wheat Flour, Sugar, Butter.",
            "nutrients": {
                "energy_kcal": 120.0,
                "protein_g": 1.5,
                "carbs_g": 17.0,
                "total_sugars_g": 8.0,
                "total_fat_g": 5.0,
                "saturated_fat_g": 3.0,
                "sodium_mg": 70.0,
            },
        },
    ).json()

    # 1. Compatible comparison ranks High Fibre Digestive Biscuit higher
    comp_ok = client.post(
        "/api/v1/products/compare",
        json={"product_ids": [p1["product_id"], p2["product_id"]]},
    )
    assert comp_ok.status_code == 200
    assert comp_ok.json()["ranking_status"] == "ranked"
    assert comp_ok.json()["recommended_relative_choice"] == "High Fibre Digestive Biscuit"

    # 2. Incompatible basis (per_100g vs per_serving) refuses ranking
    comp_refused = client.post(
        "/api/v1/products/compare",
        json={"product_ids": [p1["product_id"], p3_serving["product_id"]]},
    )
    assert comp_refused.status_code == 200
    assert comp_refused.json()["ranking_status"] == "refused_incompatible_or_incomplete"
    assert comp_refused.json()["recommended_relative_choice"] is None

    # 3. Real healthier alternatives from DB finds BrandB for BrandA
    alt_resp = client.get(
        f"/api/v1/products/{p1['product_id']}/alternatives?include_live_off=false"
    )
    assert alt_resp.status_code == 200
    alts = alt_resp.json()["alternatives"]
    assert any(a["name"] == "High Fibre Digestive Biscuit" for a in alts)


def test_search_products_local_cache_with_api_fallback(client, monkeypatch):
    client.post(
        "/api/v1/products/manual",
        json={
            "name": "Masala Baked Rice Crisps",
            "brand": "CrispHarvest",
            "category": "Snacks",
            "nutrition_basis": "per_100g",
            "ingredients_text": "Rice Flour, Sunflower Oil, Spices, Salt.",
            "nutrients": {"energy_kcal": 410.0, "total_sugars_g": 1.5, "saturated_fat_g": 1.2, "sodium_mg": 420.0},
        },
    )

    def fail_off(*args, **kwargs):
        raise OpenFoodFactsError("Network offline")

    monkeypatch.setattr("app.services.openfoodfacts._request_with_retry", fail_off)
    resp = client.get("/api/v1/products/search?q=Masala&include_live_off=true")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] >= 1
    assert data["products"][0]["name"] == "Masala Baked Rice Crisps"
    assert "unavailable" in (data["warning"] or "").lower()


@pytest.mark.live_off
def test_live_open_food_facts_barcode_and_search(client):
    """Live integration test against real Open Food Facts API (run separately)."""
    resp = client.get("/api/v1/products/barcode/3017620422003")
    assert resp.status_code == 200
    prod = resp.json()["product"]
    assert prod["barcode"] == "3017620422003"
    assert prod["source_metadata"]["source"] == "open_food_facts"
    assert prod["nutrition"]["completeness_ratio"] > 0.3

    search_resp = client.get("/api/v1/products/search?q=biscuit&page_size=5")
    assert search_resp.status_code == 200
    assert search_resp.json()["count"] >= 1
