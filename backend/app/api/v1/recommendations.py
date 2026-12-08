"""FastAPI endpoints for personalized purchase recommendations, comparison, alternatives, assistant, and rules."""

from typing import Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.v1.deps import get_current_user, require_admin_user
from app.db.models import (
    FamilyProfile,
    HealthProfile,
    Recommendation,
    RecommendationVerdict,
    Scan,
    User,
)
from app.db.session import get_db
from app.recommendations.assistant import answer_food_question
from app.recommendations.engine import evaluate_purchase_recommendation
from app.recommendations.personalized_tools import (
    compare_products_personalized,
    find_personalized_alternatives,
)
from app.recommendations.rules_config import (
    activate_rules_version,
    create_rules_version,
    get_active_rules_record,
    list_rules_versions,
)
from app.schemas.recommendations import (
    AssistantQuestionRequest,
    PersonalizedAlternativesRequest,
    PersonalizedCompareRequest,
    RecommendationEvaluateRequest,
    RuleVersionCreateRequest,
    SavedProfileEvaluateRequest,
)
from app.services.barcode import validate_barcode
from app.services.food_analyzer import analyze_label_text
from app.services.i18n import localize_recommendation
from app.services.openfoodfacts import OpenFoodFactsError, lookup_product_by_barcode
from app.services.product_intelligence import get_product_by_id

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


def _resolve_product_payload(
    db: Session,
    product_id: uuid.UUID | None = None,
    barcode: str | None = None,
    product_name: str | None = None,
    ingredients_text: str | None = None,
    nutrition_text: str | None = None,
    product_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if product_payload is not None:
        return product_payload
    if product_id is not None:
        prod = get_product_by_id(db, product_id)
        if prod is None:
            raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found.")
        return prod
    if barcode:
        val = validate_barcode(barcode)
        if not val.is_valid or not val.normalized_code:
            raise HTTPException(status_code=400, detail=f"Invalid barcode: {val.error_reason}")
        try:
            prod = lookup_product_by_barcode(db, val.normalized_code)
        except OpenFoodFactsError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        if prod is None:
            raise HTTPException(status_code=404, detail=f"Barcode '{val.normalized_code}' not found.")
        return prod
    if ingredients_text or nutrition_text:
        analyzed = analyze_label_text(
            ingredients_text=ingredients_text or "",
            nutrition_text=nutrition_text or "",
            product_name=product_name,
            source="manual_entry",
            default_status="verified",
        )
        analyzed["ingredients_text"] = ingredients_text or None
        return analyzed
    raise HTTPException(
        status_code=400,
        detail="Provide product_id, barcode, product_payload, or label text to evaluate.",
    )


def _resolve_compare_list(
    db: Session,
    product_ids: list[uuid.UUID],
    barcodes: list[str],
    inline_products: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    resolved: list[dict[str, Any]] = []
    for pid in product_ids:
        prod = get_product_by_id(db, pid)
        if prod is None:
            raise HTTPException(status_code=404, detail=f"Product '{pid}' not found.")
        resolved.append(prod)
    for code in barcodes:
        val = validate_barcode(code)
        if not val.is_valid or not val.normalized_code:
            raise HTTPException(status_code=400, detail=f"Invalid barcode '{code}': {val.error_reason}")
        try:
            prod = lookup_product_by_barcode(db, val.normalized_code)
        except OpenFoodFactsError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        if prod is None:
            raise HTTPException(status_code=404, detail=f"Barcode '{val.normalized_code}' not found.")
        resolved.append(prod)
    resolved.extend(inline_products)
    if len(resolved) < 2 or len(resolved) > 4:
        raise HTTPException(status_code=400, detail="Provide between 2 and 4 products to compare.")
    return resolved


@router.post("/evaluate", summary="Evaluate a product and return an explainable 4-verdict purchase recommendation")
def evaluate_recommendation_endpoint(
    payload: RecommendationEvaluateRequest,
    lang: str = Query(default="en"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prod = _resolve_product_payload(
        db=db,
        product_id=payload.product_id,
        barcode=payload.barcode,
        product_name=payload.product_name,
        ingredients_text=payload.ingredients_text,
        nutrition_text=payload.nutrition_text,
        product_payload=payload.product_payload,
    )
    profile_dict = payload.profile.model_dump() if payload.profile else None

    alts: list[dict[str, Any]] = []
    if payload.include_alternatives and prod.get("category"):
        alt_res = find_personalized_alternatives(
            db=db,
            target_product=prod,
            profile=profile_dict,
            limit=4,
            include_live_off=False,
        )
        alts = alt_res.get("alternatives") or []

    result = evaluate_purchase_recommendation(prod, profile=profile_dict, db=db, alternatives=alts)
    return localize_recommendation(result, lang)


@router.post("/evaluate-saved-profile", summary="Evaluate a product using authenticated customer's own health or family profile and save history")
def evaluate_with_saved_profile(
    payload: SavedProfileEvaluateRequest,
    lang: str = Query(default="en"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile_dict: dict[str, Any] | None = None
    if payload.family_profile_id is not None:
        fam = db.scalar(select(FamilyProfile).where(FamilyProfile.id == payload.family_profile_id))
        if fam is None:
            raise HTTPException(status_code=404, detail="Family profile not found.")
        if fam.owner_user_id != current_user.id:
            raise HTTPException(status_code=403, detail="Access denied to another user's family profile.")
        profile_dict = {
            "profile_label": f"{fam.member_name} ({fam.relationship_label})",
            "age": fam.age,
            "conditions": fam.conditions,
            "allergies": fam.allergies,
            "dietary_preferences": fam.dietary_preferences,
            "health_goals": fam.health_goals,
        }
    else:
        hp = db.scalar(select(HealthProfile).where(HealthProfile.user_id == current_user.id))
        if hp is not None:
            profile_dict = {
                "profile_label": current_user.name,
                "age": hp.age,
                "weight_kg": hp.weight_kg,
                "height_cm": hp.height_cm,
                "blood_group": hp.blood_group,
                "conditions": hp.conditions,
                "allergies": hp.allergies,
                "dietary_preferences": hp.dietary_preferences,
                "health_goals": hp.health_goals,
            }

    prod = _resolve_product_payload(
        db=db,
        product_id=payload.product_id,
        barcode=payload.barcode,
        product_name=payload.product_name,
        ingredients_text=payload.ingredients_text,
        nutrition_text=payload.nutrition_text,
        product_payload=payload.product_payload,
    )

    alts: list[dict[str, Any]] = []
    if payload.include_alternatives and prod.get("category"):
        alts = find_personalized_alternatives(
            db=db, target_product=prod, profile=profile_dict, limit=4, include_live_off=False
        ).get("alternatives", [])

    rec_result = evaluate_purchase_recommendation(prod, profile=profile_dict, db=db, alternatives=alts)
    rule_id, _, _ = get_active_rules_record(db)

    nova_info = (rec_result.get("ml_predictions") or {}).get("nova") or {}
    grade_info = (rec_result.get("ml_predictions") or {}).get("nutrition_grade") or {}
    scan = Scan(
        user_id=current_user.id,
        family_profile_id=payload.family_profile_id,
        product_id=uuid.UUID(prod["product_id"]) if prod.get("product_id") else None,
        scan_type="personalized_evaluation",
        extracted_payload={"product_name": prod.get("name"), "barcode": prod.get("barcode")},
        nova_class=nova_info.get("nova_class"),
        nova_confidence=nova_info.get("confidence"),
        nutrition_grade=grade_info.get("grade"),
        grade_confidence=grade_info.get("confidence"),
        data_completeness_score=(rec_result.get("evidence_and_sources") or {}).get("completeness_ratio"),
    )
    db.add(scan)
    db.flush()

    rec_row = Recommendation(
        scan_id=scan.id,
        rule_version_id=rule_id,
        verdict=RecommendationVerdict(rec_result["verdict"]),
        explanation=rec_result["simple_explanation"],
        main_concerns=rec_result["main_reasons"],
        relevant_measurements=rec_result["evidence_and_sources"].get("relevant_measurements", {}),
        personalized_reasons=rec_result["main_reasons"],
        missing_information=rec_result["missing_information"],
        suggested_next_action=" ".join(rec_result["verification_instructions"]),
        alternatives=rec_result["alternatives"],
    )
    db.add(rec_row)
    db.commit()
    rec_result["scan_id"] = str(scan.id)
    return localize_recommendation(rec_result, lang)


@router.get("/history", summary="List authenticated customer's own personalized recommendation history")
def get_recommendation_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    scans = db.scalars(
        select(Scan)
        .options(selectinload(Scan.recommendation))
        .where(Scan.user_id == current_user.id)
        .order_by(Scan.created_at.desc())
        .limit(50)
    ).all()
    return [
        {
            "scan_id": str(s.id),
            "product_id": str(s.product_id) if s.product_id else None,
            "family_profile_id": str(s.family_profile_id) if s.family_profile_id else None,
            "product_name": (s.extracted_payload or {}).get("product_name"),
            "verdict": s.recommendation.verdict.value if s.recommendation else None,
            "explanation": s.recommendation.explanation if s.recommendation else None,
            "created_at": s.created_at.isoformat(),
        }
        for s in scans
    ]


@router.get("/history/{scan_id}", summary="Retrieve one personalized recommendation record owned by the authenticated customer")
def get_recommendation_history_item(
    scan_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    scan = db.scalar(
        select(Scan).options(selectinload(Scan.recommendation)).where(Scan.id == scan_id)
    )
    if scan is None:
        raise HTTPException(status_code=404, detail="Scan record not found.")
    if scan.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied to another user's recommendation history.")
    rec = scan.recommendation
    return {
        "scan_id": str(scan.id),
        "product_id": str(scan.product_id) if scan.product_id else None,
        "product_name": (scan.extracted_payload or {}).get("product_name"),
        "verdict": rec.verdict.value if rec else None,
        "explanation": rec.explanation if rec else None,
        "main_reasons": rec.main_concerns if rec else [],
        "missing_information": rec.missing_information if rec else [],
        "suggested_next_action": rec.suggested_next_action if rec else None,
        "alternatives": rec.alternatives if rec else [],
        "created_at": scan.created_at.isoformat(),
    }


@router.post("/compare", summary="Personalized fair comparison across 2-4 products")
def personalized_compare_endpoint(
    payload: PersonalizedCompareRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    products = _resolve_compare_list(
        db=db,
        product_ids=payload.product_ids,
        barcodes=payload.barcodes,
        inline_products=payload.inline_products,
    )
    profile_dict = payload.profile.model_dump() if payload.profile else None
    return compare_products_personalized(products, profile=profile_dict, db=db)


@router.post("/alternatives", summary="Retrieve profile-filtered real healthier alternatives")
def personalized_alternatives_endpoint(
    payload: PersonalizedAlternativesRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prod = _resolve_product_payload(
        db=db,
        product_id=payload.product_id,
        barcode=payload.barcode,
        product_payload=payload.product_payload,
    )
    profile_dict = payload.profile.model_dump() if payload.profile else None
    return find_personalized_alternatives(
        db=db,
        target_product=prod,
        profile=profile_dict,
        limit=payload.limit,
        include_live_off=payload.include_live_off,
    )


@router.post("/assistant", summary="Ask the grounded local-first AI food assistant about a product or ingredient")
def assistant_endpoint(
    payload: AssistantQuestionRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile_dict = payload.profile.model_dump() if payload.profile else None
    prod = None
    if any((payload.product_id, payload.barcode, payload.product_payload)):
        prod = _resolve_product_payload(
            db=db,
            product_id=payload.product_id,
            barcode=payload.barcode,
            product_payload=payload.product_payload,
        )

    comparison_res = None
    if len(payload.comparison_inline_products) >= 2:
        comparison_res = compare_products_personalized(
            payload.comparison_inline_products, profile=profile_dict, db=db
        )

    alt_res = None
    if payload.include_alternatives and prod and prod.get("category"):
        alt_res = find_personalized_alternatives(
            db=db, target_product=prod, profile=profile_dict, limit=4, include_live_off=False
        )

    return answer_food_question(
        question=payload.question,
        product_payload=prod,
        profile=profile_dict,
        comparison_result=comparison_res,
        alternatives_result=alt_res,
        db=db,
    )


@router.get("/rules/active", summary="View active prototype screening rules configuration")
def get_active_rules_endpoint(db: Session = Depends(get_db)) -> dict[str, Any]:
    rule_id, version_tag, config = get_active_rules_record(db)
    return {
        "rule_version_id": str(rule_id) if rule_id else None,
        "version_tag": version_tag,
        "rules_config": config.model_dump(),
    }


@router.get("/rules", summary="List all recommendation rule versions (Admin only)")
def list_rules_endpoint(
    _admin: User = Depends(require_admin_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = list_rules_versions(db)
    return [
        {
            "id": str(r.id),
            "version_tag": r.version_tag,
            "is_active": r.is_active,
            "notes": r.notes,
            "rules_config": r.rules_config,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/rules", summary="Create a validated versioned recommendation rule configuration (Admin only)")
def create_rule_version_endpoint(
    payload: RuleVersionCreateRequest,
    request: Request,
    admin_user: User = Depends(require_admin_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        rec = create_rules_version(
            db=db,
            version_tag=payload.version_tag,
            rules_config=payload.rules_config,
            admin_user_id=admin_user.id,
            notes=payload.notes,
            activate=payload.activate,
            ip_address=request.client.host if request.client else None,
        )
    except (ValidationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "id": str(rec.id),
        "version_tag": rec.version_tag,
        "is_active": rec.is_active,
        "notes": rec.notes,
    }


@router.post("/rules/{version_tag}/activate", summary="Activate or roll back to a recommendation rule version (Admin only)")
def activate_rule_version_endpoint(
    version_tag: str,
    request: Request,
    admin_user: User = Depends(require_admin_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        rec = activate_rules_version(
            db=db,
            version_tag=version_tag,
            admin_user_id=admin_user.id,
            ip_address=request.client.host if request.client else None,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "id": str(rec.id),
        "version_tag": rec.version_tag,
        "is_active": rec.is_active,
    }
