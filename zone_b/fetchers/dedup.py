"""Cross-platform appearance dedup.

The same talk shows up on YouTube, Apple, Spotify and the show's own site. We
collapse them into ONE `appearance`, keep every raw source in a trail, and pick
the source most likely to have a free transcript (YouTube) as primary.

Strong key: same platform + same external id (videoId / podcast GUID).
Soft key:   same guest + same publish date (±2 days) + title trigram sim > 0.6.

Pure-Python and offline-testable.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime

_WS = re.compile(r"\s+")
_NONWORD = re.compile(r"[^a-z0-9 ]+")
# strip common podcast title noise so the same talk matches across platforms
_NOISE = re.compile(r"\b(ep|episode|podcast|full|interview|part|pt)\b\.?", re.IGNORECASE)

# platform preference for transcript ease (lower = preferred as primary source)
_PLATFORM_RANK = {"youtube": 0, "rss": 1, "podcastindex": 2}


def normalize(s: str) -> str:
    s = (s or "").lower()
    s = _NOISE.sub(" ", s)
    s = _NONWORD.sub(" ", s)
    return _WS.sub(" ", s).strip()


def _trigrams(s: str) -> set[str]:
    s = normalize(s).replace(" ", "")
    if len(s) < 3:
        return {s} if s else set()
    return {s[i:i + 3] for i in range(len(s) - 2)}


def trigram_similarity(a: str, b: str) -> float:
    ta, tb = _trigrams(a), _trigrams(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _parse_date(d: str | None) -> date | None:
    if not d:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(d[:len(fmt) + 2], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(d.replace("Z", "")).date()
    except ValueError:
        return None


def appearance_id(guest_id: str, show_name: str, published_date: str | None) -> str:
    key = f"{guest_id}|{normalize(show_name)}|{published_date or ''}"
    return "ap_" + hashlib.sha1(key.encode()).hexdigest()[:16]


@dataclass
class RawItem:
    guest_id: str
    show_name: str
    title: str
    published_date: str | None
    platform: str
    external_id: str
    url: str


@dataclass
class Appearance:
    appearance_id: str
    guest_id: str
    show_name: str
    title: str
    published_date: str | None
    primary_source: str
    sources: list[RawItem] = field(default_factory=list)


def _same_appearance(a: RawItem, b: RawItem) -> bool:
    if a.guest_id != b.guest_id:
        return False
    da, db_ = _parse_date(a.published_date), _parse_date(b.published_date)
    if da and db_ and abs((da - db_).days) > 2:
        return False
    # title OR show-name similarity (some sources only carry one cleanly)
    return (trigram_similarity(a.title, b.title) > 0.6
            or trigram_similarity(a.show_name, b.show_name) > 0.6)


def dedup(items: list[RawItem]) -> list[Appearance]:
    """Collapse raw discovery hits into deduped appearances."""
    clusters: list[list[RawItem]] = []
    for it in items:
        for cluster in clusters:
            # strong key first (exact same source seen twice)
            if any(c.platform == it.platform and c.external_id == it.external_id for c in cluster):
                cluster.append(it)
                break
            if _same_appearance(cluster[0], it):
                cluster.append(it)
                break
        else:
            clusters.append([it])

    appearances: list[Appearance] = []
    for cluster in clusters:
        primary = min(cluster, key=lambda r: _PLATFORM_RANK.get(r.platform, 9))
        appearances.append(Appearance(
            appearance_id=appearance_id(primary.guest_id, primary.show_name, primary.published_date),
            guest_id=primary.guest_id,
            show_name=primary.show_name,
            title=primary.title,
            published_date=primary.published_date,
            primary_source=primary.url,
            sources=cluster,
        ))
    return appearances
