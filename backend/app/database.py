"""SQLAlchemy database engine, session management, and schema initialization."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    """Declarative base class for all InsightX SQLAlchemy ORM models."""


def _build_engine_kwargs(database_url: str) -> dict[str, Any]:
    """Build dialect-appropriate SQLAlchemy engine keyword arguments."""
    if database_url.startswith("sqlite"):
        return {
            "connect_args": {"check_same_thread": False},
            "future": True,
        }
    return {
        "pool_pre_ping": True,
        "pool_recycle": 3600,
        "pool_size": 10,
        "max_overflow": 20,
        "future": True,
    }


engine = create_engine(
    settings.DATABASE_URL,
    **_build_engine_kwargs(settings.DATABASE_URL),
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    """Yield a request-scoped database session and ensure it is closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Import ORM models and create all missing tables in the configured database."""
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def check_db_connection() -> tuple[bool, str | None]:
    """Verify database connectivity by executing a lightweight SELECT 1 query."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True, None
    except Exception as exc:  # pragma: no cover - surfaced in health checks
        return False, str(exc)
