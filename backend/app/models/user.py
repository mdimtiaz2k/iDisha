from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, String, false, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import LANGUAGE_ENUM, USER_ROLE_ENUM, TimestampMixin, UUIDMixin, Base, Language, UserRole

if TYPE_CHECKING:
    from app.models.school import School
    from app.models.student import Student


class User(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), unique=True, index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(USER_ROLE_ENUM, nullable=False, index=True)
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schools.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    hashed_password: Mapped[str | None] = mapped_column(String(255), nullable=True)
    preferred_language: Mapped[Language] = mapped_column(
        LANGUAGE_ENUM,
        nullable=False,
        default=Language.EN,
        server_default=Language.EN.value,
    )

    school: Mapped[School | None] = relationship(
        "School",
        back_populates="users",
        foreign_keys=[school_id],
    )
    created_schools: Mapped[list[School]] = relationship(
        "School",
        back_populates="created_by_user",
        foreign_keys="School.created_by",
    )
    student: Mapped[Student | None] = relationship(
        "Student",
        back_populates="user",
        uselist=False,
        foreign_keys="Student.user_id",
    )


__all__ = ["User"]
