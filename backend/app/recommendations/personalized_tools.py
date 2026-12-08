"""Personalized product comparison and profile-aware healthier alternatives."""

from typing import Any

from sqlalchemy.orm import Session

from app.db.models import RecommendationVerdict
from app.recommendations.engine import evaluate_purchase_recommendation
from app.services.openfoodfacts import search_products
from app.services.product_intelligence import compare_products_fairly

_VERDICT_PRIORITY = {
    RecommendationVerdict.BUY_CONDITIONAL.value: 4,
    RecommendationVerdict.BUY_WITH_CAUTION.value: 3,
    RecommendationVerdict.VERIFY_BEFORE_BUYING.value: 2,
    RecommendationVerdict.AVOID_BUYING.value: 1,
}


def compare_products_personalized(
    products: list[dict[str, Any]],
    profile: dict[str, Any] | None = None,
    db: Session | None = None,
) -> dict[str, Any]:
    """Compare 2-4 products fairly while scoring each against the customer's profile & goals."""
    base_comp = compare_products_fairly(products)
    evaluations = [evaluate_purchase_recommendation(prod, profile=profile, db=db) for prod in products]
    eval_by_name = {
        (prod.get("name") or f"Product {idx}"): ev for idx, (prod, ev) in enumerate(zip(products, evaluations))
    }

    goals = {
        str(g).strip().lower().replace("-", "_").replace(" ", "_")
        for g in (profile or {}).get("health_goals") or []
    }

    enriched_rows: list[dict[str, Any]] = []
    for row in base_comp["products"]:
        ev = eval_by_name.get(row["name"], {})
        verdict = ev.get("verdict", RecommendationVerdict.VERIFY_BEFORE_BUYING.value)
        metrics = row.get("metrics") or {}

        goal_notes: list[str] = []
        goal_bonus = 0.0
        if "high_protein" in goals and metrics.get("protein_g") is not None:
            goal_bonus += min(float(metrics["protein_g"]), 30.0) * 0.6
            goal_notes.append(f"Protein: {metrics['protein_g']}g")
        if "high_fibre" in goals and metrics.get("fibre_g") is not None:
            goal_bonus += min(float(metrics["fibre_g"]), 15.0) * 1.0
            goal_notes.append(f"Fibre: {metrics['fibre_g']}g")
        if "reduce_sugar" in goals and metrics.get("total_sugars_g") is not None:
            goal_bonus -= min(float(metrics["total_sugars_g"]), 50.0) * 0.5
            goal_notes.append(f"Sugars: {metrics['total_sugars_g']}g")
        if "lower_sodium" in goals and metrics.get("sodium_mg") is not None:
            goal_bonus -= min(float(metrics["sodium_mg"]) / 100.0, 20.0) * 0.6
            goal_notes.append(f"Sodium: {metrics['sodium_mg']}mg")

        personalized_score = None
        if base_comp["ranking_status"] == "ranked" and row.get("screening_score") is not None:
            verdict_weight = _VERDICT_PRIORITY.get(verdict, 1) * 100.0
            personalized_score = round(verdict_weight + float(row["screening_score"]) + goal_bonus, 2)

        enriched_rows.append(
            {
                **row,
                "personalized_verdict": verdict,
                "personalized_reasons": ev.get("main_reasons", []),
                "allergy_concerns": ev.get("allergy_concerns", []),
                "dietary_conflicts": ev.get("dietary_conflicts", []),
                "goal_notes": goal_notes,
                "personalized_score": personalized_score,
            }
        )

    if base_comp["ranking_status"] != "ranked":
        return {
            **base_comp,
            "products": enriched_rows,
            "recommended_for_profile": None,
            "goal_fit_explanation": "Ranking refused because products have incompatible measurement bases or incomplete nutrition data.",
        }

    ranked = sorted(enriched_rows, key=lambda r: r["personalized_score"] or -999, reverse=True)
    best = ranked[0]
    if _VERDICT_PRIORITY.get(best["personalized_verdict"], 0) <= 1:
        best_pick = None
        fit_explanation = (
            "None of the compared products is suitable for the selected profile due to allergy or dietary conflicts."
        )
    else:
        best_pick = best["name"]
        fit_explanation = (
            f"'{best_pick}' best fits the selected profile ({best['personalized_verdict']}) "
            f"with screening score {best['screening_score']}."
        )
        if best["goal_notes"]:
            fit_explanation += f" Goal metrics: {', '.join(best['goal_notes'])}."

    return {
        "ranking_status": base_comp["ranking_status"],
        "refusal_reasons": base_comp["refusal_reasons"],
        "recommended_relative_choice": best_pick,
        "recommended_for_profile": best_pick,
        "goal_fit_explanation": fit_explanation,
        "products": ranked,
        "disclaimer": base_comp["disclaimer"],
    }


def find_personalized_alternatives(
    db: Session,
    target_product: dict[str, Any],
    profile: dict[str, Any] | None = None,
    limit: int = 5,
    include_live_off: bool = True,
) -> dict[str, Any]:
    """Retrieve real category alternatives that better satisfy the customer's profile & dietary restrictions."""
    category = target_product.get("category")
    target_basis = target_product.get("nutrition_basis") or "per_100g"
    target_barcode = target_product.get("barcode")

    if not category:
        return {
            "status": "category_unavailable",
            "alternatives": [],
            "note": "Product category is missing; cannot retrieve comparable alternatives.",
        }

    candidates_resp = search_products(
        db=db,
        category=category,
        page=1,
        page_size=25,
        include_live_off=include_live_off,
    )

    t_nutr = (target_product.get("nutrition") or {}).get("nutrients") or {}
    t_sugars = (t_nutr.get("total_sugars_g") or {}).get("value")
    t_sat = (t_nutr.get("saturated_fat_g") or {}).get("value")
    t_sodium = (t_nutr.get("sodium_mg") or {}).get("value")
    t_eval = evaluate_purchase_recommendation(target_product, profile=profile, db=db)
    t_priority = _VERDICT_PRIORITY.get(t_eval["verdict"], 1)

    suitable: list[dict[str, Any]] = []
    for cand in candidates_resp["products"]:
        if target_barcode and cand.get("barcode") == target_barcode:
            continue
        if cand.get("name") == target_product.get("name"):
            continue
        if cand.get("nutrition_basis") != target_basis:
            continue
        comp = (cand.get("nutrition") or {}).get("completeness_ratio", 0.0)
        if comp < 0.35:
            continue

        c_eval = evaluate_purchase_recommendation(cand, profile=profile, db=db)
        c_priority = _VERDICT_PRIORITY.get(c_eval["verdict"], 1)
        if c_eval["verdict"] == RecommendationVerdict.AVOID_BUYING.value:
            # Never recommend an alternative that triggers the user's allergy or diet restriction
            continue

        c_nutr = (cand.get("nutrition") or {}).get("nutrients") or {}
        c_sugars = (c_nutr.get("total_sugars_g") or {}).get("value")
        c_sat = (c_nutr.get("saturated_fat_g") or {}).get("value")
        c_sodium = (c_nutr.get("sodium_mg") or {}).get("value")

        reasons: list[str] = []
        if c_priority > t_priority:
            reasons.append(f"Better personalized verdict ({c_eval['verdict']} vs {t_eval['verdict']})")
        if c_sugars is not None and t_sugars is not None and c_sugars < t_sugars - 1.0:
            reasons.append(f"Lower sugars ({c_sugars}g vs {t_sugars}g)")
        if c_sat is not None and t_sat is not None and c_sat < t_sat - 0.5:
            reasons.append(f"Lower saturated fat ({c_sat}g vs {t_sat}g)")
        if c_sodium is not None and t_sodium is not None and c_sodium < t_sodium - 30.0:
            reasons.append(f"Lower sodium ({c_sodium}mg vs {t_sodium}mg)")

        if reasons:
            suitable.append(
                {
                    "product_id": cand.get("product_id"),
                    "barcode": cand.get("barcode"),
                    "name": cand.get("name"),
                    "brand": cand.get("brand"),
                    "category": cand.get("category"),
                    "image_url": (cand.get("images") or {}).get("front"),
                    "nutrition_basis": cand.get("nutrition_basis"),
                    "personalized_verdict": c_eval["verdict"],
                    "nutrition_grade": ((cand.get("ml_predictions") or {}).get("nutrition_grade") or {}).get("grade"),
                    "nova_class": ((cand.get("ml_predictions") or {}).get("nova") or {}).get("nova_class"),
                    "reasons": reasons,
                    "source": (cand.get("source_metadata") or {}).get("source"),
                }
            )

    suitable.sort(key=lambda x: _VERDICT_PRIORITY.get(x["personalized_verdict"], 0), reverse=True)
    return {
        "status": "found" if suitable else "none_found",
        "category": category,
        "alternatives": suitable[:limit],
        "warning": candidates_resp.get("warning"),
        "note": "Alternatives come strictly from real cached or Open Food Facts records matching your profile; prices and availability are not invented.",
    }
