"""Validated, versioned, and auditable prototype screening rules configuration."""

from typing import Any
import uuid

from pydantic import BaseModel, Field, ConfigDict, model_validator
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models import AuditLog, RecommendationRuleVersion


class BasisThresholds(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    high_sugar_g: float = Field(gt=0, le=100)
    high_added_sugar_g: float = Field(gt=0, le=100)
    high_saturated_fat_g: float = Field(gt=0, le=100)
    high_trans_fat_g: float = Field(ge=0, le=50)
    high_sodium_mg: float = Field(gt=0, le=20000)
    high_energy_kcal: float = Field(gt=0, le=1000)
    high_cholesterol_mg: float = Field(gt=0, le=2000)


class ConditionMultipliers(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    diabetes_sugar_multiplier: float = Field(default=0.55, gt=0.1, le=1.0)
    hypertension_sodium_multiplier: float = Field(default=0.60, gt=0.1, le=1.0)
    heart_sat_fat_multiplier: float = Field(default=0.65, gt=0.1, le=1.0)
    weight_loss_energy_multiplier: float = Field(default=0.80, gt=0.2, le=1.0)


class ScreeningRulesConfig(BaseModel):
    """Strict schema for configurable prototype screening thresholds and explanations."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    category: str = Field(default="nutrition", min_length=1, max_length=80)
    description: str = Field(default="", max_length=2000)
    references: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def preserve_safeguards(self):
        defaults = globals().get("DEFAULT_RULES_CONFIG")
        if defaults is not None:
            if self.allergen_alias_map != defaults.allergen_alias_map:
                raise ValueError("Baseline allergen aliases are protected.")
            if set(self.critical_nutrients) != set(defaults.critical_nutrients):
                raise ValueError("Critical missing-data checks are protected.")
            if set(self.supported_dietary_preferences) != set(defaults.supported_dietary_preferences):
                raise ValueError("Dietary safeguards are protected.")
            if set(self.explanation_templates) != set(defaults.explanation_templates):
                raise ValueError("All four verdict explanations are required.")
            if any(not v.strip() or len(v) > 2000 for v in self.explanation_templates.values()):
                raise ValueError("Explanations must contain 1 to 2000 characters.")
        return self

    rule_label: str = "Prototype Food Label Screening Rules (Non-Medical)"
    min_completeness_for_buy: float = Field(default=0.40, ge=0.1, le=1.0)
    min_ocr_confidence_for_buy: float = Field(default=0.65, ge=0.1, le=1.0)
    critical_nutrients: list[str] = Field(
        default_factory=lambda: ["energy_kcal", "total_sugars_g", "saturated_fat_g", "sodium_mg"]
    )
    per_100g: BasisThresholds = Field(
        default_factory=lambda: BasisThresholds(
            high_sugar_g=15.0,
            high_added_sugar_g=10.0,
            high_saturated_fat_g=5.0,
            high_trans_fat_g=0.2,
            high_sodium_mg=500.0,
            high_energy_kcal=450.0,
            high_cholesterol_mg=100.0,
        )
    )
    per_100ml: BasisThresholds = Field(
        default_factory=lambda: BasisThresholds(
            high_sugar_g=7.5,
            high_added_sugar_g=5.0,
            high_saturated_fat_g=2.5,
            high_trans_fat_g=0.1,
            high_sodium_mg=250.0,
            high_energy_kcal=100.0,
            high_cholesterol_mg=50.0,
        )
    )
    condition_multipliers: ConditionMultipliers = Field(default_factory=ConditionMultipliers)
    supported_dietary_preferences: list[str] = Field(
        default_factory=lambda: [
            "vegan",
            "vegetarian",
            "gluten_free",
            "lactose_free",
            "low_sugar",
            "low_sodium",
            "low_fat",
        ]
    )
    allergen_alias_map: dict[str, str] = Field(
        default_factory=lambda: {
            "milk": "MILK",
            "dairy": "MILK",
            "lactose": "MILK",
            "wheat": "GLUTEN_WHEAT",
            "gluten": "GLUTEN_WHEAT",
            "celiac": "GLUTEN_WHEAT",
            "soy": "SOY",
            "soya": "SOY",
            "peanut": "PEANUT",
            "peanuts": "PEANUT",
            "groundnut": "PEANUT",
            "tree nut": "TREE_NUTS",
            "tree nuts": "TREE_NUTS",
            "almond": "TREE_NUTS",
            "cashew": "TREE_NUTS",
            "walnut": "TREE_NUTS",
            "hazelnut": "TREE_NUTS",
            "pistachio": "TREE_NUTS",
            "egg": "EGG",
            "eggs": "EGG",
            "fish": "FISH",
            "shellfish": "CRUSTACEANS",
            "crustacean": "CRUSTACEANS",
            "sesame": "SESAME",
            "mustard": "MUSTARD",
            "sulphite": "SULPHITES",
            "sulfite": "SULPHITES",
            "celery": "CELERY",
            "lupin": "LUPIN",
            "mollusc": "MOLLUSCS",
        }
    )
    explanation_templates: dict[str, str] = Field(
        default_factory=lambda: {
            "BUY — CONDITIONAL CHOICE": "Available validated data shows no allergy, dietary, or threshold concerns for the selected profile. Check the physical pack for recent formulation updates.",
            "BUY WITH CAUTION": "Nutritional or processing concerns were identified for your selected profile. Consider moderating portion size or choosing a lower-concern alternative.",
            "AVOID BUYING": "Credible ingredient or allergen evidence conflicts directly with your selected allergy or dietary restriction.",
            "VERIFY BEFORE BUYING": "Critical label information is missing, low-confidence from OCR, precautionary, or conflicting across sources. Inspect the physical packaging before buying.",
        }
    )


DEFAULT_RULES_VERSION_TAG = "rules-v1.0.0"
DEFAULT_RULES_CONFIG = ScreeningRulesConfig()


def get_active_rules_record(db: Session | None) -> tuple[uuid.UUID | None, str, ScreeningRulesConfig]:
    """Load the active validated rule version from DB, or return built-in default rules."""
    if db is None:
        return None, DEFAULT_RULES_VERSION_TAG, DEFAULT_RULES_CONFIG
    row = db.scalar(
        select(RecommendationRuleVersion)
        .where(RecommendationRuleVersion.is_active.is_(True))
        .order_by(RecommendationRuleVersion.created_at.desc())
    )
    if row is None:
        return None, DEFAULT_RULES_VERSION_TAG, DEFAULT_RULES_CONFIG
    parsed = ScreeningRulesConfig.model_validate(row.rules_config)
    return row.id, row.version_tag, parsed


def create_rules_version(
    db: Session,
    version_tag: str,
    rules_config: dict[str, Any],
    admin_user_id: uuid.UUID,
    notes: str | None = None,
    activate: bool = True,
    ip_address: str | None = None,
) -> RecommendationRuleVersion:
    """Validate and persist a new versioned recommendation rule configuration with audit log."""
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(601001)"))
    validated = ScreeningRulesConfig.model_validate(rules_config)
    existing = db.scalar(
        select(RecommendationRuleVersion).where(RecommendationRuleVersion.version_tag == version_tag)
    )
    if existing is not None:
        raise ValueError(f"Rule version '{version_tag}' already exists.")

    if activate:
        active_rows = db.scalars(
            select(RecommendationRuleVersion).where(RecommendationRuleVersion.is_active.is_(True))
        ).all()
        for row in active_rows:
            row.is_active = False

    record = RecommendationRuleVersion(
        version_tag=version_tag,
        rules_config=validated.model_dump(),
        is_active=activate,
        created_by_admin_id=admin_user_id,
        notes=notes,
    )
    db.add(record)
    db.flush()

    db.add(
        AuditLog(
            actor_user_id=admin_user_id,
            actor_role="admin",
            action="recommendation_rule_created",
            resource_type="recommendation_rule_version",
            resource_id=str(record.id),
            metadata_json={"version_tag": version_tag, "activated": activate, "notes": notes},
            ip_address=ip_address,
        )
    )
    db.commit()
    db.refresh(record)
    return record


def activate_rules_version(
    db: Session,
    version_tag: str,
    admin_user_id: uuid.UUID,
    ip_address: str | None = None,
) -> RecommendationRuleVersion:
    """Activate or roll back to a previously stored validated rule version with audit log."""
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(601001)"))
    target = db.scalar(
        select(RecommendationRuleVersion).where(RecommendationRuleVersion.version_tag == version_tag)
    )
    if target is None:
        raise LookupError(f"Rule version '{version_tag}' not found.")

    # Re-validate stored config before activation
    ScreeningRulesConfig.model_validate(target.rules_config)

    for row in db.scalars(select(RecommendationRuleVersion)).all():
        row.is_active = row.id == target.id

    db.add(
        AuditLog(
            actor_user_id=admin_user_id,
            actor_role="admin",
            action="recommendation_rule_activated",
            resource_type="recommendation_rule_version",
            resource_id=str(target.id),
            metadata_json={"version_tag": version_tag},
            ip_address=ip_address,
        )
    )
    db.commit()
    db.refresh(target)
    return target


def list_rules_versions(db: Session) -> list[RecommendationRuleVersion]:
    return list(
        db.scalars(
            select(RecommendationRuleVersion).order_by(RecommendationRuleVersion.created_at.desc())
        ).all()
    )
