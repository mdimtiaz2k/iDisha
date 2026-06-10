from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models import IntakeSessionStatus, Language


class IntakeSessionCreateSchema(BaseModel):
    language: Language = Language.EN


class IntakeMessageSchema(BaseModel):
    message: str = Field(min_length=1, max_length=3000)


class IntakeSessionCreateResponseSchema(BaseModel):
    session_id: UUID
    agent_message: str
    phase: str


class IntakeMessageResponseSchema(BaseModel):
    agent_message: str
    is_complete: bool
    phase: str


class IntakeSessionStatusResponseSchema(BaseModel):
    session_id: UUID
    student_id: UUID
    agent_id: str
    language: Language
    status: IntakeSessionStatus
    phase: str
    is_complete: bool
    current_question_index: int
    agent_message: str | None
    conversation_history: list[dict[str, Any]]
    collected_data: dict[str, Any]
    started_at: datetime
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


__all__ = [
    "IntakeMessageResponseSchema",
    "IntakeMessageSchema",
    "IntakeSessionCreateResponseSchema",
    "IntakeSessionCreateSchema",
    "IntakeSessionStatusResponseSchema",
]
