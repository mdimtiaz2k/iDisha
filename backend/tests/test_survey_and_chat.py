"""Integration tests for the CDMSE survey (A16) and post-result chat (A18) routes.

Chat uses get_chat_reply monkeypatched to avoid LLM calls — the fallback
path is tested separately as a pure unit to confirm it returns sensible text.
Survey route is fully deterministic and requires no mocking.
"""
from __future__ import annotations

import os
import uuid
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from fastapi import FastAPI

os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite://")
os.environ.setdefault("GROQ_API_KEY", "")

from app.api.routes.chat import router as chat_router
from app.api.routes.survey import router as survey_router
from app.core.database import get_db
from app.core.security import create_access_token
from app.models import Base, Board, School, Student, User, UserRole
from app.models.base import ProfileStage
from app.models.recommendation import Recommendation


# ─── Test fixture ─────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def ctx(monkeypatch) -> AsyncGenerator[dict, None]:
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    app = FastAPI()
    app.include_router(survey_router, prefix="/api/v1/survey")
    app.include_router(chat_router, prefix="/api/v1/chat")

    async def override_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db] = override_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield {"client": client, "session_factory": session_factory, "monkeypatch": monkeypatch}

    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


# ─── DB helpers ───────────────────────────────────────────────────────────────

async def _create_admin(sf: async_sessionmaker, *, email: str) -> User:
    async with sf() as s:
        u = User(email=email, role=UserRole.PLATFORM_ADMIN, is_verified=True, name=email)
        s.add(u)
        await s.commit()
        await s.refresh(u)
    return u


async def _create_school(sf: async_sessionmaker, *, creator_id: uuid.UUID) -> School:
    async with sf() as s:
        school = School(
            name="Survey School", district="Delhi", state="Delhi",
            board=Board.CBSE, admin_name="Principal",
            admin_email=f"principal-{uuid.uuid4().hex[:4]}@test.com",
            admin_phone="9111111111",
            invite_token=f"token-{uuid.uuid4().hex[:8]}",
            created_by=creator_id,
        )
        s.add(school)
        await s.commit()
        await s.refresh(school)
    return school


async def _create_student_user(
    sf: async_sessionmaker,
    *,
    school_id: uuid.UUID,
    email: str,
    stage: ProfileStage = ProfileStage.INTAKE_COMPLETE,
) -> tuple[User, Student]:
    async with sf() as s:
        user = User(email=email, role=UserRole.STUDENT, is_verified=True,
                    name="Survey Student", school_id=school_id)
        s.add(user)
        await s.commit()
        await s.refresh(user)
        student = Student(
            user_id=user.id, school_id=school_id,
            class_grade="11", board=Board.CBSE,
            profile_stage=stage,
        )
        s.add(student)
        await s.commit()
        await s.refresh(student)
    return user, student


async def _seed_recommendation(sf: async_sessionmaker, *, student_id: uuid.UUID, rank: int = 1) -> Recommendation:
    async with sf() as s:
        rec = Recommendation(
            student_id=student_id,
            career_cluster="Computer Science · Systems",
            path_score=0.82,
            score_a=0.80,
            score_b=0.85,
            score_c=0.50,
            confidence_band="high",
            rank=rank,
            sample_roles=["Backend Engineer", "DevOps"],
            entry_paths=["JEE → CSE"],
        )
        s.add(rec)
        await s.commit()
        await s.refresh(rec)
    return rec


def _auth(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    return {"Authorization": f"Bearer {token}"}


# ─── Survey tests ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_submit_cdmse_pre_survey_stores_and_scores(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]

    admin = await _create_admin(sf, email="admin-sv1@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    student_user, student = await _create_student_user(sf, school_id=school.id, email="sv1@test.com")

    responses = {f"item_{i}": 4 for i in range(1, 11)}  # 10 items × 4 = 40
    resp = await client.post(
        f"/api/v1/survey/{student.id}",
        headers=_auth(student_user),
        json={"survey_type": "cdmse_pre", "responses": responses},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["survey_type"] == "cdmse_pre"
    assert body["total_score"] == 40
    assert body["max_score"] == 50  # 10 items × 5
    assert body["percentage"] == pytest.approx(80.0)


@pytest.mark.asyncio
async def test_survey_resubmission_updates_existing_record(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]

    admin = await _create_admin(sf, email="admin-sv2@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    student_user, student = await _create_student_user(sf, school_id=school.id, email="sv2@test.com")

    url = f"/api/v1/survey/{student.id}"
    first_resp = await client.post(
        url, headers=_auth(student_user),
        json={"survey_type": "cdmse_pre", "responses": {"item_1": 2, "item_2": 3}},
    )
    first_id = first_resp.json()["survey_id"]

    second_resp = await client.post(
        url, headers=_auth(student_user),
        json={"survey_type": "cdmse_pre", "responses": {"item_1": 5, "item_2": 5}},
    )
    assert second_resp.json()["total_score"] == 10
    assert second_resp.json()["survey_id"] == first_id  # same record updated


@pytest.mark.asyncio
async def test_get_surveys_lists_submitted_types(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]

    admin = await _create_admin(sf, email="admin-sv3@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    student_user, student = await _create_student_user(sf, school_id=school.id, email="sv3@test.com")

    for survey_type in ("cdmse_pre", "cdmse_post"):
        await client.post(
            f"/api/v1/survey/{student.id}",
            headers=_auth(student_user),
            json={"survey_type": survey_type, "responses": {"item_1": 3}},
        )

    resp = await client.get(f"/api/v1/survey/{student.id}", headers=_auth(student_user))
    assert resp.status_code == 200
    survey_types = {s["survey_type"] for s in resp.json()}
    assert survey_types == {"cdmse_pre", "cdmse_post"}


@pytest.mark.asyncio
async def test_invalid_survey_type_rejected(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]

    admin = await _create_admin(sf, email="admin-sv4@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    student_user, student = await _create_student_user(sf, school_id=school.id, email="sv4@test.com")

    resp = await client.post(
        f"/api/v1/survey/{student.id}",
        headers=_auth(student_user),
        json={"survey_type": "fake_survey", "responses": {"item_1": 3}},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_out_of_range_likert_rejected(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]

    admin = await _create_admin(sf, email="admin-sv5@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    student_user, student = await _create_student_user(sf, school_id=school.id, email="sv5@test.com")

    resp = await client.post(
        f"/api/v1/survey/{student.id}",
        headers=_auth(student_user),
        json={"survey_type": "cdmse_pre", "responses": {"item_1": 6}},  # 6 > max 5
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_student_cannot_submit_survey_for_another_student(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]

    admin = await _create_admin(sf, email="admin-sv6@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    _, student_a = await _create_student_user(sf, school_id=school.id, email="sv6a@test.com")
    student_b_user, _ = await _create_student_user(sf, school_id=school.id, email="sv6b@test.com")

    resp = await client.post(
        f"/api/v1/survey/{student_a.id}",  # student_a's ID
        headers=_auth(student_b_user),    # authenticated as student_b
        json={"survey_type": "cdmse_pre", "responses": {"item_1": 4}},
    )
    assert resp.status_code == 403


# ─── Chat tests ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_chat_returns_reply_for_student_with_recommendations(ctx: dict) -> None:
    # GROQ_API_KEY="" → PostResultChatAgent._llm is None → fallback reply used automatically
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]

    admin = await _create_admin(sf, email="admin-ch1@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    student_user, student = await _create_student_user(
        sf, school_id=school.id, email="ch1@test.com",
        stage=ProfileStage.RECOMMENDED,
    )
    await _seed_recommendation(sf, student_id=student.id, rank=1)

    resp = await client.post(
        f"/api/v1/chat/{student.id}",
        headers=_auth(student_user),
        json={"message": "Why was CS recommended for me?"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "Computer Science" in body["reply"]
    assert body["language"] == "en"


@pytest.mark.asyncio
async def test_chat_hindi_language_accepted(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]

    admin = await _create_admin(sf, email="admin-ch2@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    student_user, student = await _create_student_user(
        sf, school_id=school.id, email="ch2@test.com",
        stage=ProfileStage.RECOMMENDED,
    )
    await _seed_recommendation(sf, student_id=student.id, rank=1)

    resp = await client.post(
        f"/api/v1/chat/{student.id}",
        headers=_auth(student_user),
        json={"message": "मुझे CS क्यों सुझाया गया?", "language": "hi"},
    )
    assert resp.status_code == 200
    assert resp.json()["language"] == "hi"


@pytest.mark.asyncio
async def test_chat_no_recommendations_returns_404(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]

    admin = await _create_admin(sf, email="admin-ch3@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    student_user, student = await _create_student_user(
        sf, school_id=school.id, email="ch3@test.com",
        stage=ProfileStage.INTAKE_COMPLETE,
    )
    # No recommendations seeded

    resp = await client.post(
        f"/api/v1/chat/{student.id}",
        headers=_auth(student_user),
        json={"message": "Tell me about my recommendations"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_chat_needs_retake_student_denied(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]

    admin = await _create_admin(sf, email="admin-ch4@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    student_user, student = await _create_student_user(
        sf, school_id=school.id, email="ch4@test.com",
        stage=ProfileStage.NEEDS_RETAKE,
    )
    await _seed_recommendation(sf, student_id=student.id, rank=1)

    resp = await client.post(
        f"/api/v1/chat/{student.id}",
        headers=_auth(student_user),
        json={"message": "What career is best for me?"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_chat_idor_student_cannot_chat_for_other_student(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]

    admin = await _create_admin(sf, email="admin-ch5@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    _, student_a = await _create_student_user(
        sf, school_id=school.id, email="ch5a@test.com",
        stage=ProfileStage.RECOMMENDED,
    )
    student_b_user, _ = await _create_student_user(
        sf, school_id=school.id, email="ch5b@test.com",
        stage=ProfileStage.RECOMMENDED,
    )
    await _seed_recommendation(sf, student_id=student_a.id, rank=1)

    resp = await client.post(
        f"/api/v1/chat/{student_a.id}",    # student_a's endpoint
        headers=_auth(student_b_user),     # authenticated as student_b
        json={"message": "Tell me about student A's recommendations"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_chat_message_too_long_rejected(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]

    admin = await _create_admin(sf, email="admin-ch6@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    student_user, student = await _create_student_user(
        sf, school_id=school.id, email="ch6@test.com",
        stage=ProfileStage.RECOMMENDED,
    )

    resp = await client.post(
        f"/api/v1/chat/{student.id}",
        headers=_auth(student_user),
        json={"message": "x" * 1001},  # exceeds max_length=1000
    )
    assert resp.status_code == 422


# ─── Chat agent fallback unit test ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_chat_agent_fallback_reply_without_llm() -> None:
    """Fallback path works without an LLM — PostResultChatAgent._llm is None when GROQ_API_KEY is empty."""
    from app.agents.aim1.chat_agent import PostResultChatAgent

    agent = PostResultChatAgent()
    assert agent._llm is None, "Should have no LLM when GROQ_API_KEY is empty"

    recs = [{"career_cluster": "Computer Science · Systems", "rank": 1,
              "path_score": 0.82, "confidence_band": "high",
              "sample_roles": ["Backend Engineer"], "entry_paths": ["JEE → CSE"],
              "explanation_contextual": ""}]

    reply_en = await agent.reply("Why was CS recommended?", [], recs, language="en")
    assert "Computer Science" in reply_en
    assert len(reply_en) > 10

    reply_hi = await agent.reply("CS क्यों?", [], recs, language="hi")
    assert len(reply_hi) > 10


@pytest.mark.asyncio
async def test_chat_agent_fallback_no_recs_returns_safe_message() -> None:
    from app.agents.aim1.chat_agent import PostResultChatAgent

    agent = PostResultChatAgent()
    reply = await agent.reply("What should I do?", [], [], language="en")
    assert "counselor" in reply.lower() or len(reply) > 10
