"""SQLite helpers. One connection factory + schema bootstrap + optional
sqlite-vec loading for the per-guest dedup store.

sqlite-vec is loaded lazily and is *optional*: the rest of the pipeline runs
without it (the novelty dedup just degrades to "no vector dedup" and leans on
the LLM novelty pass), so a missing extension never blocks Week-1 work.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .schemas import DDL

DEFAULT_DB = str(Path(__file__).resolve().parent.parent / "data" / "guest_intel.db")


def connect(db_path: str = DEFAULT_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(DDL)
    conn.commit()


def try_load_vec(conn: sqlite3.Connection) -> bool:
    """Load sqlite-vec if available. Returns True on success, False otherwise.

    Vector dedup is a nice-to-have, not a hard dependency — see module docstring.
    """
    try:
        import sqlite_vec  # type: ignore

        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        conn.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS known_statements_vec "
            "USING vec0(embedding float[1536])"
        )
        conn.commit()
        return True
    except Exception:
        return False
