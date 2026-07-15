"""Curated 'approved channel' roster for YouTube discovery.

We only trust official show/network channels here, so clip-aggregator re-uploads
never enter the funnel. Handles are stable; channelId is resolved once via
channels.list(forHandle=...) and cached to disk to save quota.

Categories map loosely onto NP's coverage sectors so you can subset by mandate.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

# handle -> sector tag. Sectors: ai, frontier_tech, defense_aero, robotics, vc_general
# Curated 2026-07: interview/long-form channels where rostered guests actually
# appear. All handles verified against channels.list (see data/youtube_channel_ids.json).
# Dropped: clip archives, corporate promo channels, no-guest explainer channels,
# and military-policy channels whose guests never overlap the roster.
APPROVED_CHANNELS: dict[str, str] = {
    # --- AI / AI research & labs ---
    "@lexfridman": "ai",
    "@DwarkeshPatel": "ai",
    "@NoPriorsPodcast": "ai",  # hosted by Sarah Guo + Elad Gil (both rostered)
    "@CognitiveRevolutionPodcast": "ai",  # The Cognitive Revolution
    "@MachineLearningStreetTalk": "ai",
    "@latentspacepod": "ai",  # Latent Space (AI engineering)
    "@twimlai": "ai",  # The TWIML AI Podcast
    # --- Frontier tech / deep tech / science ---
    "@AcquiredFM": "frontier_tech",
    "@a16z": "frontier_tech",
    "@ycombinator": "frontier_tech",
    "@TBPNLive": "frontier_tech",  # TBPN (Technology Business Programming Network)
    # --- Defense & aerospace ---
    "@CSIS": "defense_aero",  # think tank, but defense-tech execs do speak here
    # --- Robotics / embodied AI ---
    "@therobotbrainspodcast": "robotics",  # Pieter Abbeel's interview podcast
    "@figureai": "robotics",  # official Figure channel (founder appearances)
    "@1x-tech": "robotics",  # official 1X channel (founder appearances)
    # --- VC / founders / capital markets ---
    "@allin": "vc_general",
    "@20VC": "vc_general",
    "@BG2Pod": "vc_general",  # Brad Gerstner + Bill Gurley (both rostered)
    "@startups": "vc_general",  # This Week in Startups (352k subs; NOT @thisweekinstartups, a 2k-sub squatter)
    "@iltb_podcast": "vc_general",  # Invest Like the Best / Colossus
}

_CACHE_PATH = Path(os.environ.get("YT_CHANNEL_CACHE", "data/youtube_channel_ids.json"))


def _load_cache() -> dict[str, str]:
    try:
        return json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_cache(cache: dict[str, str]) -> None:
    try:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _CACHE_PATH.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    except Exception:
        pass  # cache is best-effort; never break discovery over it


def resolve_channel_id(yt, handle: str, cache: dict[str, str]) -> str | None:
    """Resolve an @handle to a channelId, using/filling the on-disk cache.

    channels.list(forHandle=...) costs only 1 quota unit (vs 100 for search),
    and we cache so each handle is resolved at most once.
    """
    handle = handle.lstrip("@")
    key = handle.lower()
    if key in cache:
        return cache[key]
    try:
        resp = yt.channels().list(part="id", forHandle=handle).execute()
        items = resp.get("items", [])
        if not items:
            return None
        cid = items[0]["id"]
        cache[key] = cid
        _save_cache(cache)
        return cid
    except Exception:
        return None


def scouted_channels() -> dict[str, str]:
    """handle -> sector for status=approved rows produced by channel_scout
    (data/approved_channels.json). Empty dict if the file doesn't exist."""
    path = Path(os.environ.get("YT_APPROVED_CHANNELS", "data/approved_channels.json"))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out: dict[str, str] = {}
    for ch in data.get("channels", []):
        if ch.get("status") == "approved" and ch.get("handle"):
            out["@" + str(ch["handle"]).lstrip("@")] = ch.get("sector") or "frontier_tech"
    return out


def all_channels() -> dict[str, str]:
    """Curated seed list + scouted-and-approved channels, merged."""
    merged = dict(APPROVED_CHANNELS)
    merged.update(scouted_channels())
    return merged


def approved_handles(sectors: list[str] | None = None) -> list[str]:
    """Return approved @handles, optionally filtered to given sector tags."""
    chans = all_channels()
    if not sectors:
        return list(chans.keys())
    wanted = set(sectors)
    return [h for h, sec in chans.items() if sec in wanted]


def load_channel_id_cache() -> dict[str, str]:
    return _load_cache()


def remember_channel_id(handle: str, channel_id: str, cache: dict[str, str]) -> None:
    """Record an already-known handle->id mapping (saves a future API resolve)."""
    cache[handle.lstrip("@").lower()] = channel_id
    _save_cache(cache)
