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
