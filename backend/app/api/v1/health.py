"""Health and readiness endpoints."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import check_database_connection, get_db
from app.schemas.health import HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Liveness check")
def health_check() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        environment=settings.app_env,
        version="0.1.0",
    )


@router.get("/health/ready", response_model=ReadinessResponse, summary="Readiness check (DB connectivity)")
def readiness_check(db: Session = Depends(get_db)):
    try:
        check_database_connection(db)
        return ReadinessResponse(status="ready", database="connected")
    except SQLAlchemyError as exc:
        return JSONResponse(
            status_code=503,
            content=ReadinessResponse(
                status="degraded",
                database="unavailable",
                database_error=str(exc.__class__.__name__),
            ).model_dump(),
        )
