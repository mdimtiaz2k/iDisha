from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BOARD_ENUM, SCHOOL_STATUS_ENUM, TimestampMixin, UUIDMixin, Base, Board, SchoolStatus

if TYPE_CHECKING:
    from app.models.student import Student
    from app.models.user import User


class School(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "schools"

    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    district: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    board: Mapped[Board] = mapped_column(BOARD_ENUM, nullable=False, index=True)
    admin_name: Mapped[str] = mapped_column(String(255), nullable=False)
    admin_email: Mapped[str] = mapped_column(String(255), nullable=False)
    admin_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    invite_token: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, nullable=True)
    invite_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[SchoolStatus] = mapped_column(
        SCHOOL_STATUS_ENUM,
        nullable=False,
        default=SchoolStatus.INVITED,
        server_default=SchoolStatus.INVITED.value,
        index=True,
    )
    students_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)

    created_by_user: Mapped[User] = relationship(
        "User",
        back_populates="created_schools",
        foreign_keys=[created_by],
    )
    users: Mapped[list[User]] = relationship(
        "User",
        back_populates="school",
        foreign_keys="User.school_id",
    )
    students: Mapped[list[Student]] = relationship(
        "Student",
        back_populates="school",
        foreign_keys="Student.school_id",
    )


__all__ = ["School"]
