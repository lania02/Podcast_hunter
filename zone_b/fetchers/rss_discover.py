"""Appearance discovery via direct RSS subscription to known shows.

The most reliable low-hanging fruit: subscribe to the handful of shows NP
founders actually go on (config/known_shows.seed.json) and flag any new episode
whose title/description names a rostered guest or alias.

feedparser import is lazy.
"""
from __future__ import annotations

import json
import time

from .dedup import RawItem


def _guest_aliases(guest: dict) -> list[str]:
    names = [guest["name"]]
    aliases = guest.get("aliases")
    if isinstance(aliases, str):
        aliases = json.loads(aliases or "[]")
    names += aliases or []
    return [n.lower() for n in names if n]


def discover_from_show(show: dict, guests: list[dict], *, since_days: int = 7) -> list[RawItem]:
    """show: a known_shows row with rss_url. guests: roster rows to match against."""
    import feedparser  # lazy
    if not show.get("rss_url"):
        return []
    feed = feedparser.parse(show["rss_url"])
    cutoff = time.time() - since_days * 86400
    items: list[RawItem] = []
    for entry in feed.entries:
        pub_struct = entry.get("published_parsed")
        pub_epoch = time.mktime(pub_struct) if pub_struct else None
        if pub_epoch and pub_epoch < cutoff:
            continue
        haystack = (entry.get("title", "") + " " + entry.get("summary", "")).lower()
        for g in guests:
            if any(alias in haystack for alias in _guest_aliases(g)):
                enclosure = ""
                for link in entry.get("links", []):
                    if link.get("rel") == "enclosure":
                        enclosure = link.get("href", "")
                items.append(RawItem(
                    guest_id=g["guest_id"],
                    show_name=show.get("name", feed.feed.get("title", "")),
                    title=entry.get("title", ""),
                    published_date=time.strftime("%Y-%m-%d", pub_struct) if pub_struct else None,
                    platform="rss",
                    external_id=entry.get("id", entry.get("link", "")),
                    url=enclosure or entry.get("link", ""),
                ))
    return items
