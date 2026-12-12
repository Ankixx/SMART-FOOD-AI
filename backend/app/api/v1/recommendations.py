"""FastAPI endpoints for personalized purchase recommendations, comparison, alternatives, assistant, and rules."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.v1.deps import get_current_user, get_optional_current_user, require_admin_user
from app.db.models import (
    FamilyProfile,
    HealthProfile,
    PrivacyConsent,
    Recommendation,
    RecommendationVerdict,
    Scan,
    User,
    UserRole,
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


def _owned_consented_family_profiles(
    db: Session,
    current_user: User | None,
) -> list[dict[str, Any]]:
    if current_user is None or current_user.role != UserRole.CUSTOMER:
        return []
    consent = db.scalar(
        select(PrivacyConsent).where(
            PrivacyConsent.user_id == current_user.id,
            PrivacyConsent.consent_type == "family_profiles",
            PrivacyConsent.granted.is_(True),
        )
    )
    if consent is None:
        return []
    profiles = db.scalars(
        select(FamilyProfile)
        .where(FamilyProfile.owner_user_id == current_user.id)
        .order_by(FamilyProfile.member_name)
    ).all()
    return [
        {
            "profile_label": f"{profile.member_name} ({profile.relationship_label})",
            "age": profile.age,
            "conditions": profile.conditions or [],
            "allergies": profile.allergies or [],
            "dietary_preferences": profile.dietary_preferences or [],
            "health_goals": profile.health_goals or [],
        }
        for profile in profiles
    ]


@router.post("/evaluate", summary="Evaluate a product and return an explainable 4-verdict purchase recommendation")
def evaluate_recommendation_endpoint(
    payload: RecommendationEvaluateRequest,
    lang: str = Query(default="en"),
    current_user: User | None = Depends(get_optional_current_user),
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
    family_profiles = _owned_consented_family_profiles(db, current_user)

    alts: list[dict[str, Any]] = []
    if payload.include_alternatives and prod.get("category"):
        alt_res = find_personalized_alternatives(
            db=db,
            target_product=prod,
            profile=profile_dict,
            family_profiles=family_profiles,
            limit=4,
            include_live_off=False,
        )
        alts = alt_res.get("alternatives") or []

    result = evaluate_purchase_recommendation(prod, profile=profile_dict, db=db, alternatives=alts)
    family_evaluations: list[dict[str, Any]] = []
    for index, family_profile in enumerate(family_profiles):
        family_result = evaluate_purchase_recommendation(
            prod,
            profile=family_profile,
            db=db,
            alternatives=alts,
        )
        family_evaluations.append(
            {
                "profile_label": family_profile.get("profile_label") or f"Family member {index + 1}",
                "verdict": family_result["verdict"],
                "simple_explanation": family_result["simple_explanation"],
                "main_reasons": family_result["main_reasons"],
                "allergy_concerns": family_result["allergy_concerns"],
                "dietary_conflicts": family_result["dietary_conflicts"],
                "nutrition_concerns": family_result["nutrition_concerns"],
            }
        )
    if family_evaluations:
        blocked = [
            item["profile_label"]
            for item in family_evaluations
            if item["verdict"] == "AVOID BUYING"
            or bool(item.get("allergy_concerns"))
        ]
        result["family_suitability"] = {
            "profiles_evaluated": len(family_evaluations),
            "evaluations": family_evaluations,
            "overall_status": "unsuitable" if blocked else (
                "needs_caution" if any(item["verdict"] in {"BUY WITH CAUTION", "VERIFY BEFORE BUYING"} for item in family_evaluations)
                else "suitable"
            ),
            "blocking_profiles": blocked,
            "summary": (
                "Not suitable for the whole family: at least one member has an allergy or dietary conflict."
                if blocked
                else "No direct allergy or dietary conflict was found for the evaluated profiles."
            ),
        }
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
        family_consent = db.scalar(
            select(PrivacyConsent).where(
                PrivacyConsent.user_id == current_user.id,
                PrivacyConsent.consent_type == "family_profiles",
                PrivacyConsent.granted.is_(True),
            )
        )
        if family_consent is None:
            raise HTTPException(status_code=403, detail="Family profile consent is required for personalized screening.")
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
        health_consent = db.scalar(
            select(PrivacyConsent).where(
                PrivacyConsent.user_id == current_user.id,
                PrivacyConsent.consent_type == "health_profile",
                PrivacyConsent.granted.is_(True),
            )
        )
        hp = db.scalar(select(HealthProfile).where(HealthProfile.user_id == current_user.id))
        if hp is not None and health_consent is not None:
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
    resolved_name = prod.get("name") or prod.get("product_name") or payload.product_name
    ocr_summary = prod.get("ocr_summary") or {}
    if ocr_summary:
        resolved_scan_type = "ocr_label"
    elif payload.barcode or prod.get("barcode"):
        resolved_scan_type = "barcode"
    elif payload.ingredients_text or payload.nutrition_text:
        resolved_scan_type = "manual"
    else:
        resolved_scan_type = "catalog"

    explicit_allergens = [
        a.get("name") for a in (prod.get("explicit_allergens") or []) if isinstance(a, dict) and a.get("name")
    ]
    additives_codes = [
        a.get("code") for a in (prod.get("additives_detected") or []) if isinstance(a, dict) and a.get("code")
    ]

    scan = Scan(
        user_id=current_user.id,
        family_profile_id=payload.family_profile_id,
        product_id=uuid.UUID(prod["product_id"]) if prod.get("product_id") else None,
        scan_type=resolved_scan_type,
        ocr_engine_used=ocr_summary.get("selected_engine"),
        ocr_confidence=ocr_summary.get("mean_confidence"),
        extracted_payload={
            "product_name": resolved_name,
            "barcode": prod.get("barcode"),
            "source_type": resolved_scan_type,
            "allergens": explicit_allergens,
            "additives": additives_codes,
        },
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


@router.post(
    "/evaluate-family",
    summary="Evaluate a product independently for the authenticated customer and owned family profiles",
)
def evaluate_family_recommendations(
    payload: RecommendationEvaluateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if current_user.role != UserRole.CUSTOMER:
        raise HTTPException(status_code=403, detail="Customer access is required.")

    product = _resolve_product_payload(
        db=db,
        product_id=payload.product_id,
        barcode=payload.barcode,
        product_name=payload.product_name,
        ingredients_text=payload.ingredients_text,
        nutrition_text=payload.nutrition_text,
        product_payload=payload.product_payload,
    )

    health_consent = db.scalar(
        select(PrivacyConsent).where(
            PrivacyConsent.user_id == current_user.id,
            PrivacyConsent.consent_type == "health_profile",
            PrivacyConsent.granted.is_(True),
        )
    )
    health_profile = db.scalar(select(HealthProfile).where(HealthProfile.user_id == current_user.id))
    if health_consent is not None and health_profile is not None:
        owner_profile = {
            "profile_label": current_user.name,
            "age": health_profile.age,
            "conditions": health_profile.conditions or [],
            "allergies": health_profile.allergies or [],
            "dietary_preferences": health_profile.dietary_preferences or [],
            "health_goals": health_profile.health_goals or [],
        }
        owner_label = current_user.name
    else:
        owner_profile = None
        owner_label = "You (general screening)"

    profile_inputs: list[dict[str, Any]] = [
        {
            "profile_id": None,
            "profile_label": owner_label,
            "is_owner": True,
            "profile": owner_profile,
        }
    ]
    family_consent = db.scalar(
        select(PrivacyConsent).where(
            PrivacyConsent.user_id == current_user.id,
            PrivacyConsent.consent_type == "family_profiles",
            PrivacyConsent.granted.is_(True),
        )
    )
    has_owned_family_profiles = (
        db.scalar(
            select(FamilyProfile.id)
            .where(FamilyProfile.owner_user_id == current_user.id)
            .limit(1)
        )
        is not None
    )
    family_profiles = (
        db.scalars(
            select(FamilyProfile)
            .where(FamilyProfile.owner_user_id == current_user.id)
            .order_by(FamilyProfile.member_name)
        ).all()
        if family_consent is not None
        else []
    )
    profile_inputs.extend(
        {
            "profile_id": str(family.id),
            "profile_label": f"{family.member_name} ({family.relationship_label})",
            "is_owner": False,
            "profile": {
                "profile_label": f"{family.member_name} ({family.relationship_label})",
                "age": family.age,
                "conditions": family.conditions or [],
                "allergies": family.allergies or [],
                "dietary_preferences": family.dietary_preferences or [],
                "health_goals": family.health_goals or [],
            },
        }
        for family in family_profiles
    )

    evaluations: list[dict[str, Any]] = []
    for profile_item in profile_inputs:
        result = evaluate_purchase_recommendation(
            product,
            profile=profile_item["profile"],
            db=db,
        )
        evaluations.append(
            {
                "profile_id": profile_item["profile_id"],
                "profile_label": profile_item["profile_label"],
                "is_owner": profile_item["is_owner"],
                "verdict": result["verdict"],
                "simple_explanation": result["simple_explanation"],
                "main_reasons": result["main_reasons"],
                "allergy_concerns": result["allergy_concerns"],
                "dietary_conflicts": result["dietary_conflicts"],
                "nutrition_concerns": result["nutrition_concerns"],
                "missing_information": result["missing_information"],
                "verification_instructions": result["verification_instructions"],
                "limitations": result["limitations"],
            }
        )

    allergy_profiles = [
        item["profile_label"] for item in evaluations if item["allergy_concerns"]
    ]
    verdicts = [item["verdict"] for item in evaluations]
    if any(
        concern.get("severity") == "critical"
        for item in evaluations
        for concern in item["allergy_concerns"]
    ) or RecommendationVerdict.AVOID_BUYING.value in verdicts:
        overall_verdict = RecommendationVerdict.AVOID_BUYING.value
    elif allergy_profiles or RecommendationVerdict.BUY_WITH_CAUTION.value in verdicts:
        overall_verdict = RecommendationVerdict.BUY_WITH_CAUTION.value
    elif RecommendationVerdict.VERIFY_BEFORE_BUYING.value in verdicts:
        overall_verdict = RecommendationVerdict.VERIFY_BEFORE_BUYING.value
    else:
        overall_verdict = RecommendationVerdict.BUY_CONDITIONAL.value

    if allergy_profiles:
        overall_summary = (
            "An allergy-related warning applies to "
            + ", ".join(allergy_profiles)
            + "; do not treat this product as suitable for the whole family."
        )
    elif RecommendationVerdict.AVOID_BUYING.value in verdicts:
        overall_summary = "At least one profile has an avoid verdict; this product is not suitable for everyone."
    elif RecommendationVerdict.VERIFY_BEFORE_BUYING.value in verdicts:
        overall_summary = "At least one profile needs more information before the family can make a choice."
    elif RecommendationVerdict.BUY_WITH_CAUTION.value in verdicts:
        overall_summary = "At least one profile has concerns; review each person's result before choosing."
    else:
        overall_summary = "No profile-specific conflicts were detected in the available information."

    return {
        "overall_verdict": overall_verdict,
        "overall_summary": overall_summary,
        "allergy_warning_profiles": allergy_profiles,
        "profiles": evaluations,
        "profile_count": len(evaluations),
        "family_profiles_included": family_consent is not None,
        "family_consent_required": has_owned_family_profiles and family_consent is None,
        "disclaimer": "Each profile is evaluated independently. Results are screening guidance, not medical or food-safety certification.",
    }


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
        .limit(100)
    ).all()
    return [
        {
            "scan_id": str(s.id),
            "product_id": str(s.product_id) if s.product_id else None,
            "family_profile_id": str(s.family_profile_id) if s.family_profile_id else None,
            "product_name": (s.extracted_payload or {}).get("product_name"),
            "barcode": (s.extracted_payload or {}).get("barcode"),
            "scan_type": s.scan_type,
            "source_type": (s.extracted_payload or {}).get("source_type") or s.scan_type,
            "ocr_engine_used": s.ocr_engine_used,
            "nova_class": s.nova_class,
            "nutrition_grade": s.nutrition_grade,
            "allergens": (s.extracted_payload or {}).get("allergens") or [],
            "additives": (s.extracted_payload or {}).get("additives") or [],
            "verdict": s.recommendation.verdict.value if s.recommendation else None,
            "explanation": s.recommendation.explanation if s.recommendation else None,
            "main_concerns": s.recommendation.main_concerns if s.recommendation else [],
            "created_at": s.created_at.isoformat(),
        }
        for s in scans
    ]


@router.delete("/history/{scan_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an owned scan record")
def delete_recommendation_history_item(
    scan_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    scan = db.scalar(select(Scan).where(Scan.id == scan_id))
    if scan is None:
        raise HTTPException(status_code=404, detail="Scan record not found.")
    if scan.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied to another user's scan record.")
    db.delete(scan)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/insights", summary="Compute real scan & recommendation insights from database records")
def get_recommendation_insights(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    scans = db.scalars(
        select(Scan)
        .options(selectinload(Scan.recommendation))
        .where(Scan.user_id == current_user.id)
        .order_by(Scan.created_at.desc())
    ).all()

    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    suitable_count = 0
    caution_count = 0
    verify_count = 0
    avoid_count = 0
    weekly_scans = 0
    monthly_scans = 0
    additive_counter: Counter[str] = Counter()
    allergen_counter: Counter[str] = Counter()

    for s in scans:
        created = s.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if created >= week_ago:
            weekly_scans += 1
        if created >= month_ago:
            monthly_scans += 1

        if s.recommendation is not None:
            v = s.recommendation.verdict
            if v == RecommendationVerdict.BUY_CONDITIONAL:
                suitable_count += 1
            elif v == RecommendationVerdict.BUY_WITH_CAUTION:
                caution_count += 1
            elif v == RecommendationVerdict.VERIFY_BEFORE_BUYING:
                verify_count += 1
            elif v == RecommendationVerdict.AVOID_BUYING:
                avoid_count += 1

        payload = s.extracted_payload or {}
        for add in payload.get("additives") or []:
            additive_counter[str(add)] += 1
        for alg in payload.get("allergens") or []:
            allergen_counter[str(alg)] += 1

    return {
        "total_scans": len(scans),
        "suitable_count": suitable_count,
        "caution_count": caution_count,
        "verify_count": verify_count,
        "avoid_count": avoid_count,
        "weekly_scans": weekly_scans,
        "monthly_scans": monthly_scans,
        "top_flagged_additives": [{"name": k, "count": v} for k, v in additive_counter.most_common(5)],
        "top_allergens": [{"name": k, "count": v} for k, v in allergen_counter.most_common(5)],
    }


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
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    products = _resolve_compare_list(
        db=db,
        product_ids=payload.product_ids,
        barcodes=payload.barcodes,
        inline_products=payload.inline_products,
    )
    profile_dict = payload.profile.model_dump() if payload.profile else None
    family_profiles = _owned_consented_family_profiles(db, current_user)
    return compare_products_personalized(
        products,
        profile=profile_dict,
        family_profiles=family_profiles,
        db=db,
    )


@router.post("/alternatives", summary="Retrieve profile-filtered real healthier alternatives")
def personalized_alternatives_endpoint(
    payload: PersonalizedAlternativesRequest,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prod = _resolve_product_payload(
        db=db,
        product_id=payload.product_id,
        barcode=payload.barcode,
        product_payload=payload.product_payload,
    )
    profile_dict = payload.profile.model_dump() if payload.profile else None
    family_profiles = _owned_consented_family_profiles(db, current_user)
    return find_personalized_alternatives(
        db=db,
        target_product=prod,
        profile=profile_dict,
        family_profiles=family_profiles,
        limit=payload.limit,
        include_live_off=payload.include_live_off,
    )


@router.post("/assistant", summary="Ask the grounded local-first AI food assistant about a product or ingredient")
def assistant_endpoint(
    payload: AssistantQuestionRequest,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prod: dict[str, Any] | None = None
    if payload.scan_id is not None:
        if current_user is None:
            raise HTTPException(status_code=401, detail="Authentication required to reference a saved scan.")
        scan = db.scalar(select(Scan).options(selectinload(Scan.recommendation)).where(Scan.id == payload.scan_id))
        if scan is None:
            raise HTTPException(status_code=404, detail="Scan record not found.")
        if scan.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="Access denied to another user's scan.")
        prod = dict(scan.extracted_payload or {})
        if scan.product_id:
            prod["product_id"] = str(scan.product_id)
        if scan.recommendation:
            prod["verdict"] = scan.recommendation.verdict.value
            prod["explanation"] = scan.recommendation.explanation
    elif any((payload.product_id, payload.barcode, payload.product_payload)):
        prod = _resolve_product_payload(
            db=db,
            product_id=payload.product_id,
            barcode=payload.barcode,
            product_payload=payload.product_payload,
        )

    profile_dict = payload.profile.model_dump() if payload.profile else None
    if profile_dict is None and payload.family_profile_id is not None:
        if current_user is None:
            raise HTTPException(status_code=401, detail="Authentication required to reference a family profile.")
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
    elif profile_dict is None and payload.use_saved_profile and current_user is not None:
        consent = db.scalar(
            select(PrivacyConsent).where(
                PrivacyConsent.user_id == current_user.id,
                PrivacyConsent.consent_type == "health_profile",
                PrivacyConsent.granted.is_(True),
            )
        )
        if consent is not None:
            hp = db.scalar(select(HealthProfile).where(HealthProfile.user_id == current_user.id))
            if hp is not None:
                profile_dict = {
                    "profile_label": current_user.name,
                    "age": hp.age,
                    "conditions": hp.conditions,
                    "allergies": hp.allergies,
                    "dietary_preferences": hp.dietary_preferences,
                    "health_goals": hp.health_goals,
                }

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
        conversation_history=[turn.model_dump() for turn in payload.conversation_history],
        external_ai_consent=payload.external_ai_consent,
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
