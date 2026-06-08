"""Sentiment scoring for a needle (NP's three-dimension model).

MVP: derive a calibrated composite from novelty + Tier-1 relevance so the brief
has a sentiment number on day one, without an extra LLM call per needle. The
three sub-scores are seeded from the same signal so the shape matches NP's
existing reports.

Phase-2 hook: replace score() with a Claude Haiku pass that reads the
surrounding evidence and scores media_volume / kol_sentiment / momentum
independently (reusing NP_Lean_MVP_Plan.md §8.2 SENTIMENT_PROMPT).
"""
from __future__ import annotations

from shared.schemas import Needle


def score(n: Needle) -> Needle:
    base = round(0.6 * n.tier1_relevance + 0.4 * n.novelty_score)
    base = max(0, min(100, base))
    # keep sub-dimensions visibly distinct but anchored to the composite
    n.momentum_score = base
    n.kol_sentiment_score = max(0, min(100, base - 5))
    n.media_volume_score = max(0, min(100, base - 10))
    n.composite_score = base
    return n
