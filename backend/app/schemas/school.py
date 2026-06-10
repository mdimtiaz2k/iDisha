from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models import Board


class SchoolCreateSchema(BaseModel):
    name: str
    district: str
    state: str
    board: Board
    admin_name: str
    admin_email: str
    admin_phone: str


class SchoolUpdateSchema(BaseModel):
    name: str | None = None
    district: str | None = None
    state: str | None = None
    board: Board | None = None
    admin_name: str | None = None
    admin_email: str | None = None
    admin_phone: str | None = None


class SchoolResponseSchema(BaseModel):
    id: UUID
    name: str
    district: str
    state: str
    board: Board
    admin_name: str
    admin_email: str
    admin_phone: str
    status: str
    students_count: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SchoolInviteSchema(BaseModel):
    school_id: UUID


class SchoolOnboardCompleteSchema(BaseModel):
    name: str
    password: str


__all__ = [
    "SchoolCreateSchema",
    "SchoolInviteSchema",
    "SchoolOnboardCompleteSchema",
    "SchoolResponseSchema",
    "SchoolUpdateSchema",
]
