"""Hacker News top stories via the Algolia API — free, no key, no quota drama.

https://hn.algolia.com/api — we use search_by_date with a created_at/points
numeric filter, then rank by points client-side. requests import is lazy;
parsing is a pure function so tests stay offline.
"""
from __future__ import annotations

import time

_ENDPOINT = "https://hn.algolia.com/api/v1/search_by_date"


def parse_hits(hits: list[dict]) -> list[dict]:
    """Algolia hits -> normalized community items (pure, offline-testable)."""
    items = []
    for h in hits:
        sid = h.get("objectID")
        if not sid or not h.get("title"):
            continue
        items.append({
            "id": f"hn_{sid}",
            "source": "hn",
            "community": "Hacker News",
            "title": h["title"],
            "url": h.get("url") or f"https://news.ycombinator.com/item?id={sid}",
            "discussion_url": f"https://news.ycombinator.com/item?id={sid}",
            "score": int(h.get("points") or 0),
            "num_comments": int(h.get("num_comments") or 0),
            "snippet": (h.get("story_text") or "")[:300],
        })
    return items


def fetch(*, since_days: float = 1, min_points: int = 50, max_items: int = 100) -> list[dict]:
    """Top HN stories in the window with >= min_points, ranked by points."""
    import requests  # lazy

    cutoff = int(time.time() - since_days * 86400)
    resp = requests.get(
        _ENDPOINT,
        params={
            "tags": "story",
            "numericFilters": f"created_at_i>{cutoff},points>={min_points}",
            "hitsPerPage": max_items,
        },
        timeout=30,
    )
    resp.raise_for_status()
    items = parse_hits(resp.json().get("hits", []))
    items.sort(key=lambda x: -x["score"])
    return items
