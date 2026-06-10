from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Float, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import TimestampMixin, UUIDMixin, Base

if TYPE_CHECKING:
    from app.models.student import Student


class StudentProfile(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "student_profiles"

    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    profile_vector: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    riasec_scores: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False, default=dict)
    big5_scores: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False, default=dict)
    academic_scores: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False, default=dict)
    social_signals: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    gaps_flagged: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    built_by_agent: Mapped[str] = mapped_column(String(20), nullable=False, default="A7", server_default="A7")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")

    student: Mapped[Student] = relationship("Student", back_populates="profile")


__all__ = ["StudentProfile"]
