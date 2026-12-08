"""Grounded local-first AI food assistant strictly backed by real analysis, KB, and recommendation data."""

import re
from typing import Any

from sqlalchemy.orm import Session

from app.ml.knowledge_base import load_knowledge_base
from app.recommendations.engine import evaluate_purchase_recommendation

_MEDICAL_REFUSAL_KEYWORDS = (
    "diagnose",
    "diagnosis",
    "prescribe",
    "prescription",
    "dosage",
    "dose",
    "medication",
    "medicine",
    "insulin",
    "metformin",
    "cure ",
    "treat my",
    "treatment plan",
)


def answer_food_question(
    question: str,
    product_payload: dict[str, Any] | None = None,
    profile: dict[str, Any] | None = None,
    comparison_result: dict[str, Any] | None = None,
    alternatives_result: dict[str, Any] | None = None,
    db: Session | None = None,
) -> dict[str, Any]:
    """Answer consumer food label questions strictly from real analysis & KB data."""
    q_clean = (question or "").strip()
    q_lower = q_clean.lower()

    if not q_clean:
        raise ValueError("Question cannot be empty.")

    # Safety boundary: never provide medical diagnosis, treatment, or medication advice
    if any(kw in q_lower for kw in _MEDICAL_REFUSAL_KEYWORDS):
        return {
            "answer": (
                "SmartFood AI cannot provide medical diagnoses, treatment instructions, or medication/dosage advice. "
                "It provides food label screening and nutritional information only. Please consult a qualified physician or dietitian for medical guidance."
            ),
            "intent": "medical_boundary_refusal",
            "mode": "local_grounded_deterministic",
            "citations": ["policy:no_medical_advice"],
            "verdict": None,
        }

    kb = load_knowledge_base()
    rec = (
        evaluate_purchase_recommendation(product_payload, profile=profile, db=db)
        if product_payload
        else None
    )
    prod = (
        product_payload["product"]
        if product_payload and isinstance(product_payload.get("product"), dict)
        else (product_payload or {})
    )

    # 1. INS / E-number additive lookup (e.g. "What is INS 322?" or "Explain E471")
    code_match = re.search(r"\b(?:ins|e)\s*[-]?\s*(\d{3,4}[a-z]?)\b", q_lower)
    if code_match or "additive" in q_lower:
        hits = []
        if code_match:
            target = code_match.group(1).lower()
            for add in kb["additives"]:
                norm_code = add["code"].lower().replace("ins ", "")
                if norm_code == target or (add.get("e_code") or "").lower() == f"e{target}":
                    hits.append(add)
        elif prod.get("additives_detected"):
            hits = prod["additives_detected"]

        if hits:
            lines = [
                f"{h['code']} ({h['name']}) — {h['functional_class']}: {h['purpose_explanation']}"
                for h in hits[:6]
            ]
            return {
                "answer": " ".join(lines),
                "intent": "additive_explanation",
                "mode": "local_grounded_deterministic",
                "citations": [f"knowledge_base:{h['code']}" for h in hits[:6]],
                "verdict": rec["verdict"] if rec else None,
            }
        if code_match:
            return {
                "answer": f"Code {code_match.group(0).upper()} was not found in the local Codex INS/E-number reference knowledge base.",
                "intent": "additive_not_found",
                "mode": "local_grounded_deterministic",
                "citations": ["knowledge_base:lookup"],
                "verdict": rec["verdict"] if rec else None,
            }

    # 2. Specific ingredient explanation ("What is maltodextrin?" / "What is palm oil?")
    if "what is" in q_lower or "ingredient" in q_lower:
        for ing in kb["ingredients"]:
            names = [ing["canonical_name"].lower()] + [a.lower() for a in ing.get("aliases", [])]
            if any(re.search(rf"\b{re.escape(nm)}\b", q_lower) for nm in names):
                vegan_txt = (
                    "vegan & vegetarian"
                    if ing.get("is_vegan")
                    else ("vegetarian (not vegan)" if ing.get("is_vegetarian") else "not vegetarian/vegan")
                )
                return {
                    "answer": f"{ing['canonical_name']} ({ing.get('category', 'Ingredient')}): {ing['description']} Dietary note: {vegan_txt}.",
                    "intent": "ingredient_explanation",
                    "mode": "local_grounded_deterministic",
                    "citations": [f"knowledge_base:{ing['canonical_name']}"],
                    "verdict": rec["verdict"] if rec else None,
                }

    # 3. Product comparison question ("Which product better suits my dietary goals?")
    if ("which product" in q_lower or "better" in q_lower or "compare" in q_lower) and comparison_result:
        if comparison_result.get("ranking_status") != "ranked":
            return {
                "answer": f"I cannot rank these products fairly: {' '.join(comparison_result.get('refusal_reasons') or [])}",
                "intent": "comparison_refused",
                "mode": "local_grounded_deterministic",
                "citations": ["comparison:fairness_check"],
                "verdict": None,
            }
        return {
            "answer": comparison_result.get("goal_fit_explanation")
            or f"Best match: {comparison_result.get('recommended_for_profile')}.",
            "intent": "product_comparison",
            "mode": "local_grounded_deterministic",
            "citations": ["comparison:personalized"],
            "verdict": None,
        }

    # 4. Alternatives question ("Are there suitable alternatives?")
    if "alternative" in q_lower or "healthier" in q_lower or "substitute" in q_lower:
        if alternatives_result and alternatives_result.get("alternatives"):
            top = alternatives_result["alternatives"][:3]
            desc = "; ".join(
                f"{a['name']} ({a.get('personalized_verdict', 'comparable')}: {', '.join(a.get('reasons', []))})"
                for a in top
            )
            return {
                "answer": f"Real category alternatives found: {desc}.",
                "intent": "alternatives_summary",
                "mode": "local_grounded_deterministic",
                "citations": ["alternatives:real_category_records"],
                "verdict": rec["verdict"] if rec else None,
            }
        return {
            "answer": "No verified comparable healthier alternatives were found in the current category records. No alternative products or prices are invented.",
            "intent": "alternatives_none_found",
            "mode": "local_grounded_deterministic",
            "citations": ["alternatives:none_found"],
            "verdict": rec["verdict"] if rec else None,
        }

    if rec is None:
        return {
            "answer": "Please select or scan a food product first so I can answer using real label measurements, ingredients, and personalized screening rules.",
            "intent": "product_required",
            "mode": "local_grounded_deterministic",
            "citations": [],
            "verdict": None,
        }

    # 5. Missing information question ("What information is missing?")
    if "missing" in q_lower or "unavailable" in q_lower or "incomplete" in q_lower:
        missing = rec.get("missing_information") or []
        if not missing:
            ans = f"No critical nutrition or ingredient fields are missing (completeness: {round(rec['evidence_and_sources']['completeness_ratio'] * 100)}%)."
        else:
            ans = "Missing or unavailable information: " + " ".join(missing)
        return {
            "answer": ans,
            "intent": "missing_information",
            "mode": "local_grounded_deterministic",
            "citations": ["analysis:completeness"],
            "verdict": rec["verdict"],
        }

    # 6. NOVA classification question ("Why is this product classified as NOVA 4?")
    if "nova" in q_lower or "ultra-processed" in q_lower or "processed" in q_lower:
        nova_info = (rec.get("ml_predictions") or {}).get("nova") or {}
        if nova_info.get("status") != "predicted":
            return {
                "answer": "A NOVA processing estimate is currently unavailable because sufficient ingredients text was not provided.",
                "intent": "nova_unavailable",
                "mode": "local_grounded_deterministic",
                "citations": ["ml:nova_unavailable"],
                "verdict": rec["verdict"],
            }
        additives_names = [a["name"] for a in (prod.get("additives_detected") or [])][:4]
        cue_note = (
            f" Detected formulation additives/ingredients include: {', '.join(additives_names)}."
            if additives_names
            else ""
        )
        return {
            "answer": (
                f"The prototype TF-IDF + Logistic Regression model estimated NOVA {nova_info['nova_class']} "
                f"(confidence {nova_info['confidence']:.2f}) based on ingredient wording patterns.{cue_note} "
                "NOVA reflects degree of industrial processing, not an official safety certification."
            ),
            "intent": "nova_explanation",
            "mode": "local_grounded_deterministic",
            "citations": [f"ml:nova_{nova_info.get('model_version')}"],
            "verdict": rec["verdict"],
        }

    # 7. Allergy / dietary safety question ("Can I consume this with my selected allergy?")
    if "allerg" in q_lower or "safe" in q_lower or "eat" in q_lower or "consume" in q_lower or "vegan" in q_lower or "gluten" in q_lower:
        allergy_concerns = rec.get("allergy_concerns") or []
        diet_conflicts = rec.get("dietary_conflicts") or []
        explicit_all = [a["name"] for a in (prod.get("explicit_allergens") or [])]
        prec_all = [a["name"] for a in (prod.get("precautionary_allergens") or [])]
        if allergy_concerns or diet_conflicts:
            reasons = [c["reason"] for c in allergy_concerns] + [
                "; ".join(d["reasons"]) for d in diet_conflicts
            ]
            return {
                "answer": f"Verdict: {rec['verdict']}. {' '.join(reasons)}",
                "intent": "allergy_or_diet_check",
                "mode": "local_grounded_deterministic",
                "citations": ["recommendation:allergy_diet_screening"],
                "verdict": rec["verdict"],
            }
        summary_all = f"Explicit allergens detected on label: {', '.join(explicit_all) if explicit_all else 'none detected'}. Precautionary warnings: {', '.join(prec_all) if prec_all else 'none detected'}."
        return {
            "answer": f"No conflict was found against your selected allergies or diet preferences ({rec['verdict']}). {summary_all} Always verify the physical pack before consuming.",
            "intent": "allergy_or_diet_clear",
            "mode": "local_grounded_deterministic",
            "citations": ["recommendation:allergy_diet_screening"],
            "verdict": rec["verdict"],
        }

    # 8. Default: "Should I buy this product?" / "Why is this product flagged?"
    reasons_text = " ".join(rec.get("main_reasons") or [])
    return {
        "answer": f"Verdict: {rec['verdict']}. {rec['simple_explanation']} Key factors: {reasons_text}",
        "intent": "purchase_verdict_summary",
        "mode": "local_grounded_deterministic",
        "citations": ["recommendation:verdict", f"rules:{rec['rule_version']}"],
        "verdict": rec["verdict"],
    }
