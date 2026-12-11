"""Customer profile, privacy consent, family profile, and multilingual endpoints."""

from typing import Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.db.base import utcnow
from app.db.models import FamilyProfile, HealthProfile, PrivacyConsent, User
from app.db.session import get_db
from app.schemas.customer import (
    FamilyProfileCreateRequest,
    FamilyProfileOut,
    FamilyProfileUpdateRequest,
    HealthProfileOut,
    HealthProfileUpsertRequest,
    PrivacyConsentOut,
    PrivacyConsentUpdateRequest,
)
from app.services.i18n import get_i18n_bundle

router = APIRouter(prefix="/customer", tags=["customer-profiles"])


def _consent_out(row: PrivacyConsent) -> PrivacyConsentOut:
    return PrivacyConsentOut(
        consent_type=row.consent_type,
        granted=row.granted,
        granted_at=row.granted_at.isoformat() if row.granted_at else None,
        revoked_at=row.revoked_at.isoformat() if row.revoked_at else None,
    )


def _health_out(hp: HealthProfile) -> HealthProfileOut:
    return HealthProfileOut(
        age=hp.age,
        weight_kg=hp.weight_kg,
        height_cm=hp.height_cm,
        blood_group=hp.blood_group,
        conditions=hp.conditions or [],
        allergies=hp.allergies or [],
        dietary_preferences=hp.dietary_preferences or [],
        health_goals=hp.health_goals or [],
        updated_at=hp.updated_at.isoformat() if hp.updated_at else None,
    )


def _family_out(fp: FamilyProfile) -> FamilyProfileOut:
    return FamilyProfileOut(
        id=str(fp.id),
        member_name=fp.member_name,
        relationship_label=fp.relationship_label,
        age=fp.age,
        conditions=fp.conditions or [],
        allergies=fp.allergies or [],
        dietary_preferences=fp.dietary_preferences or [],
        health_goals=fp.health_goals or [],
        created_at=fp.created_at.isoformat(),
        updated_at=fp.updated_at.isoformat(),
    )


def _require_family_profile_consent(db: Session, user_id: uuid.UUID) -> None:
    consent = db.scalar(
        select(PrivacyConsent).where(
            PrivacyConsent.user_id == user_id,
            PrivacyConsent.consent_type == "family_profiles",
            PrivacyConsent.granted.is_(True),
        )
    )
    if consent is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit consent ('family_profiles') is required before storing or updating family health data.",
        )


@router.get("/i18n/{lang}", summary="Retrieve localized verdict, disclaimer, and UI strings (en, kn, hi)")
def get_localization_bundle(lang: str) -> dict[str, Any]:
    return get_i18n_bundle(lang)


@router.get("/consents", response_model=list[PrivacyConsentOut], summary="List customer privacy consents")
def list_consents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PrivacyConsentOut]:
    rows = db.scalars(select(PrivacyConsent).where(PrivacyConsent.user_id == current_user.id)).all()
    by_type = {r.consent_type: r for r in rows}
    out: list[PrivacyConsentOut] = []
    for ctype in ("health_profile", "family_profiles", "ai_vision", "analytics"):
        if ctype in by_type:
            out.append(_consent_out(by_type[ctype]))
        else:
            out.append(PrivacyConsentOut(consent_type=ctype, granted=False, granted_at=None, revoked_at=None))
    return out


@router.put("/consents", response_model=PrivacyConsentOut, summary="Grant or revoke a privacy consent")
def update_consent(
    payload: PrivacyConsentUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PrivacyConsentOut:
    row = db.scalar(
        select(PrivacyConsent).where(
            PrivacyConsent.user_id == current_user.id,
            PrivacyConsent.consent_type == payload.consent_type,
        )
    )
    now = utcnow()
    if row is None:
        row = PrivacyConsent(
            user_id=current_user.id,
            consent_type=payload.consent_type,
            granted=payload.granted,
            granted_at=now if payload.granted else None,
            revoked_at=None if payload.granted else now,
        )
        db.add(row)
    else:
        row.granted = payload.granted
        if payload.granted:
            row.granted_at = now
            row.revoked_at = None
        else:
            row.revoked_at = now
    db.commit()
    db.refresh(row)
    return _consent_out(row)


@router.get("/health-profile", response_model=HealthProfileOut | None, summary="Get authenticated customer's optional health profile")
def get_health_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HealthProfileOut | None:
    hp = db.scalar(select(HealthProfile).where(HealthProfile.user_id == current_user.id))
    if hp is None:
        return None
    return _health_out(hp)


@router.put("/health-profile", response_model=HealthProfileOut, summary="Create or update optional health profile (requires explicit consent)")
def upsert_health_profile(
    payload: HealthProfileUpsertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HealthProfileOut:
    consent = db.scalar(
        select(PrivacyConsent).where(
            PrivacyConsent.user_id == current_user.id,
            PrivacyConsent.consent_type == "health_profile",
        )
    )
    now = utcnow()
    if payload.consent_granted is True:
        if consent is None:
            consent = PrivacyConsent(
                user_id=current_user.id,
                consent_type="health_profile",
                granted=True,
                granted_at=now,
            )
            db.add(consent)
        else:
            consent.granted = True
            consent.granted_at = now
            consent.revoked_at = None
    elif consent is None or not consent.granted:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit consent ('health_profile') is required before storing sensitive health data.",
        )

    hp = db.scalar(select(HealthProfile).where(HealthProfile.user_id == current_user.id))
    if hp is None:
        hp = HealthProfile(
            user_id=current_user.id,
            age=payload.age,
            weight_kg=payload.weight_kg,
            height_cm=payload.height_cm,
            blood_group=payload.blood_group,
            conditions=payload.conditions,
            allergies=payload.allergies,
            dietary_preferences=payload.dietary_preferences,
            health_goals=payload.health_goals,
        )
        db.add(hp)
    else:
        hp.age = payload.age
        hp.weight_kg = payload.weight_kg
        hp.height_cm = payload.height_cm
        hp.blood_group = payload.blood_group
        hp.conditions = payload.conditions
        hp.allergies = payload.allergies
        hp.dietary_preferences = payload.dietary_preferences
        hp.health_goals = payload.health_goals

    db.commit()
    db.refresh(hp)
    return _health_out(hp)


@router.delete("/health-profile", summary="Delete optional health profile")
def delete_health_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    hp = db.scalar(select(HealthProfile).where(HealthProfile.user_id == current_user.id))
    if hp is not None:
        db.delete(hp)
        db.commit()
    return {"status": "health_profile_deleted"}


@router.get("/family-profiles", response_model=list[FamilyProfileOut], summary="List customer's family profiles")
def list_family_profiles(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FamilyProfileOut]:
    rows = db.scalars(
        select(FamilyProfile)
        .where(FamilyProfile.owner_user_id == current_user.id)
        .order_by(FamilyProfile.created_at.asc())
    ).all()
    return [_family_out(r) for r in rows]


@router.post("/family-profiles", response_model=FamilyProfileOut, status_code=201, summary="Create a family member profile")
def create_family_profile(
    payload: FamilyProfileCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyProfileOut:
    _require_family_profile_consent(db, current_user.id)
    fp = FamilyProfile(
        owner_user_id=current_user.id,
        member_name=payload.member_name.strip(),
        relationship_label=payload.relationship_label.strip(),
        age=payload.age,
        conditions=payload.conditions,
        allergies=payload.allergies,
        dietary_preferences=payload.dietary_preferences,
        health_goals=payload.health_goals,
    )
    db.add(fp)
    db.commit()
    db.refresh(fp)
    return _family_out(fp)


@router.patch("/family-profiles/{family_id}", response_model=FamilyProfileOut, summary="Update a family member profile")
def update_family_profile(
    family_id: uuid.UUID,
    payload: FamilyProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FamilyProfileOut:
    fp = db.scalar(select(FamilyProfile).where(FamilyProfile.id == family_id))
    if fp is None:
        raise HTTPException(status_code=404, detail="Family profile not found.")
    if fp.owner_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied to another user's family profile.")

    _require_family_profile_consent(db, current_user.id)
    for field in ("member_name", "relationship_label", "age", "conditions", "allergies", "dietary_preferences", "health_goals"):
        val = getattr(payload, field)
        if val is not None:
            setattr(fp, field, val.strip() if isinstance(val, str) else val)

    db.commit()
    db.refresh(fp)
    return _family_out(fp)


@router.delete("/family-profiles/{family_id}", summary="Delete a family member profile")
def delete_family_profile(
    family_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    fp = db.scalar(select(FamilyProfile).where(FamilyProfile.id == family_id))
    if fp is None:
        raise HTTPException(status_code=404, detail="Family profile not found.")
    if fp.owner_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied to another user's family profile.")
    db.delete(fp)
    db.commit()
    return {"status": "family_profile_deleted"}
