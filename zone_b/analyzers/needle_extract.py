"""Level-3 needle extraction — the alpha.

Two entry points:
  * extract()           — LLM novelty/extraction pass (production path).
                          Uses AGNES (OpenAI-compatible) with AGNES_API_KEY,
                          falls back to standard Anthropic if ANTHROPIC_API_KEY set.
  * extract_rulebased() — no-LLM mapping used by `guest_pipeline --dry-run`,
                          so the end-to-end shape can be demonstrated offline.

Both return Needle objects with classification set via signal_map.classify().
"""
from __future__ import annotations

import hashlib
import json
import os

from shared import dlp, prompts, signal_map
from shared.schemas import Needle

AGNES_BASE_URL = "https://apihub.agnes-ai.com/v1"
DEFAULT_MODEL = "agnes-2.0-flash"


def _needle_id(appearance_id: str, text: str) -> str:
    return "nd_" + hashlib.sha1(f"{appearance_id}|{text}".encode()).hexdigest()[:16]


def _finalize(n: Needle) -> Needle:
    n.classification = signal_map.classify(n.supply_signal_type, n.demand_signal_type)
    return n


def _llm_client(api_key: str | None = None):
    """Return an OpenAI-compatible client pointed at AGNES (preferred) or Anthropic."""
    from openai import OpenAI  # lazy; openai is already in requirements.txt
    key = api_key or os.environ.get("AGNES_API_KEY")
    if key:
        model = os.environ.get("AGNES_MODEL", DEFAULT_MODEL)
        return OpenAI(api_key=key, base_url=AGNES_BASE_URL), model
    # fallback: standard Anthropic via openai-compatible shim is not available,
    # so raise a clear error rather than silently using wrong credentials.
    raise EnvironmentError(
        "AGNES_API_KEY not set. Set it in .env to enable LLM needle extraction."
    )


def _call_llm(prompt: str, *, api_key: str | None = None, model: str | None = None) -> str:
    """Call the LLM and return the raw text response."""
    client, default_model = _llm_client(api_key)
    resp = client.chat.completions.create(
        model=model or default_model,
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.choices[0].message.content or ""


# --- Production path: LLM (AGNES) -------------------------------------------
def extract(guest: dict, appearance: dict, guest_segments: list[dict], *,
            recent_news_titles: list[str], attribution_confidence: float,
            api_key: str | None = None, model: str | None = None) -> list[Needle]:
    seg_text = "\n".join(
        f"[{int(s.get('start') or 0)}s] {s.get('text', '')}" for s in guest_segments)
    prompt = prompts.needle_prompt(
        guest_name=guest["name"], guest_role=guest.get("role", ""),
        guest_company=guest.get("company", ""),
        show_title=appearance.get("show_name", ""),
        published_date=appearance.get("published_date", ""),
        source_url=appearance.get("primary_source", ""),
        recent_news_titles="\n".join(f"- {t}" for t in recent_news_titles) or "- (none)",
        guest_segments=seg_text,
    )
    dlp.assert_clean(prompt)  # NP rule #2 backstop

    try:
        raw_text = _call_llm(prompt, api_key=api_key, model=model)
    except Exception as e:
        print(f"[warn] LLM call failed: {e}")
        return []

    # strip markdown code fences if the model wrapped the JSON
    text = raw_text.strip()
    if text.startswith("```"):
        text = "\n".join(
            line for line in text.splitlines()
            if not line.strip().startswith("```")
        ).strip()

    try:
        rows = json.loads(text)
    except json.JSONDecodeError:
        print(f"[warn] LLM returned non-JSON: {text[:200]}")
        return []

    needles: list[Needle] = []
    for r in rows:
        if r.get("signal_class") == "neither" or r.get("is_public_already"):
            continue
        quote = (r.get("quote") or "")[:400]
        n = Needle(
            needle_id=_needle_id(appearance["appearance_id"], quote),
            guest_id=guest["guest_id"], appearance_id=appearance["appearance_id"],
            company=r.get("company") or guest.get("company"),
            quote=quote, paraphrase=r.get("paraphrase"),
            timestamp_sec=r.get("timestamp_sec"),
            attribution_confidence=attribution_confidence,
            novelty_score=int(r.get("novelty_score", 0)),
            is_public_already=bool(r.get("is_public_already", False)),
            signal_class=r.get("signal_class", "neither"),
            supply_signal_type=r.get("supply_signal_type"),
            demand_signal_type=r.get("demand_signal_type"),
            tier1_relevance=int(r.get("tier1_relevance", 0)),
            why_it_matters=r.get("why_it_matters"),
            source_url=appearance.get("primary_source"),
        )
        needles.append(_finalize(n))
    return needles


# --- Dry-run path: deterministic, no LLM -----------------------------------
def extract_rulebased(guest: dict, appearance: dict, candidates: list[dict], *,
                      attribution_confidence: float) -> list[Needle]:
    """Map prefilter candidates straight onto signals using their matched codes.
    Used for offline demonstration; NOT a substitute for the LLM novelty pass."""
    needles: list[Needle] = []
    for c in candidates:
        codes = c.get("signal_codes") or []
        supply = next((x for x in codes if signal_map.get(x) and signal_map.get(x).klass == "supply"), None)
        demand = next((x for x in codes if signal_map.get(x) and signal_map.get(x).klass == "demand"), None)
        if not (supply or demand):
            continue
        klass = "supply" if supply else "demand"
        text = c.get("text", "")
        quote = " ".join(text.split()[:25])
        nov = 70 if c.get("has_figure") else 55
        n = Needle(
            needle_id=_needle_id(appearance["appearance_id"], quote),
            guest_id=guest["guest_id"], appearance_id=appearance["appearance_id"],
            company=guest.get("company"), quote=quote, paraphrase=text[:200],
            timestamp_sec=int(c["start"]) if c.get("start") is not None else None,
            attribution_confidence=attribution_confidence,
            novelty_score=nov, is_public_already=False, signal_class=klass,
            supply_signal_type=supply, demand_signal_type=demand,
            tier1_relevance=60,
            why_it_matters=f"{guest['name']} ({guest.get('company')}) — candidate {klass} signal; verify against current supply/demand.",
            source_url=appearance.get("primary_source"),
        )
        needles.append(_finalize(n))
    return needles
