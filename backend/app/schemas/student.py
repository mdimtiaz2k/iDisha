from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_serializer


class StudentCreateSchema(BaseModel):
    name: str
    email: str | None = None
    phone: str | None = None
    class_grade: str
    dob: date | None = None
    gender: str | None = None
    ses_level: str | None = None
    location_type: str | None = None
    parent_name: str | None = None
    parent_phone: str | None = None
    parent_whatsapp: str | None = None


class StudentResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    school_id: UUID
    class_grade: str

    @field_serializer("id", "user_id", "school_id")
    def serialize_uuid(self, v: UUID) -> str:
        return str(v)
    board: str | None = None
    stream: str | None = None
    dob: date | None = None
    gender: str | None = None
    ses_level: str | None = None
    location_type: str | None = None
    parent_name: str | None = None
    parent_phone: str | None = None
    consent_given: bool
    profile_stage: str
    psych_scores: dict | None = None
    created_at: datetime
    name: str | None = None
    email: str | None = None


class StudentListResponse(BaseModel):
    items: list[StudentResponseSchema]
    total: int
    page: int
    page_size: int


class PreSurveySchema(BaseModel):
    stream: str | None = None
    interests: list[str] = []
    hobbies: str | None = None


class SendOnboardingLinkResponse(BaseModel):
    student_id: str
    link_sent: bool
    channel: str
    onboarding_url: str
