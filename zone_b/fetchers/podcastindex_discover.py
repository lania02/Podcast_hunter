"""Appearance discovery via the Podcast Index API (free, open) — audio-side
coverage for talks that aren't on YouTube.

Auth = sha1(key + secret + unix_ts) in an Authorization header. We search by the
guest's name and keep episodes inside the window; the episode enclosure URL is
carried on external_id so the ASR step can transcribe audio directly.

requests + hashlib used at call time; `time` is needed for the auth header.
"""
from __future__ import annotations

import hashlib
import os
import time

from .dedup import RawItem

_BASE = "https://api.podcastindex.org/api/1.0"


def _headers(key: str, secret: str) -> dict:
    ts = str(int(time.time()))
    digest = hashlib.sha1((key + secret + ts).encode()).hexdigest()
    return {
        "X-Auth-Key": key,
        "X-Auth-Date": ts,
        "Authorization": digest,
        "User-Agent": "NP-GuestIntel/0.1",
    }


def discover_for_guest(guest: dict, *, since_days: int = 7,
                       key: str | None = None, secret: str | None = None,
                       max_results: int = 10) -> list[RawItem]:
    import requests  # lazy
    key = key or os.environ["PODCASTINDEX_API_KEY"]
    secret = secret or os.environ["PODCASTINDEX_API_SECRET"]
    cutoff = time.time() - since_days * 86400

    resp = requests.get(
        f"{_BASE}/search/byperson",
        params={"q": guest["name"], "max": max_results},
        headers=_headers(key, secret), timeout=20,
    )
    resp.raise_for_status()
    items: list[RawItem] = []
    for ep in resp.json().get("items", []):
        pub = ep.get("datePublished", 0)
        if pub and pub < cutoff:
            continue
        items.append(RawItem(
            guest_id=guest["guest_id"],
            show_name=ep.get("feedTitle", ""),
            title=ep.get("title", ""),
            published_date=time.strftime("%Y-%m-%d", time.gmtime(pub)) if pub else None,
            platform="podcastindex",
            external_id=ep.get("enclosureUrl") or str(ep.get("id", "")),
            url=ep.get("link") or ep.get("enclosureUrl", ""),
        ))
    return items
