"""Session-authenticated administrator rule governance."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict, Field
from app.api.v1.admin import AdminPrincipal, require_permission, _audit
from app.db.models import RecommendationRuleVersion
from app.db.session import get_db
from app.recommendations.rules_config import (
    ScreeningRulesConfig, DEFAULT_RULES_CONFIG, get_active_rules_record,
    list_rules_versions, create_rules_version, activate_rules_version,
)

router = APIRouter(prefix="/admin/governance", tags=["administrator-governance"])

class RuleInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version_tag: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    rules_config: ScreeningRulesConfig
    notes: str = Field(default="", max_length=1000)
    parent_version: str | None = Field(default=None, max_length=64)

def lock_rules(db):
    # Serialize changes, including the first version, on PostgreSQL.
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(601001)"))

def serialize(row):
    return dict(version_tag=row.version_tag, rules_config=ScreeningRulesConfig.model_validate(row.rules_config).model_dump(),
                notes=row.notes, is_active=row.is_active, created_at=row.created_at)

@router.get("/rules")
def rules(db: Session = Depends(get_db),
          principal: AdminPrincipal = Depends(require_permission("recommendations:read"))):
    _, active, config = get_active_rules_record(db)
    return dict(items=[serialize(r) for r in list_rules_versions(db)],
                active_version=active, active_config=config.model_dump(),
                defaults=DEFAULT_RULES_CONFIG.model_dump())

@router.post("/rules", status_code=201)
def create_rule(payload: RuleInput, request: Request, db: Session = Depends(get_db),
                principal: AdminPrincipal = Depends(require_permission("recommendations:write"))):
    lock_rules(db)
    if payload.parent_version and not db.scalar(select(RecommendationRuleVersion).where(
        RecommendationRuleVersion.version_tag == payload.parent_version)):
        raise HTTPException(404, "Parent rule version was not found.")
    try:
        row = create_rules_version(db, payload.version_tag, payload.rules_config.model_dump(),
            principal.user.id, notes=payload.notes, activate=False,
            ip_address=request.client.host if request.client else None)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return serialize(row)

@router.post("/rules/{version}/activate")
def activate_rule(version: str, request: Request, db: Session = Depends(get_db),
                  principal: AdminPrincipal = Depends(require_permission("recommendations:write"))):
    lock_rules(db)
    try:
        return serialize(activate_rules_version(db, version, principal.user.id,
            ip_address=request.client.host if request.client else None))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc

@router.post("/rules/{version}/deactivate")
def deactivate_rule(version: str, request: Request, db: Session = Depends(get_db),
                    principal: AdminPrincipal = Depends(require_permission("recommendations:write"))):
    lock_rules(db)
    row = db.scalar(select(RecommendationRuleVersion).where(RecommendationRuleVersion.version_tag == version))
    if row is None:
        raise HTTPException(404, "Rule version was not found.")
    row.is_active = False
    _audit(db, actor=principal.user, actor_role=principal.role,
           action="recommendation_rule_deactivated", resource_type="recommendation_rule_version",
           resource_id=str(row.id), outcome="success", request=request,
           metadata={"version_tag": version})
    return serialize(row)

class ModelChange(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    version_tag: str = Field(min_length=1, max_length=64)
    confidence_threshold: float = Field(ge=0.45, le=1.0)
    reason: str = Field(min_length=3, max_length=1000)

@router.get("/models")
def models(db: Session = Depends(get_db),
           principal: AdminPrincipal = Depends(require_permission("ml_models:read"))):
    from app.ml.governance import inventory, active_setting
    from app.core.config import get_settings
    items = inventory()
    for item in items:
        row = active_setting(db, item["model_name"])
        from app.ml.model_registry import _MODEL_CACHE
        item["runtime_status"] = "loaded_in_this_worker" if (item["model_name"], item["version_tag"]) in _MODEL_CACHE else "lazy_load_pending"
        if not item["verified"]:
            item["runtime_status"] = "unavailable"
        item["artifact_path"] = None
        default = get_settings().nova_min_confidence if item["model_name"] == "nova_tfidf_logreg" else get_settings().nutrition_grade_min_confidence
        item["confidence_threshold"] = row.metrics["confidence_threshold"] if row else default
        if row:
            item["is_active"] = row.version_tag == item["version_tag"]
    return {"items": items, "limitation": "Prototype model estimates. Validate against the physical label."}

@router.post("/models/{name}/activate")
def activate_model(name: str, payload: ModelChange, request: Request,
                   db: Session = Depends(get_db),
                   principal: AdminPrincipal = Depends(require_permission("ml_models:write"))):
    from app.ml.governance import inventory
    from app.db.models import MLModelVersion
    lock_rules(db)
    candidates = [v for v in inventory() if v["model_name"]==name and v["version_tag"]==payload.version_tag and v["verified"]]
    if not candidates:
        raise HTTPException(422, "Only deployment-verified existing model versions can be activated.")
    if name == "nova_tfidf_logreg" and payload.confidence_threshold < 0.5:
        raise HTTPException(422, "NOVA confidence must be at least 0.50.")
    item = candidates[0]
    for old in db.scalars(select(MLModelVersion).where(MLModelVersion.model_name==name)).all():
        old.is_active = False
    row = MLModelVersion(model_name=name, version_tag=payload.version_tag,
        artifact_path=item["artifact_path"], dataset_source=item["dataset_source"],
        metrics={**(item["metrics"] or {}), "confidence_threshold":payload.confidence_threshold},
        is_active=True)
    db.add(row)
    db.flush()
    _audit(db, actor=principal.user, actor_role=principal.role, action="ml_model_activated",
           resource_type="ml_model_version", resource_id=str(row.id), outcome="success", request=request,
           metadata={"model_name":name, **payload.model_dump()})
    return {"model_name":name, **payload.model_dump()}

@router.get("/history")
def history(db: Session = Depends(get_db),
            principal: AdminPrincipal = Depends(require_permission("ml_models:read"))):
    from app.db.models import AuditLog
    rows=db.scalars(select(AuditLog).where(
        AuditLog.resource_type.in_(["ml_model_version","recommendation_rule_version"])
    ).order_by(AuditLog.created_at.desc()).limit(200)).all()
    return {"items":[dict(action=r.action, created_at=r.created_at, metadata=r.metadata_json) for r in rows]}

@router.get('/results')
def visual_results(db: Session = Depends(get_db), principal: AdminPrincipal = Depends(require_permission('ml_models:read'))):
    from app.ml.results import results
    return results(db)
