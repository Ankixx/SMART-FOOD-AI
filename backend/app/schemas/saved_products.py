"""Pydantic schemas for Phase 5B.1 Saved Products API."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field


class SavedProductCreateRequest(BaseModel):
    product_id: uuid.UUID
    notes: str | None = Field(default=None, max_length=2000)


class SavedProductUpdateRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=2000)


class SavedProductMetadataOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    barcode: str | None = None
    name: str
    brand: str | None = None
    variant: str | None = None
    category: str | None = None
    quantity_text: str | None = None
    nutrition_basis: str
    serving_size_g: float | None = None
    source_primary: str
    verification_status: str


class SavedProductOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    notes: str | None = None
    created_at: datetime
    product: SavedProductMetadataOut


class SavedProductListOut(BaseModel):
    items: list[SavedProductOut]
    total: int
    limit: int
    offset: int
