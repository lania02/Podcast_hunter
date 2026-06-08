"""Data model — SQLite schema (Zone B) and the in-memory Needle dataclass.

Seven tables, per the approved plan. Kept SQLite-friendly: JSON columns are
stored as TEXT, the vector store rides on sqlite-vec.

`status` columns make the pipeline idempotent / re-runnable: a crashed run can
be resumed without re-fetching or re-charging an ASR job.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, field
from typing import Optional

# ---------------------------------------------------------------------------
# DDL
# ---------------------------------------------------------------------------

DDL = """
-- pre-defined roster (public figures; NOT NP-sensitive)
CREATE TABLE IF NOT EXISTS guests (
    guest_id        TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    aliases         TEXT,            -- JSON array of alternate spellings/handles
    company         TEXT NOT NULL,   -- must match 01_portfolio_companies.md
    role            TEXT,
    priority        TEXT DEFAULT 'B' CHECK (priority IN ('A','B','C')),
    yt_query_terms  TEXT,            -- JSON array of YouTube search queries
    active          INTEGER DEFAULT 1
);

-- known shows to subscribe to directly via RSS / channel id (low-hanging fruit)
CREATE TABLE IF NOT EXISTS known_shows (
    show_id         TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    rss_url         TEXT,
    youtube_channel TEXT,
    active          INTEGER DEFAULT 1
);

-- one row per *deduped* appearance (same talk across platforms collapses here)
CREATE TABLE IF NOT EXISTS appearances (
    appearance_id   TEXT PRIMARY KEY,   -- stable hash of guest+show+date
    guest_id        TEXT NOT NULL REFERENCES guests(guest_id),
    show_name       TEXT,
    title           TEXT,
    published_date  TEXT,               -- ISO date
    primary_source  TEXT,               -- url chosen for transcript (usually YouTube)
    transcript_kind TEXT,               -- 'youtube_caption' | 'asr' | null
    status          TEXT DEFAULT 'discovered'
        CHECK (status IN ('discovered','transcribed','analyzed','reported','error')),
    discovered_at   TEXT
);

-- every raw source that mapped to one appearance (audit + dedup trail)
CREATE TABLE IF NOT EXISTS appearance_sources (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    appearance_id   TEXT NOT NULL REFERENCES appearances(appearance_id),
    platform        TEXT,               -- 'youtube' | 'podcastindex' | 'rss'
    external_id     TEXT,               -- videoId / podcast GUID
    url             TEXT,
    UNIQUE (platform, external_id)
);

-- copyrighted third-party content: short retention, only guest segments kept
CREATE TABLE IF NOT EXISTS transcripts (
    appearance_id   TEXT PRIMARY KEY REFERENCES appearances(appearance_id),
    guest_segments  TEXT,               -- JSON: [{start, text, attribution_confidence}]
    audio_minutes   REAL,               -- for cost accounting
    purge_after     TEXT                -- ISO date; <=30 days from fetch
);

-- the needles (see Needle dataclass for field semantics)
CREATE TABLE IF NOT EXISTS needles (
    needle_id              TEXT PRIMARY KEY,
    guest_id               TEXT NOT NULL REFERENCES guests(guest_id),
    appearance_id          TEXT NOT NULL REFERENCES appearances(appearance_id),
    company                TEXT,
    quote                  TEXT,        -- <=25 words verbatim
    paraphrase             TEXT,
    timestamp_sec          INTEGER,
    attribution_confidence REAL,
    novelty_score          INTEGER,
    is_public_already      INTEGER,
    signal_class           TEXT,        -- 'supply' | 'demand' | 'neither'
    supply_signal_type     TEXT,        -- code from signal_map or null
    demand_signal_type     TEXT,        -- code from signal_map or null
    tier1_relevance        INTEGER,
    classification         TEXT,        -- 'tier1' | 'watching' | 'not_flagged'
    media_volume_score     INTEGER,
    kol_sentiment_score    INTEGER,
    momentum_score         INTEGER,
    composite_score        INTEGER,
    why_it_matters         TEXT,
    source_url             TEXT,
    created_at             TEXT
);

-- per-guest "known statements" vector store (talking-point dedup).
-- embeddings live in a sqlite-vec virtual table created at runtime; this table
-- holds the human-readable text + metadata keyed by the same rowid.
CREATE TABLE IF NOT EXISTS known_statements (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    guest_id        TEXT NOT NULL REFERENCES guests(guest_id),
    text            TEXT NOT NULL,
    source          TEXT,               -- 'transcript' | 'rejected_boilerplate'
    created_at      TEXT
);

-- senior recipients + their subscription preferences (drives per-person email)
CREATE TABLE IF NOT EXISTS recipients (
    recipient_id    TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    email           TEXT NOT NULL,
    sectors         TEXT,               -- JSON array; empty/[] = all sectors
    companies       TEXT,               -- JSON array; extra companies beyond sectors
    min_strength    TEXT DEFAULT 'moderate' CHECK (min_strength IN ('weak','moderate','strong')),
    active          INTEGER DEFAULT 1
);

-- delivery log (audit: who got which brief when)
CREATE TABLE IF NOT EXISTS deliveries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    recipient_id    TEXT NOT NULL REFERENCES recipients(recipient_id),
    sent_at         TEXT,
    needle_count    INTEGER,
    channel         TEXT DEFAULT 'email'
);
"""


# ---------------------------------------------------------------------------
# Needle dataclass — the unit of value
# ---------------------------------------------------------------------------

@dataclass
class Needle:
    needle_id: str
    guest_id: str
    appearance_id: str
    company: Optional[str] = None
    quote: Optional[str] = None                 # <=25 words, verbatim
    paraphrase: Optional[str] = None
    timestamp_sec: Optional[int] = None
    attribution_confidence: float = 0.0
    novelty_score: int = 0                       # 0-100
    is_public_already: bool = False
    signal_class: str = "neither"                # supply | demand | neither
    supply_signal_type: Optional[str] = None     # signal_map code
    demand_signal_type: Optional[str] = None     # signal_map code
    tier1_relevance: int = 0                      # 0-100
    classification: str = "not_flagged"          # tier1 | watching | not_flagged
    # sentiment (reuses NP's three-dimension scoring)
    media_volume_score: int = 0
    kol_sentiment_score: int = 0
    momentum_score: int = 0
    composite_score: int = 0
    why_it_matters: Optional[str] = None
    source_url: Optional[str] = None
    created_at: Optional[str] = None

    def to_row(self) -> dict:
        d = asdict(self)
        d["is_public_already"] = int(self.is_public_already)
        return d


@dataclass
class Recipient:
    recipient_id: str
    name: str
    email: str
    sectors: list[str] = field(default_factory=list)    # [] = all sectors
    companies: list[str] = field(default_factory=list)  # extra companies
    min_strength: str = "moderate"                       # weak | moderate | strong
    active: bool = True
