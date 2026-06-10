from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.database import get_db
from app.models.recommendation import Recommendation
from app.models.student import Student
from app.models.user import User, UserRole

router = APIRouter()


class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    history: list[ChatMessage] = Field(default=[], max_length=20)
    language: str = "en"

    @field_validator("language")
    @classmethod
    def validate_language(cls, v: str) -> str:
        return v if v in ("en", "hi") else "en"


class ChatResponse(BaseModel):
    reply: str
    language: str


@router.post("/{student_id}", response_model=ChatResponse)
async def chat_with_disha(
    student_id: str,
    req: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Post-result conversational endpoint (A18). Student asks follow-up Qs about their recommendations."""
    sid = uuid.UUID(student_id)

    # Verify access — student can only chat about their own profile; counselors/admins are school-scoped
    student = await db.scalar(select(Student).where(Student.id == sid))
    if current_user.role == UserRole.STUDENT:
        if not student or str(student.user_id) != str(current_user.id):
            raise HTTPException(status_code=403, detail="Access denied")
        # needs_retake students should not access chat context backed by hidden recs
        if student and student.profile_stage and student.profile_stage.value == "needs_retake":
            raise HTTPException(
                status_code=403,
                detail="Complete your psychometric quiz and intake first before chatting about recommendations.",
            )
    elif current_user.role != UserRole.PLATFORM_ADMIN:
        if not student or str(student.school_id) != str(current_user.school_id):
            raise HTTPException(status_code=403, detail="Access denied")

    # For students: only pass visible recommendations (top 3 + counselor-approved)
    from sqlalchemy import or_
    rec_query = select(Recommendation).where(Recommendation.student_id == sid).order_by(Recommendation.rank)
    if current_user.role == UserRole.STUDENT:
        rec_query = rec_query.where(
            or_(Recommendation.rank <= 3, Recommendation.counselor_approved.is_(True))
        )
    recs_result = await db.execute(rec_query.limit(5))
    recs = [
        {
            "rank": r.rank,
            "career_cluster": r.career_cluster,
            "path_score": float(r.path_score or 0),
            "confidence_band": r.confidence_band or "",
            "sample_roles": r.sample_roles or [],
            "entry_paths": r.entry_paths or [],
            "explanation_contextual": r.explanation_contextual or "",
        }
        for r in recs_result.scalars().all()
    ]

    if not recs:
        raise HTTPException(
            status_code=404,
            detail="No recommendations found. Complete the intake and ask your counselor to build your profile first.",
        )

    language = req.language if req.language in ("en", "hi") else "en"
    history = [{"role": m.role, "content": m.content} for m in req.history]

    from app.agents.aim1.chat_agent import get_chat_reply
    reply = await get_chat_reply(
        student_message=req.message,
        history=history,
        recommendations=recs,
        language=language,
    )

    return ChatResponse(reply=reply, language=language)
