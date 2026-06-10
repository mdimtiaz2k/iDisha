from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, Float, ForeignKey, Integer, JSON, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import (
    RECOMMENDATION_CONFIDENCE_BAND_ENUM,
    TimestampMixin,
    UUIDMixin,
    Base,
    RecommendationConfidenceBand,
)

if TYPE_CHECKING:
    from app.models.student import Student


class Recommendation(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "recommendations"

    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    career_cluster: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    path_score: Mapped[float] = mapped_column(Float, nullable=False)
    score_a: Mapped[float] = mapped_column(Float, nullable=False)
    score_b: Mapped[float] = mapped_column(Float, nullable=False)
    score_c: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_band: Mapped[RecommendationConfidenceBand] = mapped_column(
        RECOMMENDATION_CONFIDENCE_BAND_ENUM,
        nullable=False,
        index=True,
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    sample_roles: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    entry_paths: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    explanation_rule_trace: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    explanation_features: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    explanation_contextual: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_by_agent_11b: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    counselor_approved: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    counselor_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    student: Mapped[Student] = relationship("Student", back_populates="recommendations")


__all__ = ["Recommendation"]
