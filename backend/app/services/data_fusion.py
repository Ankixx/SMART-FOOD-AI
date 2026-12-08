"""Validated multi-source product identity verification and data fusion engine."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import re
from typing import Any

from app.ml.knowledge_base import analyze_ingredients_and_allergens
from app.ml.model_registry import predict_nova, predict_nutrition_grade
from app.ml.nutrition_parser import CORE_NUTRIENT_SPECS

_VARIANT_CONFLICT_GROUPS = [
    {"zero sugar", "sugar free", "no added sugar", "diet", "zero", "unsweetened"},
    {"classic", "original", "regular"},
    {"low fat", "skimmed", "toned", "lite", "light"},
    {"full cream", "whole milk", "double cream"},
    {"salted", "sea salt", "lightly salted"},
    {"unsalted", "no salt"},
    {"dark chocolate", "milk chocolate", "white chocolate"},
    {"decaf", "decaffeinated"},
]


@dataclass
class IdentityCheckResult:
    identity_verified: bool
    merge_allowed: bool
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _tokenize_words(text: str | None) -> set[str]:
    if not text:
        return set()
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 2}


def _extract_variant_tags(text: str | None) -> set[str]:
    if not text:
        return set()
    lower = text.lower()
    tags: set[str] = set()
    for group in _VARIANT_CONFLICT_GROUPS:
        for cue in group:
            if re.search(rf"\b{re.escape(cue)}\b", lower):
                tags.add(cue)
    return tags


def _normalize_qty_grams(qty_text: str | None) -> float | None:
    if not qty_text:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(kg|g|l|ml)\b", qty_text.lower())
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2)
    if unit in ("kg", "l"):
        val *= 1000.0
    return val


def verify_product_identity(
    primary: dict[str, Any] | None,
    secondary: dict[str, Any] | None,
) -> IdentityCheckResult:
    """Verify barcode, name, brand, variant, quantity, and nutrition basis before merging."""
    if not primary or not secondary:
        return IdentityCheckResult(identity_verified=True, merge_allowed=True)

    conflicts: list[dict[str, Any]] = []
    warnings: list[str] = []

    # 1. Barcode conflict check
    b1 = (primary.get("barcode") or "").strip()
    b2 = (secondary.get("barcode") or "").strip()
    if b1 and b2 and b1 != b2:
        conflicts.append(
            {
                "field": "barcode",
                "primary_value": b1,
                "secondary_value": b2,
                "reason": "Barcodes belong to two different products.",
            }
        )

    # 2. Brand check (if both stated)
    br1 = _tokenize_words(primary.get("brand"))
    br2 = _tokenize_words(secondary.get("brand"))
    if br1 and br2 and not br1.intersection(br2):
        conflicts.append(
            {
                "field": "brand",
                "primary_value": primary.get("brand"),
                "secondary_value": secondary.get("brand"),
                "reason": "Brand names do not match.",
            }
        )

    # 3. Product name overlap check (when both provided)
    n1 = _tokenize_words(primary.get("name"))
    n2 = _tokenize_words(secondary.get("name"))
    if n1 and n2:
        jaccard = len(n1.intersection(n2)) / len(n1.union(n2))
        if jaccard < 0.25 and not n1.issubset(n2) and not n2.issubset(n1):
            conflicts.append(
                {
                    "field": "product_name",
                    "primary_value": primary.get("name"),
                    "secondary_value": secondary.get("name"),
                    "reason": "Product names share too few tokens to be the same item.",
                }
            )

    # 4. Variant / formulation check (never merge Classic vs Zero Sugar, Salted vs Unsalted, etc.)
    v1_text = f"{primary.get('name') or ''} {primary.get('variant') or ''}"
    v2_text = f"{secondary.get('name') or ''} {secondary.get('variant') or ''}"
    tags1 = _extract_variant_tags(v1_text)
    tags2 = _extract_variant_tags(v2_text)
    if tags1 and tags2 and tags1 != tags2:
        sugar_free = {"zero sugar", "sugar free", "no added sugar", "diet", "zero", "unsweetened"}
        regular = {"classic", "original", "regular"}
        if (tags1 & sugar_free and tags2 & regular) or (tags2 & sugar_free and tags1 & regular):
            conflicts.append(
                {
                    "field": "variant_formulation",
                    "primary_value": v1_text.strip(),
                    "secondary_value": v2_text.strip(),
                    "reason": "Cannot merge sugar-free/diet variant with regular/classic formulation.",
                }
            )
        if ("salted" in tags1 and "unsalted" in tags2) or ("unsalted" in tags1 and "salted" in tags2):
            conflicts.append(
                {
                    "field": "variant_formulation",
                    "primary_value": v1_text.strip(),
                    "secondary_value": v2_text.strip(),
                    "reason": "Cannot merge salted and unsalted variants.",
                }
            )
        low_fat = {"low fat", "skimmed", "toned", "lite", "light"}
        full_fat = {"full cream", "whole milk", "double cream"}
        if (tags1 & low_fat and tags2 & full_fat) or (tags2 & low_fat and tags1 & full_fat):
            conflicts.append(
                {
                    "field": "variant_formulation",
                    "primary_value": v1_text.strip(),
                    "secondary_value": v2_text.strip(),
                    "reason": "Cannot merge low-fat/skimmed variant with full-cream variant.",
                }
            )
        choc_variants = {"dark chocolate", "milk chocolate", "white chocolate"}
        if (tags1 & choc_variants) and (tags2 & choc_variants) and (tags1 & choc_variants) != (tags2 & choc_variants):
            conflicts.append(
                {
                    "field": "variant_formulation",
                    "primary_value": v1_text.strip(),
                    "secondary_value": v2_text.strip(),
                    "reason": "Cannot merge different chocolate variants.",
                }
            )

    # 5. Pack quantity mismatch warning/conflict (e.g. 50g vs 500g)
    q1 = _normalize_qty_grams(primary.get("quantity_text"))
    q2 = _normalize_qty_grams(secondary.get("quantity_text"))
    if q1 and q2 and abs(q1 - q2) / max(q1, q2) > 0.2:
        warnings.append(
            f"Pack quantity differs between sources ({primary.get('quantity_text')} vs {secondary.get('quantity_text')}); verify identical formulation."
        )

    # 6. Nutrition basis check
    nb1 = primary.get("nutrition_basis")
    nb2 = secondary.get("nutrition_basis")
    if nb1 and nb2 and nb1 != nb2:
        warnings.append(
            f"Nutrition basis differs ({nb1} vs {nb2}); values on incompatible bases will not be merged."
        )

    merge_allowed = len(conflicts) == 0
    return IdentityCheckResult(
        identity_verified=merge_allowed,
        merge_allowed=merge_allowed,
        conflicts=conflicts,
        warnings=warnings,
    )


def _values_conflict(key: str, val_a: float, val_b: float) -> bool:
    diff = abs(val_a - val_b)
    if key == "energy_kcal":
        return diff > max(30.0, 0.15 * max(abs(val_a), abs(val_b)))
    if key in ("sodium_mg", "cholesterol_mg"):
        return diff > max(60.0, 0.20 * max(abs(val_a), abs(val_b)))
    return diff > max(1.0, 0.15 * max(abs(val_a), abs(val_b)))


def fuse_product_sources(
    barcode_record: dict[str, Any] | None = None,
    ocr_record: dict[str, Any] | None = None,
    vision_record: dict[str, Any] | None = None,
    manual_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fuse validated product sources with field-level provenance and conflict detection."""
    now = datetime.now(timezone.utc).isoformat()
    sources_present = []
    if barcode_record:
        sources_present.append(("barcode_db", barcode_record))
    if ocr_record:
        sources_present.append(("ocr", ocr_record))
    if vision_record:
        sources_present.append(("ai_vision", vision_record))

    if not sources_present and not manual_overrides:
        raise ValueError("At least one product source (barcode, OCR, vision, or manual overrides) is required.")

    primary_name, primary = sources_present[0] if sources_present else ("manual", {})
    all_warnings: list[str] = []
    identity_conflicts: list[dict[str, Any]] = []
    nutrient_conflicts: list[dict[str, Any]] = []
    provenance_map: dict[str, dict[str, Any]] = {}

    accepted_secondary: list[tuple[str, dict[str, Any]]] = []
    rejected_sources: list[str] = []

    for sec_name, sec_data in sources_present[1:]:
        id_check = verify_product_identity(primary, sec_data)
        all_warnings.extend(id_check.warnings)
        if not id_check.merge_allowed:
            identity_conflicts.extend(
                [{**c, "rejected_source": sec_name} for c in id_check.conflicts]
            )
            rejected_sources.append(sec_name)
        else:
            accepted_secondary.append((sec_name, sec_data))

    # Build fused metadata (never overwriting primary unless missing, except explicit manual overrides)
    fused_meta: dict[str, Any] = {}
    for field_name in ("barcode", "name", "brand", "variant", "category", "quantity_text", "serving_size_g", "nutrition_basis", "ingredients_text"):
        chosen_val = None
        chosen_source = "unavailable"
        chosen_status = "unavailable"

        if manual_overrides and manual_overrides.get(field_name) is not None:
            chosen_val = manual_overrides[field_name]
            chosen_source = "user_correction"
            chosen_status = "verified"
        else:
            for src_name, src_obj in [(primary_name, primary)] + accepted_secondary:
                val = src_obj.get(field_name)
                if val is not None and val != "":
                    chosen_val = val
                    chosen_source = src_name
                    chosen_status = "verified" if src_name == "barcode_db" else "provisional_ocr"
                    break

        fused_meta[field_name] = chosen_val
        provenance_map[field_name] = {
            "value": chosen_val,
            "source": chosen_source,
            "status": chosen_status,
            "updated_at_utc": now,
        }

    # Fuse nutrition facts across compatible-basis sources
    target_basis = fused_meta.get("nutrition_basis") or "per_100g"
    fused_nutrients: dict[str, dict[str, Any]] = {}
    manual_nutrients = (manual_overrides or {}).get("nutrients") or {}

    for key, (default_unit, _) in CORE_NUTRIENT_SPECS.items():
        if key in manual_nutrients and manual_nutrients[key] is not None:
            val = float(manual_nutrients[key])
            fused_nutrients[key] = {
                "value": round(val, 3),
                "unit": default_unit,
                "basis": target_basis,
                "status": "verified",
                "source": "user_correction",
                "confidence": 1.0,
                "warning": None,
            }
            provenance_map[f"nutrient.{key}"] = {
                "value": round(val, 3),
                "source": "user_correction",
                "status": "verified",
            }
            continue

        candidates: list[tuple[str, dict[str, Any]]] = []
        for src_name, src_obj in [(primary_name, primary)] + accepted_secondary:
            nutr_block = (src_obj.get("nutrition") or {}).get("nutrients") or {}
            entry = nutr_block.get(key)
            if entry and entry.get("value") is not None:
                if entry.get("basis") == target_basis:
                    candidates.append((src_name, entry))
                else:
                    all_warnings.append(
                        f"Skipped {src_name} value for {key} because basis '{entry.get('basis')}' != '{target_basis}'."
                    )

        if not candidates:
            fused_nutrients[key] = {
                "value": None,
                "unit": default_unit,
                "basis": target_basis,
                "status": "unavailable",
                "source": "none",
                "confidence": None,
                "warning": None,
            }
            provenance_map[f"nutrient.{key}"] = {
                "value": None,
                "source": "none",
                "status": "unavailable",
            }
            continue

        winner_src, winner_entry = candidates[0]
        # Detect conflicts with secondary candidates on the same basis
        for other_src, other_entry in candidates[1:]:
            if _values_conflict(key, float(winner_entry["value"]), float(other_entry["value"])):
                conflict = {
                    "nutrient_key": key,
                    "basis": target_basis,
                    "source_a": winner_src,
                    "value_a": winner_entry["value"],
                    "source_b": other_src,
                    "value_b": other_entry["value"],
                    "unit": winner_entry["unit"],
                    "severity": "high" if key in ("total_sugars_g", "saturated_fat_g", "sodium_mg", "energy_kcal") else "medium",
                }
                nutrient_conflicts.append(conflict)
                all_warnings.append(
                    f"Conflicting {key} between {winner_src} ({winner_entry['value']} {winner_entry['unit']}) and {other_src} ({other_entry['value']} {other_entry['unit']})."
                )

        fused_nutrients[key] = dict(winner_entry)
        provenance_map[f"nutrient.{key}"] = {
            "value": winner_entry["value"],
            "source": winner_entry.get("source", winner_src),
            "status": winner_entry.get("status", "provisional_ocr"),
        }

    ingredients_text = fused_meta.get("ingredients_text") or ""
    kb_res = analyze_ingredients_and_allergens(ingredients_text)
    completeness = round(
        sum(1 for m in fused_nutrients.values() if m["value"] is not None) / len(CORE_NUTRIENT_SPECS),
        3,
    )

    missing_critical = [
        k for k in ("energy_kcal", "total_sugars_g", "saturated_fat_g", "sodium_mg") if fused_nutrients[k]["value"] is None
    ]
    if missing_critical:
        all_warnings.append(
            f"Missing key nutrition values ({', '.join(missing_critical)}); preserved as null (unavailable)."
        )

    nova_ml = predict_nova(ingredients_text)
    grade_ml = predict_nutrition_grade(fused_nutrients, basis=target_basis)

    return {
        "identity_verified": len(identity_conflicts) == 0,
        "merge_blocked_sources": rejected_sources,
        "identity_conflicts": identity_conflicts,
        "nutrient_conflicts": nutrient_conflicts,
        "product": {
            "barcode": fused_meta.get("barcode"),
            "name": fused_meta.get("name") or "Unknown Product",
            "brand": fused_meta.get("brand"),
            "variant": fused_meta.get("variant"),
            "category": fused_meta.get("category"),
            "quantity_text": fused_meta.get("quantity_text"),
            "serving_size_g": fused_meta.get("serving_size_g"),
            "nutrition_basis": target_basis,
            "ingredients_text": ingredients_text or None,
            "ingredients_extracted": kb_res.ingredients_extracted,
            "matched_ingredients": kb_res.matched_ingredients,
            "additives_detected": kb_res.additives_detected,
            "explicit_allergens": kb_res.explicit_allergens,
            "precautionary_allergens": kb_res.precautionary_allergens,
            "dietary_screening": kb_res.dietary_screening,
            "nutrition": {
                "basis_detected": target_basis,
                "serving_size_g": fused_meta.get("serving_size_g"),
                "completeness_ratio": completeness,
                "warnings": all_warnings,
                "nutrients": fused_nutrients,
            },
            "ml_predictions": {
                "nova": nova_ml,
                "nutrition_grade": grade_ml,
            },
        },
        "provenance_map": provenance_map,
        "warnings": all_warnings,
        "fused_at_utc": now,
    }
