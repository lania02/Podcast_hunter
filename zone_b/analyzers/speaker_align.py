"""Map diarized Speaker A/B/C to the rostered guest, via Claude Haiku.

Diarization tells us speakers are different; it doesn't tell us WHICH one is the
guest. We show Claude each speaker's opening lines + the show metadata and ask it
to pick the guest. The returned confidence flows onto every needle and gates the
brief (founder_brief.ATTRIBUTION_MIN). This is the main defense against the #1
failure mode: publishing the host's words as the guest's.

For caption-only transcripts (no diarization) use attribute_by_proximity().
"""
from __future__ import annotations

import json
import os

from shared import dlp, prompts

HAIKU = "claude-haiku-4-5-20251001"


def _claude(api_key: str | None = None):
    import anthropic  # lazy
    key = api_key or os.environ.get("AGNES_API_KEY") or os.environ["ANTHROPIC_API_KEY"]
    return anthropic.Anthropic(api_key=key)


def align(guest: dict, show_title: str, show_description: str,
          segments: list[dict], *, api_key: str | None = None,
          model: str = HAIKU) -> tuple[str | None, float]:
    """segments: diarized [{speaker, text, start}]. Returns (guest_label, confidence)."""
    # gather up to 2 opening utterances per speaker
    samples: dict[str, list[str]] = {}
    for seg in segments:
        sp = seg.get("speaker")
        if sp is None:
            continue
        samples.setdefault(sp, [])
        if len(samples[sp]) < 2:
            samples[sp].append(seg.get("text", "")[:300])
    if not samples:
        return None, 0.0

    sample_block = "\n".join(f"Speaker {sp}: {' / '.join(txts)}" for sp, txts in samples.items())
    prompt = prompts.SPEAKER_ALIGN_PROMPT.format(
        show_title=show_title, show_description=show_description or "(none)",
        guest_name=guest["name"], guest_company=guest.get("company", ""),
        speaker_samples=sample_block,
    )
    dlp.assert_clean(prompt)  # NP rule #2 backstop

    resp = _claude(api_key).messages.create(
        model=model, max_tokens=300,
        messages=[{"role": "user", "content": prompt}],
    )
    try:
        data = json.loads(resp.content[0].text)
        return data.get("guest_speaker_label"), float(data.get("confidence", 0.0))
    except (json.JSONDecodeError, KeyError, ValueError):
        return None, 0.0


def guest_segments(segments: list[dict], guest_label: str | None, confidence: float) -> list[dict]:
    """Filter diarized segments down to the guest, stamping attribution_confidence."""
    if guest_label is None:
        return []
    return [
        {"start": s.get("start"), "text": s.get("text", ""), "attribution_confidence": confidence}
        for s in segments if s.get("speaker") == guest_label
    ]


def attribute_by_proximity(segments: list[dict], guest: dict) -> list[dict]:
    """Caption fallback (no diarization): keep all segments but stamp a LOW default
    confidence (0.6) — below ATTRIBUTION_MIN, so caption-only needles are held as
    'to verify' unless a later step raises confidence. Conservative by design."""
    return [
        {"start": s.get("start"), "text": s.get("text", ""), "attribution_confidence": 0.6}
        for s in segments
    ]
