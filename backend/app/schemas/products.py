"""Pydantic schemas for Phase 3 product lookup, search, fusion, corrections, comparison, and alternatives."""

from typing import Any
import uuid

from pydantic import BaseModel, Field


class ManualProductCreateRequest(BaseModel):
    barcode: str | None = Field(default=None, max_length=64)
    name: str = Field(..., min_length=1, max_length=255)
    brand: str | None = Field(default=None, max_length=160)
    variant: str | None = Field(default=None, max_length=160)
    category: str | None = Field(default=None, max_length=120)
    quantity_text: str | None = Field(default=None, max_length=64)
    serving_size_g: float | None = Field(default=None, gt=0)
    nutrition_basis: str = Field(default="per_100g", pattern="^(per_100g|per_100ml|per_serving)$")
    ingredients_text: str | None = Field(default=None, max_length=12000)
    nutrients: dict[str, float | None] = Field(default_factory=dict)


class OCRSourceInput(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    brand: str | None = Field(default=None, max_length=160)
    variant: str | None = Field(default=None, max_length=160)
    quantity_text: str | None = Field(default=None, max_length=64)
    ingredients_text: str = Field(default="", max_length=12000)
    nutrition_text: str = Field(default="", max_length=12000)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ManualOverridesInput(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    brand: str | None = Field(default=None, max_length=160)
    variant: str | None = Field(default=None, max_length=160)
    category: str | None = Field(default=None, max_length=120)
    quantity_text: str | None = Field(default=None, max_length=64)
    serving_size_g: float | None = Field(default=None, gt=0)
    nutrition_basis: str | None = Field(default=None, pattern="^(per_100g|per_100ml|per_serving)$")
    ingredients_text: str | None = Field(default=None, max_length=12000)
    nutrients: dict[str, float | None] = Field(default_factory=dict)


class DataFusionRequest(BaseModel):
    barcode: str | None = Field(default=None, max_length=64)
    force_refresh_barcode: bool = False
    ocr_source: OCRSourceInput | None = None
    manual_overrides: ManualOverridesInput | None = None


class CorrectionCreateRequest(BaseModel):
    field_name: str = Field(..., min_length=1, max_length=64)
    new_value: str = Field(..., min_length=1, max_length=2000)
    reason: str | None = Field(default=None, max_length=1000)
    apply_immediately: bool = False


class CorrectionResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    field_name: str
    old_value: str | None
    new_value: str
    status: str
    reason: str | None
    created_at: str
    reviewed_at: str | None


class ProductCompareRequest(BaseModel):
    product_ids: list[uuid.UUID] = Field(default_factory=list)
    barcodes: list[str] = Field(default_factory=list)
    inline_products: list[dict[str, Any]] = Field(default_factory=list)
