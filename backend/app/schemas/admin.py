"""Typed request and response schemas for the administrator API."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, model_validator


AdminRoleName = Literal["super_admin", "product_manager", "complaint_reviewer", "analyst"]
MetricStatus = Literal["available", "unavailable"]


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    device_info: str | None = Field(default=None, max_length=255)


class AdminProfile(BaseModel):
    id: UUID
    name: str
    email: EmailStr
    role: AdminRoleName
    is_active: bool
    created_at: datetime


class AdminLoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in_minutes: int
    administrator: AdminProfile
    permissions: list[str]


class AdminMeResponse(AdminProfile):
    current_session_id: UUID
    permissions: list[str]


class AdminPermissionsResponse(BaseModel):
    role: AdminRoleName
    permissions: list[str]


class AdminSessionOut(BaseModel):
    id: UUID
    device_info: str | None
    ip_address: str | None
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    current: bool


class AdminSessionPage(BaseModel):
    items: list[AdminSessionOut]
    current_session_id: UUID


class DashboardMetric(BaseModel):
    key: str
    label: str
    value: int | None
    status: MetricStatus
    definition: str


class VerdictCount(BaseModel):
    verdict: str
    count: int


class DailyAnalysisCount(BaseModel):
    date: str
    total: int
    barcode: int
    ocr: int


class ComplaintStatusCount(BaseModel):
    status: str
    count: int


class RecentActivity(BaseModel):
    id: UUID
    actor_id: UUID | None
    actor_role: str
    action: str
    occurred_at: datetime
    target_type: str
    target_id: str | None
    outcome: str


class ModelSummary(BaseModel):
    model_name: str
    version: str | None
    dataset_source: str | None
    available: bool
    metrics: dict[str, float]
    limitation: str


class DashboardResponse(BaseModel):
    generated_at: datetime
    metrics: list[DashboardMetric]
    recommendation_distribution: list[VerdictCount]
    analysis_activity: list[DailyAnalysisCount]
    complaint_status: list[ComplaintStatusCount]
    recent_activities: list[RecentActivity]
    active_models: list[ModelSummary]


class ActivityPage(BaseModel):
    items: list[RecentActivity]
    total: int
    offset: int
    limit: int


class HealthComponent(BaseModel):
    status: Literal["ok", "degraded", "unavailable"]
    detail: str


class AdminHealthResponse(BaseModel):
    backend: HealthComponent
    database: HealthComponent
    ocr_engines: dict[str, object]
    active_models: list[ModelSummary]
    generated_at: datetime


class AdminAuditLogOut(BaseModel):
    id: UUID
    actor_id: UUID | None
    actor_role: str
    action: str
    occurred_at: datetime
    target_type: str
    target_id: str | None
    outcome: str


class AdminAuditLogPage(BaseModel):
    items: list[AdminAuditLogOut]
    total: int
    offset: int
    limit: int


class AdministratorOut(AdminProfile):
    pass


class AdministratorPage(BaseModel):
    items: list[AdministratorOut]
    total: int
    offset: int
    limit: int


class AdministratorUpdateRequest(BaseModel):
    role: AdminRoleName | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def require_a_change(self):
        if self.role is None and self.is_active is None:
            raise ValueError("Provide a role or activation change.")
        return self


class MessageResponse(BaseModel):
    message: str


class PageMeta(BaseModel):
    items: list[object]
    total: int
    offset: int
    limit: int


class CustomerAdminOut(BaseModel):
    id: UUID
    name: str
    email: EmailStr
    phone_masked: str
    created_at: datetime
    updated_at: datetime
    is_active: bool
    is_email_verified: bool
    last_activity_at: datetime | None


class CustomerAdminPage(BaseModel):
    items: list[CustomerAdminOut]
    total: int
    offset: int
    limit: int


class AccountStatusRequest(BaseModel):
    is_active: bool


class NutritionFactInput(BaseModel):
    nutrient_key: str = Field(min_length=1, max_length=64)
    value: float | None = Field(default=None, ge=0)
    unit: Literal["g", "mg", "kcal", "ml"] = "g"
    basis: Literal["per_100g", "per_100ml", "per_serving"] = "per_100g"
    status: Literal["unavailable", "verified", "provisional_ocr", "calculated"] = "unavailable"
    source: str = Field(default="manual", max_length=64)
    confidence: float | None = Field(default=None, ge=0, le=1)


class ProductAdminInput(BaseModel):
    barcode: str | None = Field(default=None, max_length=64)
    name: str = Field(min_length=2, max_length=255)
    brand: str | None = Field(default=None, max_length=160)
    variant: str | None = Field(default=None, max_length=160)
    category: str | None = Field(default=None, max_length=120)
    quantity_text: str | None = Field(default=None, max_length=64)
    serving_size_g: float | None = Field(default=None, gt=0)
    nutrition_basis: Literal["per_100g", "per_100ml", "per_serving"] = "per_100g"
    ingredients_raw: str | None = None
    image_url: str | None = Field(default=None, max_length=512)
    allergens: list[str] = Field(default_factory=list)
    additives: list[str] = Field(default_factory=list)
    data_sources: list[str] = Field(default_factory=list)
    verification_status: Literal["unverified", "provisional", "verified"] = "provisional"
    nutrition_facts: list[NutritionFactInput] = Field(default_factory=list)


class NutritionFactOut(NutritionFactInput):
    id: UUID


class ProductAdminOut(BaseModel):
    id: UUID
    barcode: str | None
    name: str
    brand: str | None
    variant: str | None
    category: str | None
    quantity_text: str | None
    serving_size_g: float | None
    nutrition_basis: str
    ingredients_raw: str | None
    image_url: str | None
    allergens: list[str]
    additives: list[str]
    data_sources: list[str]
    verification_status: str
    is_archived: bool
    created_at: datetime
    updated_at: datetime
    nutrition_facts: list[NutritionFactOut]


class ProductAdminPage(BaseModel):
    items: list[ProductAdminOut]
    total: int
    offset: int
    limit: int


class IngredientAdminInput(BaseModel):
    canonical_name: str = Field(min_length=2, max_length=180)
    aliases: list[str] = Field(default_factory=list)
    category: str | None = Field(default=None, max_length=80)
    is_vegan: bool | None = None
    is_vegetarian: bool | None = None
    description: str | None = None
    allergen_associations: list[str] = Field(default_factory=list)
    evidence_references: list[str] = Field(default_factory=list)
    verification_status: Literal["unverified", "provisional", "verified"] = "provisional"


class IngredientAdminOut(IngredientAdminInput):
    id: UUID
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class IngredientAdminPage(BaseModel):
    items: list[IngredientAdminOut]
    total: int
    offset: int
    limit: int


class AdditiveAdminInput(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    e_code: str | None = Field(default=None, max_length=32)
    name: str = Field(min_length=2, max_length=180)
    alternative_names: list[str] = Field(default_factory=list)
    functional_class: str = Field(min_length=2, max_length=80)
    purpose_explanation: str = Field(min_length=2)
    dietary_considerations: list[str] = Field(default_factory=list)
    regulatory_notes: str | None = None
    evidence_references: list[str] = Field(default_factory=list)
    verification_status: Literal["unverified", "provisional", "verified"] = "provisional"


class AdditiveAdminOut(AdditiveAdminInput):
    id: UUID
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class AdditiveAdminPage(BaseModel):
    items: list[AdditiveAdminOut]
    total: int
    offset: int
    limit: int


class AllergenAdminInput(BaseModel):
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=120)
    synonyms: list[str] = Field(default_factory=list)
    category: str | None = Field(default=None, max_length=80)
    associated_ingredients: list[str] = Field(default_factory=list)
    explicit_declarations: list[str] = Field(default_factory=list)
    precautionary_declarations: list[str] = Field(default_factory=list)
    severity_notes: str | None = None
    evidence_references: list[str] = Field(default_factory=list)
    verification_status: Literal["unverified", "provisional", "verified"] = "provisional"


class AllergenAdminOut(AllergenAdminInput):
    id: UUID
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class AllergenAdminPage(BaseModel):
    items: list[AllergenAdminOut]
    total: int
    offset: int
    limit: int


class NutritionCorrectionOut(BaseModel):
    id: UUID
    product_id: UUID
    submitted_by_user_id: UUID
    reviewed_by_admin_id: UUID | None
    field_name: str
    old_value: str | None
    new_value: str
    unit: str | None
    basis: str | None
    evidence_paths: list[str]
    status: str
    reason: str | None
    review_reason: str | None
    created_at: datetime
    reviewed_at: datetime | None


class NutritionCorrectionPage(BaseModel):
    items: list[NutritionCorrectionOut]
    total: int
    offset: int
    limit: int


class NutritionCorrectionReviewRequest(BaseModel):
    review_reason: str = Field(min_length=3, max_length=2000)
