"""SQLite access helpers. One short-lived connection per operation keeps the
app safe for threaded FastAPI handlers and background build workers."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from . import config

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


def _connect() -> sqlite3.Connection:
    config.ensure_dirs()
    conn = sqlite3.connect(config.DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    config.ensure_dirs()
    with db() as conn:
        for migration in sorted(MIGRATIONS.glob("*.sql")):
            conn.executescript(migration.read_text())
    # A default settings row makes GET /settings predictable.
    with db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO settings(key, value) VALUES('ai_provider', '')"
        )


def row_to_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def rows_to_dicts(rows) -> list[dict]:
    return [dict(row) for row in rows]
