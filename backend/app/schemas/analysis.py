"""Pydantic schemas for structured food label analysis responses (Flutter & React ready)."""

from typing import Any
from pydantic import BaseModel, Field


class NutrientItemSchema(BaseModel):
    value: float | None = None
    unit: str
    basis: str
    status: str  # unavailable | verified | provisional_ocr | calculated
    source: str
    confidence: float | None = None
    warning: str | None = None


class NutritionAnalysisSchema(BaseModel):
    basis_detected: str
    equivalent_basis: str | None = None
    serving_size_g: float | None = None
    completeness_ratio: float
    warnings: list[str] = Field(default_factory=list)
    nutrients: dict[str, NutrientItemSchema]


class AdditiveItemSchema(BaseModel):
    code: str
    e_code: str | None = None
    name: str
    functional_class: str
    purpose_explanation: str
    is_vegan: bool | None = None
    is_vegetarian: bool | None = None
    matched_via: list[str] = Field(default_factory=list)


class AllergenItemSchema(BaseModel):
    code: str
    name: str
    declaration_type: str  # explicit | precautionary_may_contain
    matched_terms: list[str] = Field(default_factory=list)
    severity_notes: str | None = None


class TextAnalysisRequest(BaseModel):
    product_name: str | None = Field(default=None, max_length=255)
    ingredients_text: str = Field(default="", max_length=12000)
    nutrition_text: str = Field(default="", max_length=12000)
    source: str = Field(default="manual_entry", max_length=64)
    default_status: str = Field(default="provisional_ocr", max_length=32)


class FoodAnalysisResponse(BaseModel):
    product_name: str | None = None
    ocr_summary: dict[str, Any] | None = None
    label_metadata: dict[str, Any] = Field(default_factory=dict)
    ingredients_extracted: list[str]
    matched_ingredients: list[dict[str, Any]]
    additives_detected: list[AdditiveItemSchema]
    explicit_allergens: list[AllergenItemSchema]
    precautionary_allergens: list[AllergenItemSchema]
    dietary_screening: dict[str, Any]
    nutrition: NutritionAnalysisSchema
    ml_predictions: dict[str, Any]
    warnings: list[str] = Field(default_factory=list)
    disclaimers: list[str] = Field(default_factory=list)
