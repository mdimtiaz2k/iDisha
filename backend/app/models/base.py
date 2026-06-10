from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class UserRole(str, enum.Enum):
    PLATFORM_ADMIN = "platform_admin"
    SCHOOL_ADMIN = "school_admin"
    COUNSELOR = "counselor"
    STUDENT = "student"
    PARENT = "parent"


class Language(str, enum.Enum):
    EN = "en"
    HI = "hi"


class Board(str, enum.Enum):
    CBSE = "CBSE"
    ICSE = "ICSE"
    RBSE = "RBSE"
    MSBSHSE = "MSBSHSE"
    TN_STATE = "TN_STATE"
    UP_STATE = "UP_STATE"
    OTHER = "OTHER"


class SchoolStatus(str, enum.Enum):
    INVITED = "invited"
    ONBOARDING = "onboarding"
    ACTIVE = "active"
    SUSPENDED = "suspended"


class StudentStream(str, enum.Enum):
    SCIENCE_PCM = "science_pcm"
    SCIENCE_PCB = "science_pcb"
    COMMERCE = "commerce"
    ARTS = "arts"
    VOCATIONAL = "vocational"
    UNDECIDED = "undecided"


class Gender(str, enum.Enum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"
    PREFER_NOT_TO_SAY = "prefer_not_to_say"


class SESLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class LocationType(str, enum.Enum):
    RURAL = "rural"
    SEMI_URBAN = "semi_urban"
    URBAN = "urban"


class ProfileStage(str, enum.Enum):
    INVITED = "invited"
    CONSENTED = "consented"
    INTAKE_PARTIAL = "intake_partial"
    INTAKE_COMPLETE = "intake_complete"
    PROFILED = "profiled"
    RECOMMENDED = "recommended"
    NEEDS_RETAKE = "needs_retake"
    REPORT_SENT = "report_sent"


class IntakeSessionStatus(str, enum.Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETE = "complete"
    ABANDONED = "abandoned"


class RecommendationConfidenceBand(str, enum.Enum):
    HIGH = "high"
    MEDIUM = "medium"
    WATCH = "watch"
    LOW = "low"


class UUIDMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


USER_ROLE_ENUM = Enum(UserRole, name="user_role_enum", native_enum=False)
LANGUAGE_ENUM = Enum(Language, name="language_enum", native_enum=False)
BOARD_ENUM = Enum(Board, name="board_enum", native_enum=False)
SCHOOL_STATUS_ENUM = Enum(SchoolStatus, name="school_status_enum", native_enum=False)
STUDENT_STREAM_ENUM = Enum(StudentStream, name="student_stream_enum", native_enum=False)
GENDER_ENUM = Enum(Gender, name="gender_enum", native_enum=False)
SES_LEVEL_ENUM = Enum(SESLevel, name="ses_level_enum", native_enum=False)
LOCATION_TYPE_ENUM = Enum(LocationType, name="location_type_enum", native_enum=False)
PROFILE_STAGE_ENUM = Enum(ProfileStage, name="profile_stage_enum", native_enum=False)
INTAKE_SESSION_STATUS_ENUM = Enum(
    IntakeSessionStatus,
    name="intake_session_status_enum",
    native_enum=False,
)
RECOMMENDATION_CONFIDENCE_BAND_ENUM = Enum(
    RecommendationConfidenceBand,
    name="recommendation_confidence_band_enum",
    native_enum=False,
)


__all__ = [
    "Base",
    "Board",
    "BOARD_ENUM",
    "Gender",
    "GENDER_ENUM",
    "IntakeSessionStatus",
    "INTAKE_SESSION_STATUS_ENUM",
    "Language",
    "LANGUAGE_ENUM",
    "LocationType",
    "LOCATION_TYPE_ENUM",
    "ProfileStage",
    "PROFILE_STAGE_ENUM",
    "RecommendationConfidenceBand",
    "RECOMMENDATION_CONFIDENCE_BAND_ENUM",
    "SchoolStatus",
    "SCHOOL_STATUS_ENUM",
    "SESLevel",
    "SES_LEVEL_ENUM",
    "StudentStream",
    "STUDENT_STREAM_ENUM",
    "TimestampMixin",
    "UserRole",
    "USER_ROLE_ENUM",
    "UUIDMixin",
]
