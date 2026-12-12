"""Comprehensive tests for Phase 4 Personalized Purchase Recommendation Engine, Comparison, Alternatives, AI Assistant & RBAC."""

from sqlalchemy import select

from app.core.security import create_access_token, hash_password
from app.db.models import AuditLog, FamilyProfile, HealthProfile, PrivacyConsent, User, UserRole
from app.recommendations.engine import evaluate_purchase_recommendation
from app.recommendations.personalized_tools import compare_products_personalized


def _make_product(
    name="Plain Rolled Oats",
    category="Breakfast Cereals",
    basis="per_100g",
    serving_size_g=None,
    ingredients_text="Whole Grain Rolled Oats.",
    sugars=1.2,
    added_sugars=0.0,
    sat_fat=1.1,
    trans_fat=0.0,
    sodium=8.0,
    energy=375.0,
    protein=13.0,
    fibre=10.0,
    cholesterol=0.0,
    explicit_allergens=None,
    precautionary_allergens=None,
    additives_detected=None,
    vegan_status="likely_vegan",
    vegetarian_status="likely_vegetarian",
    nova_class=1,
    grade="A",
    completeness=0.83,
    ocr_conf=None,
):
    def _n(val, unit):
        return {
            "value": val,
            "unit": unit,
            "basis": basis,
            "status": "verified" if val is not None else "unavailable",
            "source": "open_food_facts",
            "confidence": 0.9 if val is not None else None,
            "warning": None,
        }

    return {
        "name": name,
        "brand": "TestBrand",
        "category": category,
        "nutrition_basis": basis,
        "serving_size_g": serving_size_g,
        "ingredients_text": ingredients_text,
        "explicit_allergens": explicit_allergens or [],
        "precautionary_allergens": precautionary_allergens or [],
        "additives_detected": additives_detected or [],
        "dietary_screening": {
            "vegan_status": vegan_status,
            "vegetarian_status": vegetarian_status,
            "non_vegan_reasons": ["Contains dairy."] if vegan_status == "non_vegan" else [],
            "non_vegetarian_reasons": ["Contains gelatin."] if vegetarian_status == "non_vegetarian" else [],
            "uncertain_source_notes": [],
        },
        "nutrition": {
            "basis_detected": basis,
            "serving_size_g": serving_size_g,
            "completeness_ratio": completeness,
            "warnings": [],
            "nutrients": {
                "energy_kcal": _n(energy, "kcal"),
                "protein_g": _n(protein, "g"),
                "carbs_g": _n(60.0 if energy is not None else None, "g"),
                "total_sugars_g": _n(sugars, "g"),
                "added_sugars_g": _n(added_sugars, "g"),
                "total_fat_g": _n(6.5 if sat_fat is not None else None, "g"),
                "saturated_fat_g": _n(sat_fat, "g"),
                "trans_fat_g": _n(trans_fat, "g"),
                "fibre_g": _n(fibre, "g"),
                "cholesterol_mg": _n(cholesterol, "mg"),
                "sodium_mg": _n(sodium, "mg"),
                "salt_g": _n(round(sodium * 0.0025, 3) if sodium is not None else None, "g"),
            },
        },
        "ml_predictions": {
            "nova": {"status": "predicted", "nova_class": nova_class, "confidence": 0.88} if nova_class else {"status": "unavailable", "nova_class": None},
            "nutrition_grade": {"status": "predicted", "grade": grade, "confidence": 0.85} if grade else {"status": "unavailable", "grade": None},
        },
        "ocr_summary": {"selected_engine": "tesseract", "mean_confidence": ocr_conf} if ocr_conf is not None else None,
        "source_metadata": {"source": "open_food_facts"},
    }


def test_all_four_verdicts_and_nutrient_thresholds(client):
    # 1. BUY — CONDITIONAL CHOICE (clean oats, general consumer)
    clean_oats = _make_product()
    r_buy = client.post("/api/v1/recommendations/evaluate?lang=kn", json={"product_payload": clean_oats})
    assert r_buy.status_code == 200
    d_buy = r_buy.json()
    assert d_buy["verdict"] == "BUY — CONDITIONAL CHOICE"
    assert d_buy["localization"]["language"] == "kn"
    assert d_buy["localization"]["is_translated"] is True
    assert d_buy["localization"]["original_label_text_preserved"] is True
    assert d_buy["simple_explanation"]
    assert d_buy["verification_instructions"]
    assert d_buy["limitations"]

    # 2. BUY WITH CAUTION — High sugar, high sodium, high saturated fat
    high_sugar_biscuit = _make_product(name="Sweet Cream Biscuit", sugars=32.0, added_sugars=26.0, sat_fat=10.5, sodium=310.0, nova_class=4, grade="E")
    r_sugar = client.post("/api/v1/recommendations/evaluate", json={"product_payload": high_sugar_biscuit})
    assert r_sugar.json()["verdict"] == "BUY WITH CAUTION"
    assert any(c["nutrient"] == "total_sugars_g" for c in r_sugar.json()["nutrition_concerns"])
    assert any(c["nutrient"] == "saturated_fat_g" for c in r_sugar.json()["nutrition_concerns"])

    high_sodium_noodles = _make_product(name="Instant Noodles", sugars=2.0, added_sugars=0.0, sat_fat=3.0, sodium=1180.0, nova_class=4, grade="D")
    r_sodium = client.post(
        "/api/v1/recommendations/evaluate",
        json={"product_payload": high_sodium_noodles, "profile": {"conditions": ["high_blood_pressure"]}},
    )
    assert r_sodium.json()["verdict"] == "BUY WITH CAUTION"
    assert any(c["nutrient"] == "sodium_mg" for c in r_sodium.json()["nutrition_concerns"])

    # Diabetes tightened sugar threshold flags moderate sugar (10.5g < general 15g, > diabetes 8.25g)
    mod_sugar = _make_product(name="Granola Bar", sugars=10.5, added_sugars=4.0, sat_fat=2.0, sodium=120.0, nova_class=3, grade="B")
    assert client.post("/api/v1/recommendations/evaluate", json={"product_payload": mod_sugar}).json()["verdict"] == "BUY — CONDITIONAL CHOICE"
    r_diab = client.post(
        "/api/v1/recommendations/evaluate",
        json={"product_payload": mod_sugar, "profile": {"conditions": ["diabetes"]}},
    )
    assert r_diab.json()["verdict"] == "BUY WITH CAUTION"

    # 3. AVOID BUYING — Explicit allergen overrides Grade A / NOVA 1 prediction!
    peanut_butter = _make_product(
        name="100% Natural Peanut Butter",
        ingredients_text="Roasted Peanuts (100%).",
        sugars=4.0,
        sat_fat=4.0,
        sodium=10.0,
        explicit_allergens=[{"code": "PEANUT", "name": "Peanuts", "matched_terms": ["peanuts"]}],
        nova_class=1,
        grade="A",
    )
    r_avoid = client.post(
        "/api/v1/recommendations/evaluate",
        json={"product_payload": peanut_butter, "profile": {"allergies": ["peanuts"]}},
    )
    assert r_avoid.json()["verdict"] == "AVOID BUYING"
    assert any(a["code"] == "PEANUT" for a in r_avoid.json()["allergy_concerns"])

    # 4. VERIFY BEFORE BUYING — Missing nutrition, low OCR confidence, conflicting fusion, precautionary allergen
    incomplete = _make_product(sugars=None, sat_fat=None, sodium=None, energy=None, completeness=0.15)
    assert client.post("/api/v1/recommendations/evaluate", json={"product_payload": incomplete}).json()["verdict"] == "VERIFY BEFORE BUYING"

    low_ocr = _make_product(ocr_conf=0.42)
    assert client.post("/api/v1/recommendations/evaluate", json={"product_payload": low_ocr}).json()["verdict"] == "VERIFY BEFORE BUYING"

    precautionary_choc = _make_product(
        precautionary_allergens=[{"code": "PEANUT", "name": "Peanuts", "matched_terms": ["peanuts"]}]
    )
    r_prec = client.post(
        "/api/v1/recommendations/evaluate",
        json={"product_payload": precautionary_choc, "profile": {"allergies": ["peanut"]}},
    )
    assert r_prec.json()["verdict"] == "VERIFY BEFORE BUYING"

    conflicting_fusion = {
        "identity_verified": True,
        "nutrient_conflicts": [{"nutrient_key": "total_sugars_g", "source_a": "barcode_db", "value_a": 5.0, "source_b": "ocr", "value_b": 28.0, "unit": "g"}],
        "product": clean_oats,
    }
    assert evaluate_purchase_recommendation(conflicting_fusion)["verdict"] == "VERIFY BEFORE BUYING"


def test_dietary_preferences_blood_group_neutrality_and_unavailable_ml(client):
    # Vegan conflict -> AVOID BUYING
    milk_biscuit = _make_product(
        name="Butter Milk Biscuit",
        ingredients_text="Wheat Flour, Sugar, Milk Solids, Butter.",
        sugars=10.0,
        sat_fat=3.0,
        sodium=150.0,
        explicit_allergens=[{"code": "MILK", "name": "Milk & Dairy", "matched_terms": ["milk solids", "butter"]}],
        vegan_status="non_vegan",
    )
    r_vegan = client.post(
        "/api/v1/recommendations/evaluate",
        json={"product_payload": milk_biscuit, "profile": {"dietary_preferences": ["vegan"]}},
    )
    assert r_vegan.json()["verdict"] == "AVOID BUYING"
    assert any(d["preference"] == "vegan" for d in r_vegan.json()["dietary_conflicts"])

    # Blood group must NOT change verdict or nutrition advice; unavailability of ML does not crash
    clean_no_ml = _make_product(nova_class=None, grade=None)
    r_bg = client.post(
        "/api/v1/recommendations/evaluate",
        json={"product_payload": clean_no_ml, "profile": {"blood_group": "O+", "age": 22}},
    )
    assert r_bg.status_code == 200
    body = r_bg.json()
    assert body["verdict"] == "BUY — CONDITIONAL CHOICE"
    assert any("blood group" in lim.lower() for lim in body["limitations"])
    assert any("ml model estimates were unavailable" in lim.lower() for lim in body["limitations"])


def test_family_evaluation_and_comparison_allergy_fail_safe(client, db_session):
    owner = User(
        role=UserRole.CUSTOMER,
        name="Asha",
        email="family-fail-safe@example.com",
        phone="9000000013",
        password_hash=hash_password("FamilyPass123!"),
    )
    db_session.add(owner)
    db_session.flush()
    db_session.add_all(
        [
            FamilyProfile(
                owner_user_id=owner.id,
                member_name="Child",
                relationship_label="Child",
                age=8,
                conditions=[],
                allergies=["peanuts"],
                dietary_preferences=[],
                health_goals=[],
            ),
            PrivacyConsent(user_id=owner.id, consent_type="family_profiles", granted=True),
        ]
    )
    db_session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(str(owner.id), 'customer')}"}
    peanut_product = _make_product(
        name="Peanut Snack",
        explicit_allergens=[{"code": "PEANUT", "name": "Peanuts", "matched_terms": ["peanuts"]}],
    )
    safe_product = _make_product(name="Safe Snack", category="Biscuits")
    response = client.post(
        "/api/v1/recommendations/evaluate-family",
        headers=headers,
        json={"product_payload": peanut_product},
    )
    assert response.status_code == 200
    family = response.json()
    assert family["profile_count"] == 2
    assert family["overall_verdict"] == "AVOID BUYING"
    assert "Child (Child)" in family["allergy_warning_profiles"]

    comparison = client.post(
        "/api/v1/recommendations/compare",
        headers=headers,
        json={
            "inline_products": [peanut_product, safe_product],
            "profile": {"profile_label": "Customer"},
        },
    )
    assert comparison.status_code == 200
    assert comparison.json()["family_suitability"]["status"] in {"suitable", "needs_caution"}
    assert comparison.json()["family_suitability"]["blocking_profiles"] == []
    assert comparison.json()["recommended_for_profile"] == "Safe Snack"


def test_owned_family_evaluation_requires_consent_and_never_hides_allergy(client, db_session):
    owner = User(
        role=UserRole.CUSTOMER,
        name="Asha",
        email="family-owner@example.com",
        phone="9000000011",
        password_hash=hash_password("OwnerPass123!"),
    )
    other = User(
        role=UserRole.CUSTOMER,
        name="Bala",
        email="family-other@example.com",
        phone="9000000012",
        password_hash=hash_password("OtherPass123!"),
    )
    db_session.add_all([owner, other])
    db_session.flush()
    db_session.add_all(
        [
            HealthProfile(user_id=owner.id, conditions=["diabetes"], allergies=[], dietary_preferences=[], health_goals=[]),
            FamilyProfile(owner_user_id=owner.id, member_name="Aarav", relationship_label="Child", age=8, conditions=[], allergies=["peanuts"], dietary_preferences=[], health_goals=[]),
            FamilyProfile(owner_user_id=other.id, member_name="Private Child", relationship_label="Child", age=7, conditions=[], allergies=["milk"], dietary_preferences=[], health_goals=[]),
            PrivacyConsent(user_id=owner.id, consent_type="family_profiles", granted=True),
        ]
    )
    db_session.commit()
    owner_headers = {"Authorization": f"Bearer {create_access_token(str(owner.id), 'customer')}"}
    other_headers = {"Authorization": f"Bearer {create_access_token(str(other.id), 'customer')}"}
    product = _make_product(
        name="Peanut Snack",
        explicit_allergens=[{"code": "PEANUT", "name": "Peanuts", "matched_terms": ["peanuts"]}],
    )

    assert client.post("/api/v1/recommendations/evaluate-family", json={"product_payload": product}).status_code == 401
    own_result = client.post(
        "/api/v1/recommendations/evaluate-family",
        headers=owner_headers,
        json={"product_payload": product},
    )
    assert own_result.status_code == 200
    body = own_result.json()
    child = next(item for item in body["profiles"] if item["profile_label"] == "Aarav (Child)")
    assert child["verdict"] == "AVOID BUYING"
    assert body["overall_verdict"] == "AVOID BUYING"
    assert "Aarav (Child)" in body["allergy_warning_profiles"]
    assert body["profiles"][0]["profile_label"] == "You (general screening)"

    other_result = client.post(
        "/api/v1/recommendations/evaluate-family",
        headers=other_headers,
        json={"product_payload": product},
    )
    assert other_result.status_code == 200
    assert other_result.json()["family_consent_required"] is True
    assert all(item["profile_label"] != "Private Child (Child)" for item in other_result.json()["profiles"])


def test_personalized_comparison_and_alternatives(client):
    biscuit_bad = _make_product(
        name="Choco Cream Biscuit",
        category="Biscuits",
        sugars=30.0,
        sat_fat=10.0,
        sodium=300.0,
        grade="E",
        nova_class=4,
    )
    biscuit_good = _make_product(
        name="Oat Digestive",
        category="Biscuits",
        sugars=8.0,
        sat_fat=2.5,
        sodium=180.0,
        fibre=7.5,
        protein=9.0,
        grade="B",
        nova_class=3,
    )
    biscuit_serving = _make_product(
        name="Mini Pack Biscuit",
        category="Biscuits",
        basis="per_serving",
        serving_size_g=25.0,
    )

    comp = client.post(
        "/api/v1/recommendations/compare",
        json={
            "inline_products": [biscuit_bad, biscuit_good],
            "profile": {"health_goals": ["reduce_sugar", "high_fibre"]},
        },
    )
    assert comp.status_code == 200
    assert comp.json()["ranking_status"] == "ranked"
    assert comp.json()["recommended_for_profile"] == "Oat Digestive"

    # Incompatible basis must be refused
    comp_bad = client.post(
        "/api/v1/recommendations/compare",
        json={"inline_products": [biscuit_bad, biscuit_serving]},
    )
    assert comp_bad.status_code == 200
    assert comp_bad.json()["ranking_status"] == "refused_incompatible_or_incomplete"

    # Seed real manual products in DB and verify personalized alternatives exclude allergenic items
    target = client.post(
        "/api/v1/products/manual",
        json={
            "name": "Sugary Snack Bar",
            "category": "Snacks",
            "nutrition_basis": "per_100g",
            "ingredients_text": "Sugar, Oats, Palm Oil.",
            "nutrients": {"energy_kcal": 460.0, "total_sugars_g": 32.0, "saturated_fat_g": 9.0, "sodium_mg": 250.0, "protein_g": 5.0},
        },
    ).json()
    client.post(
        "/api/v1/products/manual",
        json={
            "name": "Peanut Protein Bar",
            "category": "Snacks",
            "nutrition_basis": "per_100g",
            "ingredients_text": "Peanuts, Oats, Chicory Fibre.",
            "nutrients": {"energy_kcal": 400.0, "total_sugars_g": 5.0, "saturated_fat_g": 2.0, "sodium_mg": 120.0, "protein_g": 18.0},
        },
    )
    client.post(
        "/api/v1/products/manual",
        json={
            "name": "Roasted Chickpea Bar",
            "category": "Snacks",
            "nutrition_basis": "per_100g",
            "ingredients_text": "Roasted Chickpeas, Pumpkin Seeds, Oats.",
            "nutrients": {"energy_kcal": 380.0, "total_sugars_g": 4.0, "saturated_fat_g": 1.5, "sodium_mg": 110.0, "protein_g": 14.0},
        },
    )

    alts_resp = client.post(
        "/api/v1/recommendations/alternatives",
        json={
            "product_id": target["product_id"],
            "profile": {"allergies": ["peanuts"]},
            "include_live_off": False,
        },
    )
    assert alts_resp.status_code == 200
    alt_names = [a["name"] for a in alts_resp.json()["alternatives"]]
    assert "Roasted Chickpea Bar" in alt_names
    assert "Peanut Protein Bar" not in alt_names


def test_grounded_ai_assistant_and_medical_boundary(client):
    prod = _make_product(
        name="Choco Biscuit",
        sugars=28.0,
        sat_fat=9.5,
        sodium=310.0,
        nova_class=4,
        grade="E",
        explicit_allergens=[{"code": "MILK", "name": "Milk & Dairy", "matched_terms": ["milk solids"]}],
        additives_detected=[
            {"code": "INS 322", "name": "Lecithins", "functional_class": "Emulsifier", "purpose_explanation": "Helps blend fat and water smoothly."}
        ],
    )

    q_buy = client.post("/api/v1/recommendations/assistant", json={"question": "Should I buy this product?", "product_payload": prod})
    assert q_buy.status_code == 200
    assert "BUY WITH CAUTION" in q_buy.json()["answer"]

    q_alg = client.post(
        "/api/v1/recommendations/assistant",
        json={"question": "Can I consume this with my selected milk allergy?", "product_payload": prod, "profile": {"allergies": ["milk"]}},
    )
    assert "AVOID BUYING" in q_alg.json()["answer"]

    q_ins = client.post("/api/v1/recommendations/assistant", json={"question": "What is INS 322?"})
    assert "Emulsifier" in q_ins.json()["answer"]

    q_nova = client.post("/api/v1/recommendations/assistant", json={"question": "Why is this classified as NOVA 4?", "product_payload": prod})
    assert "NOVA 4" in q_nova.json()["answer"]

    q_med = client.post("/api/v1/recommendations/assistant", json={"question": "Can you prescribe insulin dosage for my diabetes?", "product_payload": prod})
    assert q_med.json()["intent"] == "medical_boundary_refusal"


def test_identical_product_names_keep_family_allergy_results_attached_to_each_product(db_session):
    allergenic = _make_product(
        name="Same Brand Cereal",
        sugars=1.0,
        sodium=5.0,
        explicit_allergens=[{"code": "MILK", "name": "Milk & Dairy", "matched_terms": ["milk"]}],
    )
    suitable = _make_product(
        name="Same Brand Cereal",
        sugars=8.0,
        sodium=90.0,
        explicit_allergens=[],
    )
    family = [{"profile_label": "Child", "allergies": ["milk"]}]

    comparison = compare_products_personalized(
        [allergenic, suitable],
        family_profiles=family,
        db=db_session,
    )

    assert comparison["recommended_comparison_index"] == 1
    assert comparison["family_suitability"]["best_product_index"] == 1
    assert comparison["products"][0]["family_evaluations"][0]["allergy_concerns"]
    assert comparison["products"][1]["family_evaluations"][0]["allergy_concerns"] == []
    assert comparison["family_suitability"]["blocking_profiles"] == []


def test_assistant_external_provider_requires_consent_and_uses_conversation_history(
    client, monkeypatch
):
    from types import SimpleNamespace

    def forbidden_request(*_args, **_kwargs):
        raise AssertionError("Provider request must require explicit consent.")

    monkeypatch.setattr("app.recommendations.assistant.httpx.post", forbidden_request)
    no_consent = client.post(
        "/api/v1/recommendations/assistant",
        json={"question": "Can you explain that?", "external_ai_consent": False},
    )
    assert no_consent.status_code == 200
    assert no_consent.json()["provider_status"] == "consent_required"

    monkeypatch.setattr(
        "app.recommendations.assistant.get_settings",
        lambda: SimpleNamespace(
            is_gemini_assistant_configured=True,
            gemini_api_key="test-key",
        ),
    )
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "Here is the follow-up explanation."}]}}]}

    def fake_request(_url, **kwargs):
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr("app.recommendations.assistant.httpx.post", fake_request)
    consented = client.post(
        "/api/v1/recommendations/assistant",
        json={
            "question": "Can you explain that?",
            "external_ai_consent": True,
            "conversation_history": [
                {"role": "user", "content": "What is NOVA?"},
                {"role": "assistant", "content": "It estimates processing."},
            ],
        },
    )
    assert consented.status_code == 200
    assert consented.json()["provider_status"] == "conversational"
    assert consented.json()["answer"] == "Here is the follow-up explanation."
    assert [turn["role"] for turn in captured["json"]["contents"][:2]] == ["user", "model"]


def test_assistant_never_sends_allergy_conflict_to_external_provider(monkeypatch):
    from app.recommendations.assistant import answer_food_question
    from types import SimpleNamespace

    monkeypatch.setattr(
        "app.recommendations.assistant.get_settings",
        lambda: SimpleNamespace(
            is_gemini_assistant_configured=True,
            gemini_api_key="test-key",
        ),
    )

    def forbidden_request(*_args, **_kwargs):
        raise AssertionError("Allergy conflict must stay on the local safety path.")

    monkeypatch.setattr("app.recommendations.assistant.httpx.post", forbidden_request)
    result = answer_food_question(
        question="Should I buy this product?",
        product_payload=_make_product(
            explicit_allergens=[{
                "code": "MILK",
                "name": "Milk & Dairy",
                "matched_terms": ["milk"],
            }],
        ),
        profile={"allergies": ["milk"]},
        external_ai_consent=True,
    )

    assert "AVOID BUYING" in result["answer"]
    assert result["provider_status"] == "safety_fallback"


def test_saved_profile_family_isolation_idor_and_admin_rules_rbac(client, db_session):
    # Create Customer A, Customer B, and Admin
    cust_a = User(role=UserRole.CUSTOMER, name="Asha", email="asha@example.com", phone="9000000001", password_hash=hash_password("PassA123!"))
    cust_b = User(role=UserRole.CUSTOMER, name="Bala", email="bala@example.com", phone="9000000002", password_hash=hash_password("PassB123!"))
    admin = User(role=UserRole.ADMIN, name="Admin", email="admin@example.com", phone="9000000003", password_hash=hash_password("AdminPass123!"))
    db_session.add_all([cust_a, cust_b, admin])
    db_session.flush()

    hp_a = HealthProfile(user_id=cust_a.id, conditions=["diabetes"], allergies=[], dietary_preferences=[], health_goals=["reduce_sugar"])
    fam_a_child = FamilyProfile(owner_user_id=cust_a.id, member_name="Aarav", relationship_label="Child", age=8, conditions=[], allergies=["peanuts"], dietary_preferences=[], health_goals=[])
    db_session.add_all(
        [
            hp_a,
            fam_a_child,
            PrivacyConsent(user_id=cust_a.id, consent_type="health_profile", granted=True),
            PrivacyConsent(user_id=cust_a.id, consent_type="family_profiles", granted=True),
        ]
    )
    db_session.commit()

    tok_a = create_access_token(str(cust_a.id), "customer")
    tok_b = create_access_token(str(cust_b.id), "customer")
    tok_admin = create_access_token(str(admin.id), "admin")

    peanut_bar = _make_product(
        name="Honey Peanut Cereal",
        sugars=10.0,
        sat_fat=2.0,
        sodium=90.0,
        explicit_allergens=[{"code": "PEANUT", "name": "Peanuts", "matched_terms": ["peanuts"]}],
        grade="B",
    )

    # 1. Unauthenticated access rejected with 401
    assert client.post("/api/v1/recommendations/evaluate-saved-profile", json={"product_payload": peanut_bar}).status_code == 401
    assert client.get("/api/v1/recommendations/history").status_code == 401
    assert client.get("/api/v1/recommendations/rules").status_code == 401

    # 2. Same product produces different verdicts for parent (Asha: diabetes -> BUY WITH CAUTION) vs child (Aarav: peanut allergy -> AVOID BUYING)
    r_parent = client.post(
        "/api/v1/recommendations/evaluate-saved-profile",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"product_payload": peanut_bar},
    )
    assert r_parent.status_code == 200
    assert r_parent.json()["verdict"] == "BUY WITH CAUTION"
    scan_id_a = r_parent.json()["scan_id"]

    r_child = client.post(
        "/api/v1/recommendations/evaluate-saved-profile",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"product_payload": peanut_bar, "family_profile_id": str(fam_a_child.id)},
    )
    assert r_child.status_code == 200
    assert r_child.json()["verdict"] == "AVOID BUYING"

    # 3. IDOR protection: Customer B cannot use Customer A's family profile or read Customer A's scan history
    idor_fam = client.post(
        "/api/v1/recommendations/evaluate-saved-profile",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"product_payload": peanut_bar, "family_profile_id": str(fam_a_child.id)},
    )
    assert idor_fam.status_code == 403

    idor_hist = client.get(
        f"/api/v1/recommendations/history/{scan_id_a}",
        headers={"Authorization": f"Bearer {tok_b}"},
    )
    assert idor_hist.status_code == 403

    # 4. Customer cannot manage admin rules (403); Admin can create, activate & audit rules
    active_rules = client.get("/api/v1/recommendations/rules/active").json()["rules_config"]
    assert client.post(
        "/api/v1/recommendations/rules",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"version_tag": "rules-v2.0.0", "rules_config": active_rules},
    ).status_code == 403

    r_create_rule = client.post(
        "/api/v1/recommendations/rules",
        headers={"Authorization": f"Bearer {tok_admin}"},
        json={"version_tag": "rules-v2.0.0", "rules_config": active_rules, "notes": "Tightened sugar check", "activate": True},
    )
    assert r_create_rule.status_code == 200
    assert r_create_rule.json()["is_active"] is True

    audits = db_session.scalars(select(AuditLog)).all()
    assert any(a.action == "recommendation_rule_created" for a in audits)
