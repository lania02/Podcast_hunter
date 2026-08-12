"""Create the SQLite DB, apply the schema, and load the seed roster + shows.

Usage:
    python -m data.init_db          # from the guest_intel/ directory
Idempotent: re-running upserts seeds without duplicating rows.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from shared import db

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"


def _load_json(name: str) -> dict:
    return json.loads((CONFIG / name).read_text(encoding="utf-8"))


def seed_guests(conn) -> int:
    data = _load_json("guests.seed.json")
    n = 0
    for g in data["guests"]:
        conn.execute(
            """INSERT INTO guests (guest_id, name, aliases, company, role, priority, yt_query_terms, active)
               VALUES (?,?,?,?,?,?,?,1)
               ON CONFLICT(guest_id) DO UPDATE SET
                 name=excluded.name, aliases=excluded.aliases, company=excluded.company,
                 role=excluded.role, priority=excluded.priority, yt_query_terms=excluded.yt_query_terms""",
            (g["guest_id"], g["name"], json.dumps(g.get("aliases", [])), g["company"],
             g.get("role"), g.get("priority", "B"), json.dumps(g.get("yt_query_terms", []))),
        )
        n += 1
    conn.commit()
    return n


def seed_shows(conn) -> int:
    data = _load_json("known_shows.seed.json")
    n = 0
    for s in data["shows"]:
        conn.execute(
            """INSERT INTO known_shows (show_id, name, rss_url, youtube_channel, active)
               VALUES (?,?,?,?,1)
               ON CONFLICT(show_id) DO UPDATE SET
                 name=excluded.name, rss_url=excluded.rss_url, youtube_channel=excluded.youtube_channel""",
            (s["show_id"], s["name"], s.get("rss_url"), s.get("youtube_channel")),
        )
        n += 1
    conn.commit()
    return n


def seed_recipients(conn) -> int:
    data = _load_json("recipients.seed.json")
    n = 0
    for r in data["recipients"]:
        conn.execute(
            """INSERT INTO recipients (recipient_id, name, email, sectors, companies, min_strength, active)
               VALUES (?,?,?,?,?,?,1)
               ON CONFLICT(recipient_id) DO UPDATE SET
                 name=excluded.name, email=excluded.email, sectors=excluded.sectors,
                 companies=excluded.companies, min_strength=excluded.min_strength""",
            (r["recipient_id"], r["name"], r["email"], json.dumps(r.get("sectors", [])),
             json.dumps(r.get("companies", [])), r.get("min_strength", "moderate")),
        )
        n += 1
    conn.commit()
    return n


def _table_empty(conn, table: str) -> bool:
    row = conn.execute(f"SELECT COUNT(*) AS count FROM {table}").fetchone()
    return (row["count"] if isinstance(row, dict) else row[0]) == 0


def main(*, seed_if_empty: bool = False) -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    conn = db.connect()
    db.init_schema(conn)
    vec_ok = db.try_load_vec(conn)
    g = seed_guests(conn) if not seed_if_empty or _table_empty(conn, "guests") else 0
    s = seed_shows(conn) if not seed_if_empty or _table_empty(conn, "known_shows") else 0
    r = seed_recipients(conn) if not seed_if_empty or _table_empty(conn, "recipients") else 0
    mode = "seeded-if-empty" if seed_if_empty else "seeded"
    print(
        f"schema ready ({mode}) | guests: {g} | shows: {s} | recipients: {r} "
        f"| sqlite-vec: {'on' if vec_ok else 'off'}"
    )
    conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Initialize the application database")
    parser.add_argument(
        "--seed-if-empty",
        action="store_true",
        help="seed only empty config tables; safe before every scheduled job",
    )
    args = parser.parse_args()
    main(seed_if_empty=args.seed_if_empty)
