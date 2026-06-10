"""Seed platform admin, demo counselor, and demo school."""
from __future__ import annotations

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.user import User
from app.models.school import School
from app.models.base import UserRole, Board


SEED_USERS = [
    dict(email="admin@idisha.in", name="Platform Admin", role=UserRole.PLATFORM_ADMIN, password="admin1234"),
    dict(email="counselor@idisha.in", name="Demo Counselor", role=UserRole.COUNSELOR, password="counselor1234"),
]


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        admin_user = None
        for u in SEED_USERS:
            existing = await session.scalar(select(User).where(User.email == u["email"]))
            if existing:
                print(f"Already exists: {u['email']}")
                if u["role"] == UserRole.PLATFORM_ADMIN:
                    admin_user = existing
                continue

            user = User(
                email=u["email"],
                name=u["name"],
                role=u["role"],
                hashed_password=hash_password(u["password"]),
                is_active=True,
                is_verified=True,
            )
            session.add(user)
            await session.flush()
            if u["role"] == UserRole.PLATFORM_ADMIN:
                admin_user = user
            print(f"Created {u['role'].value}: {u['email']}  /  password: {u['password']}")

        # Seed demo school so intake auto-create has something to attach to
        if admin_user:
            existing_school = await session.scalar(select(School).where(School.name == "iDisha Demo School"))
            if existing_school:
                print(f"Demo school already exists: {existing_school.id}")
                demo_school = existing_school
            else:
                demo_school = School(
                    name="iDisha Demo School",
                    district="Demo District",
                    state="Maharashtra",
                    board=Board.CBSE,
                    admin_name="Platform Admin",
                    admin_email="admin@idisha.in",
                    admin_phone="9000000000",
                    created_by=admin_user.id,
                )
                session.add(demo_school)
                await session.flush()
                print(f"Created demo school: {demo_school.id}")

            # Assign counselor to the demo school
            counselor = await session.scalar(select(User).where(User.email == "counselor@idisha.in"))
            if counselor and counselor.school_id is None:
                counselor.school_id = demo_school.id
                print(f"Linked counselor to demo school: {demo_school.id}")

        await session.commit()


if __name__ == "__main__":
    asyncio.run(seed())
