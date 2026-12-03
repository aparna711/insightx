"""FastAPI entrypoint for the InsightX backend."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.config import settings
from app.database import check_db_connection, init_db
from app.routers import ai_analyst, analytics, auth, samples, stats, upload

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize relational tables on application startup."""
    try:
        init_db()
        logger.info("InsightX database tables verified/created successfully.")
    except Exception as exc:
        logger.warning("Database initialization skipped or failed on startup: %s", exc)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description=settings.APP_TAGLINE,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(samples.router)
app.include_router(upload.router)
app.include_router(analytics.router)
app.include_router(stats.router)
app.include_router(ai_analyst.router)


@app.exception_handler(OperationalError)
async def sqlalchemy_operational_error_handler(
    _request: Request, exc: OperationalError
) -> JSONResponse:
    """Return a clear 503 response when the database is unreachable or misconfigured."""
    logger.error("Database operational error: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "detail": (
                "Database connection failed. Check DATABASE_URL in backend/.env "
                "(percent-encode special characters like '@' -> '%40' in passwords) "
                "and verify MySQL is running."
            )
        },
    )


@app.get("/api/health", tags=["system"])
def health_check() -> JSONResponse:
    """Return service health and live database connectivity status."""
    db_ok, db_error = check_db_connection()
    payload: dict[str, str] = {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "disconnected",
        "app": settings.APP_NAME,
        "tagline": settings.APP_TAGLINE,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }
    if db_error:
        payload["detail"] = db_error
    http_status = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=http_status, content=payload)
