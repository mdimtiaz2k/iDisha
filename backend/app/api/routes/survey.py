"""CDMSE Survey routes — pre/post career decision-making self-efficacy assessment."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models.student import Student
from app.models.survey_response import SurveyResponse
from app.models.user import User, UserRole

router = APIRouter()

VALID_SURVEY_TYPES = {"cdmse_pre", "cdmse_post", "readiness"}


class SurveySubmitRequest(BaseModel):
    survey_type: str
    responses: dict[str, int]  # item_N → 1..5 Likert


class SurveySubmitResponse(BaseModel):
    survey_id: str
    survey_type: str
    total_score: int
    max_score: int
    percentage: float


@router.post("/{student_id}", response_model=SurveySubmitResponse)
async def submit_survey(
    student_id: str,
    req: SurveySubmitRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if req.survey_type not in VALID_SURVEY_TYPES:
        raise HTTPException(status_code=422, detail=f"survey_type must be one of {VALID_SURVEY_TYPES}")

    if not req.responses:
        raise HTTPException(status_code=422, detail="responses cannot be empty")

    sid = uuid.UUID(student_id)
    if current_user.role == UserRole.STUDENT:
        student = await db.scalar(select(Student).where(Student.id == sid))
        if not student or str(student.user_id) != str(current_user.id):
            raise HTTPException(status_code=403, detail="Access denied")

    # Validate all responses are 1-5
    for key, val in req.responses.items():
        if not isinstance(val, int) or not (1 <= val <= 5):
            raise HTTPException(status_code=422, detail=f"Response value for {key} must be between 1 and 5")

    total = sum(req.responses.values())
    max_score = len(req.responses) * 5
    percentage = round((total / max_score) * 100, 1) if max_score > 0 else 0.0

    # Allow re-submission: update existing record if already submitted (idempotent for same type)
    existing = await db.scalar(
        select(SurveyResponse)
        .where(SurveyResponse.student_id == sid, SurveyResponse.survey_type == req.survey_type)
        .order_by(SurveyResponse.completed_at.desc())
    )
    if existing:
        existing.responses = req.responses
        existing.total_score = total
        existing.completed_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(existing)
        survey = existing
    else:
        survey = SurveyResponse(
            student_id=sid,
            survey_type=req.survey_type,
            responses=req.responses,
            total_score=total,
            completed_at=datetime.now(timezone.utc),
        )
        db.add(survey)
        await db.commit()
        await db.refresh(survey)

    return SurveySubmitResponse(
        survey_id=str(survey.id),
        survey_type=req.survey_type,
        total_score=total,
        max_score=max_score,
        percentage=percentage,
    )


@router.get("/{student_id}")
async def get_surveys(
    student_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sid = uuid.UUID(student_id)
    if current_user.role == UserRole.STUDENT:
        student = await db.scalar(select(Student).where(Student.id == sid))
        if not student or str(student.user_id) != str(current_user.id):
            raise HTTPException(status_code=403, detail="Access denied")

    result = await db.execute(
        select(SurveyResponse)
        .where(SurveyResponse.student_id == sid)
        .order_by(SurveyResponse.completed_at)
    )
    surveys = result.scalars().all()
    return [
        {
            "survey_id": str(s.id),
            "survey_type": s.survey_type,
            "total_score": s.total_score,
            "max_score": len(s.responses) * 5,
            "percentage": round((s.total_score / (len(s.responses) * 5)) * 100, 1) if s.responses and len(s.responses) > 0 and s.total_score else 0,
            "completed_at": s.completed_at.isoformat() if s.completed_at else None,
        }
        for s in surveys
    ]
