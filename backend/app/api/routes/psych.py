from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.api.routes.intake import _get_or_create_student
from app.core.database import get_db
from app.models.student import Student
from app.models.user import User, UserRole

router = APIRouter()


class PsychAssessSchema(BaseModel):
    riasec_scores: dict[str, float]
    big5_scores: dict[str, float] | None = None


@router.post("/assess", status_code=status.HTTP_200_OK)
async def submit_psych_assessment(
    payload: PsychAssessSchema,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Only students can submit assessments")

    student = await _get_or_create_student(db, current_user)

    validated_riasec: dict[str, float] = {}
    for key in ("R", "I", "A", "S", "E", "C"):
        raw = payload.riasec_scores.get(key, 0.3)
        validated_riasec[key] = max(0.0, min(1.0, float(raw)))

    scores: dict = dict(validated_riasec)
    if payload.big5_scores:
        validated_big5: dict[str, float] = {}
        for key in ("O", "C", "E", "A", "N"):
            raw = payload.big5_scores.get(key, 0.5)
            validated_big5[key] = max(0.0, min(1.0, float(raw)))
        scores["big5"] = validated_big5

    student.psych_scores = scores
    await db.commit()

    return {"status": "saved", "riasec_scores": validated_riasec, "big5_scores": scores.get("big5")}


@router.get("/assess")
async def get_psych_assessment(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Only students can view assessments")

    student = await db.scalar(select(Student).where(Student.user_id == current_user.id))
    if not student or not student.psych_scores:
        return {"riasec_scores": None, "big5_scores": None, "done": False}

    scores = student.psych_scores
    riasec = {k: v for k, v in scores.items() if k in ("R", "I", "A", "S", "E", "C")}
    big5 = scores.get("big5")
    return {"riasec_scores": riasec, "big5_scores": big5, "done": True}
