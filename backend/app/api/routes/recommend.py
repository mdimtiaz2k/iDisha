from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.models.base import ProfileStage, UserRole
from app.models.recommendation import Recommendation
from app.models.student import Student
from app.models.user import User
from app.notify.email_service import email_service
from app.schemas.profile import RecommendationResponse

router = APIRouter()
logger = get_logger(__name__)

STUDENT_DEFAULT_REC_LIMIT = 3


@router.get("/{student_id}", response_model=list[RecommendationResponse])
async def get_student_recommendations(
    student_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = (
        select(Recommendation)
        .where(Recommendation.student_id == uuid.UUID(student_id))
        .order_by(Recommendation.rank)
    )
    if current_user.role == UserRole.STUDENT:
        # IDOR: verify the student_id belongs to the requesting student
        student = await db.scalar(select(Student).where(Student.id == uuid.UUID(student_id)))
        if not student or str(student.user_id) != str(current_user.id):
            raise HTTPException(status_code=403, detail="Access denied")

        # Block recommendations when confidence < 80% — must retake
        if student.profile_stage and student.profile_stage.value == "needs_retake":
            return []
        # PROFILED stage = pipeline ran, show top 3 with "pending review" badges (counselor hasn't approved yet)

        # Show top 3 always, plus any that the counselor has explicitly approved
        # (covers the case where student requested more and counselor approved extras)
        from sqlalchemy import or_
        query = query.where(
            or_(
                Recommendation.rank <= STUDENT_DEFAULT_REC_LIMIT,
                Recommendation.counselor_approved.is_(True),
            )
        )

    result = await db.execute(query)
    recs = result.scalars().all()
    return [RecommendationResponse.model_validate(r) for r in recs]


@router.get("/{student_id}/total")
async def get_recommendation_total(
    student_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return the total number of recommendations stored for a student (ignoring visibility rules)."""
    sid = uuid.UUID(student_id)
    # IDOR: students can only check their own total; non-platform admins are school-scoped
    if current_user.role == UserRole.STUDENT:
        student = await db.scalar(select(Student).where(Student.id == sid))
        if not student or str(student.user_id) != str(current_user.id):
            raise HTTPException(status_code=403, detail="Access denied")
    elif current_user.role != UserRole.PLATFORM_ADMIN:
        student = await db.scalar(select(Student).where(Student.id == sid))
        if not student or str(student.school_id) != str(current_user.school_id):
            raise HTTPException(status_code=403, detail="Access denied")

    total = await db.scalar(
        select(func.count()).where(Recommendation.student_id == sid)
    )
    return {"total": int(total or 0)}


@router.post("/{student_id}/request-more")
async def request_more_recommendations(
    student_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Student requests additional recommendations — notifies their school's counselors."""
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Only students can request more recommendations")

    student = await db.scalar(select(Student).where(Student.id == uuid.UUID(student_id)))
    if not student or str(student.user_id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Student not found")

    counselors = await db.scalars(
        select(User).where(
            User.school_id == student.school_id,
            User.role == UserRole.COUNSELOR,
            User.is_active.is_(True),
        )
    )
    student_name = current_user.name or str(current_user.email or current_user.phone or "Student")
    review_url = f"{settings.FRONTEND_COUNSELOR_URL}/review/{student_id}"

    # Flag the student record so the counselor review page can display a banner
    existing_scores = student.psych_scores or {}
    student.psych_scores = {**existing_scores, "more_recs_requested": True}
    await db.commit()

    notified = 0
    for counselor in counselors.all():
        if counselor.email:
            try:
                email_service.send_generic(
                    to_email=counselor.email,
                    subject=f"iDisha: {student_name} requested more career recommendations",
                    body=(
                        f"Hello {counselor.name or 'Counselor'},\n\n"
                        f"{student_name} has reviewed their top 3 career recommendations and would like "
                        f"to see additional options. Please log in, approve recommendations #4 and #5 on "
                        f"the review page, and they will automatically become visible to the student:\n\n"
                        f"{review_url}\n\n"
                        f"— iDisha Platform"
                    ),
                )
                notified += 1
            except Exception as exc:
                logger.warning("counselor_notify_failed", counselor_id=str(counselor.id), error=str(exc))

    logger.info("more_recs_requested", student_id=student_id, counselors_notified=notified)
    return {"status": "requested", "counselors_notified": notified}


@router.patch("/{student_id}/{recommendation_id}/approve")
async def counselor_approve(
    student_id: str,
    recommendation_id: str,
    notes: str | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in (UserRole.COUNSELOR, UserRole.SCHOOL_ADMIN, UserRole.PLATFORM_ADMIN):
        raise HTTPException(status_code=403, detail="Only counselors and admins can approve recommendations")

    rec = await db.get(Recommendation, uuid.UUID(recommendation_id))
    if not rec or str(rec.student_id) != student_id:
        raise HTTPException(status_code=404, detail="Recommendation not found")

    # School-scoped access check for non-platform admins
    if current_user.role != UserRole.PLATFORM_ADMIN:
        student_check = await db.scalar(select(Student).where(Student.id == uuid.UUID(student_id)))
        if not student_check or str(student_check.school_id) != str(current_user.school_id):
            raise HTTPException(status_code=403, detail="Access denied — student not in your school")

    rec.counselor_approved = True
    rec.counselor_notes = notes

    student = await db.scalar(select(Student).where(Student.id == uuid.UUID(student_id)))
    if student:
        was_already_notified = student.profile_stage == ProfileStage.REPORT_SENT
        # First approval: move to RECOMMENDED so student can access recommendations
        # Subsequent approvals: escalate to REPORT_SENT (email already sent)
        if not was_already_notified:
            student.profile_stage = ProfileStage.RECOMMENDED
            user = await db.scalar(select(User).where(User.id == student.user_id))
            if user and user.email:
                report_link = f"{settings.FRONTEND_STUDENT_URL}/profile"
                email_service.send_report_ready(
                    email=user.email,
                    student_name=user.name or "Student",
                    report_link=report_link,
                )
                student.profile_stage = ProfileStage.REPORT_SENT

    await db.commit()

    return {"status": "approved", "recommendation_id": recommendation_id}


class RatingRequest(BaseModel):
    rating: int
    feedback: str | None = None


@router.post("/{student_id}/{recommendation_id}/rate")
async def rate_recommendation(
    student_id: str,
    recommendation_id: str,
    req: RatingRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Student rates a recommendation 1-5 stars."""
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Only students can rate recommendations")
    if not (1 <= req.rating <= 5):
        raise HTTPException(status_code=422, detail="Rating must be between 1 and 5")

    rec = await db.get(Recommendation, uuid.UUID(recommendation_id))
    if not rec or str(rec.student_id) != student_id:
        raise HTTPException(status_code=404, detail="Recommendation not found")

    student = await db.scalar(select(Student).where(Student.id == uuid.UUID(student_id)))
    if not student or str(student.user_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Access denied")

    # Only allow rating of recommendations the student can actually see (top 3 or counselor-approved)
    if rec.rank > STUDENT_DEFAULT_REC_LIMIT and not rec.counselor_approved:
        raise HTTPException(status_code=403, detail="Cannot rate a recommendation that is not yet visible to you")

    from app.models.recommendation_rating import RecommendationRating
    existing = await db.scalar(
        select(RecommendationRating).where(
            RecommendationRating.recommendation_id == uuid.UUID(recommendation_id)
        )
    )
    if existing:
        existing.rating = req.rating
        existing.feedback = req.feedback
        existing.rated_at = datetime.now(timezone.utc)
    else:
        db.add(RecommendationRating(
            recommendation_id=uuid.UUID(recommendation_id),
            student_id=uuid.UUID(student_id),
            rating=req.rating,
            feedback=req.feedback,
            rated_at=datetime.now(timezone.utc),
        ))

    await db.commit()
    return {"status": "rated", "rating": req.rating}
