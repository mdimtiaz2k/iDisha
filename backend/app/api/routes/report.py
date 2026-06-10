from __future__ import annotations

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.core.logging import get_logger
from app.models.recommendation import Recommendation
from app.models.student import Student
from app.models.student_profile import StudentProfile
from app.models.user import User

router = APIRouter()
logger = get_logger(__name__)


@router.post("/{student_id}/generate")
async def generate_report(
    student_id: str,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sid = uuid.UUID(student_id)
    student = await db.get(Student, sid)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    profile_res = await db.execute(
        select(StudentProfile).where(StudentProfile.student_id == sid)
    )
    profile = profile_res.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found. Run /profile/build first.")

    recs_res = await db.execute(
        select(Recommendation).where(Recommendation.student_id == sid).order_by(Recommendation.rank)
    )
    recommendations = recs_res.scalars().all()
    user_res = await db.get(User, student.user_id)

    report_data = {
        "student_name": user_res.name if user_res else "Student",
        "student_id": student_id,
        "school_id": str(student.school_id),
        "class_grade": student.class_grade,
        "stream": student.stream,
        "profile": {
            "riasec_scores": profile.riasec_scores,
            "big5_scores": profile.big5_scores,
            "academic_scores": profile.academic_scores,
            "confidence_score": profile.confidence_score,
            "gaps_flagged": profile.gaps_flagged,
        },
        "recommendations": [
            {
                "rank": r.rank,
                "cluster": r.career_cluster,
                "path_score": r.path_score,
                "confidence_band": str(r.confidence_band.value) if hasattr(r.confidence_band, "value") else str(r.confidence_band),
                "sample_roles": r.sample_roles,
                "entry_paths": r.entry_paths,
                "explanation": r.explanation_contextual,
            }
            for r in recommendations
        ],
    }

    background_tasks.add_task(_render_and_store_report, student_id, report_data)

    return {
        "status": "generating",
        "student_id": student_id,
        "message": "Report generation started. Download will be available shortly.",
    }


@router.get("/{student_id}/download")
async def download_report(
    student_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        from app.agents.aim1.report_agent import ReportAgent
        agent = ReportAgent()

        sid = uuid.UUID(student_id)
        student = await db.get(Student, sid)
        if not student:
            raise HTTPException(status_code=404, detail="Student not found")

        profile_res = await db.execute(
            select(StudentProfile).where(StudentProfile.student_id == sid)
        )
        profile = profile_res.scalar_one_or_none()
        if not profile:
            raise HTTPException(status_code=404, detail="Profile not found. Build profile first.")

        recs_res = await db.execute(
            select(Recommendation).where(Recommendation.student_id == sid).order_by(Recommendation.rank)
        )
        recommendations = list(recs_res.scalars().all())
        user_obj = await db.get(User, student.user_id)

        report_bytes = await agent.generate_pdf_report(
            student_name=user_obj.name if user_obj else "Student",
            student_id=student_id,
            profile=profile,
            recommendations=recommendations,
        )

        is_pdf = report_bytes[:4] == b"%PDF"
        media_type = "application/pdf" if is_pdf else "text/html"
        filename = f"idisha_report_{student_id[:8]}.{'pdf' if is_pdf else 'html'}"
        return Response(
            content=report_bytes,
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    except ImportError:
        raise HTTPException(status_code=501, detail="Report generation not configured")


async def _render_and_store_report(student_id: str, report_data: dict) -> None:
    logger.info("report_generation_started", student_id=student_id)
    try:
        from app.agents.aim1.report_agent import ReportAgent
        agent = ReportAgent()
        await agent.generate_from_data(report_data)
        logger.info("report_generation_complete", student_id=student_id)
    except Exception as exc:
        logger.error("report_generation_failed", student_id=student_id, error=str(exc))
