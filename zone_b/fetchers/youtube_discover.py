"""Appearance discovery via YouTube Data API v3 (core entry point).

Most long-form founder interviews live on YouTube. We run each guest's
`yt_query_terms` through search.list(order=date, publishedAfter=...), which is
cheap (100 units/call, 10k/day free). Returns dedup.RawItem rows.

videoDuration="long" (>20min) filters out the flood of <20min clip-channel
re-uploads so we keep full episodes only.

The googleapiclient import is lazy so this module imports without the dependency
installed (keeps offline tests / dry-run light).
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone

from .dedup import RawItem

SEARCH_COST_UNITS = 100  # per search.list call, for budget tracking

# YouTube videoDuration buckets: "any" | "short" (<4m) | "medium" (4-20m) | "long" (>20m)
DEFAULT_VIDEO_DURATION = "long"


def _client(api_key: str | None = None):
    from googleapiclient.discovery import build  # lazy

    return build(
        "youtube",
        "v3",
        developerKey=api_key or os.environ["YOUTUBE_API_KEY"],
        cache_discovery=False,
    )


def discover_for_guest(
    guest: dict,
    *,
    since_days: int = 7,
    api_key: str | None = None,
    max_per_query: int = 5,
    video_duration: str = DEFAULT_VIDEO_DURATION,
) -> list[RawItem]:
    """guest: a row from the guests table (dict-like). Returns raw YouTube hits.

    video_duration: pass "any" to disable the long-form filter (e.g. for guests
    who mostly do short fireside clips). Defaults to "long" (>20min).
    """
    yt = _client(api_key)
    after = (datetime.now(timezone.utc) - timedelta(days=since_days)).isoformat()
    terms = guest.get("yt_query_terms")
    if isinstance(terms, str):
        terms = json.loads(terms or "[]")
    items: list[RawItem] = []
    for q in terms or []:
        params = dict(
            q=q,
            part="snippet",
            type="video",
            order="date",
            publishedAfter=after,
            maxResults=max_per_query,
        )
        if video_duration and video_duration != "any":
            params["videoDuration"] = video_duration
        resp = yt.search().list(**params).execute()
        for it in resp.get("items", []):
            vid = it["id"]["videoId"]
            sn = it["snippet"]
            items.append(
                RawItem(
                    guest_id=guest["guest_id"],
                    show_name=sn.get("channelTitle", ""),
                    title=sn.get("title", ""),
                    published_date=sn.get("publishedAt", "")[:10],
                    platform="youtube",
                    external_id=vid,
                    url=f"https://www.youtube.com/watch?v={vid}",
                )
            )
    return items


from . import youtube_channels

# Every YouTube channel exposes a free RSS feed (latest ~15 videos) — costs
# ZERO API quota, which is what makes daily/weekly channel polling sustainable.
RSS_FEED = "https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
MIN_EPISODE_SECONDS = 20 * 60  # >20min = full episode, not a clip

_ISO_DUR = re.compile(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


def _iso_duration_seconds(dur: str | None) -> int | None:
    """ISO-8601 video duration ('PT1H23M4S') -> seconds. None if unparseable."""
    m = _ISO_DUR.fullmatch(dur or "")
    if not m or not any(m.groups()):
        return None
    h, mi, s = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 60 + s


def _rss_recent_videos(channel_id: str, since_days: int) -> tuple[list[dict], bool]:
    """(videos in window, covers_window) straight from the channel RSS (0 quota).

    covers_window is False when every feed entry is newer than the cutoff —
    the feed only carries ~15 videos, so a high-frequency channel truncates
    the lookback and the caller should page the uploads playlist instead.
    """
    import feedparser  # lazy

    feed = feedparser.parse(RSS_FEED.format(cid=channel_id))
    cutoff = datetime.now(timezone.utc) - timedelta(days=since_days)
    out: list[dict] = []
    covers_window = False
    for e in feed.entries:
        pub = e.get("published_parsed")
        vid = e.get("yt_videoid")
        if not pub or not vid:
            continue
        pub_dt = datetime(*pub[:6], tzinfo=timezone.utc)
        if pub_dt < cutoff:
            covers_window = True  # feed reaches past the window -> nothing missed
            continue
        out.append({
            "video_id": vid,
            "title": e.get("title", ""),
            "description": e.get("summary", ""),
            "published": pub_dt.strftime("%Y-%m-%d"),
            "channel_title": feed.feed.get("title", ""),
        })
    return out, covers_window


def _uploads_recent_videos(yt, channel_id: str, since_days: int,
                           max_pages: int = 6) -> list[dict]:
    """Deep lookback via the channel's uploads playlist (1 quota unit / 50
    videos, newest first). Used when the RSS feed truncates the window."""
    playlist_id = "UU" + channel_id[2:]  # UCxxxx -> UUxxxx uploads playlist
    cutoff = datetime.now(timezone.utc) - timedelta(days=since_days)
    out: list[dict] = []
    token = None
    for _ in range(max_pages):
        resp = yt.playlistItems().list(
            playlistId=playlist_id, part="snippet", maxResults=50,
            pageToken=token,
        ).execute()
        past_cutoff = False
        for it in resp.get("items", []):
            sn = it["snippet"]
            pub = sn.get("publishedAt", "")
            try:
                pub_dt = datetime.fromisoformat(pub.replace("Z", "+00:00"))
            except ValueError:
                continue
            if pub_dt < cutoff:
                past_cutoff = True
                break
            vid = (sn.get("resourceId") or {}).get("videoId")
            if not vid:
                continue
            out.append({
                "video_id": vid,
                "title": sn.get("title", ""),
                "description": sn.get("description", ""),
                "published": pub_dt.strftime("%Y-%m-%d"),
                "channel_title": sn.get("channelTitle", ""),
            })
        token = resp.get("nextPageToken")
        if past_cutoff or not token:
            break
    return out


def discover_from_channels(
    guests: list[dict],
    *,
    since_days: int = 7,
    api_key: str | None = None,
    sectors: list[str] | None = None,
    min_seconds: int = MIN_EPISODE_SECONDS,
) -> list[RawItem]:
    """Zero-quota discovery over the approved channels: read each channel's RSS
    feed (free), keep in-window videos naming a rostered guest, then spend
    1 quota unit per 50 matched videos to confirm duration (full episodes only).

    sectors: optional subset, e.g. ["ai", "defense_aero"]. None = all approved.
    """
    cache = youtube_channels.load_channel_id_cache()
    yt = None  # built lazily; only needed for uncached handles + duration check

    # precompute lowercase name+alias matchers per guest
    matchers: list[tuple[dict, list[str]]] = []
    for g in guests:
        names = [g["name"]]
        aliases = g.get("aliases")
        if isinstance(aliases, str):
            aliases = json.loads(aliases or "[]")
        names += aliases or []
        matchers.append((g, [n.lower() for n in names if n]))

    matched: list[tuple[dict, dict]] = []  # (guest, rss entry)
    for handle in youtube_channels.approved_handles(sectors):
        cid = cache.get(handle.lstrip("@").lower())
        if not cid:
            if yt is None:
                yt = _client(api_key)
            cid = youtube_channels.resolve_channel_id(yt, handle, cache)
        if not cid:
            continue
        try:
            entries, covers_window = _rss_recent_videos(cid, since_days)
        except Exception as e:
            print(f"[warn] rss feed {handle}: {e}")
            continue
        if not covers_window:
            # feed truncated the lookback (high-frequency channel) — page the
            # uploads playlist for the full window (1 unit / 50 videos)
            try:
                if yt is None:
                    yt = _client(api_key)
                entries = _uploads_recent_videos(yt, cid, since_days)
            except Exception as e:
                print(f"[warn] uploads playlist {handle}: {e} — RSS window only")
        for entry in entries:
            haystack = (entry["title"] + " " + entry["description"]).lower()
            for g, names in matchers:
                if any(n in haystack for n in names):
                    matched.append((g, entry))
                    break  # one guest match is enough per video

    # confirm full-episode duration, batched (1 unit / 50 videos); fail open —
    # a broken quota/key should never silently drop discovered appearances.
    durations: dict[str, int | None] = {}
    if matched and min_seconds:
        ids = list({e["video_id"] for _, e in matched})
        try:
            if yt is None:
                yt = _client(api_key)
            for i in range(0, len(ids), 50):
                resp = yt.videos().list(
                    part="contentDetails", id=",".join(ids[i:i + 50])
                ).execute()
                for it in resp.get("items", []):
                    durations[it["id"]] = _iso_duration_seconds(
                        it.get("contentDetails", {}).get("duration"))
        except Exception as e:
            print(f"[warn] duration check skipped: {e}")

    items: list[RawItem] = []
    for g, entry in matched:
        dur = durations.get(entry["video_id"])
        if dur is not None and dur < min_seconds:
            continue  # clip / short — not a full episode
        items.append(RawItem(
            guest_id=g["guest_id"],
            show_name=entry["channel_title"],
            title=entry["title"],
            published_date=entry["published"],
            platform="youtube",
            external_id=entry["video_id"],
            url=f"https://www.youtube.com/watch?v={entry['video_id']}",
        ))
    return items
