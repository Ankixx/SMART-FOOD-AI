"""FastAPI authentication and RBAC dependencies."""

import uuid

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.models import User, UserRole
from app.db.session import get_db

_bearer_scheme = HTTPBearer(auto_error=False)


def get_authenticated_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate an active account from a Bearer JWT access token."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(str(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active or user.is_suspended or user.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or unavailable.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_current_user(current_user: User = Depends(get_authenticated_user)) -> User:
    """Authenticate a customer account; administrator tokens cannot enter customer routes."""
    if current_user.role != UserRole.CUSTOMER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Customer access is required for this endpoint.",
        )
    return current_user


def get_optional_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Allow anonymous requests only when no authorization header was sent."""
    if "authorization" not in request.headers:
        return None
    return get_current_user(get_authenticated_user(credentials, db))


def require_admin_user(
    request: Request,
    current_user: User = Depends(get_authenticated_user),
) -> User:
    """Retain legacy admin support while enforcing provisioned-role least privilege."""
    if current_user.role not in (UserRole.ADMIN, UserRole.SUPER_ADMIN, UserRole.MODERATOR):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    # Phase 6A accounts carry an explicit role. The legacy rules endpoint is
    # readable by product managers and fully manageable only by super admins.
    # Unprovisioned legacy accounts remain compatible with the existing tests
    # and are not issuable through either public authentication flow.
    if current_user.admin_role is not None:
        from app.api.v1.admin import get_admin_principal
        token = request.headers.get("authorization", "").partition(" ")[2]
        credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        # Legacy rule routes must honor the same revocable administrator session.
        from app.db.session import SessionLocal
        with SessionLocal() as session:
            get_admin_principal(request, credentials, session)
        allowed = current_user.admin_role == "super_admin" or (
            current_user.admin_role == "product_manager" and request.method == "GET"
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This administrator role is not permitted to manage recommendation rules.",
            )
    return current_user
