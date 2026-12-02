"""SQLAlchemy engine, session factory, and schema initialization."""

import os
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from .models import Base

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = ROOT / "data" / "railway_health.db"
DEFAULT_DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{DEFAULT_DB_PATH.as_posix()}",
)


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    if not database_url.startswith("sqlite:///"):
        return
    raw_path = database_url[len("sqlite:///"):]
    if raw_path == ":memory:" or not raw_path:
        return
    db_file = Path(raw_path)
    if not db_file.is_absolute():
        db_file = (ROOT / db_file).resolve()
    db_file.parent.mkdir(parents=True, exist_ok=True)


def create_engine_for_url(database_url: Optional[str] = None) -> Engine:
    """Creates a configured SQLAlchemy Engine (with SQLite WAL & FK pragmas)."""
    url = database_url or os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL
    is_sqlite = url.startswith("sqlite")
    if is_sqlite:
        _ensure_sqlite_parent_dir(url)

    connect_args = {"check_same_thread": False} if is_sqlite else {}
    engine = create_engine(url, connect_args=connect_args, future=True)

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA temp_store=MEMORY;")
            cursor.execute("PRAGMA cache_size=-8000;")
            cursor.execute("PRAGMA busy_timeout=5000;")
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker:
    """Returns a thread-safe SQLAlchemy sessionmaker bound to engine."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(database_url: Optional[str] = None, engine: Optional[Engine] = None) -> tuple[Engine, sessionmaker]:
    """Initializes database engine, creates tables/indexes if missing, and returns (engine, session_factory)."""
    target_engine = engine if engine is not None else create_engine_for_url(database_url)
    Base.metadata.create_all(bind=target_engine)

    # Preserve compatibility with pre-existing DBs that may lack nullable geo columns.
    existing_cols = {col["name"] for col in inspect(target_engine).get_columns("inspections")}
    with target_engine.begin() as conn:
        if "latitude" not in existing_cols:
            conn.execute(text("ALTER TABLE inspections ADD COLUMN latitude FLOAT"))
        if "longitude" not in existing_cols:
            conn.execute(text("ALTER TABLE inspections ADD COLUMN longitude FLOAT"))

    # Ensure newly declared indexes are also created on pre-existing database tables.
    for table in Base.metadata.sorted_tables:
        for index in table.indexes:
            index.create(bind=target_engine, checkfirst=True)
    return target_engine, create_session_factory(target_engine)
