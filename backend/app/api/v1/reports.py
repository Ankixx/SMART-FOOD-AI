"""PDF food analysis report endpoints using SavedReport and ReportLab."""

from typing import Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.v1.deps import get_current_user
from app.db.models import HealthProfile, Notification, PrivacyConsent, Product, SavedReport, Scan, User
from app.db.session import get_db
from app.schemas.reports import ReportCreateRequest, SavedReportListOut, SavedReportOut
from app.services.report_pdf import generate_analysis_report_pdf

router = APIRouter(prefix="/reports", tags=["analysis-reports"])


def _to_report_out(report: SavedReport) -> SavedReportOut:
    return SavedReportOut(
        id=report.id,
        report_code=report.report_code,
        scan_id=report.scan_id,
        product_name=report.product_name,
        language=report.language,
        included_health_profile=report.included_health_profile,
        report_payload=report.report_payload or {},
        created_at=report.created_at,
    )


def _get_owned_report(db: Session, report_id: uuid.UUID, user_id: uuid.UUID) -> SavedReport:
    report = db.scalar(
        select(SavedReport).where(
            SavedReport.id == report_id,
            SavedReport.user_id == user_id,
        )
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    return report


def _has_health_consent(db: Session, user_id: uuid.UUID) -> bool:
    consent = db.scalar(
        select(PrivacyConsent).where(
            PrivacyConsent.user_id == user_id,
            PrivacyConsent.consent_type == "health_profile",
            PrivacyConsent.granted.is_(True),
        )
    )
    return consent is not None


def _has_family_consent(db: Session, user_id: uuid.UUID) -> bool:
    consent = db.scalar(
        select(PrivacyConsent).where(
            PrivacyConsent.user_id == user_id,
            PrivacyConsent.consent_type == "family_profiles",
            PrivacyConsent.granted.is_(True),
        )
    )
    return consent is not None


def _normalize_nutrients_from_dict(raw_nutrients: Any) -> list[dict[str, Any]]:
    if isinstance(raw_nutrients, list):
        return raw_nutrients
    if not isinstance(raw_nutrients, dict):
        return []
    items: list[dict[str, Any]] = []
    for key, val in raw_nutrients.items():
        if isinstance(val, dict):
            items.append(
                {
                    "name": key,
                    "value": val.get("value"),
                    "unit": val.get("unit") or "",
                    "status": val.get("status") or ("unavailable" if val.get("value") is None else "provisional"),
                }
            )
        else:
            items.append(
                {
                    "name": key,
                    "value": val,
                    "unit": "",
                    "status": "unavailable" if val is None else "provisional",
                }
            )
    return items


def _optional_report_sections(
    raw: dict[str, Any],
    *,
    include_health: bool,
    include_family: bool,
) -> dict[str, Any]:
    sections: dict[str, Any] = {}
    product_info = {
        key: raw.get(key)
        for key in ("brand", "barcode", "category", "nutrition_basis")
        if raw.get(key) is not None
    }
    if product_info:
        sections["product_information"] = product_info

    sources = raw.get("information_sources") or raw.get("sources")
    if isinstance(sources, (list, dict, str)):
        sections["information_sources"] = sources
    limitations = raw.get("data_limitations") or raw.get("limitations")
    if isinstance(limitations, list):
        sections["data_limitations"] = [str(item) for item in limitations]

    comparison = raw.get("comparison")
    if isinstance(comparison, dict):
        safe_comparison = {
            key: comparison.get(key)
            for key in (
                "ranking_status",
                "conclusion",
                "refusal_reasons",
                "nutrient_differences",
                "disclaimer",
            )
            if comparison.get(key) is not None
        }
        safe_products: list[dict[str, Any]] = []
        for product in comparison.get("products") or []:
            if not isinstance(product, dict):
                continue
            safe_product = {
                key: product.get(key)
                for key in (
                    "name",
                    "brand",
                    "barcode",
                    "category",
                    "nutrition_basis",
                    "completeness_ratio",
                    "metrics",
                    "metric_units",
                    "nutrient_statuses",
                    "ingredients_text",
                    "additives",
                    "explicit_allergens",
                    "precautionary_allergens",
                    "sources",
                    "nova_class",
                    "nutrition_grade",
                )
                if product.get(key) is not None
            }
            if include_health:
                for key in (
                    "personalized_verdict",
                    "personalized_explanation",
                    "personalized_reasons",
                    "allergy_concerns",
                    "dietary_conflicts",
                ):
                    if product.get(key) is not None:
                        safe_product[key] = product[key]
            safe_products.append(safe_product)
        safe_comparison["products"] = safe_products
        if include_health:
            for key in ("recommended_relative_choice", "recommended_for_profile", "goal_fit_explanation"):
                if comparison.get(key) is not None:
                    safe_comparison[key] = comparison[key]
        sections["comparison"] = safe_comparison

    if include_family:
        family_analysis = raw.get("family_analysis")
        if not isinstance(family_analysis, dict):
            recommendation = raw.get("recommendation")
            family_analysis = (
                recommendation.get("family_analysis")
                if isinstance(recommendation, dict)
                else None
            )
        if isinstance(family_analysis, dict):
            safe_profiles: list[dict[str, Any]] = []
            for profile in family_analysis.get("profiles") or []:
                if not isinstance(profile, dict):
                    continue
                safe_profile = {
                    key: profile.get(key)
                    for key in (
                        "profile_label",
                        "verdict",
                        "simple_explanation",
                        "main_reasons",
                        "dietary_conflicts",
                        "nutrition_concerns",
                        "missing_information",
                        "verification_instructions",
                    )
                    if profile.get(key) is not None
                }
                safe_profile["allergy_concerns"] = [
                    {
                        key: concern.get(key)
                        for key in ("severity", "declaration_type", "allergen", "reason")
                        if concern.get(key) is not None
                    }
                    for concern in profile.get("allergy_concerns") or []
                    if isinstance(concern, dict)
                ]
                safe_profiles.append(safe_profile)
            sections["family_analysis"] = {
                key: family_analysis.get(key)
                for key in ("overall_verdict", "overall_summary", "profile_count")
                if family_analysis.get(key) is not None
            }
            sections["family_analysis"]["profiles"] = safe_profiles
    if include_health or include_family:
        alternatives = raw.get("healthier_alternatives") or raw.get("alternatives")
        if isinstance(alternatives, dict):
            alternatives = alternatives.get("alternatives") or []
        if isinstance(alternatives, list):
            sections["healthier_alternatives"] = [
                {
                    key: item.get(key)
                    for key in ("name", "brand", "category", "nutrition_basis", "nutrition_grade", "nova_class", "reasons", "source")
                    if item.get(key) is not None
                }
                for item in alternatives
                if isinstance(item, dict)
            ]
    return sections


def _build_report_payload_from_scan(
    db: Session,
    scan: Scan,
    *,
    product_name_override: str | None,
    language: str,
    include_health: bool,
) -> tuple[str, dict[str, Any]]:
    extracted = scan.extracted_payload or {}
    product = db.get(Product, scan.product_id) if scan.product_id else None

    product_name = (
        product_name_override
        or (product.name if product else None)
        or extracted.get("product_name")
        or "Analyzed Food Product"
    )
    ingredients_text = (product.ingredients_raw if product and product.ingredients_raw else None) or extracted.get(
        "ingredients_text"
    )

    nutrients: list[dict[str, Any]] = []
    if product and product.nutrition_facts:
        for nf in product.nutrition_facts:
            nutrients.append(
                {
                    "name": nf.nutrient_key,
                    "value": float(nf.value) if nf.value is not None else None,
                    "unit": nf.unit,
                    "status": nf.status.value if hasattr(nf.status, "value") else str(nf.status),
                }
            )
    else:
        nutrients = _normalize_nutrients_from_dict(extracted.get("nutrients"))

    rec_payload: dict[str, Any] = {}
    if scan.recommendation is not None:
        rec = scan.recommendation
        rec_payload = {
            "verdict": rec.verdict.value if hasattr(rec.verdict, "value") else str(rec.verdict),
            "explanation": rec.explanation,
            "main_concerns": rec.main_concerns or [],
            "suggested_next_action": rec.suggested_next_action,
        }
        if include_health:
            rec_payload["personalized_reasons"] = rec.personalized_reasons or []

    payload: dict[str, Any] = {
        "product_name": product_name,
        "language": language,
        "analysis_date": scan.created_at.isoformat(),
        "data_source": scan.ocr_engine_used or scan.scan_type,
        "included_health_profile": include_health,
        "ingredients_text": ingredients_text,
        "nutrients": nutrients,
        "allergens": extracted.get("allergens") or [],
        "additives": extracted.get("additives") or [],
        "ml_predictions": {
            "nova_class": scan.nova_class,
            "nova_confidence": scan.nova_confidence,
            "nutrition_grade": scan.nutrition_grade,
            "grade_confidence": scan.grade_confidence,
        },
        "recommendation": rec_payload,
    }
    return product_name[:255], payload


@router.post(
    "",
    response_model=SavedReportOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a saved food analysis report",
)
def create_report(
    payload: ReportCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SavedReportOut:
    include_health = bool(payload.include_health_profile and _has_health_consent(db, current_user.id))
    include_family = _has_family_consent(db, current_user.id)

    if payload.scan_id is not None:
        scan = db.scalar(
            select(Scan)
            .options(selectinload(Scan.recommendation))
            .where(Scan.id == payload.scan_id, Scan.user_id == current_user.id)
        )
        if scan is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found.")
        product_name, report_payload = _build_report_payload_from_scan(
            db,
            scan,
            product_name_override=payload.product_name,
            language=payload.language,
            include_health=include_health,
        )
        report_payload.update(
            _optional_report_sections(
                payload.analysis_payload or {},
                include_health=include_health,
                include_family=include_family,
            )
        )
    else:
        raw = payload.analysis_payload or {}
        product_name = (payload.product_name or raw.get("product_name") or "").strip()
        if not product_name:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="product_name is required when scan_id is not provided.",
            )
        rec = dict(raw.get("recommendation") or {})
        if not include_health:
            rec.pop("personalized_reasons", None)
            rec.pop("personalized_explanation", None)
        if not include_family:
            rec.pop("family_analysis", None)
        report_payload = {
            "product_name": product_name,
            "language": payload.language,
            "analysis_date": raw.get("analysis_date"),
            "data_source": raw.get("data_source") or raw.get("source") or "analysis_payload",
            "included_health_profile": include_health,
            "ingredients_text": raw.get("ingredients_text"),
            "nutrients": _normalize_nutrients_from_dict(raw.get("nutrients")),
            "allergens": raw.get("allergens") or [],
            "explicit_allergens": raw.get("explicit_allergens") or [],
            "precautionary_allergens": raw.get("precautionary_allergens") or [],
            "additives": raw.get("additives") or [],
            "ml_predictions": raw.get("ml_predictions")
            or {
                "nova_class": raw.get("nova_class"),
                "nova_confidence": raw.get("nova_confidence"),
                "nutrition_grade": raw.get("nutrition_grade"),
                "grade_confidence": raw.get("grade_confidence"),
            },
            "recommendation": rec,
            "comparison": {},
            "information_sources": raw.get("information_sources") or [raw.get("data_source") or "analysis_payload"],
            "data_limitations": raw.get("data_limitations") or [],
        }
        report_payload.update(
            _optional_report_sections(
                raw,
                include_health=include_health,
                include_family=include_family,
            )
        )

    if include_health:
        hp = db.scalar(select(HealthProfile).where(HealthProfile.user_id == current_user.id))
        if hp is not None:
            report_payload["health_profile_context"] = {
                "conditions": hp.conditions or [],
                "allergies": hp.allergies or [],
                "dietary_preferences": hp.dietary_preferences or [],
                "health_goals": hp.health_goals or [],
            }

    report = SavedReport(
        report_code=f"SF-RPT-{uuid.uuid4().hex[:8].upper()}",
        user_id=current_user.id,
        scan_id=payload.scan_id,
        product_name=product_name[:255],
        language=payload.language,
        included_health_profile=include_health,
        report_payload=report_payload,
    )
    db.add(report)
    db.add(Notification(user_id=current_user.id, category="report", title="Report available",
                        body=f"{report.report_code} is ready to view."))
    db.commit()
    db.refresh(report)
    return _to_report_out(report)


@router.get(
    "",
    response_model=SavedReportListOut,
    summary="List saved analysis reports owned by the authenticated user",
)
def list_reports(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SavedReportListOut:
    total = (
        db.scalar(
            select(func.count())
            .select_from(SavedReport)
            .where(SavedReport.user_id == current_user.id)
        )
        or 0
    )
    rows = db.scalars(
        select(SavedReport)
        .where(SavedReport.user_id == current_user.id)
        .order_by(SavedReport.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return SavedReportListOut(
        items=[_to_report_out(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{report_id}",
    response_model=SavedReportOut,
    summary="Retrieve a saved analysis report",
)
def get_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SavedReportOut:
    return _to_report_out(_get_owned_report(db, report_id, current_user.id))


@router.get(
    "/{report_id}/pdf",
    summary="Download a PDF analysis report",
)
def download_report_pdf(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    report = _get_owned_report(db, report_id, current_user.id)
    pdf_bytes = generate_analysis_report_pdf(
        report.report_payload or {},
        report_code=report.report_code,
        created_at=report.created_at,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{report.report_code}.pdf"'},
    )


@router.delete(
    "/{report_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an owned analysis report",
)
def delete_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    report = _get_owned_report(db, report_id, current_user.id)
    db.delete(report)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
