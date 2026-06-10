from __future__ import annotations

from datetime import date

from sqlalchemy import JSON, Date, Float, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class FairnessSnapshot(UUIDMixin, TimestampMixin, Base):
    """Nightly aggregated fairness metrics. One row per day."""
    __tablename__ = "fairness_snapshots"

    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True, index=True)
    total_recommendations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ses_scores: Mapped[dict] = mapped_column(JSON, nullable=True)
    gender_scores: Mapped[dict] = mapped_column(JSON, nullable=True)
    location_scores: Mapped[dict] = mapped_column(JSON, nullable=True)
    ses_gap: Mapped[float | None] = mapped_column(Float, nullable=True)
    gender_gap: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_gap: Mapped[float | None] = mapped_column(Float, nullable=True)
    alerts: Mapped[list | None] = mapped_column(JSON, nullable=True)


__all__ = ["FairnessSnapshot"]
