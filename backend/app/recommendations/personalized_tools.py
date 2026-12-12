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
    family_profiles: list[dict[str, Any]] | None = None,
    db: Session | None = None,
) -> dict[str, Any]:
    """Compare products using recorded measurements and the actual recommendation verdicts."""
    base_comp = compare_products_fairly(products)
    evaluations = [evaluate_purchase_recommendation(prod, profile=profile, db=db) for prod in products]
    goals = {
        str(g).strip().lower().replace("-", "_").replace(" ", "_")
        for g in (profile or {}).get("health_goals") or []
    }

    enriched_rows: list[dict[str, Any]] = []
    for product_index, (row, ev) in enumerate(zip(base_comp["products"], evaluations)):
        verdict = ev.get("verdict", RecommendationVerdict.VERIFY_BEFORE_BUYING.value)
        metrics = row.get("metrics") or {}

        goal_notes: list[str] = []
        if "high_protein" in goals and metrics.get("protein_g") is not None:
            goal_notes.append(f"Protein measured at {metrics['protein_g']}g")
        if "high_fibre" in goals and metrics.get("fibre_g") is not None:
            goal_notes.append(f"Fibre measured at {metrics['fibre_g']}g")
        if "reduce_sugar" in goals and metrics.get("total_sugars_g") is not None:
            goal_notes.append(f"Total sugar measured at {metrics['total_sugars_g']}g")
        if "lower_sodium" in goals and metrics.get("sodium_mg") is not None:
            goal_notes.append(f"Sodium measured at {metrics['sodium_mg']}mg")

        family_evaluations: list[dict[str, Any]] = []
        product_payload = products[product_index]
        for index, family_profile in enumerate(family_profiles or []):
            family_ev = evaluate_purchase_recommendation(
                product_payload,
                profile=family_profile,
                db=db,
            )
            family_evaluations.append({
                "profile_label": family_profile.get("profile_label") or f"Family member {index + 1}",
                "verdict": family_ev.get("verdict"),
                "allergy_concerns": family_ev.get("allergy_concerns", []),
                "dietary_conflicts": family_ev.get("dietary_conflicts", []),
                "nutrition_concerns": family_ev.get("nutrition_concerns", []),
            })

        enriched_rows.append(
            {
                **row,
                "comparison_index": product_index,
                "personalized_verdict": verdict,
                "personalized_explanation": ev.get("simple_explanation"),
                "personalized_reasons": ev.get("main_reasons", []),
                "allergy_concerns": ev.get("allergy_concerns", []),
                "dietary_conflicts": ev.get("dietary_conflicts", []),
                "goal_notes": goal_notes,
                "family_evaluations": family_evaluations,
            }
        )

    if base_comp["ranking_status"] != "ranked":
        return {
            **base_comp,
            "products": enriched_rows,
            "recommended_for_profile": None,
            "goal_fit_explanation": base_comp["conclusion"],
            "family_suitability": {
                "profiles_evaluated": len(family_profiles or []),
                "status": "unverified",
                "blocking_profiles": [],
                "summary": "Family suitability cannot be ranked because the products are incompatible or incomplete.",
            },
        }

    eligible_indices = [
        index for index, row in enumerate(enriched_rows)
        if not row["allergy_concerns"]
        and row["personalized_verdict"] != RecommendationVerdict.AVOID_BUYING.value
        and not any(
            item["verdict"] == RecommendationVerdict.AVOID_BUYING.value
            or bool(item["allergy_concerns"])
            for item in row["family_evaluations"]
        )
    ]
    eligible = [enriched_rows[index] for index in eligible_indices]
    best_index: int | None = None
    best_pick: str | None = None
    chosen_row: dict[str, Any] | None = None
    blocking_profiles: list[str] = []
    family_status = "unverified"
    if not eligible:
        fit_explanation = "None of the compared products is suitable for the selected profile because all have allergy warnings or an avoid verdict."
        blocking_profiles = sorted({
            item["profile_label"]
            for row in enriched_rows
            for item in row["family_evaluations"]
            if item["verdict"] == RecommendationVerdict.AVOID_BUYING.value
            or bool(item["allergy_concerns"])
        })
        family_status = "unsuitable" if blocking_profiles else "unverified"
    else:
        best_priority = max(_VERDICT_PRIORITY.get(row["personalized_verdict"], 0) for row in eligible)
        best_rows = [
            (index, enriched_rows[index]) for index in eligible_indices
            if _VERDICT_PRIORITY.get(enriched_rows[index]["personalized_verdict"], 0) == best_priority
        ]
        if len(best_rows) == 1 and best_priority > _VERDICT_PRIORITY[RecommendationVerdict.VERIFY_BEFORE_BUYING.value]:
            best_index = best_rows[0][0]
        best_pick = enriched_rows[best_index]["name"] if best_index is not None else None
        if best_index is not None:
            best = enriched_rows[best_index]
            fit_explanation = (
                f"{best_pick} has the strongest available recommendation verdict for this profile "
                f"({best['personalized_verdict']}) without a detected allergy warning."
            )
            if best["goal_notes"]:
                fit_explanation += " Relevant recorded measurements: " + "; ".join(best["goal_notes"]) + "."
        else:
            fit_explanation = "No single product is clearly better for this profile; review the verdicts and measured trade-offs."

        chosen_row = enriched_rows[best_index] if best_index is not None else None
        blocking_profiles = sorted({
            item["profile_label"]
            for item in (chosen_row or {}).get("family_evaluations", [])
            if item["verdict"] == RecommendationVerdict.AVOID_BUYING.value
            or bool(item["allergy_concerns"])
        }) if chosen_row else sorted({
            item["profile_label"]
            for row in enriched_rows
            for item in row["family_evaluations"]
            if item["verdict"] == RecommendationVerdict.AVOID_BUYING.value
            or bool(item["allergy_concerns"])
        })
        evaluated_family_rows = (
            (chosen_row or {}).get("family_evaluations", [])
            if chosen_row
            else [item for row in enriched_rows for item in row["family_evaluations"]]
        )
        family_status = "unsuitable" if blocking_profiles else (
            "needs_caution"
            if any(
                item["verdict"] in {
                    RecommendationVerdict.BUY_WITH_CAUTION.value,
                    RecommendationVerdict.VERIFY_BEFORE_BUYING.value,
                }
                for item in evaluated_family_rows
            )
            else "suitable"
        )

    return {
        "ranking_status": base_comp["ranking_status"],
        "refusal_reasons": base_comp["refusal_reasons"],
        "recommended_relative_choice": best_pick,
        "recommended_for_profile": best_pick,
        "recommended_comparison_index": best_index,
        "conclusion": fit_explanation,
        "goal_fit_explanation": fit_explanation,
        "nutrient_differences": base_comp["nutrient_differences"],
        "products": enriched_rows,
        "family_suitability": {
            "profiles_evaluated": len(family_profiles or []),
            "best_product": best_pick,
            "best_product_index": best_index,
            "status": family_status,
            "blocking_profiles": blocking_profiles,
            "summary": (
                "No compared product is suitable for the whole family because an allergy or dietary conflict was found."
                if blocking_profiles
                else (
                    "No direct allergy or dietary conflict was found for the selected best product; review warnings on each compared product."
                    if best_index is not None
                    else "No clear allergy-safe best product was selected; review each profile result."
                )
            ),
        },
        "disclaimer": base_comp["disclaimer"],
    }


def find_personalized_alternatives(
    db: Session,
    target_product: dict[str, Any],
    profile: dict[str, Any] | None = None,
    family_profiles: list[dict[str, Any]] | None = None,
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
        if c_eval["verdict"] == RecommendationVerdict.AVOID_BUYING.value or c_eval["allergy_concerns"]:
            continue
        family_suitability: list[dict[str, Any]] = []
        for index, family_profile in enumerate(family_profiles or []):
            family_ev = evaluate_purchase_recommendation(cand, profile=family_profile, db=db)
            if (
                family_ev["verdict"] == RecommendationVerdict.AVOID_BUYING.value
                or family_ev.get("allergy_concerns")
            ):
                family_suitability = []
                break
            family_suitability.append({
                "profile_label": family_profile.get("profile_label") or f"Family member {index + 1}",
                "verdict": family_ev["verdict"],
            })
        if family_profiles and not family_suitability:
            continue

        c_nutr = (cand.get("nutrition") or {}).get("nutrients") or {}
        c_sugars = (c_nutr.get("total_sugars_g") or {}).get("value")
        c_added_sugars = (c_nutr.get("added_sugars_g") or {}).get("value")
        c_sat = (c_nutr.get("saturated_fat_g") or {}).get("value")
        c_sodium = (c_nutr.get("sodium_mg") or {}).get("value")
        c_fibre = (c_nutr.get("fibre_g") or {}).get("value")
        c_protein = (c_nutr.get("protein_g") or {}).get("value")
        t_added_sugars = (t_nutr.get("added_sugars_g") or {}).get("value")
        t_fibre = (t_nutr.get("fibre_g") or {}).get("value")
        t_protein = (t_nutr.get("protein_g") or {}).get("value")

        reasons: list[str] = []
        if c_priority > t_priority:
            reasons.append(f"Better personalized verdict ({c_eval['verdict']} vs {t_eval['verdict']})")
        if c_sugars is not None and t_sugars is not None and c_sugars < t_sugars - 1.0:
            reasons.append(f"Lower sugars ({c_sugars}g vs {t_sugars}g)")
        if c_added_sugars is not None and t_added_sugars is not None and c_added_sugars < t_added_sugars:
            reasons.append(f"Lower added sugar ({c_added_sugars}g vs {t_added_sugars}g)")
        if c_sat is not None and t_sat is not None and c_sat < t_sat - 0.5:
            reasons.append(f"Lower saturated fat ({c_sat}g vs {t_sat}g)")
        if c_sodium is not None and t_sodium is not None and c_sodium < t_sodium - 30.0:
            reasons.append(f"Lower sodium ({c_sodium}mg vs {t_sodium}mg)")
        if c_fibre is not None and t_fibre is not None and c_fibre > t_fibre:
            reasons.append(f"Higher fibre ({c_fibre}g vs {t_fibre}g)")
        if c_protein is not None and t_protein is not None and c_protein > t_protein:
            reasons.append(f"Higher protein ({c_protein}g vs {t_protein}g)")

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
                    "metrics": {
                        key: (entry or {}).get("value")
                        for key, entry in c_nutr.items()
                    },
                    "ingredients_text": cand.get("ingredients_text"),
                    "allergens": [
                        a.get("name")
                        for a in (cand.get("explicit_allergens") or [])
                        if a.get("name")
                    ],
                    "family_suitability": family_suitability,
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
