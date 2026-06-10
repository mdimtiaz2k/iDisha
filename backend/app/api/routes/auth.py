from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.core.redis_client import Redis, get_redis_dep
from app.core.security import (
    create_access_token,
    create_refresh_token,
    generate_otp,
    hash_password,
    verify_password,
    verify_token,
)
from app.models import AuditLog, User, UserRole
from app.notify.email_service import email_service
from app.schemas.auth import (
    AdminLoginSchema,
    OTPRequestSchema,
    OTPVerifySchema,
    RefreshTokenSchema,
    TokenResponseSchema,
    UserSchema,
)


logger = get_logger(__name__)
router = APIRouter()


def _is_email(value: str) -> bool:
    return "@" in value


def _otp_key(contact: str) -> str:
    return f"otp:{contact.strip().lower()}"


async def _send_otp(contact: str, otp: str) -> None:
    logger.info("otp_dispatch", contact=contact, otp=otp if settings.DEBUG else "***")
    if _is_email(contact):
        email_service.send_student_otp(email=contact, student_name="", otp=otp)


async def _create_audit_log(
    db: AsyncSession,
    *,
    actor_id: uuid.UUID | None,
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


def _build_token_response(
    user: User,
    *,
    refresh_token: str | None = None,
) -> TokenResponseSchema:
    payload = {
        "sub": str(user.id),
        "role": user.role.value,
        "school_id": str(user.school_id) if user.school_id else None,
    }
    access_token = create_access_token(payload)
    resolved_refresh_token = refresh_token or create_refresh_token(payload)
    return TokenResponseSchema(
        access_token=access_token,
        refresh_token=resolved_refresh_token,
        role=user.role.value,
        user_id=str(user.id),
    )


async def get_current_user(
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


def require_role(*roles: str | UserRole):
    normalized_roles = {role.value if isinstance(role, UserRole) else role for role in roles}

    async def dependency(current_user: User = Depends(get_current_user)) -> User:
        user_role = current_user.role.value
        if user_role not in normalized_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return current_user

    return dependency


def _otp_rate_key(contact: str) -> str:
    return f"otp_rate:{contact.strip().lower()}"


OTP_MAX_REQUESTS = 5  # per contact per window
OTP_RATE_WINDOW = 3600  # 1 hour


@router.post("/otp/request")
async def request_otp(
    payload: OTPRequestSchema,
    redis: Redis = Depends(get_redis_dep),
) -> dict[str, str | None]:
    if payload.phone and not payload.email:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="SMS login is not yet available. Please use your email address to log in.",
        )

    contacts = [str(c).strip().lower() for c in (payload.email, payload.phone) if c]

    # Rate limit: max 5 OTP requests per contact per hour
    for contact in contacts:
        rate_key = _otp_rate_key(contact)
        count = await redis.get(rate_key)
        if count and int(count) >= OTP_MAX_REQUESTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many OTP requests. Please wait before requesting again.",
            )
        pipe = redis.pipeline()
        pipe.incr(rate_key)
        pipe.expire(rate_key, OTP_RATE_WINDOW)
        await pipe.execute()

    otp = generate_otp()
    for contact in contacts:
        await redis.set(_otp_key(contact), otp, ex=300)
        await _send_otp(contact, otp)

    return {"message": "OTP sent"}


@router.post("/otp/verify", response_model=TokenResponseSchema)
async def verify_otp(
    payload: OTPVerifySchema,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis_dep),
) -> TokenResponseSchema:
    contact = payload.phone_or_email.strip().lower()

    # Brute-force guard: max 5 failed attempts before lockout
    attempt_key = f"otp_attempt:{contact}"
    attempt_count = await redis.get(attempt_key)
    if attempt_count and int(attempt_count) >= 5:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many failed attempts. Request a new OTP.")

    stored_otp = await redis.get(_otp_key(contact))
    if stored_otp is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP expired or not found")
    if stored_otp != payload.otp:
        # Increment attempt counter; expire with the OTP window
        pipe = redis.pipeline()
        pipe.incr(attempt_key)
        pipe.expire(attempt_key, 300)
        await pipe.execute()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP")

    if _is_email(contact):
        user = await db.scalar(select(User).where(func.lower(User.email) == contact))
        user_kwargs = {"email": contact, "phone": None}
    else:
        user = await db.scalar(select(User).where(User.phone == contact))
        user_kwargs = {"email": None, "phone": contact}

    if user is None:
        user = User(
            name=contact,
            role=UserRole.STUDENT,
            is_verified=True,
            **user_kwargs,
        )
        db.add(user)
        await db.flush()
    elif user.role not in {UserRole.STUDENT, UserRole.PARENT}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="OTP login is only available for student and parent accounts",
        )
    else:
        user.is_verified = True

    await _create_audit_log(
        db,
        actor_id=user.id,
        actor_role=user.role.value,
        action="otp_login",
        resource_type="user",
        resource_id=str(user.id),
        metadata_json={"contact": contact},
        ip_address=request.client.host if request.client else None,
    )

    await db.commit()
    await redis.delete(_otp_key(contact))
    await db.refresh(user)
    return _build_token_response(user)


@router.post("/admin/login", response_model=TokenResponseSchema)
async def admin_login(
    payload: AdminLoginSchema,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponseSchema:
    normalized_email = str(payload.email).strip().lower()
    user = await db.scalar(select(User).where(func.lower(User.email) == normalized_email))
    if user is None or not user.hashed_password or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if user.role in {UserRole.STUDENT, UserRole.PARENT}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access is not allowed for this user")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is inactive")

    await _create_audit_log(
        db,
        actor_id=user.id,
        actor_role=user.role.value,
        action="admin_login",
        resource_type="user",
        resource_id=str(user.id),
        metadata_json={"email": normalized_email},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return _build_token_response(user)


@router.post("/refresh", response_model=TokenResponseSchema)
async def refresh_access_token(
    payload: RefreshTokenSchema,
    db: AsyncSession = Depends(get_db),
) -> TokenResponseSchema:
    token_payload = verify_token(payload.refresh_token)
    if not token_payload or token_payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")

    subject = token_payload.get("sub")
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

    return _build_token_response(user, refresh_token=payload.refresh_token)


@router.patch("/profile")
async def update_profile(
    payload: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    name = (payload.get("name") or "").strip()
    if name:
        current_user.name = name

    new_password = (payload.get("new_password") or "").strip()
    if new_password:
        current_password = (payload.get("current_password") or "").strip()
        if not current_password:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="current_password is required")
        if not current_user.hashed_password or not verify_password(current_password, current_user.hashed_password):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect")
        if len(new_password) < 8:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="New password must be at least 8 characters")
        current_user.hashed_password = hash_password(new_password)

    await db.commit()
    return {"name": current_user.name, "password_changed": bool(new_password)}


@router.get("/me", response_model=UserSchema)
async def read_current_user(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from app.models.student import Student
    student = await db.scalar(select(Student).where(Student.user_id == current_user.id))
    data = {
        "id": current_user.id,
        "email": current_user.email,
        "phone": current_user.phone,
        "name": current_user.name,
        "role": current_user.role.value,
        "school_id": current_user.school_id,
        "preferred_language": current_user.preferred_language.value,
        "student_id": student.id if student else None,
        "consent_given": student.consent_given if student else False,
        "profile_stage": student.profile_stage.value if student and student.profile_stage else None,
    }
    return data


__all__ = ["get_current_user", "require_role", "router"]
