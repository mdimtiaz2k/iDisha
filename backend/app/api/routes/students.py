from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user, require_role
from app.core.config import settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.core.redis_client import get_redis_dep, Redis
from app.core.security import create_access_token, create_refresh_token, generate_otp, generate_secure_token
from app.models.base import Board, ProfileStage
from app.models.school import School
from app.models.student import Student
from app.models.user import User, UserRole
from app.notify.email_service import email_service
from app.notify.sms_service import sms_service
from app.schemas.auth import TokenResponseSchema
from app.schemas.student import (
    PreSurveySchema,
    SendOnboardingLinkResponse,
    StudentCreateSchema,
    StudentListResponse,
    StudentResponseSchema,
)

router = APIRouter()
logger = get_logger(__name__)


@router.post("", response_model=StudentResponseSchema, status_code=201)
async def enroll_student(
    payload: StudentCreateSchema,
    current_user: User = Depends(require_role(UserRole.SCHOOL_ADMIN, UserRole.PLATFORM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> StudentResponseSchema:
    if not payload.email and not payload.phone:
        raise HTTPException(status_code=422, detail="Either email or phone is required")

    school_id = current_user.school_id
    if current_user.role == UserRole.PLATFORM_ADMIN:
        raise HTTPException(status_code=422, detail="Platform admin must specify school_id — use school admin account")

    if payload.email:
        existing = await db.scalar(select(User).where(User.email == payload.email.strip().lower()))
        if existing:
            raise HTTPException(status_code=409, detail="A user with this email is already enrolled")

    user = User(
        name=payload.name,
        email=payload.email.strip().lower() if payload.email else None,
        phone=payload.phone.strip() if payload.phone else None,
        role=UserRole.STUDENT,
        school_id=school_id,
        is_verified=False,
        is_active=True,
    )
    db.add(user)
    await db.flush()

    school = await db.get(School, school_id)
    school_board = school.board if school else Board.CBSE

    student = Student(
        user_id=user.id,
        school_id=school_id,
        class_grade=str(payload.class_grade),
        board=school_board,
        dob=payload.dob,
        gender=payload.gender,
        ses_level=payload.ses_level,
        location_type=payload.location_type,
        parent_name=payload.parent_name,
        parent_phone=payload.parent_phone,
        parent_whatsapp=payload.parent_whatsapp,
        profile_stage=ProfileStage.INVITED,
    )
    db.add(student)

    if school:
        school.students_count = (school.students_count or 0) + 1
        from app.models.base import SchoolStatus
        if school.status == SchoolStatus.INVITED:
            school.status = SchoolStatus.ACTIVE

    await db.commit()
    await db.refresh(student)

    if payload.email:
        email_service.send_student_enrollment(
            email=payload.email.strip().lower(),
            student_name=payload.name,
            school_name=school.name if school else "your school",
            login_url=f"{settings.FRONTEND_STUDENT_URL}/login",
        )

    schema = StudentResponseSchema.model_validate(student)
    schema.name = payload.name
    return schema


@router.get("", response_model=StudentListResponse)
async def list_students(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    school_id: str | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Student, User.name, User.email).join(User, Student.user_id == User.id, isouter=True)

    if current_user.role == UserRole.SCHOOL_ADMIN:
        query = query.where(Student.school_id == current_user.school_id)
    elif current_user.role == UserRole.COUNSELOR:
        query = query.where(Student.school_id == current_user.school_id)
    elif current_user.role == UserRole.PLATFORM_ADMIN:
        if school_id:
            query = query.where(Student.school_id == school_id)
    else:
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar_one()

    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    rows = result.all()

    items = []
    for student, user_name, user_email in rows:
        schema = StudentResponseSchema.model_validate(student)
        schema.name = user_name or f"Student {str(student.id)[:6]}"
        schema.email = user_email
        items.append(schema)

    return StudentListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/{student_id}", response_model=StudentResponseSchema)
async def get_student(
    student_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Student, User.name)
        .join(User, Student.user_id == User.id, isouter=True)
        .where(Student.id == student_id)
    )
    row = result.first()
    if not row:
        raise HTTPException(status_code=404, detail="Student not found")

    student, user_name = row

    if current_user.role == UserRole.STUDENT:
        # Students can only view their own record
        if str(student.user_id) != str(current_user.id):
            raise HTTPException(status_code=403, detail="Access denied")
    elif current_user.role != UserRole.PLATFORM_ADMIN:
        if str(student.school_id) != str(current_user.school_id):
            raise HTTPException(status_code=403, detail="Access denied")

    schema = StudentResponseSchema.model_validate(student)
    schema.name = user_name or f"Student {str(student.id)[:6]}"
    return schema


@router.patch("/{student_id}/pre-survey", status_code=200)
async def save_pre_survey(
    student_id: str,
    payload: PreSurveySchema,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        sid = uuid.UUID(student_id)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid student ID")

    student = await db.get(Student, sid)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    if current_user.role == UserRole.STUDENT and student.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    if payload.stream:
        from app.models.base import StudentStream
        try:
            student.stream = StudentStream(payload.stream)
        except ValueError:
            pass

    student.interests = payload.interests if payload.interests else student.interests
    if payload.hobbies is not None:
        student.hobbies = payload.hobbies.strip() or None
    student.pre_survey_complete = True

    await db.commit()
    return {"ok": True, "pre_survey_complete": True}


@router.post("/{student_id}/send-link", response_model=SendOnboardingLinkResponse)
async def send_onboarding_link(
    student_id: str,
    _: User = Depends(require_role(UserRole.SCHOOL_ADMIN, UserRole.COUNSELOR, UserRole.PLATFORM_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    student = await db.get(Student, student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    user = await db.get(User, student.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Student user record not found")

    if not student.onboarding_link_token:
        student.onboarding_link_token = generate_secure_token(32)

    student.link_sent_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(student)

    onboarding_url = f"{settings.FRONTEND_STUDENT_URL}/onboard/{student.onboarding_link_token}"

    school = await db.get(School, student.school_id)
    school_name = school.name if school else "your school"

    channel = "none"
    if user.phone:
        await sms_service.send_onboarding_link(
            phone=user.phone,
            student_name=user.name or "Student",
            link=onboarding_url,
        )
        channel = "sms"

    if user.email:
        email_service.send_student_invite_link(
            email=user.email,
            student_name=user.name or "Student",
            school_name=school_name,
            invite_link=onboarding_url,
        )
        channel = "email" if channel == "none" else "sms+email"

    logger.info("onboarding_link_sent", student_id=student_id, channel=channel)

    return SendOnboardingLinkResponse(
        student_id=student_id,
        link_sent=channel != "none",
        channel=channel,
        onboarding_url=onboarding_url,
    )


@router.post("/{student_id}/consent", status_code=200)
async def record_consent(
    student_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        sid = uuid.UUID(student_id)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid student ID")

    student = await db.get(Student, sid)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    if current_user.role == UserRole.STUDENT and student.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    student.consent_given = True
    student.consent_version = "1.0"
    student.consent_timestamp = datetime.now(timezone.utc)
    if student.profile_stage == ProfileStage.INVITED:
        student.profile_stage = ProfileStage.CONSENTED

    await db.commit()
    return {"consent_given": True, "consent_version": "1.0"}


@router.post("/{student_id}/parent-otp/request", status_code=200)
async def request_parent_otp(
    student_id: str,
    payload: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis_dep),
) -> dict:
    """Send an OTP to parent email/phone for consent verification."""
    contact: str = str(payload.get("contact", "")).strip()
    if not contact:
        raise HTTPException(status_code=422, detail="Parent email or phone is required")

    sid = uuid.UUID(student_id)
    student = await db.get(Student, sid)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if current_user.role == UserRole.STUDENT and student.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Store parent contact on student record
    student.parent_phone = contact if not "@" in contact else student.parent_phone
    existing_scores = student.psych_scores or {}
    if "@" in contact:
        existing_scores["parent_email"] = contact
    student.psych_scores = existing_scores

    # Rate limit: max 5 parent OTP requests per contact per hour
    rate_key = f"parent_otp_rate:{contact}"
    count = await redis.get(rate_key)
    if count and int(count) >= 5:
        raise HTTPException(status_code=429, detail="Too many OTP requests. Please wait before requesting again.")
    pipe = redis.pipeline()
    pipe.incr(rate_key)
    pipe.expire(rate_key, 3600)
    await pipe.execute()

    otp = generate_otp()
    otp_key = f"parent_otp:{student_id}:{contact}"
    await redis.setex(otp_key, 600, otp)  # 10 minute TTL

    if "@" in contact:
        try:
            email_service.send_student_otp(email=contact, student_name="Parent", otp=otp)
        except Exception as exc:
            logger.warning("parent_otp_email_failed", contact=contact, error=str(exc))
    else:
        try:
            sms_service.send_otp(phone=contact, otp=otp)
        except Exception as exc:
            logger.warning("parent_otp_sms_failed", contact=contact, error=str(exc))

    await db.commit()
    logger.info("parent_otp_sent", student_id=student_id, contact_masked=contact[:3] + "***")
    masked = contact[:3] + "***" + (contact[-4:] if len(contact) > 7 else "")
    return {"sent": True, "contact_masked": masked, "expires_in": 600}


@router.post("/{student_id}/parent-otp/verify", status_code=200)
async def verify_parent_otp(
    student_id: str,
    payload: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis_dep),
) -> dict:
    """Verify parent OTP and mark parent consent on student record."""
    contact: str = str(payload.get("contact", "")).strip()
    otp: str = str(payload.get("otp", "")).strip()
    if not contact or not otp:
        raise HTTPException(status_code=422, detail="contact and otp are required")

    sid = uuid.UUID(student_id)
    student = await db.get(Student, sid)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if current_user.role == UserRole.STUDENT and student.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    otp_key = f"parent_otp:{student_id}:{contact}"
    stored_otp = await redis.get(otp_key)
    if not stored_otp or stored_otp != otp:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP. Please request a new one.")

    await redis.delete(otp_key)

    existing_scores = student.psych_scores or {}
    existing_scores["parent_consent_given"] = True
    existing_scores["parent_consent_at"] = datetime.now(timezone.utc).isoformat()
    existing_scores["parent_consent_contact"] = contact[:3] + "***"
    student.psych_scores = existing_scores

    await db.commit()
    logger.info("parent_consent_verified", student_id=student_id)
    return {"parent_consent_given": True}


ONBOARD_TOKEN_TTL_DAYS = 7


@router.get("/onboard/{token}", response_model=TokenResponseSchema)
async def student_onboard_via_token(
    token: str,
    db: AsyncSession = Depends(get_db),
) -> TokenResponseSchema:
    """Exchange a student invite token for a JWT (magic-link login). Token expires in 7 days."""
    from datetime import timedelta
    student = await db.scalar(
        select(Student).where(Student.onboarding_link_token == token)
    )
    if not student:
        raise HTTPException(status_code=404, detail="Invalid or expired invite link")

    # Enforce token expiry (7 days from when link was sent)
    if student.link_sent_at:
        expiry = student.link_sent_at + timedelta(days=ONBOARD_TOKEN_TTL_DAYS)
        if datetime.now(timezone.utc) > expiry:
            raise HTTPException(status_code=410, detail="Invite link has expired. Please ask your counselor for a new link.")

    user = await db.get(User, student.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=404, detail="Student account not found")

    # Invalidate token after use (single-use enforcement)
    student.onboarding_link_token = None
    await db.commit()

    payload = {
        "sub": str(user.id),
        "role": user.role.value,
        "school_id": str(user.school_id) if user.school_id else None,
    }
    return TokenResponseSchema(
        access_token=create_access_token(payload),
        refresh_token=create_refresh_token(payload),
        role=user.role.value,
        user_id=str(user.id),
    )
