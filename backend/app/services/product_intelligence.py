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


_COMPARISON_NUTRIENTS = {
    "energy_kcal": ("Energy", "kcal"),
    "carbs_g": ("Carbohydrates", "g"),
    "total_sugars_g": ("Total sugar", "g"),
    "added_sugars_g": ("Added sugar", "g"),
    "total_fat_g": ("Total fat", "g"),
    "saturated_fat_g": ("Saturated fat", "g"),
    "trans_fat_g": ("Trans fat", "g"),
    "protein_g": ("Protein", "g"),
    "fibre_g": ("Fibre", "g"),
    "sodium_mg": ("Sodium", "mg"),
    "salt_g": ("Salt", "g"),
}


def _measured_value(product: dict[str, Any], key: str) -> tuple[float | None, str | None]:
    entry = ((product.get("nutrition") or {}).get("nutrients") or {}).get(key) or {}
    value = entry.get("value")
    return (float(value) if isinstance(value, (int, float)) else None, entry.get("unit"))


def _dominates(left: dict[str, Any], right: dict[str, Any]) -> bool:
    """Return true only when measured criteria support a clear, non-trade-off choice."""
    better = False
    worse = False
    for key in ("total_sugars_g", "added_sugars_g", "saturated_fat_g", "trans_fat_g", "sodium_mg", "salt_g"):
        left_value, left_unit = _measured_value(left, key)
        right_value, right_unit = _measured_value(right, key)
        if left_value is None or right_value is None or left_unit != right_unit:
            continue
        better |= left_value < right_value
        worse |= left_value > right_value
    for key in ("fibre_g", "protein_g"):
        left_value, left_unit = _measured_value(left, key)
        right_value, right_unit = _measured_value(right, key)
        if left_value is None or right_value is None or left_unit != right_unit:
            continue
        better |= left_value > right_value
        worse |= left_value < right_value

    left_ml = left.get("ml_predictions") or {}
    right_ml = right.get("ml_predictions") or {}
    left_grade = ((left_ml.get("nutrition_grade") or {}).get("grade") or "").upper()
    right_grade = ((right_ml.get("nutrition_grade") or {}).get("grade") or "").upper()
    grade_order = {"A": 5, "B": 4, "C": 3, "D": 2, "E": 1}
    if left_grade in grade_order and right_grade in grade_order and left_grade != right_grade:
        better |= grade_order[left_grade] > grade_order[right_grade]
        worse |= grade_order[left_grade] < grade_order[right_grade]

    left_nova = ((left_ml.get("nova") or {}).get("nova_class"))
    right_nova = ((right_ml.get("nova") or {}).get("nova_class"))
    if isinstance(left_nova, int) and isinstance(right_nova, int) and left_nova != right_nova:
        better |= left_nova < right_nova
        worse |= left_nova > right_nova
    return better and not worse


def compare_products_fairly(products: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare real label data and refuse to name a winner when the evidence is incomplete or mixed."""
    if len(products) < 2:
        raise ValueError("At least 2 products are required for comparison.")

    bases = {
        p.get("nutrition_basis") or (p.get("nutrition") or {}).get("basis_detected")
        for p in products
    }
    completeness_scores = [(p.get("nutrition") or {}).get("completeness_ratio", 0.0) for p in products]

    refusal_reasons: list[str] = []
    if len(bases) > 1:
        refusal_reasons.append(
            f"Incompatible nutrition bases ({', '.join(sorted(str(b) for b in bases))}); cannot fairly rank per-serving against per-100g/100ml."
        )
    if any(score < 0.35 for score in completeness_scores):
        refusal_reasons.append(
            "One or more products lack sufficient nutrition data (< 35% completeness) for a fair comparison."
        )

    rows: list[dict[str, Any]] = []
    for product in products:
        nutrition = product.get("nutrition") or {}
        nutrient_entries = nutrition.get("nutrients") or {}
        ml = product.get("ml_predictions") or {}
        additives = product.get("additives_detected") or []
        explicit_allergens = product.get("explicit_allergens") or []
        precautionary_allergens = product.get("precautionary_allergens") or []
        metrics = {
            key: (entry or {}).get("value")
            for key, entry in nutrient_entries.items()
            if key in _COMPARISON_NUTRIENTS
        }
        metrics = {key: metrics.get(key) for key in _COMPARISON_NUTRIENTS}
        rows.append(
            {
                "product_id": product.get("product_id"),
                "name": product.get("name") or product.get("product_name") or "Product",
                "brand": product.get("brand"),
                "barcode": product.get("barcode"),
                "category": product.get("category"),
                "nutrition_basis": nutrition.get("basis_detected") or product.get("nutrition_basis"),
                "completeness_ratio": nutrition.get("completeness_ratio"),
                "metrics": metrics,
                "metric_units": {
                    key: (nutrient_entries.get(key) or {}).get("unit") or unit
                    for key, (_, unit) in _COMPARISON_NUTRIENTS.items()
                },
                "nutrient_statuses": {
                    key: (nutrient_entries.get(key) or {}).get("status") or "unavailable"
                    for key in _COMPARISON_NUTRIENTS
                },
                "ingredients_text": product.get("ingredients_text"),
                "additives": additives,
                "additives_count": len(additives),
                "explicit_allergens": [a.get("name") for a in explicit_allergens if a.get("name")],
                "precautionary_allergens": [a.get("name") for a in precautionary_allergens if a.get("name")],
                "sources": product.get("source_metadata") or {},
                "nova_class": ((ml.get("nova") or {}).get("nova_class")),
                "nutrition_grade": ((ml.get("nutrition_grade") or {}).get("grade")),
            }
        )

    ranking_status = "ranked"
    recommended_pick = None
    conclusion = "No single product clearly dominates across the available measurements; consider the displayed trade-offs."
    if refusal_reasons:
        ranking_status = "refused_incompatible_or_incomplete"
        conclusion = "A winner cannot be selected because the nutrition bases differ or required information is incomplete."
    else:
        winners = [
            product for index, product in enumerate(products)
            if all(index == other_index or _dominates(product, other) for other_index, other in enumerate(products))
        ]
        if len(winners) == 1:
            recommended_pick = winners[0].get("name") or winners[0].get("product_name") or "Product"
            conclusion = (
                f"{recommended_pick} is better on the available comparable measures without a measured trade-off. "
                "This is a label-data comparison, not a medical assessment."
            )

    differences: list[dict[str, Any]] = []
    if len(products) == 2 and not refusal_reasons:
        for key, (label, default_unit) in _COMPARISON_NUTRIENTS.items():
            first, first_unit = _measured_value(products[0], key)
            second, second_unit = _measured_value(products[1], key)
            if first is None or second is None or first_unit != second_unit:
                continue
            differences.append(
                {
                    "nutrient": key,
                    "label": label,
                    "unit": first_unit or default_unit,
                    "first_minus_second": round(first - second, 3),
                }
            )

    return {
        "ranking_status": ranking_status,
        "refusal_reasons": refusal_reasons,
        "recommended_relative_choice": recommended_pick,
        "conclusion": conclusion,
        "nutrient_differences": differences,
        "products": rows,
        "disclaimer": "Only recorded label values are compared. Estimated NOVA and nutrition grades are model outputs, not certifications.",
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
