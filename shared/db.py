"""Database helpers for local SQLite and production PostgreSQL.

sqlite-vec is loaded lazily and is *optional*: the rest of the pipeline runs
without it (the novelty dedup just degrades to "no vector dedup" and leans on
the LLM novelty pass), so a missing extension never blocks Week-1 work.
"""
from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path
from typing import Any

from .schemas import DDL

DEFAULT_DB = str(Path(__file__).resolve().parent.parent / "data" / "guest_intel.db")


class PostgresConnection:
    """Compatibility wrapper for the project's SQLite-shaped SQL calls."""

    def __init__(self, database_url: str):
        import psycopg
        from psycopg.rows import dict_row

        self._conn = psycopg.connect(database_url, row_factory=dict_row)

    @staticmethod
    def _sql(query: str) -> str:
        return query.replace("?", "%s")

    def execute(self, query: str, params: tuple[Any, ...] | list[Any] | None = None):
        return self._conn.execute(self._sql(query), params)

    def executescript(self, script: str) -> None:
        without_comments = re.sub(r"--[^\n]*", "", script)
        for statement in without_comments.split(";"):
            if statement.strip():
                self._conn.execute(statement)

    def commit(self) -> None:
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()


def connect(db_path: str | None = None):
    """Use DATABASE_URL when set; an explicit path always selects SQLite."""
    database_url = os.environ.get("DATABASE_URL") if db_path is None else None
    if database_url:
        return PostgresConnection(database_url)

    conn = sqlite3.connect(db_path or DEFAULT_DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn) -> None:
    ddl = DDL
    if isinstance(conn, PostgresConnection):
        ddl = ddl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
    conn.executescript(ddl)
    conn.commit()


def try_load_vec(conn) -> bool:
    """Load sqlite-vec if available. Returns True on success, False otherwise.

    Vector dedup is a nice-to-have, not a hard dependency — see module docstring.
    """
    if isinstance(conn, PostgresConnection):
        return False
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
