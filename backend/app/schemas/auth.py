from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, model_validator


class OTPRequestSchema(BaseModel):
    email: EmailStr | None = None
    phone: str | None = None

    @model_validator(mode="after")
    def validate_contact(self) -> "OTPRequestSchema":
        if not self.email and not self.phone:
            raise ValueError("At least one of email or phone is required")
        return self


class OTPVerifySchema(BaseModel):
    otp: str
    phone_or_email: str | None = None
    phone: str | None = None
    email: str | None = None

    @model_validator(mode="after")
    def resolve_contact(self) -> "OTPVerifySchema":
        if not self.phone_or_email:
            self.phone_or_email = self.phone or self.email or ""
        if not self.phone_or_email:
            raise ValueError("One of phone_or_email, phone, or email is required")
        return self


class AdminLoginSchema(BaseModel):
    email: EmailStr
    password: str


class TokenResponseSchema(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    role: str
    user_id: str


class RefreshTokenSchema(BaseModel):
    refresh_token: str


class UserSchema(BaseModel):
    id: UUID
    email: str | None
    phone: str | None
    name: str | None
    role: str
    school_id: UUID | None
    preferred_language: str
    student_id: UUID | None = None
    consent_given: bool = False
    profile_stage: str | None = None

    model_config = ConfigDict(from_attributes=True)


__all__ = [
    "AdminLoginSchema",
    "OTPRequestSchema",
    "OTPVerifySchema",
    "RefreshTokenSchema",
    "TokenResponseSchema",
    "UserSchema",
]
