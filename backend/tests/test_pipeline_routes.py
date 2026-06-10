"""Integration tests for profile-build pipeline routes (A7→A10→A11→A12) and
recommendation endpoints (approve, rate, IDOR, visibility rules).

run_pipeline is monkeypatched so no LangGraph / LLM calls happen.
email_service._send is patched to a no-op to suppress SMTP background tasks.
"""
from __future__ import annotations

import os
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from fastapi import FastAPI

os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite://")
os.environ.setdefault("GROQ_API_KEY", "")

import app.agents.aim1.pipeline_supervisor as supervisor_module
import app.notify.email_service as email_module
from app.api.routes.profile import router as profile_router
from app.api.routes.recommend import router as recommend_router
from app.core.database import get_db
from app.core.security import create_access_token
from app.models import Base, Board, School, Student, User, UserRole
from app.models.base import ProfileStage


# ─── Fake pipeline data ───────────────────────────────────────────────────────

@dataclass
class _FakeProfileResult:
    profile_vector: dict
    riasec_scores: dict
    big5_scores: dict
    academic_scores: dict
    confidence_score: float
    gaps_flagged: list


@dataclass
class _FakeRankedCareer:
    cluster: str
    path_score: float
    score_a: float
    score_b: float
    score_c: float
    rank: int
    confidence_band: str
    sample_roles: list
    entry_paths: list
    rule_trace: dict = field(default_factory=dict)


def _make_pipeline_state(student_id: str, confidence: float = 0.90) -> dict:
    gaps = ["big5_default"] if confidence >= 0.80 else ["riasec_estimated_from_intake", "big5_default", "ses_unknown"]
    profile = _FakeProfileResult(
        profile_vector={
            "student_id": student_id,
            "riasec_scores": {"R": 0.4, "I": 0.8, "A": 0.3, "S": 0.3, "E": 0.4, "C": 0.5},
            "interests": ["software", "programming"],
            "aspirations": "software developer",
            "stream": "science_pcm",
            "ses_level": "medium",
            "location_type": "urban",
            "class_grade": "11",
            "stream_recommendation": None,
        },
        riasec_scores={"R": 0.4, "I": 0.8, "A": 0.3, "S": 0.3, "E": 0.4, "C": 0.5},
        big5_scores={"O": 0.7, "C": 0.6, "E": 0.5, "A": 0.5, "N": 0.4},
        academic_scores={"math": 88.0, "physics": 75.0, "chemistry": 70.0,
                         "biology": 0.0, "english": 80.0, "commerce": 0.0},
        confidence_score=confidence,
        gaps_flagged=gaps,
    )
    careers = [
        _FakeRankedCareer("Computer Science · Systems", 0.82, 0.80, 0.85, 0.50, 1, "high",
                          ["Backend Engineer", "DevOps"], ["JEE → CSE", "BCA → MCA"]),
        _FakeRankedCareer("Electrical / Energy Engineering", 0.71, 0.72, 0.68, 0.50, 2, "medium",
                          ["Power Engineer"], ["JEE → IIT/NIT EE"]),
        _FakeRankedCareer("Mechatronics & Embedded Systems", 0.65, 0.65, 0.62, 0.50, 3, "medium",
                          ["Robotics Engineer"], ["JEE → IIT/NIT ME"]),
        _FakeRankedCareer("Biomedical & Life Sciences", 0.52, 0.48, 0.55, 0.50, 4, "watch",
                          ["Bioinformatician"], ["B.Sc Biotech"]),
        _FakeRankedCareer("Commerce & Finance", 0.45, 0.40, 0.48, 0.50, 5, "watch",
                          ["Analyst"], ["BBA → MBA"]),
    ]
    return {
        "student_id": student_id,
        "intake_data": {},
        "psychometric_data": None,
        "profile_result": profile,
        "ranked_careers": careers,
        "explanation_result": None,
        "error": None,
        "completed_steps": ["build_profile", "rank_careers", "explain_skipped"],
    }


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
    app.include_router(profile_router, prefix="/api/v1/profile")
    app.include_router(recommend_router, prefix="/api/v1/recommend")

    async def override_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db] = override_db

    # Silence email background tasks
    monkeypatch.setattr(email_module.email_service, "_send", lambda *a, **kw: None)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield {"client": client, "session_factory": session_factory, "monkeypatch": monkeypatch}

    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


# ─── DB helpers ───────────────────────────────────────────────────────────────

async def _create_admin(sf: async_sessionmaker, *, email: str = "admin@test.com") -> User:
    async with sf() as s:
        u = User(email=email, role=UserRole.PLATFORM_ADMIN, is_verified=True, name=email)
        s.add(u)
        await s.commit()
        await s.refresh(u)
    return u


async def _create_school(sf: async_sessionmaker, *, creator_id: uuid.UUID) -> School:
    async with sf() as s:
        school = School(
            name="Test School", district="Jaipur", state="Rajasthan",
            board=Board.CBSE, admin_name="Principal",
            admin_email="principal@test.com", admin_phone="9999999999",
            invite_token=f"token-{uuid.uuid4().hex[:8]}", created_by=creator_id,
        )
        s.add(school)
        await s.commit()
        await s.refresh(school)
    return school


async def _create_counselor(sf: async_sessionmaker, *, school_id: uuid.UUID, email: str = "counselor@test.com") -> User:
    async with sf() as s:
        u = User(email=email, role=UserRole.COUNSELOR, is_verified=True,
                 name="Test Counselor", school_id=school_id)
        s.add(u)
        await s.commit()
        await s.refresh(u)
    return u


async def _create_student_user(sf: async_sessionmaker, *, school_id: uuid.UUID, email: str) -> tuple[User, Student]:
    async with sf() as s:
        user = User(email=email, role=UserRole.STUDENT, is_verified=True,
                    name="Test Student", school_id=school_id)
        s.add(user)
        await s.commit()
        await s.refresh(user)
        student = Student(
            user_id=user.id, school_id=school_id,
            class_grade="11", board=Board.CBSE,
            profile_stage=ProfileStage.INTAKE_COMPLETE,
        )
        s.add(student)
        await s.commit()
        await s.refresh(student)
    return user, student


def _auth(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    return {"Authorization": f"Bearer {token}"}


# ─── Profile build tests ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_counselor_builds_profile_saves_recs_and_sets_profiled(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]
    mp = ctx["monkeypatch"]

    admin = await _create_admin(sf)
    school = await _create_school(sf, creator_id=admin.id)
    counselor = await _create_counselor(sf, school_id=school.id)
    _, student = await _create_student_user(sf, school_id=school.id, email="s1@test.com")

    async def fake_pipeline(student_id: str, intake_data, psychometric_data=None):
        return _make_pipeline_state(student_id, confidence=0.90)

    mp.setattr(supervisor_module, "run_pipeline", fake_pipeline)

    resp = await client.post(
        "/api/v1/profile/build",
        headers=_auth(counselor),
        json={"student_id": str(student.id)},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["confidence_score"] == pytest.approx(0.90)
    assert len(body["recommendations"]) == 5
    assert body["recommendations"][0]["career_cluster"] == "Computer Science · Systems"

    async with sf() as s:
        updated = await s.get(Student, student.id)
        assert updated.profile_stage == ProfileStage.PROFILED


@pytest.mark.asyncio
async def test_low_confidence_pipeline_sets_needs_retake(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]
    mp = ctx["monkeypatch"]

    admin = await _create_admin(sf, email="admin2@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    counselor = await _create_counselor(sf, school_id=school.id, email="c2@test.com")
    _, student = await _create_student_user(sf, school_id=school.id, email="s2@test.com")

    async def fake_pipeline(student_id: str, intake_data, psychometric_data=None):
        return _make_pipeline_state(student_id, confidence=0.60)

    mp.setattr(supervisor_module, "run_pipeline", fake_pipeline)

    resp = await client.post(
        "/api/v1/profile/build",
        headers=_auth(counselor),
        json={"student_id": str(student.id)},
    )
    assert resp.status_code == 200

    async with sf() as s:
        updated = await s.get(Student, student.id)
        assert updated.profile_stage == ProfileStage.NEEDS_RETAKE


@pytest.mark.asyncio
async def test_force_rebuild_replaces_existing_recommendations(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]
    mp = ctx["monkeypatch"]

    admin = await _create_admin(sf, email="admin3@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    counselor = await _create_counselor(sf, school_id=school.id, email="c3@test.com")
    _, student = await _create_student_user(sf, school_id=school.id, email="s3@test.com")

    async def fake_pipeline(student_id: str, intake_data, psychometric_data=None):
        return _make_pipeline_state(student_id)

    mp.setattr(supervisor_module, "run_pipeline", fake_pipeline)

    # First build
    await client.post("/api/v1/profile/build", headers=_auth(counselor),
                      json={"student_id": str(student.id)})
    # Second build with force
    resp = await client.post("/api/v1/profile/build", headers=_auth(counselor),
                             json={"student_id": str(student.id), "force_rebuild": True})
    assert resp.status_code == 200
    # Recs should still be 5 (replaced, not duplicated)
    assert len(resp.json()["recommendations"]) == 5


# ─── Recommendation read + IDOR ───────────────────────────────────────────────

@pytest.mark.asyncio
async def test_student_reads_own_recommendations_top3_only(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]
    mp = ctx["monkeypatch"]

    admin = await _create_admin(sf, email="admin4@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    counselor = await _create_counselor(sf, school_id=school.id, email="c4@test.com")
    student_user, student = await _create_student_user(sf, school_id=school.id, email="s4@test.com")

    async def fake_pipeline(student_id: str, intake_data, psychometric_data=None):
        return _make_pipeline_state(student_id)

    mp.setattr(supervisor_module, "run_pipeline", fake_pipeline)

    await client.post("/api/v1/profile/build", headers=_auth(counselor),
                      json={"student_id": str(student.id)})

    # Advance stage to RECOMMENDED so student can access recs
    async with sf() as s:
        st = await s.get(Student, student.id)
        st.profile_stage = ProfileStage.RECOMMENDED
        await s.commit()

    resp = await client.get(f"/api/v1/recommend/{student.id}", headers=_auth(student_user))
    assert resp.status_code == 200
    recs = resp.json()
    assert len(recs) == 3
    ranks = [r["rank"] for r in recs]
    assert ranks == [1, 2, 3]


@pytest.mark.asyncio
async def test_student_cannot_read_another_students_recommendations(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]
    mp = ctx["monkeypatch"]

    admin = await _create_admin(sf, email="admin5@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    counselor = await _create_counselor(sf, school_id=school.id, email="c5@test.com")
    _, student_a = await _create_student_user(sf, school_id=school.id, email="s5a@test.com")
    student_b_user, _ = await _create_student_user(sf, school_id=school.id, email="s5b@test.com")

    async def fake_pipeline(student_id: str, intake_data, psychometric_data=None):
        return _make_pipeline_state(student_id)

    mp.setattr(supervisor_module, "run_pipeline", fake_pipeline)

    await client.post("/api/v1/profile/build", headers=_auth(counselor),
                      json={"student_id": str(student_a.id)})

    # student_b tries to access student_a's recommendations
    resp = await client.get(f"/api/v1/recommend/{student_a.id}", headers=_auth(student_b_user))
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_needs_retake_student_gets_empty_recommendations(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]
    mp = ctx["monkeypatch"]

    admin = await _create_admin(sf, email="admin6@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    counselor = await _create_counselor(sf, school_id=school.id, email="c6@test.com")
    student_user, student = await _create_student_user(sf, school_id=school.id, email="s6@test.com")

    async def fake_pipeline(student_id: str, intake_data, psychometric_data=None):
        return _make_pipeline_state(student_id, confidence=0.55)

    mp.setattr(supervisor_module, "run_pipeline", fake_pipeline)

    await client.post("/api/v1/profile/build", headers=_auth(counselor),
                      json={"student_id": str(student.id)})

    resp = await client.get(f"/api/v1/recommend/{student.id}", headers=_auth(student_user))
    assert resp.status_code == 200
    assert resp.json() == []


# ─── Counselor approve ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_counselor_approve_updates_stage_to_report_sent(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]
    mp = ctx["monkeypatch"]

    admin = await _create_admin(sf, email="admin7@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    counselor = await _create_counselor(sf, school_id=school.id, email="c7@test.com")
    student_user, student = await _create_student_user(sf, school_id=school.id, email="s7@test.com")

    async def fake_pipeline(student_id: str, intake_data, psychometric_data=None):
        return _make_pipeline_state(student_id)

    mp.setattr(supervisor_module, "run_pipeline", fake_pipeline)

    build_resp = await client.post("/api/v1/profile/build", headers=_auth(counselor),
                                   json={"student_id": str(student.id)})
    rec_id = build_resp.json()["recommendations"][0]["id"]

    approve_resp = await client.patch(
        f"/api/v1/recommend/{student.id}/{rec_id}/approve",
        headers=_auth(counselor),
        params={"notes": "Great match for this student."},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "approved"

    # stage should be RECOMMENDED or REPORT_SENT (email triggered REPORT_SENT)
    async with sf() as s:
        updated = await s.get(Student, student.id)
        assert updated.profile_stage in (ProfileStage.RECOMMENDED, ProfileStage.REPORT_SENT)


@pytest.mark.asyncio
async def test_student_cannot_approve_recommendation(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]
    mp = ctx["monkeypatch"]

    admin = await _create_admin(sf, email="admin8@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    counselor = await _create_counselor(sf, school_id=school.id, email="c8@test.com")
    student_user, student = await _create_student_user(sf, school_id=school.id, email="s8@test.com")

    async def fake_pipeline(student_id: str, intake_data, psychometric_data=None):
        return _make_pipeline_state(student_id)

    mp.setattr(supervisor_module, "run_pipeline", fake_pipeline)

    build_resp = await client.post("/api/v1/profile/build", headers=_auth(counselor),
                                   json={"student_id": str(student.id)})
    rec_id = build_resp.json()["recommendations"][0]["id"]

    resp = await client.patch(
        f"/api/v1/recommend/{student.id}/{rec_id}/approve",
        headers=_auth(student_user),
    )
    assert resp.status_code == 403


# ─── Recommendation rating ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_student_rates_visible_recommendation(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]
    mp = ctx["monkeypatch"]

    admin = await _create_admin(sf, email="admin9@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    counselor = await _create_counselor(sf, school_id=school.id, email="c9@test.com")
    student_user, student = await _create_student_user(sf, school_id=school.id, email="s9@test.com")

    async def fake_pipeline(student_id: str, intake_data, psychometric_data=None):
        return _make_pipeline_state(student_id)

    mp.setattr(supervisor_module, "run_pipeline", fake_pipeline)

    build_resp = await client.post("/api/v1/profile/build", headers=_auth(counselor),
                                   json={"student_id": str(student.id)})
    # Rank #1 rec is always visible to students
    rec_id = next(r["id"] for r in build_resp.json()["recommendations"] if r["rank"] == 1)

    rate_resp = await client.post(
        f"/api/v1/recommend/{student.id}/{rec_id}/rate",
        headers=_auth(student_user),
        json={"rating": 4, "feedback": "This looks like a good fit!"},
    )
    assert rate_resp.status_code == 200
    assert rate_resp.json()["rating"] == 4


@pytest.mark.asyncio
async def test_rating_update_is_idempotent(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]
    mp = ctx["monkeypatch"]

    admin = await _create_admin(sf, email="admin10@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    counselor = await _create_counselor(sf, school_id=school.id, email="c10@test.com")
    student_user, student = await _create_student_user(sf, school_id=school.id, email="s10@test.com")

    async def fake_pipeline(student_id: str, intake_data, psychometric_data=None):
        return _make_pipeline_state(student_id)

    mp.setattr(supervisor_module, "run_pipeline", fake_pipeline)

    build_resp = await client.post("/api/v1/profile/build", headers=_auth(counselor),
                                   json={"student_id": str(student.id)})
    rec_id = next(r["id"] for r in build_resp.json()["recommendations"] if r["rank"] == 1)

    url = f"/api/v1/recommend/{student.id}/{rec_id}/rate"
    await client.post(url, headers=_auth(student_user), json={"rating": 3})
    second = await client.post(url, headers=_auth(student_user), json={"rating": 5})

    assert second.status_code == 200
    assert second.json()["rating"] == 5  # updated, not duplicated


@pytest.mark.asyncio
async def test_invalid_rating_value_rejected(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]
    mp = ctx["monkeypatch"]

    admin = await _create_admin(sf, email="admin11@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    counselor = await _create_counselor(sf, school_id=school.id, email="c11@test.com")
    student_user, student = await _create_student_user(sf, school_id=school.id, email="s11@test.com")

    async def fake_pipeline(student_id: str, intake_data, psychometric_data=None):
        return _make_pipeline_state(student_id)

    mp.setattr(supervisor_module, "run_pipeline", fake_pipeline)

    build_resp = await client.post("/api/v1/profile/build", headers=_auth(counselor),
                                   json={"student_id": str(student.id)})
    rec_id = build_resp.json()["recommendations"][0]["id"]

    resp = await client.post(
        f"/api/v1/recommend/{student.id}/{rec_id}/rate",
        headers=_auth(student_user),
        json={"rating": 6},  # out of range
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_student_cannot_rate_hidden_recommendation(ctx: dict) -> None:
    client: AsyncClient = ctx["client"]
    sf = ctx["session_factory"]
    mp = ctx["monkeypatch"]

    admin = await _create_admin(sf, email="admin12@test.com")
    school = await _create_school(sf, creator_id=admin.id)
    counselor = await _create_counselor(sf, school_id=school.id, email="c12@test.com")
    student_user, student = await _create_student_user(sf, school_id=school.id, email="s12@test.com")

    async def fake_pipeline(student_id: str, intake_data, psychometric_data=None):
        return _make_pipeline_state(student_id)

    mp.setattr(supervisor_module, "run_pipeline", fake_pipeline)

    build_resp = await client.post("/api/v1/profile/build", headers=_auth(counselor),
                                   json={"student_id": str(student.id)})
    # Rank #4 is not counselor-approved and rank > 3 → not visible to student
    hidden_rec = next(r for r in build_resp.json()["recommendations"] if r["rank"] == 4)

    resp = await client.post(
        f"/api/v1/recommend/{student.id}/{hidden_rec['id']}/rate",
        headers=_auth(student_user),
        json={"rating": 5},
    )
    assert resp.status_code == 403
