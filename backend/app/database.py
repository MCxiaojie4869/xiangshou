from collections.abc import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all ORM models."""


def _is_sqlite_url(url: str) -> bool:
    return url.startswith("sqlite")


database_url = settings.resolved_database_url
connect_args = {"check_same_thread": False} if _is_sqlite_url(database_url) else {}

engine = create_engine(database_url, connect_args=connect_args)

if _is_sqlite_url(database_url):

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request and close it cleanly."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_missing_columns(table_name: str, definitions: dict[str, str]) -> None:
    inspector = inspect(engine)
    existing = {col["name"] for col in inspector.get_columns(table_name)}
    missing = {col: ddl for col, ddl in definitions.items() if col not in existing}
    if not missing:
        return
    with engine.begin() as conn:
        for col, ddl in missing.items():
            conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col} {ddl}"))


def init_db() -> None:
    """Import ORM models and create missing database tables."""
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _ensure_missing_columns(
        "users",
        {
            "avatar_url": "TEXT",
            "phone": "VARCHAR(20)",
            "email": "VARCHAR(120)",
            "gender": "VARCHAR(16)",
            "birth_date": "DATE",
            "relation_label": "VARCHAR(30)",
            "bio": "VARCHAR(200)",
            "token_version": "INTEGER NOT NULL DEFAULT 1",
            "failed_login_count": "INTEGER NOT NULL DEFAULT 0",
            "locked_until": "DATETIME",
            "last_login_at": "DATETIME",
            "is_active": "BOOLEAN NOT NULL DEFAULT 1",
        },
    )
    _ensure_missing_columns(
        "usage_logs",
        {
            "patient_profile_id": "INTEGER",
            "patient_name": "VARCHAR(50)",
        },
    )
    _ensure_missing_columns(
        "medicines",
        {
            "leaflet_summary": "TEXT",
            "image_url": "VARCHAR(255)",
            "photo_annotations": "TEXT",
        },
    )
    _ensure_missing_columns(
        "families",
        {
            "warning_days": "INTEGER NOT NULL DEFAULT 90",
        },
    )
