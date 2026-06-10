from __future__ import annotations

from collections.abc import AsyncGenerator
import os

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from fastapi import FastAPI

os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite://")

from app.api.routes.auth import router as auth_router
from app.api.routes.schools import router as schools_router
from app.core.config import settings
from app.core.database import get_db
from app.core.redis_client import get_redis_dep
from app.core.security import create_refresh_token, hash_password
from app.models import Base, Board, School, User, UserRole


class _FakePipeline:
    def __init__(self, store: dict[str, str]) -> None:
        self._store = store
        self._cmds: list[tuple] = []

    def incr(self, key: str) -> "_FakePipeline":
        self._cmds.append(("incr", key))
        return self

    def expire(self, key: str, seconds: int) -> "_FakePipeline":
        self._cmds.append(("expire", key, seconds))
        return self

    async def execute(self) -> list:
        results = []
        for cmd in self._cmds:
            if cmd[0] == "incr":
                val = int(self._store.get(cmd[1], "0")) + 1
                self._store[cmd[1]] = str(val)
                results.append(val)
            elif cmd[0] == "expire":
                results.append(True)
        return results


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.store[key] = value

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def delete(self, key: str) -> None:
        self.store.pop(key, None)

    def pipeline(self) -> _FakePipeline:
        return _FakePipeline(self.store)


@pytest_asyncio.fixture
async def test_context(monkeypatch) -> AsyncGenerator[dict[str, object], None]:
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    redis = FakeRedis()

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    app = FastAPI()
    app.include_router(auth_router, prefix="/api/v1/auth")
    app.include_router(schools_router, prefix="/api/v1/schools")

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    async def override_get_redis() -> FakeRedis:
        return redis

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis_dep] = override_get_redis

    monkeypatch.setattr(settings, "DEBUG", True)
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield {
            "client": client,
            "session_factory": session_factory,
            "redis": redis,
        }

    app.dependency_overrides.clear()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
    await engine.dispose()


async def _create_user(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    email: str | None,
    phone: str | None,
    role: UserRole,
    school_id=None,
    password: str | None = None,
) -> User:
    async with session_factory() as session:
        user = User(
            email=email,
            phone=phone,
            name=email or phone or role.value,
            role=role,
            school_id=school_id,
            hashed_password=hash_password(password) if password else None,
            is_verified=True,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def _create_school(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    created_by,
    name: str = "Springfield Public School",
) -> School:
    async with session_factory() as session:
        school = School(
            name=name,
            district="Jaipur",
            state="Rajasthan",
            board=Board.CBSE,
            admin_name="Principal",
            admin_email="principal@example.com",
            admin_phone="9999999999",
            invite_token=f"{name.lower().replace(' ', '-')}-token",
            created_by=created_by,
        )
        session.add(school)
        await session.commit()
        await session.refresh(school)
        return school


@pytest.mark.asyncio
async def test_otp_request_verify_and_me(test_context: dict[str, object]) -> None:
    client: AsyncClient = test_context["client"]  # type: ignore[assignment]
    redis: FakeRedis = test_context["redis"]  # type: ignore[assignment]

    request_response = await client.post(
        "/api/v1/auth/otp/request",
        json={"email": "student@example.com"},
    )
    assert request_response.status_code == 200
    # OTP is stored in redis under the canonical key; read it directly from the fake store
    otp = redis.store.get("otp:student@example.com")
    assert otp is not None

    verify_response = await client.post(
        "/api/v1/auth/otp/verify",
        json={"phone_or_email": "student@example.com", "otp": otp},
    )
    assert verify_response.status_code == 200
    body = verify_response.json()
    assert body["role"] == "student"
    assert body["refresh_token"]
    assert "otp:student@example.com" not in redis.store

    me_response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me_response.status_code == 200
    assert me_response.json()["email"] == "student@example.com"


@pytest.mark.asyncio
async def test_admin_login_and_refresh(test_context: dict[str, object]) -> None:
    client: AsyncClient = test_context["client"]  # type: ignore[assignment]
    session_factory = test_context["session_factory"]  # type: ignore[assignment]

    await _create_user(
        session_factory,
        email="admin@example.com",
        phone=None,
        role=UserRole.PLATFORM_ADMIN,
        password="super-secret",
    )

    login_response = await client.post(
        "/api/v1/auth/admin/login",
        json={"email": "admin@example.com", "password": "super-secret"},
    )
    assert login_response.status_code == 200
    login_body = login_response.json()
    assert login_body["role"] == "platform_admin"

    refresh_response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": login_body["refresh_token"]},
    )
    assert refresh_response.status_code == 200
    refresh_body = refresh_response.json()
    assert refresh_body["refresh_token"] == login_body["refresh_token"]
    # Verify the new access token is valid by calling /me — don't compare token strings
    # since both may be identical if generated within the same clock second.
    me_response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {refresh_body['access_token']}"},
    )
    assert me_response.status_code == 200


@pytest.mark.asyncio
async def test_student_cannot_use_admin_login(test_context: dict[str, object]) -> None:
    client: AsyncClient = test_context["client"]  # type: ignore[assignment]
    session_factory = test_context["session_factory"]  # type: ignore[assignment]

    await _create_user(
        session_factory,
        email="student-admin@example.com",
        phone=None,
        role=UserRole.STUDENT,
        password="student-pass",
    )

    response = await client.post(
        "/api/v1/auth/admin/login",
        json={"email": "student-admin@example.com", "password": "student-pass"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_platform_admin_can_create_and_list_schools(test_context: dict[str, object]) -> None:
    client: AsyncClient = test_context["client"]  # type: ignore[assignment]
    session_factory = test_context["session_factory"]  # type: ignore[assignment]

    admin = await _create_user(
        session_factory,
        email="platform@example.com",
        phone=None,
        role=UserRole.PLATFORM_ADMIN,
    )
    tokens = {
        "Authorization": f"Bearer {create_refresh_token({'sub': str(admin.id), 'role': admin.role.value})}"
    }

    unauth_me = await client.get("/api/v1/auth/me", headers=tokens)
    assert unauth_me.status_code == 401

    from app.core.security import create_access_token

    headers = {
        "Authorization": f"Bearer {create_access_token({'sub': str(admin.id), 'role': admin.role.value})}"
    }

    create_response = await client.post(
        "/api/v1/schools",
        headers=headers,
        json={
            "name": "Green Valley School",
            "district": "Ajmer",
            "state": "Rajasthan",
            "board": "CBSE",
            "admin_name": "School Admin",
            "admin_email": "school-admin@example.com",
            "admin_phone": "8888888888",
        },
    )
    assert create_response.status_code == 201
    school_body = create_response.json()
    assert school_body["name"] == "Green Valley School"

    list_response = await client.get("/api/v1/schools", headers=headers)
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1


@pytest.mark.asyncio
async def test_school_admin_is_scoped_to_own_school(test_context: dict[str, object]) -> None:
    client: AsyncClient = test_context["client"]  # type: ignore[assignment]
    session_factory = test_context["session_factory"]  # type: ignore[assignment]

    platform_admin = await _create_user(
        session_factory,
        email="creator@example.com",
        phone=None,
        role=UserRole.PLATFORM_ADMIN,
    )
    own_school = await _create_school(session_factory, created_by=platform_admin.id, name="Own School")
    other_school = await _create_school(session_factory, created_by=platform_admin.id, name="Other School")
    school_admin = await _create_user(
        session_factory,
        email="school-admin@example.com",
        phone=None,
        role=UserRole.SCHOOL_ADMIN,
        school_id=own_school.id,
    )

    from app.core.security import create_access_token

    headers = {
        "Authorization": f"Bearer {create_access_token({'sub': str(school_admin.id), 'role': school_admin.role.value})}"
    }

    list_response = await client.get("/api/v1/schools", headers=headers)
    assert list_response.status_code == 200
    listed_schools = list_response.json()
    assert len(listed_schools) == 1
    assert listed_schools[0]["id"] == str(own_school.id)

    forbidden_response = await client.get(f"/api/v1/schools/{other_school.id}", headers=headers)
    assert forbidden_response.status_code == 403


@pytest.mark.asyncio
async def test_validate_onboarding_token_masks_email(test_context: dict[str, object]) -> None:
    client: AsyncClient = test_context["client"]  # type: ignore[assignment]
    session_factory = test_context["session_factory"]  # type: ignore[assignment]

    platform_admin = await _create_user(
        session_factory,
        email="platform2@example.com",
        phone=None,
        role=UserRole.PLATFORM_ADMIN,
    )
    school = await _create_school(session_factory, created_by=platform_admin.id)

    response = await client.get(f"/api/v1/schools/onboard/{school.invite_token}")
    assert response.status_code == 200
    assert response.json() == {
        "school_name": "Springfield Public School",
        "admin_email": "p********@example.com",
    }
