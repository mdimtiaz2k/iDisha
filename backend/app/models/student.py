from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, String, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import (
    BOARD_ENUM,
    GENDER_ENUM,
    LOCATION_TYPE_ENUM,
    PROFILE_STAGE_ENUM,
    SES_LEVEL_ENUM,
    STUDENT_STREAM_ENUM,
    TimestampMixin,
    UUIDMixin,
    Base,
    Board,
    Gender,
    LocationType,
    ProfileStage,
    SESLevel,
    StudentStream,
)

if TYPE_CHECKING:
    from app.models.intake_session import IntakeSession
    from app.models.recommendation import Recommendation
    from app.models.school import School
    from app.models.student_profile import StudentProfile
    from app.models.user import User


class Student(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "students"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    school_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    class_grade: Mapped[str] = mapped_column(String(20), nullable=False)
    board: Mapped[Board] = mapped_column(BOARD_ENUM, nullable=False, index=True)
    stream: Mapped[StudentStream | None] = mapped_column(STUDENT_STREAM_ENUM, nullable=True, index=True)
    dob: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[Gender | None] = mapped_column(GENDER_ENUM, nullable=True)
    ses_level: Mapped[SESLevel | None] = mapped_column(SES_LEVEL_ENUM, nullable=True)
    location_type: Mapped[LocationType | None] = mapped_column(LOCATION_TYPE_ENUM, nullable=True)
    parent_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    parent_phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    parent_whatsapp: Mapped[str | None] = mapped_column(String(20), nullable=True)
    psych_scores: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    interests: Mapped[list | None] = mapped_column(JSON, nullable=True)
    hobbies: Mapped[str | None] = mapped_column(String(500), nullable=True)
    pre_survey_complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    consent_given: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    consent_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    consent_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    onboarding_link_token: Mapped[str | None] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=True,
    )
    link_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    profile_stage: Mapped[ProfileStage] = mapped_column(
        PROFILE_STAGE_ENUM,
        nullable=False,
        default=ProfileStage.INVITED,
        server_default=ProfileStage.INVITED.value,
        index=True,
    )

    user: Mapped[User] = relationship("User", back_populates="student", foreign_keys=[user_id])
    school: Mapped[School] = relationship("School", back_populates="students", foreign_keys=[school_id])
    intake_sessions: Mapped[list[IntakeSession]] = relationship(
        "IntakeSession",
        back_populates="student",
        cascade="all, delete-orphan",
    )
    profile: Mapped[StudentProfile | None] = relationship(
        "StudentProfile",
        back_populates="student",
        uselist=False,
        cascade="all, delete-orphan",
    )
    recommendations: Mapped[list[Recommendation]] = relationship(
        "Recommendation",
        back_populates="student",
        cascade="all, delete-orphan",
        order_by="Recommendation.rank",
    )


__all__ = ["Student"]
