"""Level-1 keyword prefilter — the cheap, free first stage of the needle funnel.

Cuts ~80% of transcript text before any embedding or LLM cost. A guest segment
passes if it either (a) hits a signal trigger phrase from signal_map, or (b)
carries a concrete figure/date (specific numbers are where 'new information'
usually hides). Everything that passes is handed to vector dedup, then the LLM.

Pure-Python and offline-testable.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from shared import signal_map

_TRIGGERS = signal_map.trigger_index()  # [(phrase, code)], longest first

# concrete-figure heuristic: $, %, "billion/million", years, or a bare number
_FIGURE = re.compile(
    r"(\$\s?\d|\d+(?:\.\d+)?\s?(?:%|percent|billion|million|x\b)|\b20\d\d\b|\b\d{2,}\b)",
    re.IGNORECASE,
)


@dataclass
class Candidate:
    start: float | None
    text: str
    matched_codes: list[str]
    has_figure: bool

    @property
    def signal_codes(self) -> list[str]:
        return self.matched_codes


def scan_segment(text: str) -> tuple[list[str], bool]:
    low = text.lower()
    codes: list[str] = []
    for phrase, code in _TRIGGERS:
        if phrase and phrase in low and code not in codes:
            codes.append(code)
    return codes, bool(_FIGURE.search(text))


def prefilter(segments: list[dict]) -> list[Candidate]:
    """segments: [{'start': float|None, 'text': str}, ...] -> surviving Candidates."""
    out: list[Candidate] = []
    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        codes, has_fig = scan_segment(text)
        if codes or has_fig:
            out.append(Candidate(seg.get("start"), text, codes, has_fig))
    return out
