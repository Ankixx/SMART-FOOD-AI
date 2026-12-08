"""Pydantic schemas for customer registration, login, session management, password reset, and account deletion."""

from pydantic import BaseModel, EmailStr, Field, model_validator


class CustomerRegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=7, max_length=24, pattern=r"^[0-9+\-\s()]{7,24}$")
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)
    preferred_language: str = Field(default="en", pattern="^(en|kn|hi)$")

    @model_validator(mode="after")
    def passwords_match(self):
        if self.password != self.confirm_password:
            raise ValueError("Password and confirm_password do not match.")
        return self


class CustomerLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = True
    device_info: str | None = Field(default=None, max_length=255)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16)


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., min_length=16)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=16)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @model_validator(mode="after")
    def passwords_match(self):
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class CustomerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, min_length=7, max_length=24, pattern=r"^[0-9+\-\s()]{7,24}$")
    preferred_language: str | None = Field(default=None, pattern="^(en|kn|hi)$")


class AccountDeleteRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)
    confirmation_text: str = Field(..., min_length=4, max_length=32)


class CustomerProfileOut(BaseModel):
    id: str
    name: str
    email: str
    phone: str
    role: str
    is_email_verified: bool
    preferred_language: str
    created_at: str


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: CustomerProfileOut
