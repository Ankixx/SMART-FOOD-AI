"""Core PostgreSQL / SQLAlchemy ORM models for SmartFood AI."""

from datetime import datetime
from enum import Enum
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SqlEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, json_dict, json_list, utcnow, uuid_pk


class UserRole(str, Enum):
    CUSTOMER = "customer"
    ADMIN = "admin"
    SUPER_ADMIN = "super_admin"
    MODERATOR = "moderator"


class AdminRole(str, Enum):
    SUPER_ADMIN = "super_admin"
    PRODUCT_MANAGER = "product_manager"
    COMPLAINT_REVIEWER = "complaint_reviewer"
    ANALYST = "analyst"


class DataStatus(str, Enum):
    UNAVAILABLE = "unavailable"
    VERIFIED = "verified"
    PROVISIONAL_OCR = "provisional_ocr"
    CALCULATED = "calculated"


class RecommendationVerdict(str, Enum):
    BUY_CONDITIONAL = "BUY — CONDITIONAL CHOICE"
    BUY_WITH_CAUTION = "BUY WITH CAUTION"
    AVOID_BUYING = "AVOID BUYING"
    VERIFY_BEFORE_BUYING = "VERIFY BEFORE BUYING"


class ComplaintStatus(str, Enum):
    SUBMITTED = "Submitted"
    UNDER_REVIEW = "Under review"
    ADDITIONAL_INFO_REQUIRED = "Additional information required"
    RESOLVED = "Resolved"
    REJECTED = "Rejected"


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = uuid_pk()
    role: Mapped[UserRole] = mapped_column(
        SqlEnum(UserRole, name="user_role"), default=UserRole.CUSTOMER, nullable=False
    )
    # Kept separate from UserRole so customer auth and existing mobile JWT claims stay compatible.
    admin_role: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_suspended: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    two_factor_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    two_factor_secret_enc: Mapped[str | None] = mapped_column(String(255), nullable=True)
    preferred_language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    notification_preferences: Mapped[dict] = json_dict()
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    sessions: Mapped[list["UserSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    health_profile: Mapped["HealthProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    family_profiles: Mapped[list["FamilyProfile"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    refresh_token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    device_info: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="sessions")


class EmailVerificationToken(Base):
    __tablename__ = "email_verification_tokens"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)  # verify_email | reset_password
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PrivacyConsent(Base):
    __tablename__ = "privacy_consents"
    __table_args__ = (UniqueConstraint("user_id", "consent_type", name="uq_user_consent_type"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    consent_type: Mapped[str] = mapped_column(String(64), nullable=False)  # health_profile | family_profiles | ai_vision | analytics
    granted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class HealthProfile(Base, TimestampMixin):
    __tablename__ = "health_profiles"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    height_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Stored strictly as optional profile metadata; never used to drive nutritional advice.
    blood_group: Mapped[str | None] = mapped_column(String(8), nullable=True)
    conditions: Mapped[list] = json_list()
    allergies: Mapped[list] = json_list()
    dietary_preferences: Mapped[list] = json_list()
    health_goals: Mapped[list] = json_list()

    user: Mapped["User"] = relationship(back_populates="health_profile")


class FamilyProfile(Base, TimestampMixin):
    __tablename__ = "family_profiles"

    id: Mapped[uuid.UUID] = uuid_pk()
    owner_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    member_name: Mapped[str] = mapped_column(String(120), nullable=False)
    relationship_label: Mapped[str] = mapped_column(String(64), nullable=False)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    conditions: Mapped[list] = json_list()
    allergies: Mapped[list] = json_list()
    dietary_preferences: Mapped[list] = json_list()
    health_goals: Mapped[list] = json_list()

    owner: Mapped["User"] = relationship(back_populates="family_profiles")


class Product(Base, TimestampMixin):
    __tablename__ = "products"

    id: Mapped[uuid.UUID] = uuid_pk()
    barcode: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    brand: Mapped[str | None] = mapped_column(String(160), nullable=True)
    variant: Mapped[str | None] = mapped_column(String(160), nullable=True)
    category: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    quantity_text: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nutrition_basis: Mapped[str] = mapped_column(String(32), default="per_100g", nullable=False)
    serving_size_g: Mapped[float | None] = mapped_column(Float, nullable=True)
    ingredients_raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_primary: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="provisional", nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    allergens: Mapped[list] = json_list()
    additives: Mapped[list] = json_list()
    data_sources: Mapped[list] = json_list()
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    nutrition_facts: Mapped[list["ProductNutritionFact"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )


class ProductNutritionFact(Base, TimestampMixin):
    __tablename__ = "product_nutrition_facts"
    __table_args__ = (UniqueConstraint("product_id", "nutrient_key", "basis", name="uq_product_nutrient_basis"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    nutrient_key: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[float | None] = mapped_column(Numeric(10, 3), nullable=True)  # Missing is NULL, never 0
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    basis: Mapped[str] = mapped_column(String(32), default="per_100g", nullable=False)
    status: Mapped[DataStatus] = mapped_column(
        SqlEnum(DataStatus, name="data_status"), default=DataStatus.UNAVAILABLE, nullable=False
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)

    product: Mapped["Product"] = relationship(back_populates="nutrition_facts")


class IngredientReference(Base, TimestampMixin):
    __tablename__ = "ingredients"

    id: Mapped[uuid.UUID] = uuid_pk()
    canonical_name: Mapped[str] = mapped_column(String(180), unique=True, index=True, nullable=False)
    aliases: Mapped[list] = json_list()
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_vegan: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_vegetarian: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    allergen_associations: Mapped[list] = json_list()
    evidence_references: Mapped[list] = json_list()
    verification_status: Mapped[str] = mapped_column(String(32), default="provisional", nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AdditiveReference(Base, TimestampMixin):
    __tablename__ = "additives"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    functional_class: Mapped[str] = mapped_column(String(80), nullable=False)
    purpose_explanation: Mapped[str] = mapped_column(Text, nullable=False)
    regulatory_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    alternative_names: Mapped[list] = json_list()
    dietary_considerations: Mapped[list] = json_list()
    e_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    evidence_references: Mapped[list] = json_list()
    verification_status: Mapped[str] = mapped_column(String(32), default="provisional", nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AllergenReference(Base, TimestampMixin):
    __tablename__ = "allergen_references"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    synonyms: Mapped[list] = json_list()
    severity_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    associated_ingredients: Mapped[list] = json_list()
    explicit_declarations: Mapped[list] = json_list()
    precautionary_declarations: Mapped[list] = json_list()
    evidence_references: Mapped[list] = json_list()
    verification_status: Mapped[str] = mapped_column(String(32), default="provisional", nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class NutritionCorrection(Base):
    __tablename__ = "nutrition_corrections"

    id: Mapped[uuid.UUID] = uuid_pk()
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    submitted_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    reviewed_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    old_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    new_value: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    basis: Mapped[str | None] = mapped_column(String(32), nullable=True)
    evidence_paths: Mapped[list] = json_list()
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RecommendationRuleVersion(Base):
    __tablename__ = "recommendation_rule_versions"

    id: Mapped[uuid.UUID] = uuid_pk()
    version_tag: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    rules_config: Mapped[dict] = json_dict()
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Scan(Base):
    __tablename__ = "scans"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("family_profiles.id", ondelete="SET NULL"), nullable=True
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True
    )
    scan_type: Mapped[str] = mapped_column(String(32), nullable=False)
    image_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    ocr_engine_used: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ocr_raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    extracted_payload: Mapped[dict] = json_dict()
    provenance_map: Mapped[dict] = json_dict()
    conflicts: Mapped[list] = json_list()
    nova_class: Mapped[int | None] = mapped_column(Integer, nullable=True)
    nova_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    nutrition_grade: Mapped[str | None] = mapped_column(String(4), nullable=True)
    grade_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_completeness_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)

    recommendation: Mapped["Recommendation | None"] = relationship(
        back_populates="scan", uselist=False, cascade="all, delete-orphan"
    )


class Recommendation(Base):
    __tablename__ = "recommendations"

    id: Mapped[uuid.UUID] = uuid_pk()
    scan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"), unique=True)
    rule_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("recommendation_rule_versions.id", ondelete="SET NULL"), nullable=True
    )
    verdict: Mapped[RecommendationVerdict] = mapped_column(
        SqlEnum(RecommendationVerdict, name="recommendation_verdict"), nullable=False
    )
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    main_concerns: Mapped[list] = json_list()
    relevant_measurements: Mapped[dict] = json_dict()
    personalized_reasons: Mapped[list] = json_list()
    missing_information: Mapped[list] = json_list()
    suggested_next_action: Mapped[str] = mapped_column(Text, nullable=False)
    alternatives: Mapped[list] = json_list()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    scan: Mapped["Scan"] = relationship(back_populates="recommendation")


class SavedProduct(Base):
    __tablename__ = "saved_products"
    __table_args__ = (UniqueConstraint("user_id", "product_id", name="uq_saved_user_product"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class GroceryList(Base, TimestampMixin):
    __tablename__ = "grocery_lists"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)

    items: Mapped[list["GroceryListItem"]] = relationship(back_populates="grocery_list", cascade="all, delete-orphan")


class GroceryListItem(Base, TimestampMixin):
    __tablename__ = "grocery_list_items"

    id: Mapped[uuid.UUID] = uuid_pk()
    grocery_list_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("grocery_lists.id", ondelete="CASCADE"), index=True
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL"), nullable=True
    )
    custom_name: Mapped[str] = mapped_column(String(180), nullable=False)
    quantity: Mapped[str | None] = mapped_column(String(64), nullable=True)
    quantity_count: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    unit_price: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)  # Missing price is NULL, never invented
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    price_source: Mapped[str] = mapped_column(String(32), default="unavailable", nullable=False)
    is_checked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_verdict: Mapped[str | None] = mapped_column(String(64), nullable=True)

    grocery_list: Mapped["GroceryList"] = relationship(back_populates="items")


class GroceryBillEstimate(Base):
    __tablename__ = "grocery_bill_estimates"

    id: Mapped[uuid.UUID] = uuid_pk()
    bill_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    grocery_list_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("grocery_lists.id", ondelete="SET NULL"), nullable=True
    )
    list_name: Mapped[str] = mapped_column(String(120), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    subtotal: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    total: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    priced_items_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unpriced_items_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_snapshot: Mapped[list] = json_list()
    is_official_invoice: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SavedReport(Base):
    __tablename__ = "saved_reports"

    id: Mapped[uuid.UUID] = uuid_pk()
    report_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    scan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scans.id", ondelete="SET NULL"), nullable=True
    )
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    included_health_profile: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    report_payload: Mapped[dict] = json_dict()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="general", nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Complaint(Base, TimestampMixin):
    __tablename__ = "complaints"

    id: Mapped[uuid.UUID] = uuid_pk()
    ticket_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    scan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("scans.id", ondelete="SET NULL"), nullable=True)
    product_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    brand: Mapped[str | None] = mapped_column(String(160), nullable=True)
    barcode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    manufacturer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    batch_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    mfg_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    expiry_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    identified_concerns: Mapped[list] = json_list()
    evidence_paths: Mapped[list] = json_list()
    is_draft: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    submitted_to_authority: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[ComplaintStatus] = mapped_column(
        SqlEnum(ComplaintStatus, name="complaint_status"), default=ComplaintStatus.SUBMITTED, nullable=False
    )
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class MLModelVersion(Base):
    __tablename__ = "ml_model_versions"

    id: Mapped[uuid.UUID] = uuid_pk()
    model_name: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    version_tag: Mapped[str] = mapped_column(String(64), nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(512), nullable=False)
    dataset_source: Mapped[str] = mapped_column(String(255), nullable=False)
    metrics: Mapped[dict] = json_dict()
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class FeatureFlag(Base):
    __tablename__ = "feature_flags"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Announcement(Base):
    __tablename__ = "announcements"

    id: Mapped[uuid.UUID] = uuid_pk()
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    audience: Mapped[str] = mapped_column(String(32), default="all", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class ApkRelease(Base):
    __tablename__ = "apk_releases"

    id: Mapped[uuid.UUID] = uuid_pk()
    version_name: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    version_code: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    min_android_sdk: Mapped[int | None] = mapped_column(Integer, nullable=True)
    file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    release_notes: Mapped[str] = mapped_column(Text, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    package_name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    signature_status: Mapped[str] = mapped_column(String(20), default="unavailable", nullable=False)
    certificate_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_debug: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_recommended: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


Index("uq_apk_recommended", ApkRelease.is_recommended, unique=True,
      postgresql_where=ApkRelease.is_recommended.is_(True), sqlite_where=ApkRelease.is_recommended.is_(True))


class WebsiteContent(Base):
    __tablename__ = "website_contents"

    slug: Mapped[str] = mapped_column(String(80), primary_key=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    content_json: Mapped[dict] = json_dict()
    updated_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), default="about", nullable=False)
    locale: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    published_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ContentRevision(Base):
    __tablename__ = "website_content_revisions"
    __table_args__ = (UniqueConstraint("slug", "version", name="uq_content_version"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    slug: Mapped[str] = mapped_column(ForeignKey("website_contents.slug"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


@event.listens_for(ContentRevision, "before_update")
@event.listens_for(ContentRevision, "before_delete")
def _prevent_content_revision_changes(_mapper, _connection, _target):
    raise ValueError("Content revisions are immutable.")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_resource", "resource_type", "resource_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict] = json_dict()
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)


@event.listens_for(AuditLog, "before_update")
def _prevent_audit_log_update(_mapper, _connection, _target) -> None:
    raise ValueError("Audit log records are immutable.")


@event.listens_for(AuditLog, "before_delete")
def _prevent_audit_log_delete(_mapper, _connection, _target) -> None:
    raise ValueError("Audit log records are immutable.")


class ApiUsageLog(Base):
    __tablename__ = "api_usage_logs"

    id: Mapped[uuid.UUID] = uuid_pk()
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    path: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)


class ErrorLog(Base):
    __tablename__ = "error_logs"

    id: Mapped[uuid.UUID] = uuid_pk()
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), default="error", nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    context_json: Mapped[dict] = json_dict()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)
