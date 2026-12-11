"""Pydantic schemas for Milestone 5B customer health profiles, family profiles, and consents."""

from pydantic import BaseModel, Field


class PrivacyConsentUpdateRequest(BaseModel):
    consent_type: str = Field(..., pattern="^(health_profile|family_profiles|ai_vision|analytics)$")
    granted: bool


class PrivacyConsentOut(BaseModel):
    consent_type: str
    granted: bool
    granted_at: str | None
    revoked_at: str | None


class HealthProfileUpsertRequest(BaseModel):
    consent_granted: bool | None = None
    age: int | None = Field(default=None, ge=0, le=120)
    weight_kg: float | None = Field(default=None, gt=0, le=500)
    height_cm: float | None = Field(default=None, gt=0, le=300)
    blood_group: str | None = Field(default=None, max_length=8)
    conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    dietary_preferences: list[str] = Field(default_factory=list)
    health_goals: list[str] = Field(default_factory=list)


class HealthProfileOut(BaseModel):
    age: int | None = None
    weight_kg: float | None = None
    height_cm: float | None = None
    blood_group: str | None = None
    blood_group_note: str = "Optional metadata only; excluded from nutritional recommendations."
    conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    dietary_preferences: list[str] = Field(default_factory=list)
    health_goals: list[str] = Field(default_factory=list)
    updated_at: str | None = None


class FamilyProfileCreateRequest(BaseModel):
    member_name: str = Field(..., min_length=1, max_length=120)
    relationship_label: str = Field(..., min_length=1, max_length=64)
    age: int | None = Field(default=None, ge=0, le=120)
    conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    dietary_preferences: list[str] = Field(default_factory=list)
    health_goals: list[str] = Field(default_factory=list)


class FamilyProfileUpdateRequest(BaseModel):
    member_name: str | None = Field(default=None, min_length=1, max_length=120)
    relationship_label: str | None = Field(default=None, min_length=1, max_length=64)
    age: int | None = Field(default=None, ge=0, le=120)
    conditions: list[str] | None = None
    allergies: list[str] | None = None
    dietary_preferences: list[str] | None = None
    health_goals: list[str] | None = None


class FamilyProfileOut(BaseModel):
    id: str
    member_name: str
    relationship_label: str
    age: int | None
    conditions: list[str]
    allergies: list[str]
    dietary_preferences: list[str]
    health_goals: list[str]
    created_at: str
    updated_at: str
