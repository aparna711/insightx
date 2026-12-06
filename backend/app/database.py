"""SQLAlchemy database engine, session management, and schema initialization."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine, inspect, text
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


def _migrate_branches_columns() -> None:
    """Safely rename legacy branches columns (area_sqft, opened_date) if present."""
    inspector = inspect(engine)
    if not inspector.has_table("branches"):
        return
    cols = {col["name"] for col in inspector.get_columns("branches")}
    is_mysql = engine.dialect.name == "mysql"
    with engine.begin() as conn:
        if "area_sqft" in cols and "floor_area_sqft" not in cols:
            stmt = (
                "ALTER TABLE branches CHANGE COLUMN area_sqft floor_area_sqft INT NOT NULL"
                if is_mysql
                else "ALTER TABLE branches RENAME COLUMN area_sqft TO floor_area_sqft"
            )
            conn.execute(text(stmt))
        if "opened_date" in cols and "opening_date" not in cols:
            stmt = (
                "ALTER TABLE branches CHANGE COLUMN opened_date opening_date DATE NOT NULL"
                if is_mysql
                else "ALTER TABLE branches RENAME COLUMN opened_date TO opening_date"
            )
            conn.execute(text(stmt))


def _migrate_upload_batch_id_columns() -> None:
    """Safely add upload_batch_id FK columns to existing domain tables if missing."""
    domain_tables = (
        "branches",
        "products",
        "sales",
        "sale_items",
        "inventory",
        "wastage",
        "complaints",
        "replacements",
    )
    inspector = inspect(engine)
    is_mysql = engine.dialect.name == "mysql"
    for table_name in domain_tables:
        if not inspector.has_table(table_name):
            continue
        cols = {col["name"] for col in inspector.get_columns(table_name)}
        if "upload_batch_id" in cols:
            continue
        with engine.begin() as conn:
            conn.execute(
                text(f"ALTER TABLE {table_name} ADD COLUMN upload_batch_id VARCHAR(36) NULL")
            )
            conn.execute(
                text(
                    f"CREATE INDEX ix_{table_name}_upload_batch_id ON {table_name} (upload_batch_id)"
                )
            )
            if is_mysql:
                conn.execute(
                    text(
                        f"ALTER TABLE {table_name} "
                        f"ADD CONSTRAINT fk_{table_name}_upload_batch_id "
                        f"FOREIGN KEY (upload_batch_id) REFERENCES upload_batches(batch_id) "
                        f"ON DELETE SET NULL"
                    )
                )


def init_db() -> None:
    """Import ORM models, create missing tables, and apply safe column migrations."""
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _migrate_branches_columns()
    _migrate_upload_batch_id_columns()


def check_db_connection() -> tuple[bool, str | None]:
    """Verify database connectivity by executing a lightweight SELECT 1 query."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True, None
    except Exception as exc:  # pragma: no cover - surfaced in health checks
        return False, str(exc)
