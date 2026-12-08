"""Manual product entry, user corrections, fair product comparison, and real alternatives."""

from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import DataStatus, NutritionCorrection, Product, ProductNutritionFact, User, UserRole
from app.ml.nutrition_parser import CORE_NUTRIENT_SPECS
from app.services.openfoodfacts import db_product_to_dict, search_products


def save_manual_product(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Persist a manually entered food product and return enriched analysis."""
    basis = payload.get("nutrition_basis") or "per_100g"
    product = Product(
        barcode=payload.get("barcode"),
        name=payload["name"],
        brand=payload.get("brand"),
        variant=payload.get("variant"),
        category=payload.get("category"),
        quantity_text=payload.get("quantity_text"),
        nutrition_basis=basis,
        serving_size_g=payload.get("serving_size_g"),
        ingredients_raw=payload.get("ingredients_text"),
        source_primary="manual_entry",
        verification_status="user_submitted",
    )
    db.add(product)
    db.flush()

    nutrients_input = payload.get("nutrients") or {}
    for key, (default_unit, _) in CORE_NUTRIENT_SPECS.items():
        val = nutrients_input.get(key)
        fact = ProductNutritionFact(
            product_id=product.id,
            nutrient_key=key,
            value=val,
            unit=default_unit,
            basis=basis,
            status=DataStatus.VERIFIED if val is not None else DataStatus.UNAVAILABLE,
            source="manual_entry",
            confidence=1.0 if val is not None else None,
        )
        db.add(fact)

    db.commit()
    db.refresh(product)
    loaded = db.scalar(
        select(Product).options(selectinload(Product.nutrition_facts)).where(Product.id == product.id)
    )
    return db_product_to_dict(loaded, cache_hit=False)


def _get_or_create_anonymous_contributor(db: Session) -> uuid.UUID:
    """Fallback system contributor until Phase 5 customer auth attaches real user IDs."""
    user = db.scalar(select(User).where(User.email == "contributor@smartfood.local"))
    if user is None:
        user = User(
            role=UserRole.CUSTOMER,
            name="Community Contributor",
            email="contributor@smartfood.local",
            phone="0000000000",
            password_hash="disabled-system-placeholder",
            is_active=False,
        )
        db.add(user)
        db.flush()
    return user.id


def submit_product_correction(
    db: Session,
    product_id: uuid.UUID,
    field_name: str,
    new_value: str,
    reason: str | None = None,
    user_id: uuid.UUID | None = None,
    apply_immediately: bool = False,
) -> NutritionCorrection:
    """Record a nutrition or metadata correction on a product with full auditability."""
    product = db.scalar(
        select(Product).options(selectinload(Product.nutrition_facts)).where(Product.id == product_id)
    )
    if product is None:
        raise LookupError(f"Product '{product_id}' not found.")

    old_value: str | None = None
    if field_name in ("name", "brand", "variant", "category", "quantity_text", "ingredients_raw"):
        old_val = getattr(product, field_name)
        old_value = str(old_val) if old_val is not None else None
        if apply_immediately:
            setattr(product, field_name, new_value)
    else:
        fact = next((f for f in product.nutrition_facts if f.nutrient_key == field_name), None)
        old_value = str(fact.value) if fact and fact.value is not None else None
        if apply_immediately:
            num_val = float(new_value)
            if num_val < 0:
                raise ValueError("Corrected nutrient value cannot be negative.")
            if fact is None:
                unit = CORE_NUTRIENT_SPECS.get(field_name, ("g", []))[0]
                fact = ProductNutritionFact(
                    product_id=product.id,
                    nutrient_key=field_name,
                    value=num_val,
                    unit=unit,
                    basis=product.nutrition_basis,
                    status=DataStatus.VERIFIED,
                    source="user_correction",
                    confidence=1.0,
                )
                db.add(fact)
            else:
                fact.value = num_val
                fact.status = DataStatus.VERIFIED
                fact.source = "user_correction"
                fact.confidence = 1.0

    actor_id = user_id or _get_or_create_anonymous_contributor(db)
    correction = NutritionCorrection(
        product_id=product.id,
        submitted_by_user_id=actor_id,
        field_name=field_name,
        old_value=old_value,
        new_value=new_value,
        status="approved" if apply_immediately else "pending",
        reason=reason,
        reviewed_at=datetime.now(timezone.utc) if apply_immediately else None,
    )
    db.add(correction)
    db.commit()
    db.refresh(correction)
    return correction


def list_product_corrections(db: Session, product_id: uuid.UUID) -> list[NutritionCorrection]:
    """List submitted/approved corrections for a product newest-first."""
    return list(
        db.scalars(
            select(NutritionCorrection)
            .where(NutritionCorrection.product_id == product_id)
            .order_by(NutritionCorrection.created_at.desc())
        ).all()
    )


def get_product_by_id(db: Session, product_id: uuid.UUID) -> dict[str, Any] | None:
    """Fetch a cached or manual product by UUID."""
    prod = db.scalar(
        select(Product).options(selectinload(Product.nutrition_facts)).where(Product.id == product_id)
    )
    if prod is None:
        return None
    return db_product_to_dict(prod, cache_hit=True)


def compare_products_fairly(products: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare 2-4 products across nutrients/additives/NOVA/grade, refusing unfair ranking on incompatible data."""
    if len(products) < 2:
        raise ValueError("At least 2 products are required for comparison.")

    bases = {p.get("nutrition_basis") or (p.get("nutrition") or {}).get("basis_detected") for p in products}
    completeness_scores = [
        (p.get("nutrition") or {}).get("completeness_ratio", 0.0) for p in products
    ]

    refusal_reasons: list[str] = []
    if len(bases) > 1:
        refusal_reasons.append(
            f"Incompatible nutrition bases ({', '.join(sorted(str(b) for b in bases))}); cannot fairly rank per-serving against per-100g/100ml."
        )
    if any(score < 0.35 for score in completeness_scores):
        refusal_reasons.append(
            "One or more products lack sufficient nutrition data (< 35% completeness) for a fair comparison."
        )

    comparison_rows: list[dict[str, Any]] = []
    grade_points = {"A": 5, "B": 4, "C": 3, "D": 2, "E": 1}

    for prod in products:
        nutr = (prod.get("nutrition") or {}).get("nutrients") or {}
        nova = ((prod.get("ml_predictions") or {}).get("nova") or {}).get("nova_class")
        grade = ((prod.get("ml_predictions") or {}).get("nutrition_grade") or {}).get("grade")

        def val(k: str) -> float | None:
            return (nutr.get(k) or {}).get("value")

        sugars = val("total_sugars_g")
        sat_fat = val("saturated_fat_g")
        sodium = val("sodium_mg")
        fibre = val("fibre_g")
        protein = val("protein_g")

        # Heuristic screening score only computed when comparable
        score = None
        if not refusal_reasons:
            score = 50.0
            if grade in grade_points:
                score += grade_points[grade] * 8.0
            if nova in (1, 2, 3, 4):
                score += (5 - nova) * 5.0
            if sugars is not None:
                score -= min(sugars, 50.0) * 0.6
            if sat_fat is not None:
                score -= min(sat_fat, 30.0) * 0.8
            if sodium is not None:
                score -= min(sodium / 100.0, 20.0) * 0.7
            if fibre is not None:
                score += min(fibre, 15.0) * 1.2
            if protein is not None:
                score += min(protein, 30.0) * 0.5
            score = round(score, 2)

        comparison_rows.append(
            {
                "name": prod.get("name"),
                "brand": prod.get("brand"),
                "barcode": prod.get("barcode"),
                "nutrition_basis": prod.get("nutrition_basis"),
                "completeness_ratio": (prod.get("nutrition") or {}).get("completeness_ratio"),
                "metrics": {
                    "energy_kcal": val("energy_kcal"),
                    "total_sugars_g": sugars,
                    "added_sugars_g": val("added_sugars_g"),
                    "total_fat_g": val("total_fat_g"),
                    "saturated_fat_g": sat_fat,
                    "trans_fat_g": val("trans_fat_g"),
                    "sodium_mg": sodium,
                    "protein_g": protein,
                    "fibre_g": fibre,
                },
                "additives_count": len(prod.get("additives_detected") or []),
                "explicit_allergens": [a["name"] for a in (prod.get("explicit_allergens") or [])],
                "nova_class": nova,
                "nutrition_grade": grade,
                "screening_score": score,
            }
        )

    ranking_status = "ranked"
    recommended_pick = None
    if refusal_reasons:
        ranking_status = "refused_incompatible_or_incomplete"
    else:
        ranked = sorted(comparison_rows, key=lambda r: r["screening_score"] or -999, reverse=True)
        comparison_rows = ranked
        recommended_pick = ranked[0]["name"]

    return {
        "ranking_status": ranking_status,
        "refusal_reasons": refusal_reasons,
        "recommended_relative_choice": recommended_pick,
        "products": comparison_rows,
        "disclaimer": "Comparison reflects available label data and prototype screening metrics, not medical advice.",
    }


def find_healthier_alternatives(
    db: Session,
    target_product: dict[str, Any],
    limit: int = 5,
    include_live_off: bool = True,
) -> dict[str, Any]:
    """Retrieve real comparable healthier alternatives in the same category (never invented)."""
    category = target_product.get("category")
    target_basis = target_product.get("nutrition_basis") or "per_100g"
    target_barcode = target_product.get("barcode")
    target_nutr = (target_product.get("nutrition") or {}).get("nutrients") or {}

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
        page_size=20,
        include_live_off=include_live_off,
    )

    grade_rank = {"A": 1, "B": 2, "C": 3, "D": 4, "E": 5}
    t_grade = ((target_product.get("ml_predictions") or {}).get("nutrition_grade") or {}).get("grade")
    t_sugars = (target_nutr.get("total_sugars_g") or {}).get("value")
    t_sat = (target_nutr.get("saturated_fat_g") or {}).get("value")
    t_sodium = (target_nutr.get("sodium_mg") or {}).get("value")

    better: list[dict[str, Any]] = []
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

        c_nutr = (cand.get("nutrition") or {}).get("nutrients") or {}
        c_grade = ((cand.get("ml_predictions") or {}).get("nutrition_grade") or {}).get("grade")
        c_sugars = (c_nutr.get("total_sugars_g") or {}).get("value")
        c_sat = (c_nutr.get("saturated_fat_g") or {}).get("value")
        c_sodium = (c_nutr.get("sodium_mg") or {}).get("value")

        reasons: list[str] = []
        if c_grade and t_grade and grade_rank.get(c_grade, 9) < grade_rank.get(t_grade, 9):
            reasons.append(f"Higher estimated nutritional grade ({c_grade} vs {t_grade})")
        if c_sugars is not None and t_sugars is not None and c_sugars < t_sugars - 1.0:
            reasons.append(f"Lower sugars ({c_sugars}g vs {t_sugars}g)")
        if c_sat is not None and t_sat is not None and c_sat < t_sat - 0.5:
            reasons.append(f"Lower saturated fat ({c_sat}g vs {t_sat}g)")
        if c_sodium is not None and t_sodium is not None and c_sodium < t_sodium - 30.0:
            reasons.append(f"Lower sodium ({c_sodium}mg vs {t_sodium}mg)")

        if reasons:
            better.append(
                {
                    "barcode": cand.get("barcode"),
                    "name": cand.get("name"),
                    "brand": cand.get("brand"),
                    "category": cand.get("category"),
                    "nutrition_basis": cand.get("nutrition_basis"),
                    "nutrition_grade": c_grade,
                    "nova_class": ((cand.get("ml_predictions") or {}).get("nova") or {}).get("nova_class"),
                    "reasons": reasons,
                    "source": (cand.get("source_metadata") or {}).get("source"),
                }
            )

    return {
        "status": "found" if better else "none_found",
        "category": category,
        "alternatives": better[:limit],
        "warning": candidates_resp.get("warning"),
        "note": "Alternatives come strictly from real cached or Open Food Facts category records; prices and store availability are not invented.",
    }
