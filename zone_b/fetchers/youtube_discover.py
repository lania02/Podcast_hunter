"""Appearance discovery via YouTube Data API v3 (core entry point).

Most long-form founder interviews live on YouTube. We run each guest's
`yt_query_terms` through search.list(order=date, publishedAfter=...), which is
cheap (100 units/call, 10k/day free). Returns dedup.RawItem rows.

The googleapiclient import is lazy so this module imports without the dependency
installed (keeps offline tests / dry-run light).
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

from .dedup import RawItem

SEARCH_COST_UNITS = 100  # per search.list call, for budget tracking


def _client(api_key: str | None = None):
    from googleapiclient.discovery import build  # lazy
    return build("youtube", "v3", developerKey=api_key or os.environ["YOUTUBE_API_KEY"],
                 cache_discovery=False)


def discover_for_guest(guest: dict, *, since_days: int = 7, api_key: str | None = None,
                       max_per_query: int = 5) -> list[RawItem]:
    """guest: a row from the guests table (dict-like). Returns raw YouTube hits."""
    yt = _client(api_key)
    after = (datetime.now(timezone.utc) - timedelta(days=since_days)).isoformat()
    terms = guest.get("yt_query_terms")
    if isinstance(terms, str):
        terms = json.loads(terms or "[]")
    items: list[RawItem] = []
    for q in terms or []:
        resp = yt.search().list(
            q=q, part="snippet", type="video", order="date",
            publishedAfter=after, maxResults=max_per_query,
        ).execute()
        for it in resp.get("items", []):
            vid = it["id"]["videoId"]
            sn = it["snippet"]
            items.append(RawItem(
                guest_id=guest["guest_id"],
                show_name=sn.get("channelTitle", ""),
                title=sn.get("title", ""),
                published_date=sn.get("publishedAt", "")[:10],
                platform="youtube",
                external_id=vid,
                url=f"https://www.youtube.com/watch?v={vid}",
            ))
    return items
