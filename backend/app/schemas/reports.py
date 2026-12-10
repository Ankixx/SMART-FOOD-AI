"""Pydantic schemas for PDF food analysis reports."""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, Field, model_validator


class ReportCreateRequest(BaseModel):
    scan_id: uuid.UUID | None = None
    product_name: str | None = Field(default=None, min_length=1, max_length=255)
    language: str = Field(default="en", pattern="^(en|kn|hi)$")
    include_health_profile: bool = False
    analysis_payload: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_source(self) -> "ReportCreateRequest":
        if self.scan_id is None and self.analysis_payload is None:
            raise ValueError("Either scan_id or analysis_payload must be provided.")
        return self


class SavedReportOut(BaseModel):
    id: uuid.UUID
    report_code: str
    scan_id: uuid.UUID | None = None
    product_name: str
    language: str
    included_health_profile: bool
    report_payload: dict[str, Any]
    created_at: datetime


class SavedReportListOut(BaseModel):
    items: list[SavedReportOut]
    total: int
    limit: int
    offset: int
