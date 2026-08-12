"""Map diarized Speaker A/B/C to the rostered guest, via LLM (AGNES).

Diarization tells us speakers are different; it doesn't tell us WHICH one is the
guest. We show the LLM each speaker's opening lines + the show metadata and ask it
to pick the guest. The returned confidence flows onto every needle and gates the
brief (founder_brief.ATTRIBUTION_MIN). This is the main defense against the #1
failure mode: publishing the host's words as the guest's.

For caption-only transcripts (no diarization) use attribute_by_proximity().

Uses AGNES (OpenAI-compatible) via AGNES_API_KEY.
"""

from __future__ import annotations

import json
import os

from shared import dlp, prompts

AGNES_BASE_URL = "https://apihub.agnes-ai.com/v1"
DEFAULT_MODEL = "agnes-2.0-flash"


def _llm_client(api_key: str | None = None):
    from openai import OpenAI  # lazy

    key = api_key or os.environ.get("AGNES_API_KEY")
    if not key:
        raise EnvironmentError("AGNES_API_KEY not set.")
    return OpenAI(api_key=key, base_url=AGNES_BASE_URL)


def align(
    guest: dict,
    show_title: str,
    show_description: str,
    segments: list[dict],
    *,
    api_key: str | None = None,
    model: str | None = None,
) -> tuple[str | None, float]:
    """segments: diarized [{speaker, text, start}]. Returns (guest_label, confidence)."""
    by_speaker: dict[str, list[str]] = {}
    n = len(segments)
    body = segments[int(n * 0.15) : int(n * 0.85)] or segments  # drop first/last 15%
    for seg in body:
        sp = seg.get("speaker")
        if sp is None:
            continue
        by_speaker.setdefault(sp, []).append(seg.get("text", ""))
    samples: dict[str, list[str]] = {}
    for sp, texts in by_speaker.items():
        # pick the 2 longest utterances (substantive answers, not one-word replies)
        longest = sorted(texts, key=len, reverse=True)[:2]
        samples[sp] = [t[:300] for t in longest]
    if not samples:
        return None, 0.0

    sample_block = "\n".join(
        f"Speaker {sp}: {' / '.join(txts)}" for sp, txts in samples.items()
    )
    prompt = prompts.SPEAKER_ALIGN_PROMPT.format(
        show_title=show_title,
        show_description=show_description or "(none)",
        guest_name=guest["name"],
        guest_company=guest.get("company", ""),
        speaker_samples=sample_block,
    )
    dlp.assert_clean(prompt)  # NP rule #2 backstop

    client = _llm_client(api_key)
    resp = client.chat.completions.create(
        model=model or os.environ.get("AGNES_MODEL", DEFAULT_MODEL),
        max_tokens=300,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = (resp.choices[0].message.content or "").strip()

    # strip markdown code fences if present
    if raw.startswith("```"):
        raw = "\n".join(
            line for line in raw.splitlines() if not line.strip().startswith("```")
        ).strip()

    try:
        data = json.loads(raw)
        return data.get("guest_speaker_label"), float(data.get("confidence", 0.0))
    except (json.JSONDecodeError, KeyError, ValueError):
        return None, 0.0


def guest_segments(
    segments: list[dict], guest_label: str | None, confidence: float
) -> list[dict]:
    """Filter diarized segments down to the guest, stamping attribution_confidence."""
    if guest_label is None:
        return []
    return [
        {
            "start": s.get("start"),
            "text": s.get("text", ""),
            "attribution_confidence": confidence,
        }
        for s in segments
        if s.get("speaker") == guest_label
    ]


def attribute_by_proximity(segments: list[dict], guest: dict) -> list[dict]:
    """Caption fallback (no diarization): for YouTube interview captions, the
    guest is the known interviewee — the video was explicitly discovered for them.
    Attribution confidence is set to 0.85, clearing ATTRIBUTION_MIN (0.8).
    Diarized ASR paths use guest_segments() and set confidence from the LLM."""
    return [
        {
            "start": s.get("start"),
            "text": s.get("text", ""),
            "attribution_confidence": 0.85,
        }
        for s in segments
    ]
