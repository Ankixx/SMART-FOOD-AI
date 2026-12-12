"""Pydantic schemas for personalized recommendations, comparison, alternatives, assistant, and rules."""

from typing import Any, Literal
import uuid

from pydantic import BaseModel, Field


class ScreeningProfileInput(BaseModel):
    profile_label: str | None = Field(default=None, max_length=120)
    age: int | None = Field(default=None, ge=0, le=120)
    weight_kg: float | None = Field(default=None, gt=0, le=500)
    height_cm: float | None = Field(default=None, gt=0, le=300)
    # Stored/accepted as optional metadata only; never drives nutritional logic.
    blood_group: str | None = Field(default=None, max_length=8)
    conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    dietary_preferences: list[str] = Field(default_factory=list)
    health_goals: list[str] = Field(default_factory=list)


class RecommendationEvaluateRequest(BaseModel):
    product_id: uuid.UUID | None = None
    barcode: str | None = Field(default=None, max_length=64)
    product_name: str | None = Field(default=None, max_length=255)
    ingredients_text: str | None = Field(default=None, max_length=12000)
    nutrition_text: str | None = Field(default=None, max_length=12000)
    product_payload: dict[str, Any] | None = None
    profile: ScreeningProfileInput | None = None
    include_alternatives: bool = False


class SavedProfileEvaluateRequest(BaseModel):
    product_id: uuid.UUID | None = None
    barcode: str | None = Field(default=None, max_length=64)
    product_name: str | None = Field(default=None, max_length=255)
    ingredients_text: str | None = Field(default=None, max_length=12000)
    nutrition_text: str | None = Field(default=None, max_length=12000)
    product_payload: dict[str, Any] | None = None
    family_profile_id: uuid.UUID | None = None
    include_alternatives: bool = False


class PersonalizedCompareRequest(BaseModel):
    product_ids: list[uuid.UUID] = Field(default_factory=list)
    barcodes: list[str] = Field(default_factory=list)
    inline_products: list[dict[str, Any]] = Field(default_factory=list)
    profile: ScreeningProfileInput | None = None


class PersonalizedAlternativesRequest(BaseModel):
    product_id: uuid.UUID | None = None
    barcode: str | None = Field(default=None, max_length=64)
    product_payload: dict[str, Any] | None = None
    profile: ScreeningProfileInput | None = None
    limit: int = Field(default=5, ge=1, le=10)
    include_live_off: bool = True


class AssistantConversationTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2000)


class AssistantQuestionRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)
    scan_id: uuid.UUID | None = None
    family_profile_id: uuid.UUID | None = None
    use_saved_profile: bool = False
    product_id: uuid.UUID | None = None
    barcode: str | None = Field(default=None, max_length=64)
    product_payload: dict[str, Any] | None = None
    profile: ScreeningProfileInput | None = None
    comparison_inline_products: list[dict[str, Any]] = Field(default_factory=list)
    include_alternatives: bool = False
    conversation_history: list[AssistantConversationTurn] = Field(default_factory=list, max_length=12)
    external_ai_consent: bool = False


class RuleVersionCreateRequest(BaseModel):
    version_tag: str = Field(..., min_length=2, max_length=64)
    rules_config: dict[str, Any]
    notes: str | None = Field(default=None, max_length=1000)
    activate: bool = True
