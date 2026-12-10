"""Versioned ML artifact registry, lazy inference loader, and rollback support."""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from app.core.config import get_settings
from app.ml.train_models import NUTRITION_FEATURES

_MODEL_CACHE: dict[tuple[str, str], Any] = {}


def _registry_path(artifacts_dir: Path) -> Path:
    return artifacts_dir / "registry.json"


def load_registry(artifacts_dir: Path | None = None) -> dict[str, Any]:
    base = artifacts_dir or Path(get_settings().ml_models_dir)
    path = _registry_path(base)
    if not path.exists():
        return {"models": {"nova_tfidf_logreg": [], "nutrition_rf": []}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_registry(registry: dict[str, Any], artifacts_dir: Path | None = None) -> None:
    base = artifacts_dir or Path(get_settings().ml_models_dir)
    base.mkdir(parents=True, exist_ok=True)
    _registry_path(base).write_text(json.dumps(registry, indent=2), encoding="utf-8")


def register_model_version(
    artifacts_dir: Path,
    model_name: str,
    version_tag: str,
    artifact_path: str,
    dataset_source: str,
    metrics: dict[str, Any],
    activate: bool = True,
) -> dict[str, Any]:
    registry = load_registry(artifacts_dir)
    entries = registry.setdefault("models", {}).setdefault(model_name, [])

    if activate:
        for entry in entries:
            entry["is_active"] = False

    record = {
        "model_name": model_name,
        "version_tag": version_tag,
        "artifact_path": artifact_path,
        "dataset_source": dataset_source,
        "metrics": metrics,
        "is_active": activate,
        "registered_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    entries = [e for e in entries if e["version_tag"] != version_tag]
    entries.append(record)
    registry["models"][model_name] = entries
    save_registry(registry, artifacts_dir)
    _MODEL_CACHE.clear()
    return record


def activate_model_version(
    model_name: str, version_tag: str, artifacts_dir: Path | None = None
) -> dict[str, Any]:
    base = artifacts_dir or Path(get_settings().ml_models_dir)
    registry = load_registry(base)
    entries = registry.get("models", {}).get(model_name, [])
    found = None
    for entry in entries:
        if entry["version_tag"] == version_tag:
            entry["is_active"] = True
            found = entry
        else:
            entry["is_active"] = False
    if found is None:
        raise ValueError(f"Model version '{model_name}:{version_tag}' not found in registry.")
    save_registry(registry, base)
    _MODEL_CACHE.clear()
    return found


def get_active_model_entry(model_name: str, artifacts_dir: Path | None = None) -> dict[str, Any] | None:
    registry = load_registry(artifacts_dir)
    for entry in registry.get("models", {}).get(model_name, []):
        if entry.get("is_active"):
            return entry
    return None


def _load_cached_model(model_name: str, artifacts_dir: Path | None = None) -> tuple[Any | None, dict[str, Any] | None]:
    entry = get_active_model_entry(model_name, artifacts_dir)
    if artifacts_dir is None:
        from app.ml.governance import runtime_entry
        configured = runtime_entry(model_name)
        if configured is not None:
            entry = configured
    if entry is None or entry.get("unavailable"):
        return None, None
    key = (model_name, entry["version_tag"])
    if key not in _MODEL_CACHE:
        artifact = Path(entry["artifact_path"])
        if not artifact.is_absolute():
            artifact = Path(get_settings().ml_models_dir).parent / artifact
        if not artifact.exists():
            return None, entry
        _MODEL_CACHE[key] = joblib.load(artifact)
    return _MODEL_CACHE[key], entry


def predict_nova(
    ingredients_text: str,
    artifacts_dir: Path | None = None,
    min_confidence: float | None = None,
) -> dict[str, Any]:
    """Predict NOVA food processing group (1-4) from ingredients text."""
    clean = (ingredients_text or "").strip().lower()
    if len(clean) < 6:
        return {
            "status": "insufficient_data",
            "nova_class": None,
            "confidence": None,
            "model_version": None,
            "is_official_certification": False,
            "note": "No ingredients list was extracted; NOVA classification requires actual ingredients.",
        }
    model, entry = _load_cached_model("nova_tfidf_logreg", artifacts_dir)
    if model is None or entry is None:
        return {
            "status": "model_unavailable",
            "nova_class": None,
            "confidence": None,
            "model_version": None,
            "is_official_certification": False,
            "note": "NOVA ML model artifact is not trained or registered.",
        }
    probs = model.predict_proba([clean])[0]
    classes = list(model.classes_)
    best_idx = int(np.argmax(probs))
    best_conf = round(float(probs[best_idx]), 4)
    threshold = min_confidence if min_confidence is not None else entry.get("confidence_threshold", get_settings().nova_min_confidence)

    if best_conf < threshold:
        return {
            "status": "low_confidence",
            "nova_class": None,
            "raw_predicted_class": int(classes[best_idx]),
            "confidence": best_conf,
            "min_confidence": threshold,
            "probabilities": {str(int(c)): round(float(p), 4) for c, p in zip(classes, probs)},
            "model_version": entry["version_tag"],
            "is_official_certification": False,
            "note": (
                f"NOVA prediction abstained: ML confidence ({best_conf:.0%}) is below "
                f"the {threshold:.0%} reliability threshold."
            ),
        }

    return {
        "status": "predicted",
        "nova_class": int(classes[best_idx]),
        "confidence": best_conf,
        "min_confidence": threshold,
        "probabilities": {str(int(c)): round(float(p), 4) for c, p in zip(classes, probs)},
        "model_version": entry["version_tag"],
        "is_official_certification": False,
        "note": "Prototype TF-IDF + Logistic Regression estimate; not an official classification.",
    }


def predict_nutrition_grade(
    nutrients: dict[str, dict[str, Any]],
    basis: str = "per_100g",
    artifacts_dir: Path | None = None,
    min_confidence: float | None = None,
) -> dict[str, Any]:
    """Predict nutritional quality grade (A-E) from validated per-100g/100ml nutrients."""
    if basis == "per_serving":
        return {
            "status": "unavailable_for_basis",
            "grade": None,
            "confidence": None,
            "model_version": None,
            "is_official_certification": False,
            "note": "Nutrition grade model requires per-100g or per-100ml reference values; per-serving only cannot be safely compared.",
        }

    row_map: dict[str, float | None] = {
        "energy_kcal_100g": nutrients.get("energy_kcal", {}).get("value"),
        "fat_100g": nutrients.get("total_fat_g", {}).get("value"),
        "saturated_fat_100g": nutrients.get("saturated_fat_g", {}).get("value"),
        "carbs_100g": nutrients.get("carbs_g", {}).get("value"),
        "sugars_100g": nutrients.get("total_sugars_g", {}).get("value"),
        "fibre_100g": nutrients.get("fibre_g", {}).get("value"),
        "proteins_100g": nutrients.get("protein_g", {}).get("value"),
        "salt_100g": nutrients.get("salt_g", {}).get("value"),
        "sodium_100g": (
            round(float(nutrients["sodium_mg"]["value"]) / 1000.0, 4)
            if nutrients.get("sodium_mg", {}).get("value") is not None
            else None
        ),
    }

    available = sum(1 for v in row_map.values() if v is not None)
    if available < 4:
        return {
            "status": "insufficient_data",
            "grade": None,
            "confidence": None,
            "model_version": None,
            "is_official_certification": False,
            "note": f"Only {available}/9 nutrition features available (minimum 4 required).",
        }

    model, entry = _load_cached_model("nutrition_rf", artifacts_dir)
    if model is None or entry is None:
        return {
            "status": "model_unavailable",
            "grade": None,
            "confidence": None,
            "model_version": None,
            "is_official_certification": False,
            "note": "Nutrition grade Random Forest model artifact is not trained or registered.",
        }

    X = pd.DataFrame([{col: row_map[col] for col in NUTRITION_FEATURES}])
    probs = model.predict_proba(X)[0]
    classes = list(model.classes_)
    best_idx = int(np.argmax(probs))
    best_conf = round(float(probs[best_idx]), 4)
    threshold = min_confidence if min_confidence is not None else entry.get("confidence_threshold", get_settings().nutrition_grade_min_confidence)

    if best_conf < threshold:
        return {
            "status": "low_confidence",
            "grade": None,
            "raw_predicted_grade": str(classes[best_idx]),
            "confidence": best_conf,
            "min_confidence": threshold,
            "probabilities": {str(c): round(float(p), 4) for c, p in zip(classes, probs)},
            "model_version": entry["version_tag"],
            "is_official_certification": False,
            "note": (
                f"Nutrition grade abstained: ML confidence ({best_conf:.0%}) is below "
                f"the {threshold:.0%} reliability threshold."
            ),
        }

    return {
        "status": "predicted",
        "grade": str(classes[best_idx]),
        "confidence": best_conf,
        "min_confidence": threshold,
        "probabilities": {str(c): round(float(p), 4) for c, p in zip(classes, probs)},
        "model_version": entry["version_tag"],
        "is_official_certification": False,
        "note": "Prototype Random Forest nutritional quality estimate; not an official Nutri-Score certification.",
    }
