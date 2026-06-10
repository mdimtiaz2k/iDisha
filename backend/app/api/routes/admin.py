from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import require_role
from app.core.config import settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.models.audit_log import AuditLog
from app.models.base import ProfileStage, SESLevel
from app.models.fairness_snapshot import FairnessSnapshot
from app.models.intake_session import IntakeSession, IntakeSessionStatus
from app.models.recommendation import Recommendation
from app.models.school import School
from app.models.student import Student
from app.models.student_profile import StudentProfile
from app.models.user import User, UserRole

router = APIRouter()
logger = get_logger(__name__)


@router.get("/stats")
async def platform_stats(
    _: User = Depends(require_role(UserRole.PLATFORM_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    school_count = (await db.execute(select(func.count(School.id)))).scalar_one()
    student_count = (await db.execute(select(func.count(Student.id)))).scalar_one()

    active_cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    active_sessions = (
        await db.execute(
            select(func.count(IntakeSession.id)).where(
                IntakeSession.status == IntakeSessionStatus.ACTIVE,
                IntakeSession.started_at >= active_cutoff,
            )
        )
    ).scalar_one()

    completed_sessions = (
        await db.execute(
            select(func.count(IntakeSession.id)).where(
                IntakeSession.status == IntakeSessionStatus.COMPLETE
            )
        )
    ).scalar_one()

    stage_rows = (
        await db.execute(
            select(Student.profile_stage, func.count(Student.id))
            .group_by(Student.profile_stage)
        )
    ).all()
    profile_stage_breakdown = {
        (row[0].value if row[0] else "none"): row[1]
        for row in stage_rows
    }

    return {
        "schools": school_count,
        "students": student_count,
        "active_sessions_24h": active_sessions,
        "completed_sessions": completed_sessions,
        "profile_stage_breakdown": profile_stage_breakdown,
        "agent_health": await _get_agent_health(),
    }


@router.get("/agents")
async def list_agents(
    _: User = Depends(require_role(UserRole.PLATFORM_ADMIN)),
):
    return {"agents": await _get_agent_health()}


@router.get("/audit-logs")
async def get_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    actor_id: str | None = None,
    action: str | None = None,
    resource_type: str | None = None,
    _: User = Depends(require_role(UserRole.PLATFORM_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    query = select(AuditLog).order_by(AuditLog.created_at.desc())

    if actor_id:
        query = query.where(AuditLog.actor_id == actor_id)
    if action:
        query = query.where(AuditLog.action.ilike(f"%{action}%"))
    if resource_type:
        query = query.where(AuditLog.resource_type == resource_type)

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar_one()

    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    logs = result.scalars().all()

    return {
        "items": [
            {
                "id": str(log.id),
                "actor_id": str(log.actor_id) if log.actor_id else None,
                "actor_role": log.actor_role,
                "action": log.action,
                "resource_type": log.resource_type,
                "resource_id": log.resource_id,
                "ip_address": log.ip_address,
                "created_at": log.created_at.isoformat(),
            }
            for log in logs
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


FAIRNESS_GAP_THRESHOLD = 8.0  # percentage points


@router.post("/fairness-snapshot", status_code=200)
async def create_fairness_snapshot(
    _: User = Depends(require_role(UserRole.PLATFORM_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """Create (or update) today's fairness snapshot — call nightly from a scheduler."""
    from datetime import date as date_type
    today = date_type.today()

    existing = await db.scalar(
        select(FairnessSnapshot).where(FairnessSnapshot.snapshot_date == today)
    )

    # Re-use fairness computation from the report endpoint logic inline
    ses_rows = (await db.execute(
        select(Student.ses_level, func.avg(Recommendation.path_score), func.count(Recommendation.id))
        .join(Recommendation, Recommendation.student_id == Student.id)
        .group_by(Student.ses_level)
    )).all()

    ses_scores = {str(r[0].value if hasattr(r[0], "value") else r[0]): round(float(r[1]) * 100, 1) for r in ses_rows if r[0] and r[1]}

    gender_rows = (await db.execute(
        select(Student.gender, func.avg(Recommendation.path_score), func.count(Recommendation.id))
        .join(Recommendation, Recommendation.student_id == Student.id)
        .group_by(Student.gender)
    )).all()
    gender_scores = {str(r[0].value if hasattr(r[0], "value") else r[0]): round(float(r[1]) * 100, 1) for r in gender_rows if r[0] and r[1]}

    location_rows = (await db.execute(
        select(Student.location_type, func.avg(Recommendation.path_score), func.count(Recommendation.id))
        .join(Recommendation, Recommendation.student_id == Student.id)
        .group_by(Student.location_type)
    )).all()
    location_scores = {str(r[0].value if hasattr(r[0], "value") else r[0]): round(float(r[1]) * 100, 1) for r in location_rows if r[0] and r[1]}

    def _gap(d): return round(max(d.values()) - min(d.values()), 1) if len(d) >= 2 else 0.0
    ses_gap = _gap(ses_scores)
    gender_gap = _gap(gender_scores)
    location_gap = _gap(location_scores)

    alerts = []
    for axis, gap, scores in [("SES", ses_gap, ses_scores), ("Gender", gender_gap, gender_scores), ("Location", location_gap, location_scores)]:
        if gap > FAIRNESS_GAP_THRESHOLD:
            alerts.append({"axis": axis, "gap": gap, "scores": scores})

    total = (await db.execute(select(func.count(Recommendation.id)))).scalar_one()

    if existing:
        existing.total_recommendations = total
        existing.ses_scores = ses_scores
        existing.gender_scores = gender_scores
        existing.location_scores = location_scores
        existing.ses_gap = ses_gap
        existing.gender_gap = gender_gap
        existing.location_gap = location_gap
        existing.alerts = alerts
    else:
        db.add(FairnessSnapshot(
            snapshot_date=today,
            total_recommendations=total,
            ses_scores=ses_scores,
            gender_scores=gender_scores,
            location_scores=location_scores,
            ses_gap=ses_gap,
            gender_gap=gender_gap,
            location_gap=location_gap,
            alerts=alerts,
        ))

    await db.commit()
    return {"snapshot_date": str(today), "alerts": len(alerts), "total": total}


@router.get("/fairness-history")
async def fairness_history(
    days: int = 30,
    _: User = Depends(require_role(UserRole.PLATFORM_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """Return last N days of fairness snapshots for trend analysis."""
    from datetime import date as date_type, timedelta
    since = date_type.today() - timedelta(days=days)
    result = await db.execute(
        select(FairnessSnapshot)
        .where(FairnessSnapshot.snapshot_date >= since)
        .order_by(FairnessSnapshot.snapshot_date.desc())
    )
    snapshots = result.scalars().all()
    return [
        {
            "date": str(s.snapshot_date),
            "ses_gap": s.ses_gap,
            "gender_gap": s.gender_gap,
            "location_gap": s.location_gap,
            "has_alerts": bool(s.alerts),
            "total": s.total_recommendations,
        }
        for s in snapshots
    ]


@router.get("/fairness-report")
async def fairness_report(
    _: User = Depends(require_role(UserRole.PLATFORM_ADMIN, UserRole.SCHOOL_ADMIN, UserRole.COUNSELOR)),
    db: AsyncSession = Depends(get_db),
):
    """Compute average path_score by SES level and gender. Flag any axis where gap > 8 percentage points."""
    # Average score by SES level
    ses_rows = (
        await db.execute(
            select(Student.ses_level, func.avg(Recommendation.path_score), func.count(Recommendation.id))
            .join(Recommendation, Recommendation.student_id == Student.id)
            .group_by(Student.ses_level)
        )
    ).all()

    ses_scores: dict[str, float] = {}
    for row in ses_rows:
        if row[0] and row[1]:
            ses_scores[str(row[0].value if hasattr(row[0], "value") else row[0])] = round(float(row[1]) * 100, 1)

    # Average score by gender
    from app.models.base import Gender
    gender_rows = (
        await db.execute(
            select(Student.gender, func.avg(Recommendation.path_score), func.count(Recommendation.id))
            .join(Recommendation, Recommendation.student_id == Student.id)
            .group_by(Student.gender)
        )
    ).all()

    gender_scores: dict[str, float] = {}
    for row in gender_rows:
        if row[0] and row[1]:
            gender_scores[str(row[0].value if hasattr(row[0], "value") else row[0])] = round(float(row[1]) * 100, 1)

    # Average score by location type
    location_rows = (
        await db.execute(
            select(Student.location_type, func.avg(Recommendation.path_score), func.count(Recommendation.id))
            .join(Recommendation, Recommendation.student_id == Student.id)
            .group_by(Student.location_type)
        )
    ).all()

    location_scores: dict[str, float] = {}
    for row in location_rows:
        if row[0] and row[1]:
            location_scores[str(row[0].value if hasattr(row[0], "value") else row[0])] = round(float(row[1]) * 100, 1)

    def _compute_gap(scores: dict[str, float]) -> float:
        vals = list(scores.values())
        return round(max(vals) - min(vals), 1) if len(vals) >= 2 else 0.0

    ses_gap = _compute_gap(ses_scores)
    gender_gap = _compute_gap(gender_scores)
    location_gap = _compute_gap(location_scores)

    alerts: list[dict] = []
    if ses_gap > FAIRNESS_GAP_THRESHOLD:
        alerts.append({
            "axis": "SES",
            "gap": ses_gap,
            "message": f"SES score gap of {ses_gap}pt exceeds {FAIRNESS_GAP_THRESHOLD}pt threshold",
            "scores": ses_scores,
        })
    if gender_gap > FAIRNESS_GAP_THRESHOLD:
        alerts.append({
            "axis": "Gender",
            "gap": gender_gap,
            "message": f"Gender score gap of {gender_gap}pt exceeds {FAIRNESS_GAP_THRESHOLD}pt threshold",
            "scores": gender_scores,
        })
    if location_gap > FAIRNESS_GAP_THRESHOLD:
        alerts.append({
            "axis": "Location",
            "gap": location_gap,
            "message": f"Location score gap of {location_gap}pt exceeds {FAIRNESS_GAP_THRESHOLD}pt threshold",
            "scores": location_scores,
        })

    total_recs = (await db.execute(select(func.count(Recommendation.id)))).scalar_one()

    return {
        "total_recommendations_analysed": total_recs,
        "ses_scores": ses_scores,
        "gender_scores": gender_scores,
        "location_scores": location_scores,
        "gaps": {"ses": ses_gap, "gender": gender_gap, "location": location_gap},
        "alerts": alerts,
        "has_alerts": len(alerts) > 0,
        "threshold": FAIRNESS_GAP_THRESHOLD,
    }


def _check_import(module: str, symbol: str) -> str:
    """Return 'active' if import succeeds, 'error' otherwise."""
    try:
        mod = __import__(module, fromlist=[symbol])
        getattr(mod, symbol)
        return "active"
    except Exception:
        return "error"


async def _check_qdrant() -> str:
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            r = await client.get(f"{settings.QDRANT_URL}/healthz")
            return "active" if r.status_code == 200 else "degraded"
    except Exception:
        return "degraded"


async def _check_redis() -> str:
    try:
        from app.core.redis_client import get_redis
        redis = await get_redis()
        await redis.ping()
        return "active"
    except Exception:
        return "degraded"


def _llm_status() -> str:
    """'active' if an LLM key is configured, 'degraded' if missing (falls back to heuristics)."""
    return "active" if settings.GROQ_API_KEY else "degraded"


async def _get_agent_health() -> list[dict]:
    redis_ok = await _check_redis()
    qdrant_ok = await _check_qdrant()
    llm_ok = _llm_status()

    def _agent(agent_id, name, aim, agent_type, status):
        return {"id": agent_id, "name": name, "aim": aim, "type": agent_type, "status": status}

    return [
        _agent("A3", "Intake Agent", "AIM1", "LangGraph",
               redis_ok if _check_import("app.agents.aim1.intake_agent", "IntakeState") == "active" else "error"),
        _agent("A7", "Profile Builder", "AIM1", "LLM+Rule",
               llm_ok if _check_import("app.agents.aim1.profile_builder", "ProfileBuilderAgent") == "active" else "error"),
        _agent("A8-supervisor", "Pipeline Supervisor", "AIM1", "LangGraph",
               _check_import("app.agents.aim1.pipeline_supervisor", "_pipeline")),
        _agent("A8", "Career Ranker", "AIM1", "ML",
               _check_import("app.ml.career_ranker", "CareerRanker")),
        _agent("A9", "RAG Retriever", "AIM2", "RAG",
               qdrant_ok if _check_import("app.agents.aim2.explanation_agent", "ExplanationAgent") == "active" else "error"),
        _agent("A11", "Explanation Agent", "AIM2", "XAI",
               llm_ok if _check_import("app.agents.aim2.explanation_agent", "ExplanationAgent") == "active" else "error"),
        _agent("A11b", "Explainability Verifier", "AIM2", "LLM",
               llm_ok if _check_import("app.agents.aim2.explanation_agent", "ExplanationAgent") == "active" else "error"),
        _agent("A12", "Report Agent", "AIM1", "Template",
               _check_import("app.agents.aim1.report_agent", "ReportAgent")),
        _agent("A18", "Post-Result Chat Agent", "AIM2", "LLM",
               llm_ok if _check_import("app.agents.aim1.chat_agent", "PostResultChatAgent") == "active" else "error"),
    ]
