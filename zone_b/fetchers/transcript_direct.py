"""Direct caption fetch — runs youtube-transcript-api in-process.

Local deployment runs on a residential IP, so YouTube's datacenter-IP block
(the whole reason Supadata existed) does not apply. This backend fetches
captions directly and for free; keep Supadata in the chain as a paid fallback:

    TRANSCRIPT_PROVIDER=direct,supadata

Supports both youtube-transcript-api 0.6.x (classmethod get_transcript) and
1.x (instance .fetch). Import is lazy so offline tests stay dependency-free.
"""
from __future__ import annotations

import re

from .transcript_hosted import TranscriptUnavailable

_YT_ID_RE = re.compile(r"(?:v=|youtu\.be/|embed/|shorts/|live/)([A-Za-z0-9_-]{11})")


def _extract_video_id(url: str) -> str | None:
    m = _YT_ID_RE.search(url)
    return m.group(1) if m else None


def fetch(url: str, *, lang: str = "en") -> list[dict]:
    """Return [{'start': float_seconds, 'text': str}, ...] or raise TranscriptUnavailable."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi  # lazy
    except ImportError:
        raise TranscriptUnavailable(
            "youtube-transcript-api not installed — pip install youtube-transcript-api"
        )

    video_id = _extract_video_id(url)
    if not video_id:
        raise TranscriptUnavailable(f"could not extract YouTube video ID from: {url}")

    languages = [lang, "en"] if lang != "en" else ["en"]
    try:
        api = YouTubeTranscriptApi()
        if hasattr(api, "fetch"):  # >=1.0 instance API
            raw = api.fetch(video_id, languages=languages).to_raw_data()
        else:  # 0.6.x classmethod API
            raw = YouTubeTranscriptApi.get_transcript(video_id, languages=languages)
    except Exception as e:
        raise TranscriptUnavailable(f"direct caption fetch failed for {video_id}: {e}")

    return [{"start": float(s["start"]), "text": s.get("text", "")} for s in raw]
