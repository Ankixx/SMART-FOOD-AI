"""Customer authentication, session rotation/revocation, password reset, and account deletion APIs."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import re
import time
from typing import Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
import jwt
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    generate_secure_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.base import utcnow
from app.db.models import (
    AuditLog,
    EmailVerificationToken,
    Notification,
    User,
    UserRole,
    UserSession,
)
from app.db.session import get_db
from app.schemas.auth import (
    AccountDeleteRequest,
    AuthTokenResponse,
    CustomerLoginRequest,
    CustomerProfileOut,
    CustomerRegisterRequest,
    CustomerUpdateRequest,
    ForgotPasswordRequest,
    RefreshTokenRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
)

router = APIRouter(prefix="/auth", tags=["customer-auth"])

# Simple sliding-window in-memory rate limiter for auth routes
_AUTH_RATE_WINDOW_SEC = 60
_AUTH_RATE_MAX_CALLS = 30
_AUTH_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)


def clear_auth_rate_limits() -> None:
    _AUTH_RATE_BUCKETS.clear()


def _enforce_rate_limit(request: Request, scope: str, max_calls: int = _AUTH_RATE_MAX_CALLS) -> None:
    client_ip = request.client.host if request.client else "unknown"
    key = f"{scope}:{client_ip}"
    now = time.monotonic()
    bucket = [ts for ts in _AUTH_RATE_BUCKETS[key] if now - ts < _AUTH_RATE_WINDOW_SEC]
    if len(bucket) >= max_calls:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication requests. Please wait before retrying.",
        )
    bucket.append(now)
    _AUTH_RATE_BUCKETS[key] = bucket


def _normalize_phone(phone: str) -> str:
    return re.sub(r"[\s\-()]", "", phone.strip())


def _user_out(user: User) -> CustomerProfileOut:
    return CustomerProfileOut(
        id=str(user.id),
        name=user.name,
        email=user.email,
        phone=user.phone,
        role=user.role.value,
        is_email_verified=user.is_email_verified,
        preferred_language=user.preferred_language,
        created_at=user.created_at.isoformat(),
    )


def _issue_session_tokens(
    db: Session,
    user: User,
    device_info: str | None,
    ip_address: str | None,
    remember_me: bool = True,
) -> AuthTokenResponse:
    settings = get_settings()
    ttl_days = settings.refresh_token_expire_days if remember_me else 1
    session = UserSession(
        user_id=user.id,
        refresh_token_hash="pending",
        device_info=device_info,
        ip_address=ip_address,
        expires_at=utcnow() + timedelta(days=ttl_days),
    )
    db.add(session)
    db.flush()

    refresh_token = create_refresh_token(str(user.id), str(session.id))
    session.refresh_token_hash = hash_token(refresh_token)
    access_token = create_access_token(str(user.id), user.role.value)
    db.commit()

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_minutes=settings.access_token_expire_minutes,
        user=_user_out(user),
    )


@router.post("/register", status_code=status.HTTP_201_CREATED, summary="Register a new customer account")
def register_customer(
    payload: CustomerRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _enforce_rate_limit(request, "register", max_calls=15)
    email_norm = payload.email.strip().lower()
    phone_norm = _normalize_phone(payload.phone)

    existing = db.scalar(
        select(User).where(or_(User.email == email_norm, User.phone == phone_norm))
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address or phone number already exists.",
        )

    user = User(
        role=UserRole.CUSTOMER,
        name=payload.name.strip(),
        email=email_norm,
        phone=phone_norm,
        password_hash=hash_password(payload.password),
        preferred_language=payload.preferred_language,
        notification_preferences={
            "complaint_updates": True,
            "analysis_updates": True,
            "announcements": True,
        },
    )
    db.add(user)
    db.flush()

    raw_verify_token = generate_secure_token(24)
    db.add(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=hash_token(raw_verify_token),
            purpose="verify_email",
            expires_at=utcnow() + timedelta(hours=24),
        )
    )
    db.add(
        Notification(
            user_id=user.id,
            title="Welcome to SmartFood AI",
            body="Your account is ready. Complete your optional health profile anytime for personalized recommendations.",
            category="account",
        )
    )
    db.add(
        AuditLog(
            actor_user_id=user.id,
            actor_role="customer",
            action="customer_registered",
            resource_type="user",
            resource_id=str(user.id),
            metadata_json={"preferred_language": payload.preferred_language},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    db.refresh(user)

    tokens = _issue_session_tokens(
        db,
        user,
        device_info="registration",
        ip_address=request.client.host if request.client else None,
    )
    # Never fabricate email delivery when SMTP is not configured
    return {
        **tokens.model_dump(),
        "email_verification_status": "pending_smtp_not_configured",
        "email_verification_note": "SMTP email delivery is not configured in local environment; verification token was stored hashed in the database.",
    }


@router.post("/login", response_model=AuthTokenResponse, summary="Customer login with email and password")
def login_customer(
    payload: CustomerLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    _enforce_rate_limit(request, "login", max_calls=20)
    settings = get_settings()
    email_norm = payload.email.strip().lower()

    user = db.scalar(select(User).where(User.email == email_norm))
    if user is None or user.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    # Separate customer and administrator authentication strictly
    if user.role != UserRole.CUSTOMER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator accounts must sign in through the separate admin authentication portal.",
        )

    if user.is_suspended or not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is suspended or inactive.")

    now = utcnow()
    if user.locked_until is not None:
        locked_until = user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail="Account temporarily locked due to repeated failed login attempts. Try again later.",
            )

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.max_failed_login_attempts:
            user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    user.failed_login_attempts = 0
    user.locked_until = None
    db.commit()

    return _issue_session_tokens(
        db,
        user,
        device_info=payload.device_info,
        ip_address=request.client.host if request.client else None,
        remember_me=payload.remember_me,
    )


@router.post("/refresh", response_model=AuthTokenResponse, summary="Rotate refresh token and issue a fresh access token")
def refresh_customer_session(
    payload: RefreshTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    try:
        claims = decode_refresh_token(payload.refresh_token)
        user_id = claims["sub"]
        session_id = uuid.UUID(str(claims["sid"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token.") from exc

    session = db.scalar(select(UserSession).where(UserSession.id == session_id))
    if (
        session is None
        or str(session.user_id) != str(user_id)
        or session.revoked_at is not None
        or session.refresh_token_hash != hash_token(payload.refresh_token)
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session is invalid or has been revoked.")

    exp = session.expires_at if session.expires_at.tzinfo else session.expires_at.replace(tzinfo=timezone.utc)
    if exp <= utcnow():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session expired.")

    user = db.scalar(select(User).where(User.id == session.user_id))
    if user is None or not user.is_active or user.is_suspended or user.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account unavailable.")

    # Rotate refresh token on the same session
    settings = get_settings()
    new_refresh = create_refresh_token(str(user.id), str(session.id))
    session.refresh_token_hash = hash_token(new_refresh)
    session.expires_at = utcnow() + timedelta(days=settings.refresh_token_expire_days)
    session.ip_address = request.client.host if request.client else session.ip_address
    db.commit()

    return AuthTokenResponse(
        access_token=create_access_token(str(user.id), user.role.value),
        refresh_token=new_refresh,
        expires_in_minutes=settings.access_token_expire_minutes,
        user=_user_out(user),
    )


@router.post("/logout", summary="Revoke the active refresh session and log out")
def logout_customer(
    payload: RefreshTokenRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    now = utcnow()
    if payload and payload.refresh_token:
        token_hash = hash_token(payload.refresh_token)
        sess = db.scalar(
            select(UserSession).where(
                UserSession.user_id == current_user.id,
                UserSession.refresh_token_hash == token_hash,
            )
        )
        if sess:
            sess.revoked_at = now
    else:
        for sess in db.scalars(
            select(UserSession).where(UserSession.user_id == current_user.id, UserSession.revoked_at.is_(None))
        ).all():
            sess.revoked_at = now
    db.commit()
    return {"status": "logged_out"}


@router.get("/sessions", summary="List active login sessions for the authenticated customer")
def list_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == current_user.id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.created_at.desc())
    ).all()
    return [
        {
            "session_id": str(s.id),
            "device_info": s.device_info,
            "ip_address": s.ip_address,
            "created_at": s.created_at.isoformat(),
            "expires_at": s.expires_at.isoformat(),
        }
        for s in rows
    ]


@router.delete("/sessions/{session_id}", summary="Revoke a specific customer session")
def revoke_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    sess = db.scalar(select(UserSession).where(UserSession.id == session_id))
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    if sess.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied to another user's session.")
    sess.revoked_at = utcnow()
    db.commit()
    return {"status": "session_revoked"}


@router.post("/verify-email", summary="Verify customer email using verification token")
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    token_rec = db.scalar(
        select(EmailVerificationToken).where(
            EmailVerificationToken.token_hash == hash_token(payload.token),
            EmailVerificationToken.purpose == "verify_email",
            EmailVerificationToken.used_at.is_(None),
        )
    )
    if token_rec is None:
        raise HTTPException(status_code=400, detail="Invalid or already used verification token.")
    exp = token_rec.expires_at if token_rec.expires_at.tzinfo else token_rec.expires_at.replace(tzinfo=timezone.utc)
    if exp <= utcnow():
        raise HTTPException(status_code=400, detail="Verification token has expired.")

    user = db.scalar(select(User).where(User.id == token_rec.user_id))
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    user.is_email_verified = True
    token_rec.used_at = utcnow()
    db.commit()
    return {"status": "email_verified", "email": user.email}


@router.post("/forgot-password", summary="Create a password reset token (honest SMTP availability notice)")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _enforce_rate_limit(request, "forgot_password", max_calls=10)
    email_norm = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email_norm, User.deleted_at.is_(None)))

    if user is not None and user.role == UserRole.CUSTOMER:
        raw_reset = generate_secure_token(24)
        db.add(
            EmailVerificationToken(
                user_id=user.id,
                token_hash=hash_token(raw_reset),
                purpose="reset_password",
                expires_at=utcnow() + timedelta(minutes=30),
            )
        )
        db.commit()

    # Never simulate SMTP success or disclose account existence
    return {
        "status": "reset_infrastructure_ready",
        "email_delivery_status": "smtp_not_configured",
        "message": "If an account exists, a hashed password reset token was generated. Live email delivery requires configuring an SMTP provider in backend .env.",
    }


@router.post("/reset-password", summary="Reset customer password using a valid reset token")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)) -> dict[str, str]:
    token_rec = db.scalar(
        select(EmailVerificationToken).where(
            EmailVerificationToken.token_hash == hash_token(payload.token),
            EmailVerificationToken.purpose == "reset_password",
            EmailVerificationToken.used_at.is_(None),
        )
    )
    if token_rec is None:
        raise HTTPException(status_code=400, detail="Invalid or already used password reset token.")
    exp = token_rec.expires_at if token_rec.expires_at.tzinfo else token_rec.expires_at.replace(tzinfo=timezone.utc)
    if exp <= utcnow():
        raise HTTPException(status_code=400, detail="Password reset token has expired.")

    user = db.scalar(select(User).where(User.id == token_rec.user_id))
    if user is None or user.deleted_at is not None:
        raise HTTPException(status_code=404, detail="User not found.")

    user.password_hash = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    token_rec.used_at = utcnow()
    # Revoke all active sessions after password reset
    for sess in db.scalars(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
    ).all():
        sess.revoked_at = utcnow()
    db.commit()
    return {"status": "password_reset_complete"}


@router.get("/me", response_model=CustomerProfileOut, summary="Get authenticated customer's profile")
def get_me(current_user: User = Depends(get_current_user)) -> CustomerProfileOut:
    return _user_out(current_user)


@router.patch("/me", response_model=CustomerProfileOut, summary="Update authenticated customer's name, phone, or preferred language")
def update_me(
    payload: CustomerUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CustomerProfileOut:
    if payload.name is not None:
        current_user.name = payload.name.strip()
    if payload.phone is not None:
        norm_phone = _normalize_phone(payload.phone)
        conflict = db.scalar(select(User).where(User.phone == norm_phone, User.id != current_user.id))
        if conflict is not None:
            raise HTTPException(status_code=409, detail="Phone number already in use.")
        current_user.phone = norm_phone
    if payload.preferred_language is not None:
        current_user.preferred_language = payload.preferred_language
    db.commit()
    db.refresh(current_user)
    return _user_out(current_user)


@router.delete("/account", summary="Authenticate and delete the customer account with session revocation")
def delete_account(
    payload: AccountDeleteRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if payload.confirmation_text.strip().upper() != "DELETE":
        raise HTTPException(status_code=400, detail="Type DELETE to confirm account deletion.")
    if not verify_password(payload.password, current_user.password_hash):
        raise HTTPException(status_code=401, detail="Password verification failed.")

    now = utcnow()
    # Anonymize PII & soft-delete while preserving immutable audit trail
    current_user.is_active = False
    current_user.deleted_at = now
    current_user.name = "Deleted User"
    current_user.email = f"deleted_{current_user.id}@deleted.local"
    current_user.phone = f"del_{str(current_user.id)[:18]}"

    for sess in db.scalars(select(UserSession).where(UserSession.user_id == current_user.id)).all():
        sess.revoked_at = now

    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            actor_role="customer",
            action="customer_account_deleted",
            resource_type="user",
            resource_id=str(current_user.id),
            metadata_json={"retention_policy": "pii_anonymized_sessions_revoked"},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    return {"status": "account_deleted"}
