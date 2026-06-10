from __future__ import annotations

import base64
from collections.abc import AsyncGenerator
import importlib.metadata as importlib_metadata
import json
import os
import sys
import types
from uuid import UUID

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from fastapi import FastAPI

os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite://")

if "jose" not in sys.modules:
    jose_module = types.ModuleType("jose")

    class _JWTError(Exception):
        pass

    class _JWTCodec:
        @staticmethod
        def encode(payload, key, algorithm=None):  # noqa: ARG004 - test stub
            return base64.urlsafe_b64encode(json.dumps(payload, default=str).encode("utf-8")).decode("utf-8")

        @staticmethod
        def decode(token, key, algorithms=None):  # noqa: ARG004 - test stub
            try:
                data = base64.urlsafe_b64decode(token.encode("utf-8"))
                return json.loads(data.decode("utf-8"))
            except Exception as exc:  # pragma: no cover - defensive test stub
                raise _JWTError(str(exc)) from exc

    jose_module.JWTError = _JWTError
    jose_module.jwt = _JWTCodec()
    sys.modules["jose"] = jose_module

if "passlib.context" not in sys.modules:
    passlib_module = types.ModuleType("passlib")
    passlib_context_module = types.ModuleType("passlib.context")

    class _CryptContext:
        def __init__(self, *args, **kwargs):  # noqa: D401, ANN002, ANN003
            pass

        def hash(self, password: str) -> str:
            return f"hashed::{password}"

        def verify(self, plain: str, hashed: str) -> bool:
            return hashed == f"hashed::{plain}"

    passlib_context_module.CryptContext = _CryptContext
    passlib_module.context = passlib_context_module
    sys.modules["passlib"] = passlib_module
    sys.modules["passlib.context"] = passlib_context_module

if "email_validator" not in sys.modules:
    email_validator_module = types.ModuleType("email_validator")

    class _EmailNotValidError(ValueError):
        pass

    class _ValidatedEmail:
        def __init__(self, email: str) -> None:
            self.normalized = email

    def _validate_email(email: str, check_deliverability: bool = False):  # noqa: ARG001
        return _ValidatedEmail(email)

    email_validator_module.EmailNotValidError = _EmailNotValidError
    email_validator_module.validate_email = _validate_email
    sys.modules["email_validator"] = email_validator_module

_original_version = importlib_metadata.version


def _patched_version(distribution_name: str) -> str:
    if distribution_name == "email-validator":
        return "2.0.0"
    return _original_version(distribution_name)


importlib_metadata.version = _patched_version

import app.api.routes.intake as intake_route_module
from app.api.routes.intake import router as intake_router
from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token
from app.models import (
    Base,
    Board,
    IntakeSession,
    IntakeSessionStatus,
    ProfileStage,
    School,
    Student,
    User,
    UserRole,
)


@pytest_asyncio.fixture
async def test_context(monkeypatch) -> AsyncGenerator[dict[str, object], None]:
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    app = FastAPI()
    app.include_router(intake_router, prefix="/api/v1/intake")

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(settings, "DEBUG", True)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield {
            "client": client,
            "session_factory": session_factory,
        }

    app.dependency_overrides.clear()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
    await engine.dispose()


async def _create_user(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    email: str,
    role: UserRole,
    school_id=None,
) -> User:
    async with session_factory() as session:
        user = User(
            email=email,
            phone=None,
            name=email,
            role=role,
            school_id=school_id,
            is_verified=True,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def _create_school(session_factory: async_sessionmaker[AsyncSession], *, creator_id) -> School:
    async with session_factory() as session:
        school = School(
            name="Apex Senior Secondary School",
            district="Jaipur",
            state="Rajasthan",
            board=Board.CBSE,
            admin_name="Principal",
            admin_email="principal@example.com",
            admin_phone="9999999999",
            invite_token="intake-school-token",
            created_by=creator_id,
        )
        session.add(school)
        await session.commit()
        await session.refresh(school)
        return school


async def _create_student(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    user_id,
    school_id,
    class_grade: str = "11",
) -> Student:
    async with session_factory() as session:
        student = Student(
            user_id=user_id,
            school_id=school_id,
            class_grade=class_grade,
            board=Board.CBSE,
            profile_stage=ProfileStage.CONSENTED,
        )
        session.add(student)
        await session.commit()
        await session.refresh(student)
        return student


def _student_headers(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    return {"Authorization": f"Bearer {token}"}


def _make_state(
    *,
    student_id: str,
    session_id: str,
    agent_message: str,
    phase: str,
    question_count: int,
    is_complete: bool,
    collected_data: dict | None = None,
):
    payload = collected_data or {}
    payload.setdefault("_meta", {})
    payload["_meta"]["current_phase"] = phase
    payload["_meta"]["next_question"] = agent_message
    return {
        "student_id": student_id,
        "session_id": session_id,
        "language": "en",
        "messages": [AIMessage(content=agent_message)],
        "current_phase": phase,
        "collected_data": payload,
        "question_count": question_count,
        "max_questions": 15,
        "is_complete": is_complete,
        "next_question": agent_message,
        "error": None,
    }


@pytest.mark.asyncio
async def test_create_intake_session_persists_agent_state(
    test_context: dict[str, object],
    monkeypatch,
) -> None:
    client: AsyncClient = test_context["client"]  # type: ignore[assignment]
    session_factory = test_context["session_factory"]  # type: ignore[assignment]

    creator = await _create_user(session_factory, email="platform@example.com", role=UserRole.PLATFORM_ADMIN)
    school = await _create_school(session_factory, creator_id=creator.id)
    student_user = await _create_user(
        session_factory,
        email="student1@example.com",
        role=UserRole.STUDENT,
        school_id=school.id,
    )
    student = await _create_student(session_factory, user_id=student_user.id, school_id=school.id)

    state_store: dict[str, dict] = {}

    async def fake_start_intake_session(student_id: str, session_id: str, language: str = "en", pre_survey: dict | None = None) -> dict:
        state_store[session_id] = _make_state(
            student_id=student_id,
            session_id=session_id,
            agent_message="Hi! What is your name, and are you in Class 11 or Class 12?",
            phase="background",
            question_count=1,
            is_complete=False,
        )
        return {
            "agent_message": "Hi! What is your name, and are you in Class 11 or Class 12?",
            "is_complete": False,
            "collected_data": {},
            "phase": "background",
        }

    async def fake_get_session_state(session_id: str):
        return state_store.get(session_id)

    monkeypatch.setattr(intake_route_module, "start_intake_session", fake_start_intake_session)
    monkeypatch.setattr(intake_route_module, "get_session_state", fake_get_session_state)

    response = await client.post(
        "/api/v1/intake/sessions",
        headers=_student_headers(student_user),
        json={"language": "en"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["phase"] == "background"
    assert body["agent_message"].startswith("Hi!")

    session_id = UUID(body["session_id"])
    async with session_factory() as session:
        intake_session = await session.get(IntakeSession, session_id)
        assert intake_session is not None
        assert intake_session.student_id == student.id
        assert intake_session.current_question_index == 1
        assert intake_session.status == IntakeSessionStatus.ACTIVE
        assert intake_session.collected_data["_meta"]["current_phase"] == "background"

        db_student = await session.get(Student, student.id)
        assert db_student is not None
        assert db_student.profile_stage == ProfileStage.INTAKE_PARTIAL


@pytest.mark.asyncio
async def test_submit_message_completes_session_and_updates_student_profile(
    test_context: dict[str, object],
    monkeypatch,
) -> None:
    client: AsyncClient = test_context["client"]  # type: ignore[assignment]
    session_factory = test_context["session_factory"]  # type: ignore[assignment]

    creator = await _create_user(session_factory, email="platform2@example.com", role=UserRole.PLATFORM_ADMIN)
    school = await _create_school(session_factory, creator_id=creator.id)
    student_user = await _create_user(
        session_factory,
        email="student2@example.com",
        role=UserRole.STUDENT,
        school_id=school.id,
    )
    student = await _create_student(session_factory, user_id=student_user.id, school_id=school.id)

    state_store: dict[str, dict] = {}

    async def fake_start_intake_session(student_id: str, session_id: str, language: str = "en", pre_survey: dict | None = None) -> dict:
        state_store[session_id] = _make_state(
            student_id=student_id,
            session_id=session_id,
            agent_message="Hi! What is your name, and are you in Class 11 or Class 12?",
            phase="background",
            question_count=1,
            is_complete=False,
        )
        return {
            "agent_message": "Hi! What is your name, and are you in Class 11 or Class 12?",
            "is_complete": False,
            "collected_data": {},
            "phase": "background",
        }

    async def fake_get_session_state(session_id: str):
        return state_store.get(session_id)

    async def fake_restore_session_state(state) -> None:
        state_store[state["session_id"]] = state

    async def fake_process_student_message(session_id: str, message: str) -> dict:
        current_state = state_store[session_id]
        current_state["messages"] = [
            *current_state["messages"],
            HumanMessage(content=message),
            AIMessage(content="Thank you. I have recorded your responses, and this intake session is complete."),
        ]
        current_state["current_phase"] = "complete"
        current_state["question_count"] = 2
        current_state["is_complete"] = True
        current_state["next_question"] = "Thank you. I have recorded your responses, and this intake session is complete."
        current_state["collected_data"] = {
            "name": "Aarav",
            "_meta": {
                "current_phase": "complete",
                "next_question": current_state["next_question"],
            },
        }
        return {
            "agent_message": current_state["next_question"],
            "is_complete": True,
            "collected_data": {"name": "Aarav"},
            "phase": "complete",
        }

    monkeypatch.setattr(intake_route_module, "start_intake_session", fake_start_intake_session)
    monkeypatch.setattr(intake_route_module, "get_session_state", fake_get_session_state)
    monkeypatch.setattr(intake_route_module, "restore_session_state", fake_restore_session_state)
    monkeypatch.setattr(intake_route_module, "process_student_message", fake_process_student_message)

    create_response = await client.post(
        "/api/v1/intake/sessions",
        headers=_student_headers(student_user),
        json={"language": "en"},
    )
    assert create_response.status_code == 201
    session_id = create_response.json()["session_id"]

    message_response = await client.post(
        f"/api/v1/intake/sessions/{session_id}/message",
        headers=_student_headers(student_user),
        json={"message": "My name is Aarav and I am in Class 11."},
    )
    assert message_response.status_code == 200
    message_body = message_response.json()
    assert message_body["is_complete"] is True
    assert message_body["phase"] == "complete"

    async with session_factory() as session:
        intake_session = await session.get(IntakeSession, UUID(session_id))
        assert intake_session is not None
        assert intake_session.status == IntakeSessionStatus.COMPLETE
        assert intake_session.completed_at is not None
        assert intake_session.collected_data["name"] == "Aarav"

        db_student = await session.get(Student, student.id)
        assert db_student is not None
        assert db_student.profile_stage == ProfileStage.INTAKE_COMPLETE


@pytest.mark.asyncio
async def test_student_cannot_access_another_students_session(
    test_context: dict[str, object],
    monkeypatch,
) -> None:
    client: AsyncClient = test_context["client"]  # type: ignore[assignment]
    session_factory = test_context["session_factory"]  # type: ignore[assignment]

    creator = await _create_user(session_factory, email="platform3@example.com", role=UserRole.PLATFORM_ADMIN)
    school = await _create_school(session_factory, creator_id=creator.id)

    owner_user = await _create_user(
        session_factory,
        email="owner@example.com",
        role=UserRole.STUDENT,
        school_id=school.id,
    )
    owner_student = await _create_student(session_factory, user_id=owner_user.id, school_id=school.id)

    other_user = await _create_user(
        session_factory,
        email="other@example.com",
        role=UserRole.STUDENT,
        school_id=school.id,
    )
    await _create_student(session_factory, user_id=other_user.id, school_id=school.id)

    state_store: dict[str, dict] = {}

    async def fake_start_intake_session(student_id: str, session_id: str, language: str = "en", pre_survey: dict | None = None) -> dict:
        state_store[session_id] = _make_state(
            student_id=student_id,
            session_id=session_id,
            agent_message="Hi! What is your name, and are you in Class 11 or Class 12?",
            phase="background",
            question_count=1,
            is_complete=False,
        )
        return {
            "agent_message": "Hi! What is your name, and are you in Class 11 or Class 12?",
            "is_complete": False,
            "collected_data": {},
            "phase": "background",
        }

    async def fake_get_session_state(session_id: str):
        return state_store.get(session_id)

    monkeypatch.setattr(intake_route_module, "start_intake_session", fake_start_intake_session)
    monkeypatch.setattr(intake_route_module, "get_session_state", fake_get_session_state)

    create_response = await client.post(
        "/api/v1/intake/sessions",
        headers=_student_headers(owner_user),
        json={"language": "en"},
    )
    assert create_response.status_code == 201
    session_id = create_response.json()["session_id"]

    forbidden_response = await client.get(
        f"/api/v1/intake/sessions/{session_id}",
        headers=_student_headers(other_user),
    )
    assert forbidden_response.status_code == 403

    async with session_factory() as session:
        db_student = await session.get(Student, owner_student.id)
        assert db_student is not None
        assert db_student.profile_stage == ProfileStage.INTAKE_PARTIAL
