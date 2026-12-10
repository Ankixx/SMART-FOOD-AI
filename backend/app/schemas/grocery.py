"""Pydantic schemas for Phase 5B.2 Grocery List Management API."""

from datetime import datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, Field, field_validator, model_validator


def _strip_required(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Value cannot be blank.")
    return cleaned


class GroceryListCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _strip_required(value)


class GroceryListUpdateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _strip_required(value)


class GroceryItemCreateRequest(BaseModel):
    product_id: uuid.UUID | None = None
    custom_name: str | None = Field(default=None, min_length=1, max_length=180)
    quantity: str | None = Field(default=None, max_length=64)
    quantity_count: float = Field(default=1.0, gt=0)
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    currency: str = Field(default="INR", min_length=3, max_length=8)
    is_checked: bool = False

    @field_validator("custom_name")
    @classmethod
    def validate_custom_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _strip_required(value)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if len(cleaned) < 3:
            raise ValueError("Currency code must be at least 3 characters.")
        return cleaned

    @model_validator(mode="after")
    def ensure_name_or_product(self) -> "GroceryItemCreateRequest":
        if self.product_id is None and not self.custom_name:
            raise ValueError("Either product_id or custom_name must be provided.")
        return self


class GroceryItemUpdateRequest(BaseModel):
    custom_name: str | None = Field(default=None, min_length=1, max_length=180)
    quantity: str | None = Field(default=None, max_length=64)
    quantity_count: float | None = Field(default=None, gt=0)
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    currency: str | None = Field(default=None, min_length=3, max_length=8)
    is_checked: bool | None = None

    @field_validator("custom_name")
    @classmethod
    def validate_custom_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _strip_required(value)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if len(cleaned) < 3:
            raise ValueError("Currency code must be at least 3 characters.")
        return cleaned


class GroceryItemOut(BaseModel):
    id: uuid.UUID
    grocery_list_id: uuid.UUID
    product_id: uuid.UUID | None = None
    custom_name: str
    quantity: str | None = None
    quantity_count: float
    unit_price: Decimal | None = None
    line_total: Decimal | None = None
    currency: str
    price_source: str
    is_checked: bool
    last_verdict: str | None = None
    created_at: datetime
    updated_at: datetime


class GroceryListSummaryOut(BaseModel):
    id: uuid.UUID
    name: str
    total_items: int
    checked_items: int
    priced_items_count: int
    unpriced_items_count: int
    currency: str | None = "INR"
    has_mixed_currencies: bool = False
    available_price_subtotal: Decimal | None = None
    created_at: datetime
    updated_at: datetime


class GroceryListDetailOut(GroceryListSummaryOut):
    items: list[GroceryItemOut]


class GroceryListPaginatedOut(BaseModel):
    items: list[GroceryListSummaryOut]
    total: int
    limit: int
    offset: int
