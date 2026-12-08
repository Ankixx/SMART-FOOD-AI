"""Collect real food product records from Open Food Facts (ODbL v1.0) for ML training."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
from typing import Any

import httpx
import pandas as pd

OFF_SEARCH_URL = "https://world.openfoodfacts.org/api/v2/search"
USER_AGENT = "SmartFoodAI-Research/0.1 (student-project@smartfood.local)"

CATEGORY_QUERIES = [
    "en:biscuits-and-cakes",
    "en:sweet-snacks",
    "en:salty-snacks",
    "en:noodles",
    "en:beverages",
    "en:dairies",
    "en:breakfast-cereals",
    "en:sauces",
    "en:breads",
    "en:fruits-and-vegetables-based-foods",
    "en:fats",
    "en:oils",
    "en:sugars",
    "en:flours",
    "en:honeys",
    "en:milks",
    "en:condiments",
]

FIELDS = ",".join(
    [
        "code",
        "product_name",
        "brands",
        "categories_tags",
        "ingredients_text",
        "nova_group",
        "nutriscore_grade",
        "nutriments",
    ]
)


def _signature(name: str, brands: str, ingredients: str) -> str:
    norm = f"{name.strip().lower()}|{brands.strip().lower()}|{ingredients.strip().lower()}"
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def _extract_nutriment(nutriments: dict[str, Any], key: str) -> float | None:
    val = nutriments.get(f"{key}_100g")
    if val is None:
        return None
    try:
        fval = float(val)
    except (TypeError, ValueError):
        return None
    if fval < 0:
        return None
    return fval


def fetch_open_food_facts_dataset(
    output_dir: Path,
    pages_per_category: int = 2,
    page_size: int = 100,
) -> Path:
    """Download, deduplicate, and audit real OFF records into a clean CSV + manifest."""
    output_dir.mkdir(parents=True, exist_ok=True)
    raw_records: list[dict[str, Any]] = []
    seen_codes: set[str] = set()
    seen_sigs: set[str] = set()
    duplicate_count = 0
    invalid_nutrition_count = 0

    headers = {"User-Agent": USER_AGENT}
    with httpx.Client(timeout=25.0, headers=headers) as client:
        for category in CATEGORY_QUERIES:
            for page in range(1, pages_per_category + 1):
                params = {
                    "categories_tags": category,
                    "fields": FIELDS,
                    "page_size": page_size,
                    "page": page,
                }
                payload = None
                for attempt in range(3):
                    try:
                        resp = client.get(OFF_SEARCH_URL, params=params)
                        if resp.status_code in (429, 502, 503, 504):
                            time.sleep(1.5 * (attempt + 1))
                            continue
                        resp.raise_for_status()
                        payload = resp.json()
                        break
                    except Exception as exc:
                        if attempt == 2:
                            print(f"[WARN] Category {category} page {page} failed: {exc}")
                        else:
                            time.sleep(1.5 * (attempt + 1))
                if payload is None:
                    break

                products = payload.get("products") or []
                if not products:
                    break

                for prod in products:
                    code = str(prod.get("code") or "").strip()
                    name = str(prod.get("product_name") or "").strip()
                    brands = str(prod.get("brands") or "").strip()
                    ingredients = str(prod.get("ingredients_text") or "").strip()
                    nova = prod.get("nova_group")
                    grade = str(prod.get("nutriscore_grade") or "").strip().lower()

                    if not code or not name:
                        continue
                    if code in seen_codes:
                        duplicate_count += 1
                        continue
                    sig = _signature(name, brands, ingredients)
                    if ingredients and sig in seen_sigs:
                        duplicate_count += 1
                        continue

                    seen_codes.add(code)
                    if ingredients:
                        seen_sigs.add(sig)

                    nutriments = prod.get("nutriments") or {}
                    energy_kcal = _extract_nutriment(nutriments, "energy-kcal")
                    fat = _extract_nutriment(nutriments, "fat")
                    sat_fat = _extract_nutriment(nutriments, "saturated-fat")
                    carbs = _extract_nutriment(nutriments, "carbohydrates")
                    sugars = _extract_nutriment(nutriments, "sugars")
                    fibre = _extract_nutriment(nutriments, "fiber")
                    proteins = _extract_nutriment(nutriments, "proteins")
                    salt = _extract_nutriment(nutriments, "salt")
                    sodium = _extract_nutriment(nutriments, "sodium")

                    # Sanity checks against corrupted crowd-sourced nutrition entries
                    if any(
                        x is not None and x > 100.0
                        for x in (fat, sat_fat, carbs, sugars, fibre, proteins, salt)
                    ) or (energy_kcal is not None and energy_kcal > 950.0):
                        invalid_nutrition_count += 1
                        continue
                    if sat_fat is not None and fat is not None and sat_fat > fat + 1.0:
                        invalid_nutrition_count += 1
                        continue
                    if sugars is not None and carbs is not None and sugars > carbs + 1.0:
                        invalid_nutrition_count += 1
                        continue

                    try:
                        nova_int = int(nova) if nova in (1, 2, 3, 4, "1", "2", "3", "4") else None
                    except (TypeError, ValueError):
                        nova_int = None

                    grade_clean = grade if grade in ("a", "b", "c", "d", "e") else None

                    raw_records.append(
                        {
                            "code": code,
                            "product_name": name,
                            "brands": brands,
                            "category_query": category,
                            "ingredients_text": ingredients,
                            "signature": sig,
                            "nova_group": nova_int,
                            "nutriscore_grade": grade_clean.upper() if grade_clean else None,
                            "energy_kcal_100g": energy_kcal,
                            "fat_100g": fat,
                            "saturated_fat_100g": sat_fat,
                            "carbs_100g": carbs,
                            "sugars_100g": sugars,
                            "fibre_100g": fibre,
                            "proteins_100g": proteins,
                            "salt_100g": salt,
                            "sodium_100g": sodium,
                        }
                    )
                time.sleep(0.8)

    df = pd.DataFrame(raw_records)
    csv_path = output_dir / "openfoodfacts_clean.csv"
    df.to_csv(csv_path, index=False)

    manifest = {
        "source": "Open Food Facts API v2 (https://world.openfoodfacts.org)",
        "license": "Open Database License (ODbL v1.0)",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "categories_queried": CATEGORY_QUERIES,
        "total_clean_records": int(len(df)),
        "duplicates_removed": duplicate_count,
        "corrupted_nutrition_filtered": invalid_nutrition_count,
        "nova_class_counts": (
            df["nova_group"].dropna().astype(int).value_counts().sort_index().to_dict()
            if not df.empty
            else {}
        ),
        "nutriscore_class_counts": (
            df["nutriscore_grade"].dropna().value_counts().sort_index().to_dict()
            if not df.empty
            else {}
        ),
        "limitations": [
            "Crowd-sourced product labels may contain user-submitted OCR or regional formulation noise.",
            "Class distribution reflects packaged grocery prevalence (NOVA 4 tends to be over-represented relative to NOVA 2).",
            "Optional nutrients such as dietary fibre may be missing on some regional labels and are preserved as NaN, not zero.",
        ],
    }
    manifest_path = output_dir / "dataset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return csv_path


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[2] / "ml_artifacts" / "datasets"
    path = fetch_open_food_facts_dataset(out)
    print(f"Saved dataset to {path}")
