from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any
import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from langchain_core.messages import messages_from_dict, messages_to_dict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.aim1.intake_agent import (
    DEFAULT_MAX_QUESTIONS,
    IntakeState,
    get_session_state,
    process_student_message,
    restore_session_state,
    start_intake_session,
)
from app.api.routes.auth import require_role
from app.core.database import get_db
from app.core.logging import get_logger
from app.core.security import verify_token
from app.models import (
    AuditLog,
    IntakeSession,
    IntakeSessionStatus,
    Language,
    ProfileStage,
    Student,
    User,
    UserRole,
)
from app.schemas.intake import (
    IntakeMessageResponseSchema,
    IntakeMessageSchema,
    IntakeSessionCreateResponseSchema,
    IntakeSessionCreateSchema,
    IntakeSessionStatusResponseSchema,
)


logger = get_logger(__name__)
router = APIRouter()


async def _get_current_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not authorization:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authorization header")

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authorization header")

    payload = verify_token(token)
    if not payload or payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired access token")

    subject = payload.get("sub")
    if not subject:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")

    try:
        user_id = uuid.UUID(str(subject))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject") from exc

    user = await db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is inactive")
    return user


async def _require_student_user(current_user: User = Depends(_get_current_user)) -> User:
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    return current_user


async def _create_audit_log(
    db: AsyncSession,
    *,
    actor_id,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str,
    metadata_json: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata_json=metadata_json or {},
            ip_address=ip_address,
        )
    )


async def _get_student_for_user_or_404(db: AsyncSession, user: User) -> Student:
    student = await db.scalar(select(Student).where(Student.user_id == user.id))
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student record not found")
    return student


async def _get_or_create_student(db: AsyncSession, user: User) -> Student:
    """POC: auto-create a student record linked to the first available school."""
    from app.models.school import School
    from app.models.base import Board

    student = await db.scalar(select(Student).where(Student.user_id == user.id))
    if student:
        return student

    demo_school = await db.scalar(select(School).limit(1))
    if demo_school is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No school exists yet. Ask your admin to create a school first.",
        )

    student = Student(
        user_id=user.id,
        school_id=demo_school.id,
        class_grade="11",
        board=Board.CBSE,
        profile_stage=ProfileStage.CONSENTED,
        consent_given=True,
    )
    db.add(student)
    demo_school.students_count = (demo_school.students_count or 0) + 1
    await db.flush()
    logger.info("poc_student_auto_created", user_id=str(user.id), school_id=str(demo_school.id))
    return student


async def _get_intake_session_or_404(db: AsyncSession, session_id: UUID) -> IntakeSession:
    session = await db.scalar(select(IntakeSession).where(IntakeSession.id == session_id))
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Intake session not found")
    return session


def _ensure_session_access(student: Student, session: IntakeSession) -> None:
    if session.student_id != student.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You cannot access this intake session")


def _session_phase(session: IntakeSession) -> str:
    collected_data = session.collected_data or {}
    meta = collected_data.get("_meta", {}) if isinstance(collected_data, dict) else {}
    phase = meta.get("current_phase")
    if isinstance(phase, str) and phase:
        return phase
    if session.status == IntakeSessionStatus.COMPLETE:
        return "complete"
    return "background"


def _session_is_complete(session: IntakeSession) -> bool:
    return session.status == IntakeSessionStatus.COMPLETE or _session_phase(session) == "complete"


def _last_agent_message(conversation_history: list[dict[str, Any]]) -> str | None:
    for message in reversed(conversation_history):
        if message.get("type") == "ai":
            data = message.get("data", {})
            content = data.get("content")
            if isinstance(content, str) and content.strip():
                return content.strip()
            if isinstance(content, list):
                parts = []
                for item in content:
                    if isinstance(item, str):
                        parts.append(item.strip())
                    elif isinstance(item, dict) and isinstance(item.get("text"), str):
                        parts.append(str(item["text"]).strip())
                combined = " ".join(part for part in parts if part).strip()
                if combined:
                    return combined
    return None


def _public_collected_data(collected_data: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in (collected_data or {}).items()
        if key != "_meta" and value not in ("", None, [], {})
    }


def _state_from_session(session: IntakeSession) -> IntakeState:
    stored_data = copy.deepcopy(session.collected_data or {})
    meta = stored_data.get("_meta")
    if not isinstance(meta, dict):
        meta = {}
        stored_data["_meta"] = meta

    return {
        "student_id": str(session.student_id),
        "session_id": str(session.id),
        "language": session.language.value if isinstance(session.language, Language) else str(session.language),
        "messages": messages_from_dict(session.conversation_history or []),
        "current_phase": str(meta.get("current_phase") or ("complete" if session.status == IntakeSessionStatus.COMPLETE else "background")),
        "collected_data": stored_data,
        "question_count": session.current_question_index,
        "max_questions": DEFAULT_MAX_QUESTIONS,
        "is_complete": session.status == IntakeSessionStatus.COMPLETE,
        "next_question": meta.get("next_question"),
        "error": meta.get("error"),
    }


def _sync_session_from_state(session: IntakeSession, state: IntakeState) -> None:
    stored_data = copy.deepcopy(state["collected_data"])
    meta = stored_data.setdefault("_meta", {})
    meta["current_phase"] = state["current_phase"]
    meta["next_question"] = state["next_question"]
    meta["error"] = state["error"]
    meta["is_complete"] = state["is_complete"]

    session.language = Language.HI if state["language"] == Language.HI.value else Language.EN
    session.conversation_history = messages_to_dict(state["messages"])
    session.current_question_index = state["question_count"]
    session.collected_data = stored_data
    session.status = IntakeSessionStatus.COMPLETE if state["is_complete"] else IntakeSessionStatus.ACTIVE
    session.completed_at = datetime.now(timezone.utc) if state["is_complete"] else None


async def _ensure_live_state(session: IntakeSession) -> None:
    live_state = await get_session_state(str(session.id))
    if live_state is None:
        await restore_session_state(_state_from_session(session))


async def _notify_counselors_intake_complete(
    db: AsyncSession,
    student: Student,
    student_name: str,
) -> None:
    from app.core.config import settings
    from app.notify.email_service import email_service

    counselors = await db.scalars(
        select(User).where(
            User.school_id == student.school_id,
            User.role == UserRole.COUNSELOR,
            User.is_active == True,  # noqa: E712
        )
    )
    for counselor in counselors.all():
        if counselor.email:
            review_url = f"{settings.FRONTEND_COUNSELOR_URL}/review/{student.id}"
            email_service.send_counselor_intake_notification(
                counselor_email=counselor.email,
                counselor_name=counselor.name or counselor.email,
                student_name=student_name,
                review_url=review_url,
            )
            logger.info("counselor_notified", counselor_id=str(counselor.id), student_id=str(student.id))


@router.post(
    "/sessions",
    response_model=IntakeSessionCreateResponseSchema,
    status_code=status.HTTP_201_CREATED,
)
async def create_session(
    payload: IntakeSessionCreateSchema,
    request: Request,
    current_user: User = Depends(_require_student_user),
    db: AsyncSession = Depends(get_db),
) -> IntakeSessionCreateResponseSchema:
    student = await _get_or_create_student(db, current_user)

    # Abandon any previously active sessions so only one is ever active
    stale = await db.scalars(
        select(IntakeSession).where(
            IntakeSession.student_id == student.id,
            IntakeSession.status == IntakeSessionStatus.ACTIVE,
        )
    )
    for s in stale.all():
        s.status = IntakeSessionStatus.ABANDONED

    session = IntakeSession(
        student_id=student.id,
        language=payload.language,
        status=IntakeSessionStatus.ACTIVE,
        conversation_history=[],
        current_question_index=0,
        collected_data={},
    )
    db.add(session)
    await db.flush()

    pre_survey = {
        "name": current_user.name,
        "class_grade": student.class_grade,
        "stream": student.stream.value if student.stream else None,
        "interests": student.interests or [],
        "hobbies": student.hobbies or "",
    }
    result = await start_intake_session(
        student_id=str(student.id),
        session_id=str(session.id),
        language=payload.language.value,
        pre_survey=pre_survey,
    )
    state = await get_session_state(str(session.id))
    if state is None:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Unable to initialize intake session")

    _sync_session_from_state(session, state)
    if student.profile_stage != ProfileStage.INTAKE_COMPLETE:
        student.profile_stage = ProfileStage.INTAKE_PARTIAL

    await _create_audit_log(
        db,
        actor_id=current_user.id,
        actor_role=current_user.role.value,
        action="start_intake_session",
        resource_type="intake_session",
        resource_id=str(session.id),
        metadata_json={"phase": result["phase"], "language": payload.language.value},
        ip_address=request.client.host if request.client else None,
    )

    await db.commit()
    return IntakeSessionCreateResponseSchema(
        session_id=session.id,
        agent_message=result["agent_message"],
        phase=result["phase"],
    )


@router.post(
    "/sessions/{session_id}/message",
    response_model=IntakeMessageResponseSchema,
)
async def submit_message(
    session_id: UUID,
    payload: IntakeMessageSchema,
    request: Request,
    current_user: User = Depends(_require_student_user),
    db: AsyncSession = Depends(get_db),
) -> IntakeMessageResponseSchema:
    student = await _get_student_for_user_or_404(db, current_user)
    session = await _get_intake_session_or_404(db, session_id)
    _ensure_session_access(student, session)

    if session.status == IntakeSessionStatus.COMPLETE:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Intake session is already complete")

    await _ensure_live_state(session)
    result = await process_student_message(str(session.id), payload.message)
    state = await get_session_state(str(session.id))
    if state is None:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Unable to update intake session")

    _sync_session_from_state(session, state)
    action = "continue_intake_session"

    if state["is_complete"]:
        student.profile_stage = ProfileStage.INTAKE_COMPLETE
        student_name = current_user.name or str(current_user.email or current_user.phone or "Student")
        await _notify_counselors_intake_complete(db, student, student_name)
        action = "complete_intake_session"
    elif student.profile_stage != ProfileStage.INTAKE_COMPLETE:
        student.profile_stage = ProfileStage.INTAKE_PARTIAL

    await _create_audit_log(
        db,
        actor_id=current_user.id,
        actor_role=current_user.role.value,
        action=action,
        resource_type="intake_session",
        resource_id=str(session.id),
        metadata_json={"phase": result["phase"], "is_complete": result["is_complete"]},
        ip_address=request.client.host if request.client else None,
    )

    await db.commit()
    return IntakeMessageResponseSchema(
        agent_message=result["agent_message"],
        is_complete=result["is_complete"],
        phase=result["phase"],
    )


@router.get(
    "/sessions/active",
    response_model=IntakeSessionStatusResponseSchema,
)
async def get_active_session(
    current_user: User = Depends(_require_student_user),
    db: AsyncSession = Depends(get_db),
) -> IntakeSessionStatusResponseSchema:
    """Return the student's most recent incomplete session, or 404 if none."""
    student = await _get_student_for_user_or_404(db, current_user)
    session = await db.scalar(
        select(IntakeSession)
        .where(
            IntakeSession.student_id == student.id,
            IntakeSession.status == IntakeSessionStatus.ACTIVE,
        )
        .order_by(IntakeSession.started_at.desc())
    )
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active intake session")

    await _ensure_live_state(session)

    return IntakeSessionStatusResponseSchema(
        session_id=session.id,
        student_id=session.student_id,
        agent_id=session.agent_id,
        language=session.language,
        status=session.status,
        phase=_session_phase(session),
        is_complete=_session_is_complete(session),
        current_question_index=session.current_question_index,
        agent_message=_last_agent_message(session.conversation_history or []),
        conversation_history=session.conversation_history or [],
        collected_data=_public_collected_data(session.collected_data or {}),
        started_at=session.started_at,
        completed_at=session.completed_at,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


@router.get(
    "/sessions/{session_id}",
    response_model=IntakeSessionStatusResponseSchema,
)
async def get_session(
    session_id: UUID,
    current_user: User = Depends(_require_student_user),
    db: AsyncSession = Depends(get_db),
) -> IntakeSessionStatusResponseSchema:
    student = await _get_student_for_user_or_404(db, current_user)
    session = await _get_intake_session_or_404(db, session_id)
    _ensure_session_access(student, session)

    return IntakeSessionStatusResponseSchema(
        session_id=session.id,
        student_id=session.student_id,
        agent_id=session.agent_id,
        language=session.language,
        status=session.status,
        phase=_session_phase(session),
        is_complete=_session_is_complete(session),
        current_question_index=session.current_question_index,
        agent_message=_last_agent_message(session.conversation_history or []),
        conversation_history=session.conversation_history or [],
        collected_data=_public_collected_data(session.collected_data or {}),
        started_at=session.started_at,
        completed_at=session.completed_at,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


@router.get("/counselor/student/{student_id}/latest")
async def counselor_get_latest_session(
    student_id: str,
    current_user=Depends(require_role(UserRole.COUNSELOR, UserRole.SCHOOL_ADMIN, UserRole.PLATFORM_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """Return the most recent intake session (complete or active) for a student — counselor access only."""
    sid = uuid.UUID(student_id)
    session = await db.scalar(
        select(IntakeSession)
        .where(IntakeSession.student_id == sid)
        .order_by(IntakeSession.started_at.desc())
    )
    if session is None:
        raise HTTPException(status_code=404, detail="No intake session found for this student")

    history = session.conversation_history or []
    return {
        "session_id": str(session.id),
        "status": session.status.value if session.status else "unknown",
        "language": session.language.value if session.language else "en",
        "started_at": session.started_at.isoformat() if session.started_at else None,
        "completed_at": session.completed_at.isoformat() if session.completed_at else None,
        "conversation_history": history,
        "collected_data": _public_collected_data(session.collected_data or {}),
    }


__all__ = ["router"]
