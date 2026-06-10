from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user, require_role
from app.core.database import get_db
from app.core.logging import get_logger
from app.models.base import ProfileStage, SESLevel, StudentStream
from app.models.recommendation import Recommendation
from app.models.student import Student
from app.models.student_profile import StudentProfile
from app.models.user import User, UserRole
from app.schemas.profile import (
    ProfileBuildRequest,
    ProfileBuildResponse,
    RecommendationResponse,
    StudentProfileResponse,
)

router = APIRouter()
logger = get_logger(__name__)


@router.get("/{student_id}", response_model=StudentProfileResponse)
async def get_profile(
    student_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.student_id == uuid.UUID(student_id))
    )
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")

    return StudentProfileResponse.model_validate(profile)


@router.post("/build", response_model=ProfileBuildResponse)
async def build_profile(
    req: ProfileBuildRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(
        require_role(UserRole.PLATFORM_ADMIN, UserRole.SCHOOL_ADMIN, UserRole.COUNSELOR)
    ),
    db: AsyncSession = Depends(get_db),
):
    student_uuid = uuid.UUID(req.student_id)
    student = await db.get(Student, student_uuid)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    existing_result = await db.execute(
        select(StudentProfile).where(StudentProfile.student_id == student_uuid)
    )
    existing_profile = existing_result.scalar_one_or_none()
    if existing_profile and not req.force_rebuild:
        recs_result = await db.execute(
            select(Recommendation)
            .where(Recommendation.student_id == student_uuid)
            .order_by(Recommendation.rank)
        )
        recs = recs_result.scalars().all()
        return _build_response(existing_profile, recs)

    from app.agents.aim1.pipeline_supervisor import run_pipeline
    from app.models.intake_session import IntakeSession

    intake_result = await db.execute(
        select(IntakeSession)
        .where(IntakeSession.student_id == student_uuid)
        .order_by(IntakeSession.started_at.desc())
    )
    intake_session = intake_result.scalars().first()
    intake_data: dict = {}
    if intake_session and intake_session.collected_data:
        intake_data = intake_session.collected_data

    if student.psych_scores:
        _ps = student.psych_scores
        psychometric_data = {
            "riasec_scores": {k: v for k, v in _ps.items() if k in ("R", "I", "A", "S", "E", "C")},
            "big5_scores": _ps.get("big5"),
        }
    else:
        psychometric_data = None

    pipeline_state = await run_pipeline(
        student_id=req.student_id,
        intake_data=intake_data,
        psychometric_data=psychometric_data,
    )

    if pipeline_state.get("error"):
        raise HTTPException(status_code=500, detail=pipeline_state["error"])

    profile_result = pipeline_state["profile_result"]
    ranked = pipeline_state["ranked_careers"]
    exp_result = pipeline_state.get("explanation_result")

    if existing_profile:
        existing_profile.profile_vector = profile_result.profile_vector
        existing_profile.riasec_scores = profile_result.riasec_scores
        existing_profile.big5_scores = profile_result.big5_scores
        existing_profile.academic_scores = profile_result.academic_scores
        existing_profile.confidence_score = profile_result.confidence_score
        existing_profile.gaps_flagged = profile_result.gaps_flagged
        existing_profile.version = (existing_profile.version or 1) + 1
        db_profile = existing_profile
    else:
        db_profile = StudentProfile(
            student_id=uuid.UUID(req.student_id),
            profile_vector=profile_result.profile_vector,
            riasec_scores=profile_result.riasec_scores,
            big5_scores=profile_result.big5_scores,
            academic_scores=profile_result.academic_scores,
            confidence_score=profile_result.confidence_score,
            gaps_flagged=profile_result.gaps_flagged,
        )
        db.add(db_profile)

    await db.execute(
        delete(Recommendation).where(Recommendation.student_id == uuid.UUID(req.student_id))
    )

    db_recs: list[Recommendation] = []
    for career in ranked:
        exp_bundle = next(
            (e for e in exp_result.explanations if e.cluster == career.cluster), None
        ) if exp_result else None
        rec = Recommendation(
            student_id=uuid.UUID(req.student_id),
            career_cluster=career.cluster,
            path_score=career.path_score,
            score_a=career.score_a,
            score_b=career.score_b,
            score_c=career.score_c,
            confidence_band=career.confidence_band,
            rank=career.rank,
            sample_roles=career.sample_roles,
            entry_paths=career.entry_paths,
            explanation_rule_trace=exp_bundle.rule_trace if exp_bundle else None,
            explanation_features=exp_bundle.feature_attribution if exp_bundle else None,
            explanation_contextual=exp_bundle.contextual_narrative if exp_bundle else None,
        )
        db.add(rec)
        db_recs.append(rec)

    inferred_stream = profile_result.profile_vector.get("stream")
    if inferred_stream and not student.stream:
        try:
            student.stream = StudentStream(inferred_stream)
        except ValueError:
            try:
                student.stream = StudentStream[inferred_stream.upper()]
            except KeyError:
                pass
    inferred_ses = profile_result.profile_vector.get("ses_level")
    if inferred_ses and not student.ses_level:
        try:
            student.ses_level = SESLevel(inferred_ses)
        except ValueError:
            try:
                student.ses_level = SESLevel[inferred_ses.upper()]
            except KeyError:
                pass

    LOW_CONFIDENCE_THRESHOLD = 0.80
    if profile_result.confidence_score < LOW_CONFIDENCE_THRESHOLD:
        student.profile_stage = ProfileStage.NEEDS_RETAKE
    else:
        # PROFILED = pipeline complete, awaiting counselor review
        # Counselor approval moves it to RECOMMENDED; email delivery moves it to REPORT_SENT
        student.profile_stage = ProfileStage.PROFILED

    await db.commit()
    await db.refresh(db_profile)

    top_cluster = (exp_result.top_cluster if exp_result else None) or (ranked[0].cluster if ranked else "")
    return ProfileBuildResponse(
        student_id=req.student_id,
        profile=StudentProfileResponse.model_validate(db_profile),
        recommendations=[RecommendationResponse.model_validate(r) for r in db_recs],
        top_cluster=top_cluster,
        summary_narrative=exp_result.summary_narrative if exp_result else f"Top recommendation: {top_cluster}",
        confidence_score=profile_result.confidence_score,
        gaps_flagged=profile_result.gaps_flagged,
    )


@router.get("/{student_id}/recommendations", response_model=list[RecommendationResponse])
async def get_recommendations(
    student_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Recommendation)
        .where(Recommendation.student_id == uuid.UUID(student_id))
        .order_by(Recommendation.rank)
    )
    recs = result.scalars().all()
    if not recs:
        raise HTTPException(status_code=404, detail="No recommendations found")
    return [RecommendationResponse.model_validate(r) for r in recs]


def _build_response(profile: StudentProfile, recs: list[Recommendation]) -> ProfileBuildResponse:
    top = recs[0].career_cluster if recs else ""
    return ProfileBuildResponse(
        student_id=str(profile.student_id),
        profile=StudentProfileResponse.model_validate(profile),
        recommendations=[RecommendationResponse.model_validate(r) for r in recs],
        top_cluster=top,
        summary_narrative=f"Profile already built. Top recommendation: {top}",
        confidence_score=profile.confidence_score or 0.5,
        gaps_flagged=profile.gaps_flagged or [],
    )
