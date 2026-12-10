"""Personalized 4-verdict purchase recommendation engine for SmartFood AI."""

from typing import Any

from sqlalchemy.orm import Session

from app.db.models import RecommendationVerdict
from app.recommendations.rules_config import ScreeningRulesConfig, get_active_rules_record


def _normalize_tokens(items: list[str] | None) -> set[str]:
    return {str(x).strip().lower().replace("-", "_").replace(" ", "_") for x in (items or []) if str(x).strip()}


def _resolve_user_allergen_codes(
    allergies: list[str] | None,
    conditions: set[str],
    dietary_prefs: set[str],
    rules: ScreeningRulesConfig,
) -> tuple[set[str], list[str]]:
    """Map user-entered allergy strings and intolerances to canonical KB allergen codes + raw terms."""
    codes: set[str] = set()
    raw_terms: list[str] = []

    for item in allergies or []:
        raw = str(item).strip().lower()
        if not raw:
            continue
        raw_terms.append(raw)
        if raw.upper() in set(rules.allergen_alias_map.values()):
            codes.add(raw.upper())
            continue
        matched = False
        for alias, code in rules.allergen_alias_map.items():
            if alias in raw or raw in alias:
                codes.add(code)
                matched = True
        if not matched:
            raw_terms.append(raw)

    if "gluten_intolerance" in conditions or "celiac" in conditions or "gluten_free" in dietary_prefs:
        codes.add("GLUTEN_WHEAT")
    if "lactose_intolerance" in conditions or "lactose_free" in dietary_prefs:
        codes.add("MILK")

    return codes, sorted(set(raw_terms))


def _extract_product_envelope(payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Accept either a bare product/analysis dict or a Phase 3 fusion response envelope."""
    if "product" in payload and isinstance(payload["product"], dict):
        return payload["product"], payload
    return payload, {}


def _scaled_per_100(
    nutrients: dict[str, dict[str, Any]],
    basis: str,
    serving_size_g: float | None,
) -> tuple[dict[str, float | None], str, list[str]]:
    """Return numeric nutrient values on per_100g/per_100ml when possible, without inventing missing values."""
    notes: list[str] = []
    out: dict[str, float | None] = {}

    if basis in ("per_100g", "per_100ml"):
        for k, entry in nutrients.items():
            out[k] = entry.get("value")
        return out, basis, notes

    # per_serving can ONLY be scaled if serving_size_g is explicitly known and > 0
    if basis == "per_serving" and serving_size_g and serving_size_g > 0:
        factor = 100.0 / float(serving_size_g)
        for k, entry in nutrients.items():
            val = entry.get("value")
            out[k] = round(float(val) * factor, 3) if val is not None else None
        notes.append(
            f"Label measurements reported per serving ({serving_size_g}g) were normalized to per-100g equivalents for threshold screening."
        )
        return out, "per_100g", notes

    for k, entry in nutrients.items():
        out[k] = entry.get("value")
    return out, basis, notes


def evaluate_purchase_recommendation(
    product_payload: dict[str, Any],
    profile: dict[str, Any] | None = None,
    db: Session | None = None,
    alternatives: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Produce an explainable 4-verdict personalized purchase recommendation."""
    _, rule_version_tag, rules = get_active_rules_record(db)
    prod, fusion_env = _extract_product_envelope(product_payload)

    prof = profile or {}
    profile_label = prof.get("profile_label") or ("General Consumer" if not profile else "Customer Profile")
    conditions = _normalize_tokens(prof.get("conditions"))
    dietary_prefs = _normalize_tokens(prof.get("dietary_preferences"))
    goals = _normalize_tokens(prof.get("health_goals"))
    user_allergen_codes, user_raw_allergies = _resolve_user_allergen_codes(
        prof.get("allergies"), conditions, dietary_prefs, rules
    )

    nutrition_block = prod.get("nutrition") or {}
    nutrients_raw = nutrition_block.get("nutrients") or {}
    basis = nutrition_block.get("basis_detected") or prod.get("nutrition_basis") or "per_100g"
    serving_size_g = nutrition_block.get("serving_size_g") or prod.get("serving_size_g")
    completeness = float(nutrition_block.get("completeness_ratio") or 0.0)

    explicit_allergens = prod.get("explicit_allergens") or []
    precautionary_allergens = prod.get("precautionary_allergens") or []
    dietary_screening = prod.get("dietary_screening") or {}
    ingredients_text = (prod.get("ingredients_text") or "").strip()
    additives_detected = prod.get("additives_detected") or []

    ml_preds = prod.get("ml_predictions") or {}
    nova_pred = ml_preds.get("nova") or {}
    grade_pred = ml_preds.get("nutrition_grade") or {}
    ocr_summary = prod.get("ocr_summary") or fusion_env.get("ocr_summary")

    # Lists for structured explanation
    allergy_concerns: list[dict[str, Any]] = []
    dietary_conflicts: list[dict[str, Any]] = []
    nutrition_concerns: list[dict[str, Any]] = []
    missing_information: list[str] = []
    reliability_issues: list[str] = []
    verification_instructions: list[str] = []
    main_reasons: list[str] = []

    # ------------------------------------------------------------------
    # 1. Explicit & Ingredient Allergy Screening (Highest Priority -> AVOID)
    # ------------------------------------------------------------------
    explicit_conflict_found = False
    precautionary_conflict_found = False

    for alg in explicit_allergens:
        code = alg.get("code")
        if code in user_allergen_codes:
            explicit_conflict_found = True
            allergy_concerns.append(
                {
                    "severity": "critical",
                    "declaration_type": "explicit",
                    "allergen": alg.get("name"),
                    "code": code,
                    "matched_terms": alg.get("matched_terms") or [],
                    "reason": f"Contains {alg.get('name')} ({', '.join(alg.get('matched_terms') or [])}), which conflicts with {profile_label}'s allergy/intolerance settings.",
                }
            )

    # Check custom/unmapped allergy strings directly in ingredients text
    lower_ing = ingredients_text.lower()
    for term in user_raw_allergies:
        if term not in rules.allergen_alias_map and len(term) >= 3 and term in lower_ing:
            explicit_conflict_found = True
            allergy_concerns.append(
                {
                    "severity": "critical",
                    "declaration_type": "explicit_ingredient_text",
                    "allergen": term.title(),
                    "code": "CUSTOM",
                    "matched_terms": [term],
                    "reason": f"Ingredient text contains '{term}', matching {profile_label}'s listed allergy.",
                }
            )

    for alg in precautionary_allergens:
        code = alg.get("code")
        if code in user_allergen_codes:
            precautionary_conflict_found = True
            allergy_concerns.append(
                {
                    "severity": "warning",
                    "declaration_type": "precautionary_may_contain",
                    "allergen": alg.get("name"),
                    "code": code,
                    "matched_terms": alg.get("matched_terms") or [],
                    "reason": f"Precautionary cross-contact warning ('May contain {alg.get('name')}') conflicts with {profile_label}'s allergy settings.",
                }
            )

    # ------------------------------------------------------------------
    # 2. Dietary Preference Screening
    # ------------------------------------------------------------------
    dietary_conflict_confirmed = False
    dietary_uncertain = False
    veg_status = dietary_screening.get("vegetarian_status")
    vegan_status = dietary_screening.get("vegan_status")

    if "vegan" in dietary_prefs:
        if vegan_status == "non_vegan":
            dietary_conflict_confirmed = True
            reasons = dietary_screening.get("non_vegan_reasons") or ["Non-vegan ingredient detected."]
            dietary_conflicts.append(
                {
                    "preference": "vegan",
                    "status": "conflict",
                    "reasons": reasons,
                }
            )
        elif vegan_status in ("uncertain_source", "unverified"):
            dietary_uncertain = True
            notes = dietary_screening.get("uncertain_source_notes") or [
                "Ingredient origin (plant vs animal) could not be verified from label."
            ]
            dietary_conflicts.append(
                {
                    "preference": "vegan",
                    "status": "uncertain",
                    "reasons": notes,
                }
            )

    if "vegetarian" in dietary_prefs:
        if veg_status == "non_vegetarian":
            dietary_conflict_confirmed = True
            dietary_conflicts.append(
                {
                    "preference": "vegetarian",
                    "status": "conflict",
                    "reasons": dietary_screening.get("non_vegetarian_reasons")
                    or ["Non-vegetarian ingredient detected."],
                }
            )
        elif veg_status == "unverified":
            dietary_uncertain = True
            dietary_conflicts.append(
                {
                    "preference": "vegetarian",
                    "status": "uncertain",
                    "reasons": ["Ingredients unavailable to confirm vegetarian suitability."],
                }
            )

    if "gluten_free" in dietary_prefs or "gluten_intolerance" in conditions or "celiac" in conditions:
        if any(a.get("code") == "GLUTEN_WHEAT" for a in explicit_allergens):
            dietary_conflict_confirmed = True
            dietary_conflicts.append(
                {
                    "preference": "gluten_free",
                    "status": "conflict",
                    "reasons": ["Contains wheat/barley/rye gluten ingredients."],
                }
            )

    if "lactose_free" in dietary_prefs or "lactose_intolerance" in conditions:
        if any(a.get("code") == "MILK" for a in explicit_allergens):
            dietary_conflict_confirmed = True
            dietary_conflicts.append(
                {
                    "preference": "lactose_free",
                    "status": "conflict",
                    "reasons": ["Contains milk or dairy-derived ingredients."],
                }
            )

    # ------------------------------------------------------------------
    # 3. Completeness, Conflicts, OCR Uncertainty & Missing Information
    # ------------------------------------------------------------------
    if not ingredients_text:
        missing_information.append("Full ingredients list is missing.")
        reliability_issues.append("Ingredients list is unavailable; allergen and additive screening is incomplete.")

    missing_critical = [
        k for k in rules.critical_nutrients if (nutrients_raw.get(k) or {}).get("value") is None
    ]
    if missing_critical:
        missing_information.append(
            f"Unavailable nutrition measurements: {', '.join(missing_critical)}."
        )

    if completeness < rules.min_completeness_for_buy:
        reliability_issues.append(
            f"Nutrition table completeness is low ({round(completeness * 100)}%, minimum {round(rules.min_completeness_for_buy * 100)}% required for positive recommendation)."
        )

    if basis == "per_serving" and not serving_size_g:
        missing_information.append("Serving size in grams/ml is missing for per-serving nutrition table.")
        reliability_issues.append(
            "Measurements are only available per serving without serving weight, preventing standard per-100g screening."
        )

    if fusion_env:
        if fusion_env.get("identity_verified") is False:
            reliability_issues.append(
                "Product identity or variant mismatch detected between barcode database and scanned label."
            )
        for nc in fusion_env.get("nutrient_conflicts") or []:
            reliability_issues.append(
                f"Conflicting {nc['nutrient_key']} values between {nc['source_a']} ({nc['value_a']} {nc['unit']}) and {nc['source_b']} ({nc['value_b']} {nc['unit']})."
            )

    if ocr_summary:
        ocr_conf = ocr_summary.get("mean_confidence")
        if ocr_summary.get("selected_engine") == "none":
            reliability_issues.append("OCR could not read text from the uploaded label image.")
        elif ocr_conf is not None and float(ocr_conf) < rules.min_ocr_confidence_for_buy:
            reliability_issues.append(
                f"Low OCR confidence ({float(ocr_conf):.2f} < {rules.min_ocr_confidence_for_buy:.2f}); extracted text is provisional."
            )

    for w in nutrition_block.get("warnings") or []:
        if "Implausible" in w or "Inconsistent" in w:
            reliability_issues.append(w)

    # ------------------------------------------------------------------
    # 4. Nutritional Threshold Screening (Personalized by Profile)
    # ------------------------------------------------------------------
    scaled_vals, effective_basis, scaling_notes = _scaled_per_100(nutrients_raw, basis, serving_size_g)
    base_thresh = rules.per_100ml if effective_basis == "per_100ml" else rules.per_100g

    sugar_limit = base_thresh.high_sugar_g
    added_sugar_limit = base_thresh.high_added_sugar_g
    sodium_limit = base_thresh.high_sodium_mg
    sat_fat_limit = base_thresh.high_saturated_fat_g
    energy_limit = base_thresh.high_energy_kcal

    if "diabetes" in conditions or "low_sugar" in dietary_prefs or "reduce_sugar" in goals:
        sugar_limit = round(sugar_limit * rules.condition_multipliers.diabetes_sugar_multiplier, 2)
        added_sugar_limit = round(added_sugar_limit * rules.condition_multipliers.diabetes_sugar_multiplier, 2)
    if (
        "hypertension" in conditions
        or "high_blood_pressure" in conditions
        or "low_sodium" in dietary_prefs
        or "lower_sodium" in goals
    ):
        sodium_limit = round(sodium_limit * rules.condition_multipliers.hypertension_sodium_multiplier, 2)
    if (
        "heart_disease" in conditions
        or "high_cholesterol" in conditions
        or "heart_health" in goals
        or "low_fat" in dietary_prefs
    ):
        sat_fat_limit = round(sat_fat_limit * rules.condition_multipliers.heart_sat_fat_multiplier, 2)
    if "weight_loss" in goals:
        energy_limit = round(energy_limit * rules.condition_multipliers.weight_loss_energy_multiplier, 2)

    if effective_basis in ("per_100g", "per_100ml"):
        sugars_val = scaled_vals.get("total_sugars_g")
        if sugars_val is not None and sugars_val > sugar_limit:
            nutrition_concerns.append(
                {
                    "nutrient": "total_sugars_g",
                    "measured_value": sugars_val,
                    "unit": "g",
                    "basis": effective_basis,
                    "threshold": sugar_limit,
                    "reason": f"High total sugars ({sugars_val}g {effective_basis} exceeds screening threshold of {sugar_limit}g).",
                }
            )

        added_sugars_val = scaled_vals.get("added_sugars_g")
        if added_sugars_val is not None and added_sugars_val > added_sugar_limit:
            nutrition_concerns.append(
                {
                    "nutrient": "added_sugars_g",
                    "measured_value": added_sugars_val,
                    "unit": "g",
                    "basis": effective_basis,
                    "threshold": added_sugar_limit,
                    "reason": f"High added sugars ({added_sugars_val}g {effective_basis} exceeds threshold of {added_sugar_limit}g).",
                }
            )

        sat_fat_val = scaled_vals.get("saturated_fat_g")
        if sat_fat_val is not None and sat_fat_val > sat_fat_limit:
            nutrition_concerns.append(
                {
                    "nutrient": "saturated_fat_g",
                    "measured_value": sat_fat_val,
                    "unit": "g",
                    "basis": effective_basis,
                    "threshold": sat_fat_limit,
                    "reason": f"High saturated fat ({sat_fat_val}g {effective_basis} exceeds threshold of {sat_fat_limit}g).",
                }
            )

        trans_fat_val = scaled_vals.get("trans_fat_g")
        if trans_fat_val is not None and trans_fat_val > base_thresh.high_trans_fat_g:
            nutrition_concerns.append(
                {
                    "nutrient": "trans_fat_g",
                    "measured_value": trans_fat_val,
                    "unit": "g",
                    "basis": effective_basis,
                    "threshold": base_thresh.high_trans_fat_g,
                    "reason": f"Measurable trans fat detected ({trans_fat_val}g {effective_basis}); minimizing trans fats is recommended.",
                }
            )

        sodium_val = scaled_vals.get("sodium_mg")
        if sodium_val is not None and sodium_val > sodium_limit:
            nutrition_concerns.append(
                {
                    "nutrient": "sodium_mg",
                    "measured_value": sodium_val,
                    "unit": "mg",
                    "basis": effective_basis,
                    "threshold": sodium_limit,
                    "reason": f"High sodium ({sodium_val}mg {effective_basis} exceeds threshold of {sodium_limit}mg).",
                }
            )

        chol_val = scaled_vals.get("cholesterol_mg")
        if (
            chol_val is not None
            and ("heart_disease" in conditions or "high_cholesterol" in conditions)
            and chol_val > base_thresh.high_cholesterol_mg
        ):
            nutrition_concerns.append(
                {
                    "nutrient": "cholesterol_mg",
                    "measured_value": chol_val,
                    "unit": "mg",
                    "basis": effective_basis,
                    "threshold": base_thresh.high_cholesterol_mg,
                    "reason": f"Elevated cholesterol ({chol_val}mg {effective_basis}) flagged for heart/cholesterol profile.",
                }
            )

        energy_val = scaled_vals.get("energy_kcal")
        if "weight_loss" in goals and energy_val is not None and energy_val > energy_limit:
            nutrition_concerns.append(
                {
                    "nutrient": "energy_kcal",
                    "measured_value": energy_val,
                    "unit": "kcal",
                    "basis": effective_basis,
                    "threshold": energy_limit,
                    "reason": f"High calorie density ({energy_val} kcal {effective_basis}) relative to weight-loss goal.",
                }
            )

    # ML Nutritional Quality & Processing Context
    grade_val = grade_pred.get("grade") if grade_pred.get("status") == "predicted" else None
    if grade_val in ("D", "E"):
        nutrition_concerns.append(
            {
                "nutrient": "estimated_nutrition_grade",
                "measured_value": grade_val,
                "unit": "grade",
                "basis": effective_basis,
                "threshold": "C or better",
                "reason": f"Estimated nutritional quality grade is {grade_val} (prototype Random Forest screening).",
            }
        )

    nova_val = nova_pred.get("nova_class") if nova_pred.get("status") == "predicted" else None
    processing_note = None
    if nova_val == 4:
        processing_note = (
            "Estimated as NOVA 4 (ultra-processed formulation). NOVA indicates processing level rather than food safety."
        )

    # ------------------------------------------------------------------
    # 5. Final Verdict Selection (Strict Honesty Priority)
    # ------------------------------------------------------------------
    has_missing_critical_for_buy = len(missing_critical) >= 2 or not ingredients_text
    if explicit_conflict_found or dietary_conflict_confirmed:
        verdict = RecommendationVerdict.AVOID_BUYING.value
    elif (
        reliability_issues
        or has_missing_critical_for_buy
        or precautionary_conflict_found
        or dietary_uncertain
    ):
        verdict = RecommendationVerdict.VERIFY_BEFORE_BUYING.value
    elif nutrition_concerns:
        verdict = RecommendationVerdict.BUY_WITH_CAUTION.value
    else:
        verdict = RecommendationVerdict.BUY_CONDITIONAL.value

    label_metadata = prod.get("label_metadata") or fusion_env.get("label_metadata") or {}
    if label_metadata.get("is_expired") is True:
        verdict = RecommendationVerdict.AVOID_BUYING.value
        expiry_str = label_metadata.get("expiry_date") or "unknown date"
        main_reasons.insert(
            0,
            f"EXPIRED PRODUCT: Expiry date ({expiry_str}) has passed. Do not purchase or consume expired food.",
        )
    elif label_metadata.get("expiry_date_ambiguous") is True:
        if verdict in (
            RecommendationVerdict.BUY_CONDITIONAL.value,
            RecommendationVerdict.BUY_WITH_CAUTION.value,
        ):
            verdict = RecommendationVerdict.VERIFY_BEFORE_BUYING.value
        main_reasons.insert(
            0,
            "Expiry date on the label could not be parsed unambiguously; verify the printed expiry date on the package.",
        )

    # Build customer-friendly main reasons & verification steps
    for item in allergy_concerns:
        main_reasons.append(item["reason"])
    for item in dietary_conflicts:
        main_reasons.extend(item["reasons"])
    for item in nutrition_concerns:
        main_reasons.append(item["reason"])
    for issue in reliability_issues:
        main_reasons.append(issue)
    if processing_note:
        main_reasons.append(processing_note)
    if not main_reasons:
        main_reasons.append(
            f"No allergen, dietary, or nutritional threshold concerns detected for {profile_label} across available verified fields."
        )

    if verdict == RecommendationVerdict.VERIFY_BEFORE_BUYING.value:
        verification_instructions.append(
            "Inspect the physical product packaging directly for complete ingredients, allergen warnings, and nutrition table."
        )
        if precautionary_conflict_found:
            verification_instructions.append(
                "Cross-contact ('May contain') warning detected; contact the manufacturer or avoid if sensitivity is severe."
            )
        if fusion_env.get("nutrient_conflicts"):
            verification_instructions.append(
                "Conflicting nutrient values were found between database and label OCR; trust the physical pack label and submit a correction."
            )
    elif verdict == RecommendationVerdict.AVOID_BUYING.value:
        verification_instructions.append(
            "Do not purchase for the selected profile without consulting a qualified professional or choosing an allergen/diet-safe alternative."
        )
    elif verdict == RecommendationVerdict.BUY_WITH_CAUTION.value:
        verification_instructions.append(
            "Compare portion sizes against your daily intake limits and review healthier alternatives if available."
        )
    else:
        verification_instructions.append(
            "Confirm on the physical wrapper that ingredients and nutrition values match this analysis (manufacturers occasionally reformulate)."
        )

    # Neutral additive explanations (never labelled harmful simply for presence)
    additive_notes = [
        {
            "code": a.get("code"),
            "name": a.get("name"),
            "functional_class": a.get("functional_class"),
            "purpose_explanation": a.get("purpose_explanation"),
        }
        for a in additives_detected
    ]

    # Collect provenance / sources
    sources_used: list[str] = []
    if prod.get("source_metadata", {}).get("source"):
        sources_used.append(prod["source_metadata"]["source"])
    if ocr_summary and ocr_summary.get("selected_engine"):
        sources_used.append(f"ocr:{ocr_summary['selected_engine']}")
    if fusion_env.get("provenance_map"):
        for meta in fusion_env["provenance_map"].values():
            src = meta.get("source")
            if src and src not in ("none", "unavailable") and src not in sources_used:
                sources_used.append(src)
    if not sources_used:
        sources_used.append("label_analysis")

    limitations = list(scaling_notes) + [
        "Recommendations use configurable prototype screening rules and ML estimates, not medical diagnoses or official food-safety certifications.",
        "Missing nutrients are kept unavailable (null) and never treated as zero.",
    ]
    if prof.get("blood_group"):
        limitations.append(
            "Blood group is stored solely as optional profile metadata and is intentionally excluded from nutritional recommendations due to lack of validated clinical evidence."
        )
    if nova_pred.get("status") != "predicted" or grade_pred.get("status") != "predicted":
        limitations.append(
            "One or more ML model estimates were unavailable for this record; screening relied on deterministic label measurements and ingredient rules."
        )

    return {
        "verdict": verdict,
        "rule_version": rule_version_tag,
        "profile_summary": {
            "profile_label": profile_label,
            "conditions": sorted(conditions),
            "allergies_screened": sorted(user_allergen_codes) + [t for t in user_raw_allergies if t not in rules.allergen_alias_map],
            "dietary_preferences": sorted(dietary_prefs),
            "health_goals": sorted(goals),
        },
        "simple_explanation": rules.explanation_templates.get(verdict, ""),
        "main_reasons": main_reasons,
        "nutrition_concerns": nutrition_concerns,
        "allergy_concerns": allergy_concerns,
        "dietary_conflicts": dietary_conflicts,
        "additives_context": additive_notes,
        "missing_information": missing_information,
        "evidence_and_sources": {
            "sources": sources_used,
            "nutrition_basis": basis,
            "completeness_ratio": completeness,
            "ocr_confidence": ocr_summary.get("mean_confidence") if ocr_summary else None,
            "identity_verified": fusion_env.get("identity_verified", True),
            "nutrient_conflicts": fusion_env.get("nutrient_conflicts", []),
            "relevant_measurements": {
                k: nutrients_raw[k]
                for k in ("energy_kcal", "total_sugars_g", "added_sugars_g", "saturated_fat_g", "trans_fat_g", "sodium_mg", "protein_g", "fibre_g")
                if k in nutrients_raw
            },
        },
        "ml_predictions": {
            "nova": nova_pred,
            "nutrition_grade": grade_pred,
        },
        "verification_instructions": verification_instructions,
        "alternatives": alternatives or [],
        "limitations": limitations,
    }
