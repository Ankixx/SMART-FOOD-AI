"""Open Food Facts API client, structured extraction, DB caching, and retry/rate-limit handling."""

from datetime import datetime, timedelta, timezone
import json
import re
import time
from typing import Any

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.db.base import utcnow
from app.db.models import DataStatus, Product, ProductNutritionFact
from app.ml.knowledge_base import analyze_ingredients_and_allergens
from app.ml.model_registry import predict_nova, predict_nutrition_grade
from app.ml.nutrition_parser import CORE_NUTRIENT_SPECS

_CACHE_TTL_HOURS = 24
_IN_MEMORY_BARCODE_CACHE: dict[str, tuple[datetime, dict[str, Any]]] = {}

# Map Open Food Facts nutriment prefixes to canonical SmartFood AI nutrient keys
_OFF_NUTRIENT_MAP: list[tuple[str, str, str, float]] = [
    # (canonical_key, off_base_key, target_unit, scale_from_off_100g)
    ("energy_kcal", "energy-kcal", "kcal", 1.0),
    ("protein_g", "proteins", "g", 1.0),
    ("carbs_g", "carbohydrates", "g", 1.0),
    ("total_sugars_g", "sugars", "g", 1.0),
    ("added_sugars_g", "added-sugars", "g", 1.0),
    ("total_fat_g", "fat", "g", 1.0),
    ("saturated_fat_g", "saturated-fat", "g", 1.0),
    ("trans_fat_g", "trans-fat", "g", 1.0),
    ("fibre_g", "fiber", "g", 1.0),
    ("cholesterol_mg", "cholesterol", "mg", 1000.0),  # OFF stores cholesterol in g/100g
    ("sodium_mg", "sodium", "mg", 1000.0),  # OFF stores sodium in g/100g
    ("salt_g", "salt", "g", 1.0),
]


class OpenFoodFactsError(Exception):
    """Raised when Open Food Facts cannot be reached after bounded retries."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def clear_memory_cache() -> None:
    _IN_MEMORY_BARCODE_CACHE.clear()


def _parse_serving_size_grams(serving_text: str | None, off_quantity: Any) -> float | None:
    if off_quantity is not None:
        try:
            val = float(off_quantity)
            if val > 0:
                return round(val, 2)
        except (TypeError, ValueError):
            pass
    if serving_text:
        m = re.search(r"(\d+(?:\.\d+)?)\s*(g|ml)\b", serving_text, flags=re.IGNORECASE)
        if m:
            return round(float(m.group(1)), 2)
    return None


def _identify_variant(raw_prod: dict[str, Any]) -> str | None:
    parts: list[str] = []
    generic = (raw_prod.get("generic_name") or "").strip()
    quantity = (raw_prod.get("quantity") or "").strip()
    packaging = (raw_prod.get("packaging") or "").strip()
    name = (raw_prod.get("product_name") or "").strip()

    for cue in ("sugar free", "zero sugar", "diet", "light", "low fat", "salted", "unsalted", "masala", "classic", "chocolate"):
        if cue in name.lower() and cue not in parts:
            parts.append(cue.title())
    if quantity:
        parts.append(quantity)
    elif generic and generic.lower() != name.lower():
        parts.append(generic[:60])
    elif packaging:
        parts.append(packaging.split(",")[0].strip()[:40])
    return " | ".join(parts) if parts else None


def _extract_off_nutrients(raw_prod: dict[str, Any]) -> tuple[str, float | None, dict[str, dict[str, Any]], list[str]]:
    nutriments = raw_prod.get("nutriments") or {}
    raw_basis = str(raw_prod.get("nutrition_data_per") or "100g").lower()
    quantity_str = str(raw_prod.get("quantity") or "").lower()

    if "100ml" in raw_basis or (
        "ml" in quantity_str and "g" not in quantity_str.replace("mg", "")
    ):
        basis = "per_100ml"
        suffix = "_100g"  # OFF stores per-100ml values under *_100g keys as well
    elif "serving" in raw_basis and not any(f"{k}_100g" in nutriments for _, k, _, _ in _OFF_NUTRIENT_MAP):
        basis = "per_serving"
        suffix = "_serving"
    else:
        basis = "per_100g"
        suffix = "_100g"

    serving_g = _parse_serving_size_grams(
        raw_prod.get("serving_size"), raw_prod.get("serving_quantity")
    )

    nutrients: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []

    for canonical_key, off_key, unit, scale in _OFF_NUTRIENT_MAP:
        raw_val = nutriments.get(f"{off_key}{suffix}")
        if raw_val is None and suffix == "_100g":
            raw_val = nutriments.get(f"{off_key}_value") if raw_prod.get("nutrition_data_per") == "100g" else None

        if raw_val is None or raw_val == "":
            nutrients[canonical_key] = {
                "value": None,
                "unit": unit,
                "basis": basis,
                "status": DataStatus.UNAVAILABLE.value,
                "source": "open_food_facts",
                "confidence": None,
                "warning": None,
            }
            continue

        try:
            num = float(raw_val) * scale
        except (TypeError, ValueError):
            nutrients[canonical_key] = {
                "value": None,
                "unit": unit,
                "basis": basis,
                "status": DataStatus.UNAVAILABLE.value,
                "source": "open_food_facts",
                "confidence": None,
                "warning": f"Non-numeric OFF value '{raw_val}' ignored.",
            }
            continue

        if num < 0:
            nutrients[canonical_key] = {
                "value": None,
                "unit": unit,
                "basis": basis,
                "status": DataStatus.UNAVAILABLE.value,
                "source": "open_food_facts",
                "confidence": None,
                "warning": f"Negative OFF value ({num}) rejected.",
            }
            continue

        nutrients[canonical_key] = {
            "value": round(num, 3),
            "unit": unit,
            "basis": basis,
            "status": DataStatus.VERIFIED.value,
            "source": "open_food_facts",
            "confidence": 0.9,
            "warning": None,
        }

    # If energy_kcal is unavailable but Open Food Facts provides energy in kJ, convert explicitly
    if nutrients["energy_kcal"]["value"] is None:
        kj_val = nutriments.get(f"energy-kj{suffix}") or nutriments.get(f"energy{suffix}")
        if kj_val is not None and kj_val != "":
            try:
                kj_num = float(kj_val)
                if kj_num >= 0:
                    nutrients["energy_kcal"] = {
                        "value": round(kj_num / 4.184, 2),
                        "unit": "kcal",
                        "basis": basis,
                        "status": DataStatus.CALCULATED.value,
                        "source": "calculated_from_off_kj",
                        "confidence": 0.9,
                        "warning": f"Converted from Open Food Facts {kj_num} kJ (factor 4.184).",
                    }
            except (TypeError, ValueError):
                pass

    # Explicit derived calculations only when one half of sodium/salt is missing
    sodium = nutrients["sodium_mg"]
    salt = nutrients["salt_g"]
    if sodium["value"] is not None and salt["value"] is None:
        nutrients["salt_g"] = {
            "value": round((sodium["value"] / 1000.0) * 2.5, 3),
            "unit": "g",
            "basis": basis,
            "status": DataStatus.CALCULATED.value,
            "source": "calculated_from_off_sodium",
            "confidence": 0.9,
            "warning": "Calculated from Open Food Facts sodium (salt = sodium * 2.5).",
        }
    elif salt["value"] is not None and sodium["value"] is None:
        nutrients["sodium_mg"] = {
            "value": round((salt["value"] / 2.5) * 1000.0, 1),
            "unit": "mg",
            "basis": basis,
            "status": DataStatus.CALCULATED.value,
            "source": "calculated_from_off_salt",
            "confidence": 0.9,
            "warning": "Calculated from Open Food Facts salt (sodium = salt * 400).",
        }

    # Missing nutrition warnings for critical screening nutrients
    critical_keys = ("energy_kcal", "total_sugars_g", "saturated_fat_g", "sodium_mg")
    missing_critical = [k for k in critical_keys if nutrients[k]["value"] is None]
    if missing_critical:
        warnings.append(
            f"Missing key Open Food Facts nutrition fields ({', '.join(missing_critical)}); preserved as unavailable (null)."
        )

    available = sum(1 for v in nutrients.values() if v["value"] is not None)
    if available == 0:
        warnings.append("No nutrition facts recorded in Open Food Facts for this product; scan nutrition table to complete.")

    return basis, serving_g, nutrients, warnings


def normalize_off_product(raw_prod: dict[str, Any], retrieved_at: datetime | None = None) -> dict[str, Any]:
    """Normalize a raw Open Food Facts product payload into SmartFood AI's canonical structure."""
    now = retrieved_at or datetime.now(timezone.utc)
    barcode = str(raw_prod.get("code") or "").strip() or None
    name = str(raw_prod.get("product_name") or "").strip() or "Unnamed Product"
    brand = str(raw_prod.get("brands") or "").strip() or None
    quantity_text = str(raw_prod.get("quantity") or "").strip() or None
    variant = _identify_variant(raw_prod)

    categories_raw = raw_prod.get("categories_tags") or []
    category = None
    if categories_raw:
        category = str(categories_raw[-1]).replace("en:", "").replace("-", " ").title()

    ingredients_text = str(raw_prod.get("ingredients_text") or "").strip()
    off_allergen_tags = [
        str(t).replace("en:", "").replace("-", " ") for t in (raw_prod.get("allergens_tags") or [])
    ]
    off_traces_tags = [
        str(t).replace("en:", "").replace("-", " ") for t in (raw_prod.get("traces_tags") or [])
    ]
    off_additives_tags = [
        str(t).replace("en:", "").upper() for t in (raw_prod.get("additives_tags") or [])
    ]

    # Combine ingredients text + OFF structured allergen/additive tags for complete enrichment
    enriched_text_parts = [ingredients_text]
    if off_additives_tags:
        enriched_text_parts.append("Additives: " + ", ".join(off_additives_tags))
    if off_allergen_tags:
        enriched_text_parts.append("Contains: " + ", ".join(off_allergen_tags))
    if off_traces_tags:
        enriched_text_parts.append("May contain: " + ", ".join(off_traces_tags))

    kb_res = analyze_ingredients_and_allergens("\n".join(p for p in enriched_text_parts if p))

    basis, serving_g, nutrients, nutrition_warnings = _extract_off_nutrients(raw_prod)
    completeness = round(
        sum(1 for m in nutrients.values() if m["value"] is not None) / len(CORE_NUTRIENT_SPECS),
        3,
    )

    if not ingredients_text:
        nutrition_warnings.append("Ingredients list is missing in Open Food Facts; scan ingredients label to verify.")

    nova_ml = predict_nova(ingredients_text)
    grade_ml = predict_nutrition_grade(nutrients, basis=basis)

    off_nova = raw_prod.get("nova_group")
    off_grade = str(raw_prod.get("nutriscore_grade") or "").strip().upper() or None
    if off_grade not in ("A", "B", "C", "D", "E"):
        off_grade = None

    images = {
        "front": raw_prod.get("image_front_url") or raw_prod.get("image_url"),
        "ingredients": raw_prod.get("image_ingredients_url"),
        "nutrition": raw_prod.get("image_nutrition_url"),
    }

    return {
        "barcode": barcode,
        "name": name,
        "brand": brand,
        "variant": variant,
        "category": category,
        "categories_tags": categories_raw,
        "quantity_text": quantity_text,
        "serving_size_text": raw_prod.get("serving_size"),
        "serving_size_g": serving_g,
        "nutrition_basis": basis,
        "images": images,
        "ingredients_text": ingredients_text or None,
        "ingredients_extracted": kb_res.ingredients_extracted,
        "matched_ingredients": kb_res.matched_ingredients,
        "additives_detected": kb_res.additives_detected,
        "explicit_allergens": kb_res.explicit_allergens,
        "precautionary_allergens": kb_res.precautionary_allergens,
        "dietary_screening": kb_res.dietary_screening,
        "nutrition": {
            "basis_detected": basis,
            "serving_size_g": serving_g,
            "completeness_ratio": completeness,
            "warnings": nutrition_warnings,
            "nutrients": nutrients,
        },
        "ml_predictions": {
            "nova": nova_ml,
            "nutrition_grade": grade_ml,
            "open_food_facts_reported": {
                "nova_group": int(off_nova) if off_nova in (1, 2, 3, 4, "1", "2", "3", "4") else None,
                "nutriscore_grade": off_grade,
            },
        },
        "source_metadata": {
            "source": "open_food_facts",
            "license": "ODbL v1.0",
            "retrieved_at_utc": now.isoformat(),
            "cache_hit": False,
        },
    }


def _request_with_retry(
    url: str,
    params: dict[str, Any] | None = None,
    max_attempts: int = 3,
    timeout_s: float = 12.0,
) -> dict[str, Any]:
    settings = get_settings()
    headers = {"User-Agent": settings.open_food_facts_user_agent}
    last_exc: Exception | None = None
    with httpx.Client(timeout=timeout_s, headers=headers) as client:
        for attempt in range(max_attempts):
            try:
                resp = client.get(url, params=params)
                if resp.status_code == 404:
                    return {"status": 0, "product": None}
                if resp.status_code in (429, 502, 503, 504):
                    time.sleep(0.8 * (2**attempt))
                    continue
                resp.raise_for_status()
                return resp.json()
            except httpx.TimeoutException as exc:
                last_exc = exc
                if attempt < max_attempts - 1:
                    time.sleep(0.6 * (2**attempt))
            except httpx.HTTPStatusError as exc:
                raise OpenFoodFactsError(
                    f"Open Food Facts returned HTTP {exc.response.status_code}.",
                    status_code=exc.response.status_code,
                ) from exc
            except httpx.RequestError as exc:
                last_exc = exc
                if attempt < max_attempts - 1:
                    time.sleep(0.6 * (2**attempt))
    raise OpenFoodFactsError(f"Open Food Facts request failed after {max_attempts} attempts: {last_exc}")


def cache_product_in_db(db: Session, normalized: dict[str, Any]) -> Product:
    """Persist or refresh a normalized product and its nutrient facts in PostgreSQL/SQLite."""
    barcode = normalized.get("barcode")
    existing: Product | None = None
    if barcode:
        existing = db.scalar(
            select(Product)
            .options(selectinload(Product.nutrition_facts))
            .where(Product.barcode == barcode)
        )

    if existing is None:
        existing = Product(
            barcode=barcode,
            name=normalized["name"],
            brand=normalized.get("brand"),
            variant=normalized.get("variant"),
            category=normalized.get("category"),
            quantity_text=normalized.get("quantity_text"),
            nutrition_basis=normalized.get("nutrition_basis") or "per_100g",
            serving_size_g=normalized.get("serving_size_g"),
            ingredients_raw=normalized.get("ingredients_text"),
            source_primary=normalized["source_metadata"]["source"],
            verification_status="verified" if normalized["source_metadata"]["source"] == "open_food_facts" else "provisional",
        )
        db.add(existing)
        db.flush()
    else:
        existing.name = normalized["name"]
        existing.brand = normalized.get("brand")
        existing.variant = normalized.get("variant")
        existing.category = normalized.get("category")
        existing.quantity_text = normalized.get("quantity_text")
        existing.nutrition_basis = normalized.get("nutrition_basis") or "per_100g"
        existing.serving_size_g = normalized.get("serving_size_g")
        existing.ingredients_raw = normalized.get("ingredients_text")
        existing.source_primary = normalized["source_metadata"]["source"]
        existing.updated_at = utcnow()

    existing_facts = {(f.nutrient_key, f.basis): f for f in existing.nutrition_facts}
    nutrients_map = normalized["nutrition"]["nutrients"]
    for key, info in nutrients_map.items():
        basis = info["basis"]
        status_enum = DataStatus(info["status"])
        fact = existing_facts.get((key, basis))
        if fact is None:
            fact = ProductNutritionFact(
                product_id=existing.id,
                nutrient_key=key,
                value=info["value"],
                unit=info["unit"],
                basis=basis,
                status=status_enum,
                source=info["source"],
                confidence=info.get("confidence"),
            )
            db.add(fact)
        else:
            fact.value = info["value"]
            fact.unit = info["unit"]
            fact.status = status_enum
            fact.source = info["source"]
            fact.confidence = info.get("confidence")

    db.commit()
    db.refresh(existing)
    return existing


def db_product_to_dict(product: Product, cache_hit: bool = True) -> dict[str, Any]:
    """Serialize a cached ORM Product back into the canonical product intelligence dictionary."""
    ingredients_text = product.ingredients_raw or ""
    kb_res = analyze_ingredients_and_allergens(ingredients_text)

    nutrients: dict[str, dict[str, Any]] = {}
    for key, (default_unit, _) in CORE_NUTRIENT_SPECS.items():
        nutrients[key] = {
            "value": None,
            "unit": default_unit,
            "basis": product.nutrition_basis,
            "status": DataStatus.UNAVAILABLE.value,
            "source": product.source_primary,
            "confidence": None,
            "warning": None,
        }

    for fact in product.nutrition_facts:
        nutrients[fact.nutrient_key] = {
            "value": float(fact.value) if fact.value is not None else None,
            "unit": fact.unit,
            "basis": fact.basis,
            "status": fact.status.value,
            "source": fact.source,
            "confidence": fact.confidence,
            "warning": None,
        }

    completeness = round(
        sum(1 for m in nutrients.values() if m["value"] is not None) / len(CORE_NUTRIENT_SPECS),
        3,
    )
    warnings: list[str] = []
    missing_critical = [k for k in ("energy_kcal", "total_sugars_g", "saturated_fat_g", "sodium_mg") if nutrients[k]["value"] is None]
    if missing_critical:
        warnings.append(f"Missing nutrition fields ({', '.join(missing_critical)}); preserved as unavailable (null).")
    if not ingredients_text:
        warnings.append("Ingredients text is unavailable in cached record.")

    nova_ml = predict_nova(ingredients_text)
    grade_ml = predict_nutrition_grade(nutrients, basis=product.nutrition_basis)

    return {
        "product_id": str(product.id),
        "barcode": product.barcode,
        "name": product.name,
        "brand": product.brand,
        "variant": product.variant,
        "category": product.category,
        "categories_tags": [],
        "quantity_text": product.quantity_text,
        "serving_size_text": f"{product.serving_size_g} g" if product.serving_size_g else None,
        "serving_size_g": product.serving_size_g,
        "nutrition_basis": product.nutrition_basis,
        "images": {"front": None, "ingredients": None, "nutrition": None},
        "ingredients_text": ingredients_text or None,
        "ingredients_extracted": kb_res.ingredients_extracted,
        "matched_ingredients": kb_res.matched_ingredients,
        "additives_detected": kb_res.additives_detected,
        "explicit_allergens": kb_res.explicit_allergens,
        "precautionary_allergens": kb_res.precautionary_allergens,
        "dietary_screening": kb_res.dietary_screening,
        "nutrition": {
            "basis_detected": product.nutrition_basis,
            "serving_size_g": product.serving_size_g,
            "completeness_ratio": completeness,
            "warnings": warnings,
            "nutrients": nutrients,
        },
        "ml_predictions": {
            "nova": nova_ml,
            "nutrition_grade": grade_ml,
            "open_food_facts_reported": {"nova_group": None, "nutriscore_grade": None},
        },
        "source_metadata": {
            "source": product.source_primary,
            "license": "ODbL v1.0" if product.source_primary == "open_food_facts" else "user_or_ocr",
            "retrieved_at_utc": product.updated_at.isoformat() if product.updated_at else datetime.now(timezone.utc).isoformat(),
            "cache_hit": cache_hit,
        },
    }


def lookup_product_by_barcode(
    db: Session,
    barcode: str,
    force_refresh: bool = False,
) -> dict[str, Any] | None:
    """Lookup barcode from cache (if fresh) or Open Food Facts API v2, caching result in DB."""
    now = datetime.now(timezone.utc)
    if not force_refresh and barcode in _IN_MEMORY_BARCODE_CACHE:
        cached_at, cached_payload = _IN_MEMORY_BARCODE_CACHE[barcode]
        if now - cached_at < timedelta(hours=_CACHE_TTL_HOURS):
            payload_copy = dict(cached_payload)
            payload_copy["source_metadata"] = {**cached_payload["source_metadata"], "cache_hit": True}
            return payload_copy

    db_prod = db.scalar(
        select(Product)
        .options(selectinload(Product.nutrition_facts))
        .where(Product.barcode == barcode)
    )
    if db_prod and not force_refresh:
        updated = db_prod.updated_at
        if updated and updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        if updated and (now - updated) < timedelta(hours=_CACHE_TTL_HOURS):
            result = db_product_to_dict(db_prod, cache_hit=True)
            _IN_MEMORY_BARCODE_CACHE[barcode] = (now, result)
            return result

    settings = get_settings()
    url = f"{settings.open_food_facts_base_url.rstrip('/')}/api/v2/product/{barcode}.json"
    raw_resp = _request_with_retry(url)
    if raw_resp.get("status") == 0 or not raw_resp.get("product"):
        return None

    normalized = normalize_off_product(raw_resp["product"], retrieved_at=now)
    normalized["barcode"] = barcode
    saved = cache_product_in_db(db, normalized)
    normalized["product_id"] = str(saved.id)
    _IN_MEMORY_BARCODE_CACHE[barcode] = (now, normalized)
    return normalized


def search_products(
    db: Session,
    query: str | None = None,
    brand: str | None = None,
    category: str | None = None,
    page: int = 1,
    page_size: int = 15,
    include_live_off: bool = True,
) -> dict[str, Any]:
    """Search local cached products and optionally Open Food Facts by name, brand, or category."""
    results: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    # 1. Local DB search first
    stmt = select(Product).options(selectinload(Product.nutrition_facts))
    if query:
        like_q = f"%{query.strip()}%"
        stmt = stmt.where(or_(Product.name.ilike(like_q), Product.brand.ilike(like_q)))
    if brand:
        stmt = stmt.where(Product.brand.ilike(f"%{brand.strip()}%"))
    if category:
        stmt = stmt.where(Product.category.ilike(f"%{category.strip()}%"))

    local_rows = db.scalars(stmt.limit(page_size)).all()
    for row in local_rows:
        item = db_product_to_dict(row, cache_hit=True)
        dedup_key = row.barcode or str(row.id)
        seen_keys.add(dedup_key)
        results.append(item)

    external_warning: str | None = None
    if include_live_off and (query or brand or category):
        settings = get_settings()
        params: dict[str, Any] = {
            "page": page,
            "page_size": page_size,
            "fields": "code,product_name,brands,generic_name,quantity,serving_size,serving_quantity,packaging,categories_tags,ingredients_text,additives_tags,allergens_tags,traces_tags,nova_group,nutriscore_grade,nutriments,nutrition_data_per,image_url,image_front_url,image_ingredients_url,image_nutrition_url",
        }
        if query:
            # Search-a-licious handles full text. Quote user text as a literal phrase.
            def quoted(term: str) -> str:
                return json.dumps(term.strip(), ensure_ascii=False)

            terms = [quoted(query)]
            if brand:
                terms.append("brands:" + quoted(brand))
            if category:
                slug = category.strip().lower().replace(" ", "-")
                terms.append("categories_tags:" + quoted(slug if ":" in slug else f"en:{slug}"))
            params["q"] = " ".join(terms)
            url = settings.open_food_facts_search_url
            result_key = "hits"
        else:
            if brand:
                params["brands_tags"] = brand.strip().lower().replace(" ", "-")
            if category:
                slug = category.strip().lower().replace(" ", "-")
                params["categories_tags"] = slug if ":" in slug else f"en:{slug}"
            url = f"{settings.open_food_facts_base_url.rstrip('/')}/api/v2/search"
            result_key = "products"
        try:
            payload = _request_with_retry(url, params=params, max_attempts=2, timeout_s=10.0)
            for prod in payload.get(result_key) or []:
                if isinstance(prod.get("brands"), list):
                    prod = {**prod, "brands": ", ".join(prod["brands"])}
                code = str(prod.get("code") or "").strip()
                if not prod.get("product_name"):
                    continue
                if code and code in seen_keys:
                    continue
                norm = normalize_off_product(prod)
                if code:
                    seen_keys.add(code)
                results.append(norm)
        except OpenFoodFactsError as exc:
            external_warning = f"Live Open Food Facts search unavailable ({exc}); showing cached matches only."

    return {
        "count": len(results),
        "page": page,
        "page_size": page_size,
        "warning": external_warning,
        "products": results[:page_size],
    }
