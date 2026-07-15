"""Reddit top posts — three access tiers, best available wins.

  1. OAuth app-only (REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET set): full JSON
     with scores via oauth.reddit.com. Free tier, 100 req/min — plenty.
  2. Combined multireddit RSS (`r/a+b+c/top/.rss`): still open without auth
     and it's a SINGLE request for all subreddits, so the ~10 req/min anonymous
     rate limit never bites. No scores/comment counts (set to 0) — ranking then
     leans on the watchlist + LLM selection.

Failures warn and are non-fatal. Parse functions are pure so tests stay
offline. requests/feedparser imports are lazy.
"""
from __future__ import annotations

import os
import re

_UA = "np-community-brief/0.1 (research digest; contact: ops@nonpublic.example)"

_TAGS = re.compile(r"<[^>]+>")
_SUB_FROM_LINK = re.compile(r"reddit\.com/r/([^/]+)/")


def parse_children(children: list[dict], subreddit: str) -> list[dict]:
    """Reddit JSON listing children -> normalized community items."""
    items = []
    for c in children:
        d = c.get("data") or {}
        pid = d.get("id")
        if not pid or not d.get("title") or d.get("stickied"):
            continue
        permalink = f"https://www.reddit.com{d.get('permalink', '')}"
        items.append({
            "id": f"rd_{pid}",
            "source": "reddit",
            "community": f"r/{subreddit}",
            "title": d["title"],
            "url": d.get("url") or permalink,
            "discussion_url": permalink,
            "score": int(d.get("score") or 0),
            "num_comments": int(d.get("num_comments") or 0),
            "snippet": (d.get("selftext") or "")[:300],
        })
    return items


def parse_rss_entries(entries: list, subreddit: str | None = None) -> list[dict]:
    """Reddit RSS entries -> normalized items (no scores available via RSS).

    subreddit=None (multireddit feed): the subreddit is read from each entry's
    permalink instead.
    """
    items = []
    for e in entries:
        eid = (e.get("id") or "").split("_")[-1]  # "t3_abc123" -> "abc123"
        link = e.get("link", "")
        title = e.get("title", "")
        if not eid or not title:
            continue
        sub = subreddit
        if not sub:
            m = _SUB_FROM_LINK.search(link)
            sub = m.group(1) if m else "reddit"
        snippet = _TAGS.sub(" ", e.get("summary", ""))
        items.append({
            "id": f"rd_{eid}",
            "source": "reddit",
            "community": f"r/{sub}",
            "title": title,
            "url": link,
            "discussion_url": link,
            "score": 0,
            "num_comments": 0,
            "snippet": " ".join(snippet.split())[:300],
        })
    return items


def _oauth_token() -> str | None:
    """App-only OAuth token, or None when creds aren't configured."""
    cid = os.environ.get("REDDIT_CLIENT_ID")
    secret = os.environ.get("REDDIT_CLIENT_SECRET")
    if not (cid and secret):
        return None
    import requests  # lazy
    try:
        resp = requests.post(
            "https://www.reddit.com/api/v1/access_token",
            auth=(cid, secret),
            data={"grant_type": "client_credentials"},
            headers={"User-Agent": _UA},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()["access_token"]
    except Exception as e:
        print(f"[warn] reddit oauth failed ({e}); trying unauthenticated")
        return None


def fetch_subreddit(subreddit: str, token: str, *, window: str = "day",
                    limit: int = 30) -> list[dict]:
    """Top posts of one subreddit via OAuth JSON. window: hour|day|week|month."""
    import requests  # lazy

    resp = requests.get(
        f"https://oauth.reddit.com/r/{subreddit}/top",
        params={"t": window, "limit": limit, "raw_json": 1},
        headers={"User-Agent": _UA, "Authorization": f"Bearer {token}"},
        timeout=30,
    )
    resp.raise_for_status()
    return parse_children(resp.json().get("data", {}).get("children", []), subreddit)


def fetch_rss_multi(subreddits: list[str], *, window: str = "day",
                    limit: int = 100) -> list[dict]:
    """All subreddits in ONE anonymous request via the multireddit RSS feed."""
    import feedparser  # lazy

    url = (f"https://www.reddit.com/r/{'+'.join(subreddits)}/top/.rss"
           f"?t={window}&limit={min(limit, 100)}")
    feed = feedparser.parse(url, agent=_UA)
    status = getattr(feed, "status", 200)
    if status != 200 or not feed.entries:
        raise RuntimeError(f"multireddit rss status={status}, entries={len(feed.entries)}")
    return parse_rss_entries(feed.entries)


def fetch(subreddits: list[str], *, window: str = "day", limit: int = 30) -> list[dict]:
    """Top posts across subreddits: OAuth JSON when creds exist, else one
    combined RSS request. Failures warn and return what we have."""
    if not subreddits:
        return []
    items: list[dict] = []
    token = _oauth_token()
    if token:
        for sub in subreddits:
            try:
                items += fetch_subreddit(sub, token, window=window, limit=limit)
            except Exception as e:
                print(f"[warn] reddit r/{sub}: {e}")
    else:
        try:
            items = fetch_rss_multi(subreddits, window=window,
                                    limit=limit * len(subreddits))
        except Exception as e:
            print(f"[warn] reddit rss: {e}")
    items.sort(key=lambda x: -x["score"])
    return items
