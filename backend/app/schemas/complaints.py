"""Pydantic schemas for simple internal food complaint reporting."""

from datetime import datetime
import uuid

from pydantic import BaseModel, Field, field_validator


class ComplaintCreateRequest(BaseModel):
    product_id: uuid.UUID | None = None
    scan_id: uuid.UUID | None = None
    product_name: str | None = Field(default=None, max_length=255)
    brand: str | None = Field(default=None, max_length=160)
    barcode: str | None = Field(default=None, max_length=64)
    manufacturer: str | None = Field(default=None, max_length=255)
    batch_number: str | None = Field(default=None, max_length=80)
    mfg_date: str | None = Field(default=None, max_length=32)
    expiry_date: str | None = Field(default=None, max_length=32)
    category: str = Field(..., min_length=1, max_length=80)
    description: str = Field(..., min_length=10, max_length=4000)
    identified_concerns: list[str] = Field(default_factory=list)
    is_draft: bool = False

    @field_validator("category", "description")
    @classmethod
    def strip_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class ComplaintOut(BaseModel):
    id: uuid.UUID
    ticket_code: str
    product_id: uuid.UUID | None = None
    scan_id: uuid.UUID | None = None
    product_name: str | None = None
    brand: str | None = None
    barcode: str | None = None
    manufacturer: str | None = None
    batch_number: str | None = None
    mfg_date: str | None = None
    expiry_date: str | None = None
    category: str
    description: str
    identified_concerns: list[str]
    evidence_paths: list[str]
    is_draft: bool
    submitted_to_authority: bool
    authority_notice: str = (
        "Internal SmartFood AI record only. Complaints are not automatically submitted to government authorities."
    )
    status: str
    created_at: datetime
    updated_at: datetime


class ComplaintListOut(BaseModel):
    items: list[ComplaintOut]
    total: int
    limit: int
    offset: int
