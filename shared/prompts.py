"""LLM prompts. Style inherited from NP_Lean_MVP_Plan.md §8:
strict JSON, calibrated scoring, and a hard no-fabrication rule.

The needle prompt injects the *exact* signal codes from signal_map so Claude
can only classify into NP's existing Tier-1 taxonomy (or `neither`).
"""

from __future__ import annotations

from . import signal_map


def _signal_menu() -> str:
    lines = []
    for s in signal_map.ALL_SIGNALS:
        lines.append(f"  - {s.code}  ({s.label})")
    return "\n".join(lines)


# --- Speaker alignment (cheap, Haiku) --------------------------------------
# ASR gives Speaker A/B/C. Decide which one is the rostered guest.
SPEAKER_ALIGN_PROMPT = """You are aligning anonymous diarized speakers to roles.

SHOW: {show_title}
DESCRIPTION: {show_description}
ROSTERED GUEST WE CARE ABOUT: {guest_name} ({guest_company})

Below are the first utterances of each diarized speaker label.
{speaker_samples}

TASK: Decide which speaker label (if any) is {guest_name}.
Key cues:
- The HOST asks questions (utterances ending in "?"), welcomes/introduces, and
  often SAYS the guest's name aloud (e.g. "{guest_name}, thanks for joining").
  The person who says "{guest_name}" is almost always the HOST, not the guest.
- The GUEST gives longer, declarative answers about their own company/work
  ({guest_company}) in the first person ("we built...", "our model...").
Pick the speaker who ANSWERS as {guest_name}, not the one who names them.
Return STRICT JSON:
{{
  "guest_speaker_label": "A" | "B" | ... | null,
  "confidence": 0.0-1.0,
  "reasoning": "one sentence"
}}
If you cannot tell with reasonable confidence, return null with low confidence.
"""


# --- Needle extraction + novelty (the alpha; Opus for final pass) -----------
NEEDLE_EXTRACT_PROMPT = """You are a sourcing analyst for NonPublic (NP), a private
secondaries firm. You read what a company founder/executive said on a podcast and
extract ONLY genuinely new, non-obvious statements that bear on whether NP could
SOURCE supply (shares becoming available) or place it (buyer demand).

GUEST: {guest_name} — {guest_role} at {guest_company}
SHOW: {show_title} ({published_date})
SOURCE_URL: {source_url}

RECENT PUBLIC NEWS ABOUT {guest_company} (last 30 days) — treat anything already
covered here as NOT new:
{recent_news_titles}

GUEST'S OWN WORDS (already attributed to the guest, not the host):
{guest_segments}

RULES (non-negotiable):
1. Extract only statements EXPLICITLY present in the words above. Never infer,
   embellish, or fabricate. If a number/date/name is ambiguous, leave it out or
   set the field to null and flag it in `to_verify`.
2. `quote` must be <=25 words, verbatim from the text.
3. Reject boilerplate the guest says in every interview, and anything already in
   the recent public news above (set is_public_already=true and drop it).
4. Map each kept statement to NP's signal taxonomy. Use ONLY these codes:
{signal_menu}
   If a statement is new and interesting but maps to none, signal_class="neither"
   and do not include it (this brief is sourcing-only).
5. Be calibrated. A typical interview yields 0-3 real needles. Reserve
   novelty_score 80+ and tier1_relevance 80+ for genuinely market-moving lines.

Return STRICT JSON, an array (possibly empty) of:
{{
  "quote": "<=25 words verbatim",
  "paraphrase": "one neutral sentence",
  "timestamp_sec": integer or null,
  "company": "{guest_company}",
  "novelty_score": 0-100,
  "is_public_already": boolean,
  "signal_class": "supply" | "demand" | "neither",
  "supply_signal_type": "<code or null>",
  "demand_signal_type": "<code or null>",
  "tier1_relevance": 0-100,
  "why_it_matters": "1-2 sentences, NP sourcing/pricing angle",
  "to_verify": "null, or what an analyst should double-check"
}}
"""


def needle_prompt(**kw) -> str:
    return NEEDLE_EXTRACT_PROMPT.format(signal_menu=_signal_menu(), **kw)


# --- Channel scouting (vet a channel by its "about" page) --------------------
CHANNEL_SCOUT_PROMPT = """You vet YouTube channels for a tech/VC intelligence
pipeline. Given a channel's title and "about" description, decide whether it is
a PODCAST / long-form INTERVIEW channel focused on technology, startups,
venture capital, or adjacent frontier sectors (AI, semiconductors, defense
tech, robotics).

CHANNEL TITLE: {title}
SUBSCRIBERS: {subs}
ABOUT:
{about}

Judge only from the text above. Clip/compilation channels, news-anchor
channels, personal vlogs, and education/explainer channels with no guests do
NOT count as podcast channels. Return STRICT JSON:
{{
  "is_podcast": boolean,
  "is_tech": boolean,
  "sector": "ai" | "frontier_tech" | "defense_aero" | "vc_general" | "other",
  "reason": "one sentence"
}}
"""


def channel_scout_prompt(*, title: str, subs: str, about: str) -> str:
    return CHANNEL_SCOUT_PROMPT.format(title=title, subs=subs, about=about)


# --- Community brief (HN / Reddit selection) ---------------------------------
COMMUNITY_BRIEF_PROMPT = """You are a tech/VC intelligence analyst for NonPublic
(NP), a private secondaries firm. Below are top Hacker News and Reddit items
from the last {window}. Select what an investor tracking private tech companies
(AI labs, semiconductors, defense tech, space, robotics, late-stage startups)
should actually read, and say why in one line each.

ITEMS (id | source | score | title):
{items}

Rules:
1. Select at most {max_items}. Drop memes, support questions, tutorials,
   flame wars, and pure consumer-product chatter.
2. category = "watchlist" if the item names a specific private company / AI lab
   / founder NP could track; otherwise "tech_pulse" for broader market signals
   (funding climate, chip supply, regulation, infrastructure).
3. Reference only ids from the list. Never invent items.
Return STRICT JSON, an array (possibly empty) of:
{{
  "id": "<item id>",
  "category": "watchlist" | "tech_pulse",
  "why_it_matters": "one sentence, investor angle",
  "companies": ["named companies; may be empty"]
}}
"""


def community_brief_prompt(*, window: str, items: str, max_items: int) -> str:
    return COMMUNITY_BRIEF_PROMPT.format(window=window, items=items, max_items=max_items)
