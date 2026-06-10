"""
Run once to bootstrap demo data:
  cd backend && .venv/Scripts/python scripts/seed_demo.py
Creates: 1 platform admin, 1 school, 1 demo student (with onboarding token printed).
"""
from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from app.core.config import settings
from app.core.security import hash_password, generate_secure_token
from app.models.base import Base
from app.models.user import User, UserRole
from app.models.school import School, SchoolStatus
from app.models.student import Student
import app.models  # noqa: F401 — registers all models

ADMIN_EMAIL = "admin@idisha.in"
ADMIN_PASSWORD = "Admin@1234"
ADMIN_NAME = "Platform Admin"


async def seed():
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as db:
        # --- Platform Admin ---
        from sqlalchemy import select
        existing = (await db.execute(select(User).where(User.email == ADMIN_EMAIL))).scalar_one_or_none()
        if existing:
            print(f"[skip] Admin user already exists: {ADMIN_EMAIL}")
            admin = existing
        else:
            admin = User(
                id=str(uuid.uuid4()),
                email=ADMIN_EMAIL,
                name=ADMIN_NAME,
                role=UserRole.PLATFORM_ADMIN,
                hashed_password=hash_password(ADMIN_PASSWORD),
                is_active=True,
                is_verified=True,
            )
            db.add(admin)
            await db.flush()
            print(f"[created] Platform Admin: {ADMIN_EMAIL} / {ADMIN_PASSWORD}")

        # --- Demo School ---
        school_q = await db.execute(select(School).where(School.name == "Demo School Jaipur"))
        school = school_q.scalar_one_or_none()
        if school:
            print(f"[skip] School already exists: {school.name}")
        else:
            school = School(
                id=str(uuid.uuid4()),
                name="Demo School Jaipur",
                district="Jaipur",
                state="Rajasthan",
                board="CBSE",
                admin_name="School Admin",
                admin_email="school@demo.in",
                admin_phone="9876543210",
                status=SchoolStatus.ACTIVE,
                created_by=admin.id,
            )
            db.add(school)
            await db.flush()
            print(f"[created] School: Demo School Jaipur (id={school.id})")

        # --- Demo School Admin User ---
        s_admin_email = "schooladmin@demo.in"
        sa_q = await db.execute(select(User).where(User.email == s_admin_email))
        s_admin = sa_q.scalar_one_or_none()
        if not s_admin:
            s_admin = User(
                id=str(uuid.uuid4()),
                email=s_admin_email,
                name="School Admin",
                role=UserRole.SCHOOL_ADMIN,
                hashed_password=hash_password("School@1234"),
                school_id=school.id,
                is_active=True,
                is_verified=True,
            )
            db.add(s_admin)
            await db.flush()
            print(f"[created] School Admin: {s_admin_email} / School@1234")

        # --- Demo Counselor ---
        c_email = "counselor@demo.in"
        c_q = await db.execute(select(User).where(User.email == c_email))
        counselor = c_q.scalar_one_or_none()
        if not counselor:
            counselor = User(
                id=str(uuid.uuid4()),
                email=c_email,
                name="Demo Counselor",
                role=UserRole.COUNSELOR,
                hashed_password=hash_password("Counselor@1234"),
                school_id=school.id,
                is_active=True,
                is_verified=True,
            )
            db.add(counselor)
            await db.flush()
            print(f"[created] Counselor: {c_email} / Counselor@1234")

        # --- Demo Student User ---
        s_phone = "9000000001"
        su_q = await db.execute(select(User).where(User.phone == s_phone))
        student_user = su_q.scalar_one_or_none()
        if not student_user:
            student_user = User(
                id=str(uuid.uuid4()),
                phone=s_phone,
                name="Aarav Demo",
                role=UserRole.STUDENT,
                school_id=school.id,
                is_active=True,
                is_verified=True,
            )
            db.add(student_user)
            await db.flush()

        # --- Demo Student Record ---
        st_q = await db.execute(select(Student).where(Student.user_id == student_user.id))
        student = st_q.scalar_one_or_none()
        if not student:
            token = generate_secure_token(32)
            student = Student(
                id=str(uuid.uuid4()),
                user_id=student_user.id,
                school_id=school.id,
                class_grade="11",
                board="CBSE",
                onboarding_link_token=token,
                consent_given=True,
                consent_version="v1.0",
            )
            db.add(student)
            await db.flush()
            print(f"[created] Student: Aarav Demo  phone={s_phone}")
            print(f"          Onboarding token: {token}")
            print(f"          OTP login: POST /api/v1/auth/otp/request  phone={s_phone}")
        else:
            print(f"[skip] Student already exists: Aarav Demo")

        await db.commit()
        print("\nDone. Credentials summary:")
        print(f"  Platform Admin : {ADMIN_EMAIL} / {ADMIN_PASSWORD}")
        print(f"  School Admin   : {s_admin_email} / School@1234")
        print(f"  Counselor      : {c_email} / Counselor@1234")
        print(f"  Student OTP    : phone={s_phone}  (OTP returned in DEBUG mode)")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
