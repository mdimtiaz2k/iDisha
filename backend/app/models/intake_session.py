from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import INTAKE_SESSION_STATUS_ENUM, LANGUAGE_ENUM, TimestampMixin, UUIDMixin, Base, IntakeSessionStatus, Language

if TYPE_CHECKING:
    from app.models.student import Student


class IntakeSession(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "intake_sessions"

    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    agent_id: Mapped[str] = mapped_column(String(20), nullable=False, default="A3", server_default="A3")
    language: Mapped[Language] = mapped_column(
        LANGUAGE_ENUM,
        nullable=False,
        default=Language.EN,
        server_default=Language.EN.value,
    )
    status: Mapped[IntakeSessionStatus] = mapped_column(
        INTAKE_SESSION_STATUS_ENUM,
        nullable=False,
        default=IntakeSessionStatus.ACTIVE,
        server_default=IntakeSessionStatus.ACTIVE.value,
        index=True,
    )
    conversation_history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    current_question_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    collected_data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    student: Mapped[Student] = relationship("Student", back_populates="intake_sessions")


__all__ = ["IntakeSession"]
