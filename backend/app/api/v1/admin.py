"""Separate administrator authentication, RBAC, dashboard, and governance APIs."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta, timezone
import hashlib
import hmac
from pathlib import Path
import secrets
import time
import uuid
from typing import Callable

from argon2 import PasswordHasher
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import distinct, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.models import (
    AdminRole,
    ApiUsageLog,
    AuditLog,
    Complaint,
    ComplaintStatus,
    Product,
    Recommendation,
    RecommendationVerdict,
    SavedReport,
    Scan,
    User,
    UserRole,
    UserSession,
    utcnow,
)
from app.db.session import check_database_connection, get_db
from app.ml.model_registry import load_registry
from app.ocr.engine import check_ocr_engines
from app.schemas.admin import (
    ActivityPage,
    AdminAuditLogOut,
    AdminAuditLogPage,
    AdminHealthResponse,
    AdminLoginRequest,
    AdminLoginResponse,
    AdminMeResponse,
    AdminPermissionsResponse,
    AdminProfile,
    AdminRoleName,
    AdminSessionOut,
    AdminSessionPage,
    AdministratorUpdateRequest,
    AdministratorOut,
    AdministratorPage,
    ComplaintStatusCount,
    DailyAnalysisCount,
    DashboardMetric,
    DashboardResponse,
    HealthComponent,
    ModelSummary,
    RecentActivity,
    VerdictCount,
)


router = APIRouter(prefix="/admin", tags=["administrator"])
_bearer = HTTPBearer(auto_error=False)
_RATE_WINDOW_SECONDS = 60
_LOGIN_LIMIT_PER_WINDOW = 15
_LOGIN_BUCKETS: dict[str, list[float]] = defaultdict(list)
_DUMMY_PASSWORD_HASH = PasswordHasher().hash(secrets.token_urlsafe(32))
_ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    AdminRole.SUPER_ADMIN.value: frozenset(
        {
            "dashboard:read",
            "analytics:read",
            "system:health",
            "audit:read",
            "administrators:read",
            "administrators:write",
            "sessions:read",
            "sessions:revoke",
            "products:read",
            "products:write",
            "ingredients:read",
            "ingredients:write",
            "additives:read",
            "additives:write",
            "allergens:read",
            "allergens:write",
            "complaints:read",
            "complaints:write",
            "reports:read",
            "recommendations:read",
            "ml_models:read",
        }
    ),
    AdminRole.PRODUCT_MANAGER.value: frozenset(
        {
            "dashboard:read",
            "analytics:read",
            "system:health",
            "products:read",
            "products:write",
            "ingredients:read",
            "ingredients:write",
            "additives:read",
            "additives:write",
            "allergens:read",
            "allergens:write",
            "recommendations:read",
            "ml_models:read",
        }
    ),
    AdminRole.COMPLAINT_REVIEWER.value: frozenset(
        {"dashboard:read", "complaints:read", "complaints:write", "reports:read", "sessions:read", "sessions:revoke"}
    ),
    AdminRole.ANALYST.value: frozenset(
        {"dashboard:read", "analytics:read", "system:health", "reports:read", "ml_models:read", "sessions:read", "sessions:revoke"}
    ),
}
_PENDING_COMPLAINT_STATUSES = (
    ComplaintStatus.SUBMITTED,
    ComplaintStatus.UNDER_REVIEW,
    ComplaintStatus.ADDITIONAL_INFO_REQUIRED,
)
_VERDICT_ORDER = (
    RecommendationVerdict.BUY_CONDITIONAL,
    RecommendationVerdict.BUY_WITH_CAUTION,
    RecommendationVerdict.AVOID_BUYING,
    RecommendationVerdict.VERIFY_BEFORE_BUYING,
)
_COOKIE_REFRESH = "smartfood_admin_refresh"
_COOKIE_CSRF = "smartfood_admin_csrf"


@dataclass(frozen=True)
class AdminPrincipal:
    user: User
    session: UserSession
    role: str
    permissions: frozenset[str]


def clear_admin_rate_limits() -> None:
    """Clear the process-local login limiter; exposed for isolated tests."""
    _LOGIN_BUCKETS.clear()


def _permissions_for(role: str | None) -> frozenset[str]:
    return _ROLE_PERMISSIONS.get(role or "", frozenset())


def _admin_profile(user: User) -> AdminProfile:
    return AdminProfile(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.admin_role,
        is_active=user.is_active,
        created_at=user.created_at,
    )


def _audit(
    db: Session,
    *,
    actor: User | None,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str | None,
    outcome: str,
    request: Request,
    metadata: dict | None = None,
    commit: bool = True,
) -> None:
    safe_metadata = {"outcome": outcome}
    if metadata:
        safe_metadata.update(metadata)
    db.add(
        AuditLog(
            actor_user_id=actor.id if actor else None,
            actor_role=actor_role[:32],
            action=action[:80],
            resource_type=resource_type[:64],
            resource_id=resource_id[:64] if resource_id else None,
            metadata_json=safe_metadata,
            ip_address=request.client.host if request.client else None,
        )
    )
    if commit:
        db.commit()


def _audit_denial(db: Session, request: Request, actor: User | None = None, reason: str = "unauthorized") -> None:
    try:
        _audit(
            db,
            actor=actor,
            actor_role=(actor.admin_role if actor and actor.admin_role else "unknown"),
            action="admin.access.denied",
            resource_type="authorization",
            resource_id=request.url.path,
            outcome="denied",
            request=request,
            metadata={"reason": reason[:48]},
        )
    except SQLAlchemyError:
        db.rollback()


def _enforce_login_rate(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = [stamp for stamp in _LOGIN_BUCKETS[client_ip] if now - stamp < _RATE_WINDOW_SECONDS]
    if len(bucket) >= _LOGIN_LIMIT_PER_WINDOW:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many administrator sign-in attempts. Please wait before retrying.",
        )
    bucket.append(now)
    _LOGIN_BUCKETS[client_ip] = bucket


def _cookie_path() -> str:
    return f"{get_settings().api_v1_prefix}/admin/auth"


def _secure_cookie() -> bool:
    return get_settings().app_env.lower() not in {"development", "dev", "local", "test"}


def _set_session_cookies(response: Response, refresh_token: str, csrf_token: str) -> None:
    lifetime = get_settings().refresh_token_expire_days * 24 * 60 * 60
    common = {"max_age": lifetime, "secure": _secure_cookie(), "samesite": "lax"}
    response.set_cookie(_COOKIE_REFRESH, refresh_token, path=_cookie_path(), httponly=True, **common)
    # Remove the previous API-scoped CSRF cookie before writing the one the SPA reads.
    response.delete_cookie(_COOKIE_CSRF, path=_cookie_path(), secure=_secure_cookie(), samesite="lax")
    response.set_cookie(_COOKIE_CSRF, csrf_token, path="/", httponly=False, **common)


def _clear_session_cookies(response: Response) -> None:
    for name in (_COOKIE_REFRESH, _COOKIE_CSRF):
        response.delete_cookie(name, path=_cookie_path(), secure=_secure_cookie(), samesite="lax")
    response.delete_cookie(_COOKIE_CSRF, path="/", secure=_secure_cookie(), samesite="lax")


def _validate_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin not in get_settings().cors_origins:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Request origin is not permitted.")


def _validate_csrf(request: Request) -> None:
    cookie_value = request.cookies.get(_COOKIE_CSRF, "")
    header_value = request.headers.get("x-csrf-token", "")
    if not cookie_value or not header_value or not hmac.compare_digest(cookie_value, header_value):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed.")


def _session_expired(session: UserSession) -> bool:
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at <= utcnow()


def get_admin_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> AdminPrincipal:
    """Validate administrator identity, role, active state, and revocable DB session."""
    if credentials is None or not credentials.credentials:
        _audit_denial(db, request, reason="missing_token")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Administrator sign-in is required.")
    try:
        claims = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(str(claims["sub"]))
        session_id = uuid.UUID(str(claims["sid"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        _audit_denial(db, request, reason="invalid_token")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Administrator session is invalid or expired.")

    user = db.scalar(select(User).where(User.id == user_id))
    session = db.scalar(select(UserSession).where(UserSession.id == session_id, UserSession.user_id == user_id))
    valid_role = user is not None and user.role in (UserRole.ADMIN, UserRole.SUPER_ADMIN) and user.admin_role in _ROLE_PERMISSIONS
    if (
        user is None
        or session is None
        or not valid_role
        or not user.is_active
        or user.is_suspended
        or user.deleted_at is not None
        or session.revoked_at is not None
        or _session_expired(session)
        or claims.get("role") != user.admin_role
    ):
        _audit_denial(db, request, actor=user, reason="inactive_or_revoked_session")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Administrator session is invalid or expired.")
    return AdminPrincipal(user=user, session=session, role=user.admin_role, permissions=_permissions_for(user.admin_role))


def require_permission(permission: str) -> Callable:
    def dependency(
        request: Request,
        principal: AdminPrincipal = Depends(get_admin_principal),
        db: Session = Depends(get_db),
    ) -> AdminPrincipal:
        if permission not in principal.permissions:
            _audit_denial(db, request, actor=principal.user, reason=f"missing_permission:{permission}")
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This administrator role is not permitted to perform this action.")
        return principal

    return dependency


def _issue_access(principal_user: User, session: UserSession) -> str:
    return create_access_token(
        str(principal_user.id),
        str(principal_user.admin_role),
        extra_claims={"sid": str(session.id)},
    )


def _auth_response(user: User, session: UserSession) -> AdminLoginResponse:
    return AdminLoginResponse(
        access_token=_issue_access(user, session),
        expires_in_minutes=get_settings().access_token_expire_minutes,
        administrator=_admin_profile(user),
        permissions=sorted(_permissions_for(user.admin_role)),
    )


@router.post("/auth/login", response_model=AdminLoginResponse, summary="Sign in to the separate administrator portal")
def admin_login(payload: AdminLoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> AdminLoginResponse:
    _validate_origin(request)
    _enforce_login_rate(request)
    email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    password_ok = verify_password(payload.password, user.password_hash if user else _DUMMY_PASSWORD_HASH)

    if user is None or not password_ok:
        if user and user.role in (UserRole.ADMIN, UserRole.SUPER_ADMIN) and user.admin_role in _ROLE_PERMISSIONS:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= get_settings().max_failed_login_attempts:
                user.locked_until = utcnow() + timedelta(minutes=get_settings().lockout_minutes)
        _audit(
            db,
            actor=user if user and user.role != UserRole.CUSTOMER else None,
            actor_role="administrator",
            action="admin.login.failed",
            resource_type="authentication",
            resource_id=None,
            outcome="failed",
            request=request,
            metadata={"subject_hash": hashlib.sha256(email.encode("utf-8")).hexdigest()[:16]},
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid administrator email or password.")

    if user.role == UserRole.CUSTOMER:
        _audit(db, actor=None, actor_role="customer", action="admin.login.denied", resource_type="authentication", resource_id=None, outcome="denied", request=request)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid administrator email or password.")
    if user.admin_role not in _ROLE_PERMISSIONS:
        _audit(db, actor=user, actor_role="administrator", action="admin.login.denied", resource_type="authentication", resource_id=str(user.id), outcome="denied", request=request, metadata={"reason": "role_not_provisioned"})
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is not provisioned for the administrator portal.")
    if not user.is_active or user.is_suspended or user.deleted_at is not None:
        _audit(db, actor=user, actor_role=user.admin_role, action="admin.login.denied", resource_type="authentication", resource_id=str(user.id), outcome="denied", request=request, metadata={"reason": "inactive"})
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This administrator account is inactive.")

    if user.locked_until is not None:
        locked_until = user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=timezone.utc)
        if locked_until > utcnow():
            _audit(db, actor=user, actor_role=user.admin_role, action="admin.login.locked", resource_type="authentication", resource_id=str(user.id), outcome="denied", request=request)
            raise HTTPException(status_code=status.HTTP_423_LOCKED, detail="Administrator access is temporarily locked. Try again later.")

    user.failed_login_attempts = 0
    user.locked_until = None
    session = UserSession(
        user_id=user.id,
        refresh_token_hash="pending",
        device_info=(payload.device_info or request.headers.get("user-agent", "administrator browser"))[:255],
        ip_address=request.client.host if request.client else None,
        expires_at=utcnow() + timedelta(days=get_settings().refresh_token_expire_days),
    )
    db.add(session)
    db.flush()
    refresh_token = create_refresh_token(str(user.id), str(session.id))
    session.refresh_token_hash = hash_token(refresh_token)
    csrf_token = secrets.token_urlsafe(32)
    _audit(db, actor=user, actor_role=user.admin_role, action="admin.login.succeeded", resource_type="authentication", resource_id=str(session.id), outcome="success", request=request, commit=False)
    db.commit()
    _set_session_cookies(response, refresh_token, csrf_token)
    return _auth_response(user, session)


@router.post("/auth/renew", response_model=AdminLoginResponse, summary="Rotate the administrator refresh session")
def renew_admin_session(request: Request, response: Response, db: Session = Depends(get_db)) -> AdminLoginResponse:
    _validate_origin(request)
    token = request.cookies.get(_COOKIE_REFRESH)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Administrator refresh session is unavailable.")
    _validate_csrf(request)
    try:
        claims = decode_refresh_token(token)
        user_id = uuid.UUID(str(claims["sub"]))
        session_id = uuid.UUID(str(claims["sid"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Administrator refresh session is invalid or expired.") from exc
    session = db.scalar(select(UserSession).where(UserSession.id == session_id, UserSession.user_id == user_id))
    user = db.scalar(select(User).where(User.id == user_id))
    if (
        session is None
        or user is None
        or session.revoked_at is not None
        or session.refresh_token_hash != hash_token(token)
        or _session_expired(session)
        or user.role not in (UserRole.ADMIN, UserRole.SUPER_ADMIN)
        or user.admin_role not in _ROLE_PERMISSIONS
        or not user.is_active
        or user.is_suspended
        or user.deleted_at is not None
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Administrator refresh session is invalid or expired.")

    rotated = create_refresh_token(str(user.id), str(session.id))
    session.refresh_token_hash = hash_token(rotated)
    session.expires_at = utcnow() + timedelta(days=get_settings().refresh_token_expire_days)
    session.ip_address = request.client.host if request.client else session.ip_address
    _audit(db, actor=user, actor_role=user.admin_role, action="admin.session.renewed", resource_type="session", resource_id=str(session.id), outcome="success", request=request, commit=False)
    db.commit()
    _set_session_cookies(response, rotated, request.cookies[_COOKIE_CSRF])
    return _auth_response(user, session)


@router.post("/auth/logout", summary="Revoke the administrator refresh session and clear browser cookies")
def admin_logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, str]:
    _validate_origin(request)
    token = request.cookies.get(_COOKIE_REFRESH)
    if token:
        _validate_csrf(request)
        try:
            claims = decode_refresh_token(token)
            user_id = uuid.UUID(str(claims["sub"]))
            session_id = uuid.UUID(str(claims["sid"]))
            session = db.scalar(select(UserSession).where(UserSession.id == session_id, UserSession.user_id == user_id))
            user = db.scalar(select(User).where(User.id == user_id))
            if session and session.revoked_at is None and session.refresh_token_hash == hash_token(token):
                session.revoked_at = utcnow()
                _audit(db, actor=user, actor_role=(user.admin_role if user and user.admin_role else "administrator"), action="admin.logout", resource_type="session", resource_id=str(session.id), outcome="success", request=request, commit=False)
                db.commit()
        except (jwt.PyJWTError, KeyError, ValueError):
            db.rollback()
    _clear_session_cookies(response)
    return {"message": "Administrator session ended."}


@router.get("/auth/me", response_model=AdminMeResponse, summary="Return the current administrator and effective permissions")
def get_admin_me(principal: AdminPrincipal = Depends(get_admin_principal)) -> AdminMeResponse:
    return AdminMeResponse(
        **_admin_profile(principal.user).model_dump(),
        current_session_id=principal.session.id,
        permissions=sorted(principal.permissions),
    )


@router.get("/auth/permissions", response_model=AdminPermissionsResponse, summary="Return server-enforced permissions for the current role")
def get_admin_permissions(principal: AdminPrincipal = Depends(get_admin_principal)) -> AdminPermissionsResponse:
    return AdminPermissionsResponse(role=principal.role, permissions=sorted(principal.permissions))


@router.get("/auth/sessions", response_model=AdminSessionPage, summary="List sessions belonging to the current administrator")
def list_admin_sessions(principal: AdminPrincipal = Depends(require_permission("sessions:read")), db: Session = Depends(get_db)) -> AdminSessionPage:
    rows = db.scalars(select(UserSession).where(UserSession.user_id == principal.user.id).order_by(UserSession.created_at.desc()).limit(100)).all()
    return AdminSessionPage(
        current_session_id=principal.session.id,
        items=[
            AdminSessionOut(
                id=row.id,
                device_info=row.device_info,
                ip_address=row.ip_address,
                created_at=row.created_at,
                expires_at=row.expires_at,
                revoked_at=row.revoked_at,
                current=row.id == principal.session.id,
            )
            for row in rows
        ],
    )


@router.delete("/auth/sessions/{session_id}", summary="Revoke one of the current administrator's sessions")
def revoke_admin_session(
    session_id: uuid.UUID,
    request: Request,
    principal: AdminPrincipal = Depends(require_permission("sessions:revoke")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    session = db.scalar(select(UserSession).where(UserSession.id == session_id, UserSession.user_id == principal.user.id))
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Administrator session was not found.")
    if session.revoked_at is None:
        session.revoked_at = utcnow()
        _audit(db, actor=principal.user, actor_role=principal.role, action="admin.session.revoked", resource_type="session", resource_id=str(session.id), outcome="success", request=request, commit=False)
        db.commit()
    return {"message": "Administrator session revoked."}


def _metric(key: str, label: str, value: int | None, definition: str) -> DashboardMetric:
    return DashboardMetric(key=key, label=label, value=value, status="available" if value is not None else "unavailable", definition=definition)


def _active_model_summaries() -> list[ModelSummary]:
    settings = get_settings()
    artifacts_dir = Path(settings.ml_models_dir)
    if not artifacts_dir.is_absolute():
        artifacts_dir = Path(__file__).resolve().parents[3] / artifacts_dir
    try:
        registry = load_registry(artifacts_dir)
    except (OSError, ValueError):
        registry = {"models": {}}
    models = registry.get("models", {}) if isinstance(registry, dict) else {}
    result: list[ModelSummary] = []
    for name in ("nova_tfidf_logreg", "nutrition_rf"):
        active = next((row for row in models.get(name, []) if row.get("is_active") is True), None)
        if not active:
            result.append(ModelSummary(model_name=name, version=None, dataset_source=None, available=False, metrics={}, limitation="No active registry entry is available."))
            continue
        artifact = Path(str(active.get("artifact_path") or ""))
        if not artifact.is_absolute():
            artifact = artifacts_dir.parent / artifact
        raw_metrics = active.get("metrics") if isinstance(active.get("metrics"), dict) else {}
        metrics = {
            key: float(raw_metrics[key])
            for key in ("accuracy", "macro_f1", "weighted_f1")
            if isinstance(raw_metrics.get(key), (int, float))
        }
        result.append(
            ModelSummary(
                model_name=name,
                version=str(active.get("version_tag")) if active.get("version_tag") else None,
                dataset_source=str(active.get("dataset_source")) if active.get("dataset_source") else None,
                available=artifact.is_file(),
                metrics=metrics,
                limitation="Prototype estimate, not a medical or food-safety certification; performance depends on label quality and training data.",
            )
        )
    return result


def _activity_out(row: AuditLog) -> RecentActivity:
    outcome = row.metadata_json.get("outcome", "recorded") if isinstance(row.metadata_json, dict) else "recorded"
    return RecentActivity(
        id=row.id,
        actor_id=row.actor_user_id,
        actor_role=row.actor_role,
        action=row.action,
        occurred_at=row.created_at,
        target_type=row.resource_type,
        target_id=row.resource_id,
        outcome=str(outcome)[:24],
    )


def _dashboard_data(db: Session, *, include_audit_activity: bool) -> DashboardResponse:
    now = utcnow()
    thirty_days_ago = now - timedelta(days=30)
    since = now - timedelta(days=13)
    total_customers = db.scalar(select(func.count(User.id)).where(User.role == UserRole.CUSTOMER, User.deleted_at.is_(None))) or 0
    active_customers = db.scalar(
        select(func.count(distinct(Scan.user_id)))
        .join(User, User.id == Scan.user_id)
        .where(User.role == UserRole.CUSTOMER, User.is_active.is_(True), User.deleted_at.is_(None), Scan.created_at >= thirty_days_ago)
    ) or 0
    total_products = db.scalar(select(func.count(Product.id))) or 0
    total_analyses = db.scalar(select(func.count(Scan.id))) or 0
    barcode_lookups = db.scalar(
        select(func.count(ApiUsageLog.id)).where(ApiUsageLog.path.like("%/products/barcode/%"))
    ) or 0
    ocr_activity = db.scalar(
        select(func.count(ApiUsageLog.id)).where(
            (ApiUsageLog.path.like("%/analysis/label-image%"))
            | (ApiUsageLog.path.like("%/analysis/label-text%"))
            | (ApiUsageLog.path.like("%/products/fuse-image%"))
        )
    ) or 0
    total_recommendations = db.scalar(select(func.count(Recommendation.scan_id))) or 0
    pending_complaints = db.scalar(
        select(func.count(Complaint.id)).where(Complaint.is_draft.is_(False), Complaint.status.in_(_PENDING_COMPLAINT_STATUSES))
    ) or 0
    resolved_complaints = db.scalar(
        select(func.count(Complaint.id)).where(Complaint.is_draft.is_(False), Complaint.status == ComplaintStatus.RESOLVED)
    ) or 0
    available_reports = db.scalar(select(func.count(SavedReport.id))) or 0
    recommendation_rows = db.execute(select(Recommendation.verdict, func.count(Recommendation.scan_id)).group_by(Recommendation.verdict)).all()
    verdict_counts = {row[0]: int(row[1]) for row in recommendation_rows}
    distribution = [VerdictCount(verdict=verdict.value, count=verdict_counts.get(verdict, 0)) for verdict in _VERDICT_ORDER]

    daily_rows = db.execute(
        select(func.date(Scan.created_at), func.count(Scan.id))
        .where(Scan.created_at >= since)
        .group_by(func.date(Scan.created_at))
        .order_by(func.date(Scan.created_at))
    ).all()
    daily_total = {str(day): int(count) for day, count in daily_rows}
    usage_rows = db.execute(
        select(func.date(ApiUsageLog.created_at), ApiUsageLog.path, func.count(ApiUsageLog.id))
        .where(ApiUsageLog.created_at >= since)
        .where(
            (ApiUsageLog.path.like("%/products/barcode/%"))
            | (ApiUsageLog.path.like("%/analysis/label-image%"))
            | (ApiUsageLog.path.like("%/analysis/label-text%"))
            | (ApiUsageLog.path.like("%/products/fuse-image%"))
        )
        .group_by(func.date(ApiUsageLog.created_at), ApiUsageLog.path)
    ).all()
    daily_barcode: dict[str, int] = defaultdict(int)
    daily_ocr: dict[str, int] = defaultdict(int)
    for day, path, count in usage_rows:
        key = str(day)
        if "/products/barcode/" in str(path):
            daily_barcode[key] += int(count)
        else:
            daily_ocr[key] += int(count)
    activities = [
        DailyAnalysisCount(
            date=(now.date() - timedelta(days=day_offset)).isoformat(),
            total=daily_total.get((now.date() - timedelta(days=day_offset)).isoformat(), 0),
            barcode=daily_barcode.get((now.date() - timedelta(days=day_offset)).isoformat(), 0),
            ocr=daily_ocr.get((now.date() - timedelta(days=day_offset)).isoformat(), 0),
        )
        for day_offset in reversed(range(14))
    ]

    complaint_rows = db.execute(
        select(Complaint.status, func.count(Complaint.id))
        .where(Complaint.is_draft.is_(False))
        .group_by(Complaint.status)
    ).all()
    complaint_counts = {row[0]: int(row[1]) for row in complaint_rows}
    complaint_status = [ComplaintStatusCount(status=item.value, count=complaint_counts.get(item, 0)) for item in ComplaintStatus]
    audit_rows = (
        db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(8)).all()
        if include_audit_activity
        else []
    )
    metric_values = [
        _metric("customers_total", "Registered customers", int(total_customers), "Active, non-deleted accounts with the customer role."),
        _metric("customers_active_30d", "Active customers", int(active_customers), "Distinct active customer accounts with at least one persisted analysis in the last 30 days."),
        _metric("products_total", "Products", int(total_products), "Product records currently stored in the product catalog."),
        _metric("analyses_total", "Food analyses", int(total_analyses), "Persisted scan records; live OCR requests that were not saved as scans are excluded."),
        _metric("barcode_lookups", "Recorded barcode lookups", int(barcode_lookups), "API telemetry rows matching the barcode lookup route; this is recorded activity, not an estimate of unlogged requests."),
        _metric("ocr_activity", "Recorded OCR activity", int(ocr_activity), "API telemetry rows for label-image, label-text, or image-fusion routes; unlogged requests are excluded."),
        _metric("recommendations_total", "Recommendations", int(total_recommendations), "Persisted recommendation records."),
        _metric("complaints_pending", "Pending complaints", int(pending_complaints), "Non-draft complaints in Submitted, Under review, or Additional information required status."),
        _metric("complaints_resolved", "Resolved complaints", int(resolved_complaints), "Non-draft complaints with Resolved status."),
        _metric("reports_available", "Available reports", int(available_reports), "Saved food analysis reports stored in the database."),
    ]
    return DashboardResponse(
        generated_at=now,
        metrics=metric_values,
        recommendation_distribution=distribution,
        analysis_activity=activities,
        complaint_status=complaint_status,
        recent_activities=[_activity_out(row) for row in audit_rows],
        active_models=_active_model_summaries(),
    )


@router.get("/dashboard/metrics", response_model=DashboardResponse, summary="Read real database-backed dashboard metrics and trends")
def get_dashboard_metrics(principal: AdminPrincipal = Depends(require_permission("dashboard:read")), db: Session = Depends(get_db)) -> DashboardResponse:
    try:
        return _dashboard_data(db, include_audit_activity="audit:read" in principal.permissions)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Dashboard data is temporarily unavailable.") from exc


@router.get("/dashboard/activity", response_model=ActivityPage, summary="Read paginated system activity from audit records")
def get_dashboard_activity(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=100),
    action: str | None = Query(default=None, min_length=1, max_length=80),
    principal: AdminPrincipal = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
) -> ActivityPage:
    query = select(AuditLog)
    if action:
        query = query.where(AuditLog.action == action)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)).all()
    return ActivityPage(items=[_activity_out(row) for row in rows], total=int(total), offset=offset, limit=limit)


@router.get("/dashboard/health", response_model=AdminHealthResponse, summary="Read authorized backend, database, OCR, and model health")
def get_admin_health(principal: AdminPrincipal = Depends(require_permission("system:health")), db: Session = Depends(get_db)) -> AdminHealthResponse:
    settings = get_settings()
    try:
        check_database_connection(db)
        database = HealthComponent(status="ok", detail="Database query succeeded.")
    except SQLAlchemyError:
        db.rollback()
        database = HealthComponent(status="unavailable", detail="Database query failed.")
    try:
        ocr = check_ocr_engines()
        ocr_status = "ok" if ocr and all(bool(value) for value in ocr.values() if isinstance(value, bool)) else "degraded"
    except Exception:
        ocr = {"status": "unavailable"}
        ocr_status = "unavailable"
    models = _active_model_summaries()
    model_status = "ok" if models and all(model.available for model in models) else "degraded"
    return AdminHealthResponse(
        backend=HealthComponent(status="ok", detail=f"{settings.app_name} is responding."),
        database=database,
        ocr_engines={**ocr, "status": ocr_status},
        active_models=models,
        generated_at=utcnow(),
    )


@router.get("/audit-logs", response_model=AdminAuditLogPage, summary="Read paginated administrator audit events")
def get_admin_audit_logs(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    action: str | None = Query(default=None, min_length=1, max_length=80),
    outcome: str | None = Query(default=None, pattern="^(success|failed|denied|recorded)$"),
    principal: AdminPrincipal = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
) -> AdminAuditLogPage:
    query = select(AuditLog)
    if action:
        query = query.where(AuditLog.action == action)
    if outcome:
        query = query.where(AuditLog.metadata_json["outcome"].as_string() == outcome)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)).all()
    items = [
        AdminAuditLogOut(
            id=row.id,
            actor_id=row.actor_user_id,
            actor_role=row.actor_role,
            action=row.action,
            occurred_at=row.created_at,
            target_type=row.resource_type,
            target_id=row.resource_id,
            outcome=(row.metadata_json.get("outcome", "recorded") if isinstance(row.metadata_json, dict) else "recorded"),
        )
        for row in rows
    ]
    return AdminAuditLogPage(items=items, total=int(total), offset=offset, limit=limit)


@router.get("/administrators", response_model=AdministratorPage, summary="List provisioned administrator accounts")
def list_administrators(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=100),
    principal: AdminPrincipal = Depends(require_permission("administrators:read")),
    db: Session = Depends(get_db),
) -> AdministratorPage:
    query = select(User).where(User.role.in_((UserRole.ADMIN, UserRole.SUPER_ADMIN)), User.admin_role.is_not(None))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(User.created_at.desc()).offset(offset).limit(limit)).all()
    return AdministratorPage(items=[AdministratorOut(**_admin_profile(row).model_dump()) for row in rows], total=int(total), offset=offset, limit=limit)


@router.patch("/administrators/{administrator_id}", response_model=AdministratorOut, summary="Change administrator role or activation state")
def update_administrator(
    administrator_id: uuid.UUID,
    payload: AdministratorUpdateRequest,
    request: Request,
    principal: AdminPrincipal = Depends(require_permission("administrators:write")),
    db: Session = Depends(get_db),
) -> AdministratorOut:
    target = db.scalar(
        select(User).where(
            User.id == administrator_id,
            User.role.in_((UserRole.ADMIN, UserRole.SUPER_ADMIN)),
            User.admin_role.is_not(None),
        )
    )
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Administrator account was not found.")
    new_role = payload.role or target.admin_role
    new_active = payload.is_active if payload.is_active is not None else target.is_active
    if target.id == principal.user.id and (new_role != target.admin_role or not new_active):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You cannot change your own role or deactivate your own account.")
    if target.admin_role == AdminRole.SUPER_ADMIN.value and target.is_active and (new_role != AdminRole.SUPER_ADMIN.value or not new_active):
        active_super_admins = db.scalar(
            select(func.count(User.id)).where(
                User.role == UserRole.SUPER_ADMIN,
                User.admin_role == AdminRole.SUPER_ADMIN.value,
                User.is_active.is_(True),
                User.is_suspended.is_(False),
                User.deleted_at.is_(None),
            )
        ) or 0
        if active_super_admins <= 1:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The last active super administrator cannot be demoted or deactivated.")

    previous = {"role": target.admin_role, "is_active": target.is_active}
    target.admin_role = new_role
    target.role = UserRole.SUPER_ADMIN if new_role == AdminRole.SUPER_ADMIN.value else UserRole.ADMIN
    target.is_active = new_active
    if new_role != previous["role"] or not new_active:
        active_sessions = db.scalars(select(UserSession).where(UserSession.user_id == target.id, UserSession.revoked_at.is_(None))).all()
        for session in active_sessions:
            session.revoked_at = utcnow()
    _audit(
        db,
        actor=principal.user,
        actor_role=principal.role,
        action="admin.account.updated",
        resource_type="administrator",
        resource_id=str(target.id),
        outcome="success",
        request=request,
        metadata={"previous_role": previous["role"], "role": new_role, "previous_active": previous["is_active"], "is_active": new_active},
        commit=False,
    )
    db.commit()
    db.refresh(target)
    return AdministratorOut(**_admin_profile(target).model_dump())
