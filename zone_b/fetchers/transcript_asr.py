"""ASR fallback via AssemblyAI — for audio-only podcasts and YouTube videos
without usable captions.

Chosen for the cost/diarization sweet spot (~$0.17/audio-hour incl. speaker
labels). Diarization is mandatory here: we MUST be able to separate the guest
from the host. AssemblyAI returns Speaker A/B/C; the speaker_align analyzer then
decides which label is our rostered guest.

assemblyai import is lazy. A daily minutes cap guards against cost blowups.
"""
from __future__ import annotations

import os

COST_PER_MINUTE_USD = 0.17 / 60  # rough, incl. diarization


class ASRBudgetExceeded(Exception):
    pass


def transcribe(audio_url: str, *, api_key: str | None = None,
               minutes_spent_today: float = 0.0,
               daily_cap_minutes: float | None = None) -> dict:
    """Transcribe a remote audio URL with diarization.

    Returns {'segments': [{'start': float, 'text': str, 'speaker': 'A'|...}],
             'audio_minutes': float}.
    Raises ASRBudgetExceeded if the daily minutes cap would be blown.
    """
    import assemblyai as aai  # lazy
    aai.settings.api_key = api_key or os.environ["ASSEMBLYAI_API_KEY"]

    config = aai.TranscriptionConfig(speaker_labels=True)
    transcript = aai.Transcriber().transcribe(audio_url, config)

    audio_minutes = (transcript.audio_duration or 0) / 60.0
    cap = daily_cap_minutes if daily_cap_minutes is not None else float(
        os.environ.get("DAILY_ASR_MINUTES_CAP", "120"))
    if minutes_spent_today + audio_minutes > cap:
        raise ASRBudgetExceeded(
            f"daily ASR cap {cap}min would be exceeded "
            f"({minutes_spent_today:.0f}+{audio_minutes:.0f})")

    segments = []
    for utt in (transcript.utterances or []):
        segments.append({
            "start": (utt.start or 0) / 1000.0,   # ms -> s
            "text": utt.text or "",
            "speaker": utt.speaker,               # 'A' / 'B' / ...
        })
    return {"segments": segments, "audio_minutes": audio_minutes}
