from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import _build_token_response, require_role
from app.core.config import settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.core.security import generate_secure_token, hash_password
from app.models import AuditLog, School, User, UserRole
from app.models.base import SchoolStatus
from app.notify.email_service import email_service
from app.schemas.auth import TokenResponseSchema
from app.schemas.school import SchoolCreateSchema, SchoolOnboardCompleteSchema, SchoolResponseSchema, SchoolUpdateSchema


logger = get_logger(__name__)
router = APIRouter()


def _mask_email(email: str) -> str:
    local_part, _, domain = email.partition("@")
    if not domain:
        return email
    visible = local_part[:1] or "*"
    return f"{visible}{'*' * max(len(local_part) - 1, 2)}@{domain}"


async def _send_school_invite_email(email: str, school_name: str, invite_link: str) -> None:
    logger.info("school_invite_dispatch", email=email, invite_link=invite_link)
    email_service.send_school_invite(
        admin_email=email,
        admin_name=email,
        school_name=school_name,
        invite_link=invite_link,
    )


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


async def _get_school_or_404(db: AsyncSession, school_id: UUID) -> School:
    school = await db.scalar(select(School).where(School.id == school_id))
    if school is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="School not found")
    return school


def _ensure_school_access(current_user: User, school: School) -> None:
    if current_user.role == UserRole.PLATFORM_ADMIN:
        return
    if current_user.school_id != school.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You cannot access this school")


@router.post(
    "",
    response_model=SchoolResponseSchema,
    status_code=status.HTTP_201_CREATED,
)
async def create_school(
    payload: SchoolCreateSchema,
    request: Request,
    current_user: User = Depends(require_role(UserRole.PLATFORM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> School:
    school = School(
        name=payload.name,
        district=payload.district,
        state=payload.state,
        board=payload.board,
        admin_name=payload.admin_name,
        admin_email=payload.admin_email,
        admin_phone=payload.admin_phone,
        invite_token=generate_secure_token(),
        created_by=current_user.id,
    )
    db.add(school)
    await db.flush()

    await _create_audit_log(
        db,
        actor_id=current_user.id,
        actor_role=current_user.role.value,
        action="create_school",
        resource_type="school",
        resource_id=str(school.id),
        metadata_json={"name": school.name, "district": school.district},
        ip_address=request.client.host if request.client else None,
    )

    await db.commit()
    await db.refresh(school)
    return school


@router.get("", response_model=list[SchoolResponseSchema])
async def list_schools(
    current_user: User = Depends(
        require_role(UserRole.PLATFORM_ADMIN, UserRole.SCHOOL_ADMIN, UserRole.COUNSELOR)
    ),
    db: AsyncSession = Depends(get_db),
) -> list[School]:
    if current_user.role == UserRole.PLATFORM_ADMIN:
        result = await db.scalars(select(School).order_by(School.created_at.desc()))
        return list(result.all())

    if current_user.school_id is None:
        return []

    result = await db.scalars(select(School).where(School.id == current_user.school_id))
    return list(result.all())


@router.get("/{school_id}", response_model=SchoolResponseSchema)
async def get_school(
    school_id: UUID,
    current_user: User = Depends(
        require_role(UserRole.PLATFORM_ADMIN, UserRole.SCHOOL_ADMIN, UserRole.COUNSELOR)
    ),
    db: AsyncSession = Depends(get_db),
) -> School:
    school = await _get_school_or_404(db, school_id)
    _ensure_school_access(current_user, school)
    return school


@router.patch("/{school_id}", response_model=SchoolResponseSchema)
async def update_school(
    school_id: UUID,
    payload: SchoolUpdateSchema,
    current_user: User = Depends(require_role(UserRole.PLATFORM_ADMIN, UserRole.SCHOOL_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> School:
    school = await _get_school_or_404(db, school_id)
    _ensure_school_access(current_user, school)

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(school, field, value)

    await db.commit()
    await db.refresh(school)
    return school


@router.post("/{school_id}/invite")
async def send_school_invite(
    school_id: UUID,
    request: Request,
    current_user: User = Depends(require_role(UserRole.PLATFORM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    school = await _get_school_or_404(db, school_id)
    school.invite_token = generate_secure_token()
    school.invite_sent_at = datetime.now(timezone.utc)
    invite_link = f"{settings.FRONTEND_ADMIN_URL}/onboard?token={school.invite_token}"

    await _send_school_invite_email(school.admin_email, school.name, invite_link)
    await _create_audit_log(
        db,
        actor_id=current_user.id,
        actor_role=current_user.role.value,
        action="send_school_invite",
        resource_type="school",
        resource_id=str(school.id),
        metadata_json={"admin_email": school.admin_email},
        ip_address=request.client.host if request.client else None,
    )

    await db.commit()
    return {"message": "Invite sent", "invite_link": invite_link}


@router.get("/onboard/{token}")
async def validate_onboarding_token(
    token: str,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    school = await db.scalar(select(School).where(School.invite_token == token))
    if school is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid onboarding token")

    return {
        "school_name": school.name,
        "admin_email": _mask_email(school.admin_email),
    }


@router.post("/onboard/{token}", response_model=TokenResponseSchema)
async def complete_onboarding(
    token: str,
    payload: SchoolOnboardCompleteSchema,
    db: AsyncSession = Depends(get_db),
) -> TokenResponseSchema:
    school = await db.scalar(select(School).where(School.invite_token == token))
    if school is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid or expired onboarding token")

    existing = await db.scalar(select(User).where(User.email == school.admin_email))
    if existing and existing.role == UserRole.SCHOOL_ADMIN:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This school has already been onboarded")

    admin_user = User(
        name=payload.name,
        email=school.admin_email,
        phone=school.admin_phone,
        role=UserRole.SCHOOL_ADMIN,
        school_id=school.id,
        hashed_password=hash_password(payload.password),
        is_verified=True,
        is_active=True,
    )
    db.add(admin_user)

    school.status = SchoolStatus.ACTIVE
    school.invite_token = None

    await db.commit()
    await db.refresh(admin_user)
    return _build_token_response(admin_user)


@router.get("/{school_id}/counselors")
async def list_counselors(
    school_id: UUID,
    current_user: User = Depends(require_role(UserRole.PLATFORM_ADMIN, UserRole.SCHOOL_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    school = await _get_school_or_404(db, school_id)
    _ensure_school_access(current_user, school)
    result = await db.scalars(
        select(User)
        .where(User.school_id == school_id, User.role == UserRole.COUNSELOR, User.is_active == True)  # noqa: E712
        .order_by(User.created_at.desc())
    )
    return [
        {"id": str(u.id), "name": u.name, "email": u.email, "created_at": u.created_at.isoformat()}
        for u in result.all()
    ]


@router.post("/{school_id}/counselors", status_code=status.HTTP_201_CREATED)
async def add_counselor(
    school_id: UUID,
    payload: dict,
    current_user: User = Depends(require_role(UserRole.PLATFORM_ADMIN, UserRole.SCHOOL_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    school = await _get_school_or_404(db, school_id)
    _ensure_school_access(current_user, school)

    email = (payload.get("email") or "").strip().lower()
    name = (payload.get("name") or "").strip()
    password = payload.get("password") or ""

    if not email or not name or not password:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="name, email and password are required")

    existing = await db.scalar(select(User).where(User.email == email))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A user with this email already exists")

    counselor = User(
        name=name,
        email=email,
        role=UserRole.COUNSELOR,
        school_id=school_id,
        hashed_password=hash_password(password),
        is_verified=True,
        is_active=True,
    )
    db.add(counselor)
    await db.commit()
    await db.refresh(counselor)

    email_service.send_counselor_welcome(
        email=email,
        counselor_name=name,
        school_name=school.name,
        temp_password=password,
        login_url=f"{settings.FRONTEND_COUNSELOR_URL}/login",
    )

    return {"id": str(counselor.id), "name": counselor.name, "email": counselor.email}


__all__ = ["router"]
