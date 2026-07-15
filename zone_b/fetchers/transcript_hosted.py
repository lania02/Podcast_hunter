"""Hosted transcript fetch via Supadata — paid fallback for the free in-process
fetcher. Supadata fetches from its own IP pool, so YouTube's datacenter-IP block
never touches us: we just make one HTTPS call and get text back. Useful if this
machine is ever on a blocked network, or as a redundancy layer.

Works for YouTube (and other platforms) and can transcribe videos that have no
captions. NOTE: hosted transcript APIs do NOT do speaker diarization — output is
flat text, so attribution downstream uses the name-proximity heuristic at a low
default confidence. For audio-only multi-speaker talks that need reliable
guest/host separation, use transcript_asr.py (AssemblyAI) instead.

requests import is lazy.
"""
from __future__ import annotations

import os

_BASE = "https://api.supadata.ai/v1"


class TranscriptUnavailable(Exception):
    """Raised when Supadata can't return a transcript for a URL."""


def fetch(url: str, *, api_key: str | None = None, lang: str = "en") -> list[dict]:
    """Return [{'start': float_seconds, 'text': str}, ...] or raise.

    Uses the timestamped (text=false) response so we keep offsets for the brief.
    """
    import requests  # lazy
    api_key = api_key or os.environ["SUPADATA_API_KEY"]
    try:
        resp = requests.get(
            f"{_BASE}/transcript",
            params={"url": url, "lang": lang, "text": "false"},
            headers={"x-api-key": api_key},
            timeout=60,
        )
    except Exception as e:
        raise TranscriptUnavailable(f"supadata request failed for {url}: {e}")

    if resp.status_code != 200:
        raise TranscriptUnavailable(f"supadata {resp.status_code} for {url}: {resp.text[:200]}")

    data = resp.json()
    content = data.get("content")
    if not content:
        raise TranscriptUnavailable(f"supadata returned no content for {url}")

    segments: list[dict] = []
    for item in content:
        offset_ms = item.get("offset", 0) or 0
        segments.append({"start": offset_ms / 1000.0, "text": item.get("text", "")})
    return segments
