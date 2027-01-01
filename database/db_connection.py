"""SQLite connection, schema bootstrap and transaction helpers.

Rules (PRD section 9):
* parameterized queries only - no string-built SQL values;
* foreign keys enabled on every connection;
* multi-statement writes run inside transactions with rollback on error.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from config import get_settings
from utils.error_handler import DatabaseError
from utils.logger import get_logger

logger = get_logger("database")

_SCHEMA_PATH = Path(__file__).with_name("schema.sql")
_db_path: Path | None = None


def set_database_path(path: Path | str | None) -> None:
    """Override the database location (used by tests)."""
    global _db_path
    _db_path = Path(path) if path is not None else None


def get_database_path() -> Path:
    if _db_path is not None:
        return _db_path
    return get_settings().sqlite_db_path


def get_connection() -> sqlite3.Connection:
    """Open a connection with row factory and foreign keys enabled."""
    path = get_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        conn = sqlite3.connect(str(path), timeout=15)
    except sqlite3.Error as exc:  # pragma: no cover
        logger.error("Cannot open database at %s: %s", path, exc)
        raise DatabaseError(cause=exc) from exc
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


def init_db() -> None:
    """Create tables if they do not exist yet (idempotent)."""
    schema = _SCHEMA_PATH.read_text(encoding="utf-8")
    conn = get_connection()
    try:
        conn.executescript(schema)
        conn.commit()
    finally:
        conn.close()
    logger.debug("Database schema ensured at %s", get_database_path())


@contextmanager
def read_connection() -> Iterator[sqlite3.Connection]:
    """Read-only convenience: yields a connection that is always closed."""
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """Commit on success, roll back on any exception."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _bump_counter(conn: sqlite3.Connection, name: str, width: int) -> str:
    conn.execute(
        "INSERT INTO counters(name, value) VALUES(?, 1) "
        "ON CONFLICT(name) DO UPDATE SET value = value + 1",
        (name,),
    )
    row = conn.execute("SELECT value FROM counters WHERE name = ?", (name,)).fetchone()
    return f"{name}{row['value']:0{width}d}"


def next_id(prefix: str, width: int = 3, conn: sqlite3.Connection | None = None) -> str:
    """Return the next sequential identifier such as ``doc001``."""
    if conn is not None:
        return _bump_counter(conn, prefix, width)
    with transaction() as new_conn:
        return _bump_counter(new_conn, prefix, width)
