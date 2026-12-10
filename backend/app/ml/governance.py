"""Trusted local model inventory and persisted governance settings."""
import hashlib
import json
from pathlib import Path
from sqlalchemy import select
from app.core.config import get_settings
from app.db.models import MLModelVersion
from app.ml.model_registry import load_registry

BACKEND = Path(__file__).resolve().parents[2]
# Deployment-controlled hashes. Administrator APIs cannot modify this allowlist.
TRUST_FILE = BACKEND / "app/data/trusted_models.json"

def artifacts_root():
    configured = Path(get_settings().ml_models_dir)
    return (configured if configured.is_absolute() else BACKEND / configured).resolve()

def inventory():
    root = artifacts_root()
    trusted = json.loads(TRUST_FILE.read_text("utf8"))
    items = []
    for name, entries in load_registry(root).get("models", {}).items():
        for entry in entries:
            version = entry["version_tag"]
            artifact = Path(entry["artifact_path"])
            if not artifact.is_absolute():
                artifact = BACKEND / artifact
            artifact = artifact.resolve()
            expected = trusted.get(name, {}).get(version)
            available = artifact.is_relative_to(root) and artifact.is_file()
            verified = available and expected is not None and hashlib.sha256(artifact.read_bytes()).hexdigest() == expected
            metrics_file = artifact.with_name("metrics.json")
            evaluation = json.loads(metrics_file.read_text("utf8")) if verified and metrics_file.is_file() else {}
            items.append(dict(model_name=name, version_tag=version,
                available=available, verified=verified, is_active=bool(entry.get("is_active")),
                metrics=evaluation.get("test_metrics"), splits=evaluation.get("splits"),
                class_distribution=evaluation.get("class_distribution"),
                dataset_source=entry.get("dataset_source"), algorithm=evaluation.get("algorithm"),
                artifact_path=str(artifact) if verified else None))
    return items

def active_setting(db, name):
    return db.scalar(select(MLModelVersion).where(MLModelVersion.model_name==name,
        MLModelVersion.is_active.is_(True)).order_by(MLModelVersion.created_at.desc()))

def runtime_entry(name):
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        row = active_setting(db, name)
        if row is None:
            return None
        matches = [v for v in inventory() if v["model_name"]==name and v["version_tag"]==row.version_tag and v["verified"]]
        if not matches:
            return {"version_tag": row.version_tag, "artifact_path": "", "unavailable": True}
        return {**matches[0], "confidence_threshold": row.metrics.get("confidence_threshold")}
