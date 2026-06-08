"""Signal taxonomy — the bridge between a spoken needle and NP's Tier-1 framework.

Every enum here is lifted verbatim from
`CLAUDE_for_NP_Project/03_tier1_definition.md`. Do NOT invent signal types:
if a needle does not map to one of these, it is `neither` and does not belong
in the Founder Signals brief.

The Level-1 keyword prefilter (zone_b/analyzers/prefilter.py) reads the
`triggers` lists here, so the trigger vocabulary and the signal taxonomy stay
in one place.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Strength = Literal["strong", "moderate", "weak"]
SignalClass = Literal["supply", "demand", "neither"]


@dataclass(frozen=True)
class SignalType:
    code: str                       # stable key stored on the needle
    label: str                      # human label shown in the brief
    klass: SignalClass
    strength: Strength
    triggers: tuple[str, ...] = field(default_factory=tuple)
    # `spoken` = can a guest plausibly *reveal* this just by talking?
    # (e.g. an IPO *filing* is a document event, but "we're not in a rush to
    #  IPO" is spoken liquidity commentary that maps to moderate supply.)
    spoken: bool = True


# --- SUPPLY SIGNALS (stock may become available) ---------------------------
SUPPLY_SIGNALS: tuple[SignalType, ...] = (
    SignalType(
        "strong_supply:ipo_path", "Strong Supply — IPO path commentary",
        "supply", "strong",
        ("ipo", "go public", "s-1", "public offering", "direct listing", "lock-up", "lockup"),
    ),
    SignalType(
        "strong_supply:tender", "Strong Supply — tender / liquidity window",
        "supply", "strong",
        ("tender", "tender offer", "buyback", "liquidity program", "liquidity event"),
    ),
    SignalType(
        "strong_supply:new_round", "Strong Supply — fresh primary round (post-round diversification)",
        "supply", "strong",
        ("closed our round", "new round", "just raised", "raising", "series", "primary round"),
    ),
    SignalType(
        "strong_supply:leadership_departure", "Strong Supply — senior departure",
        "supply", "strong",
        ("stepping down", "leaving", "my last", "departure", "moving on", "transition out"),
    ),
    SignalType(
        "strong_supply:secondary_activity", "Strong Supply — secondary market activity",
        "supply", "strong",
        ("secondary", "forge", "hiive", "equityzen", "sell shares", "selling shares"),
    ),
    SignalType(
        "moderate_supply:public_liquidity_commentary",
        "Moderate Supply — public liquidity commentary",
        "supply", "moderate",
        ("not in a rush to ipo", "no plans to ipo", "stay private", "in no hurry",
         "employees", "early team", "give people liquidity", "tax", "diversify", "vesting", "cliff"),
    ),
    SignalType(
        "moderate_supply:vesting_event", "Moderate Supply — vesting / comp event",
        "supply", "moderate",
        ("vesting cliff", "four-year", "4-year", "rsu", "refresh grant", "equity refresh"),
    ),
    SignalType(
        "weak_supply:sentiment", "Weak Supply — general valuation chatter (note only)",
        "supply", "weak",
        ("valuation", "overvalued", "bubble"),
    ),
)

# --- DEMAND SIGNALS (buyers want this stock) -------------------------------
DEMAND_SIGNALS: tuple[SignalType, ...] = (
    SignalType(
        "strong_demand:customer_revenue", "Strong Demand — major customer / revenue milestone",
        "demand", "strong",
        ("customer", "customers", "revenue", "arr", "run rate", "bookings", "contract",
         "signed", "deployment", "enterprise demand", "sold out", "backlog"),
    ),
    SignalType(
        "strong_demand:sovereign_capital", "Strong Demand — government / sovereign capital",
        "demand", "strong",
        ("sovereign", "government", "defense department", "dod", "procurement",
         "national security", "ministry", "state-backed"),
    ),
    SignalType(
        "strong_demand:strategic_acquirer", "Strong Demand — strategic / acquirer activity",
        "demand", "strong",
        ("acquire", "acquisition", "m&a", "strategic", "merge"),
    ),
    SignalType(
        "moderate_demand:founder_media_tour", "Moderate Demand — founder media / podcast circuit",
        "demand", "moderate",
        (),  # the appearance itself triggers this; no keyword needed
    ),
    SignalType(
        "moderate_demand:hyperscaler_partnership", "Moderate Demand — hyperscaler / strategic partnership",
        "demand", "moderate",
        ("partnership", "partnered", "nvidia", "microsoft", "amazon", "aws", "google cloud",
         "azure", "oracle", "hyperscaler"),
    ),
    SignalType(
        "weak_demand:sector_hype", "Weak Demand — general sector hype (note only)",
        "demand", "weak",
        ("hottest", "everyone wants", "so much demand"),
    ),
)

ALL_SIGNALS: tuple[SignalType, ...] = SUPPLY_SIGNALS + DEMAND_SIGNALS
_BY_CODE = {s.code: s for s in ALL_SIGNALS}

# Valid codes are exported so the LLM novelty pass can be schema-validated:
# Claude must return one of these or `neither`.
VALID_SUPPLY_CODES = tuple(s.code for s in SUPPLY_SIGNALS)
VALID_DEMAND_CODES = tuple(s.code for s in DEMAND_SIGNALS)


def get(code: str) -> SignalType | None:
    return _BY_CODE.get(code)


def strength_of(code: str | None) -> Strength | None:
    s = _BY_CODE.get(code) if code else None
    return s.strength if s else None


# --- Tier-1 classification (the table in 03_tier1_definition.md) -----------
Classification = Literal["tier1", "watching", "not_flagged"]

_RANK = {"strong": 2, "moderate": 1, "weak": 0, None: -1}


def classify(supply_code: str | None, demand_code: str | None) -> Classification:
    """Combine a supply strength and a demand strength into the Tier-1 call.

    Mirrors the classification matrix in 03_tier1_definition.md:
      Strong+Strong / Strong+Moderate / Moderate+Strong -> Tier 1
      Moderate+Moderate                                  -> Watching
      Strong+None / None+Strong                          -> Watching
      Weak-only / None+None                              -> Not flagged
    """
    s = _RANK[strength_of(supply_code)]
    d = _RANK[strength_of(demand_code)]

    # weak signals never carry a classification on their own
    if s <= 0 and d <= 0:
        return "not_flagged"
    if s >= 1 and d >= 2:   # moderate+ supply, strong demand
        return "tier1"
    if s >= 2 and d >= 1:   # strong supply, moderate+ demand
        return "tier1"
    if s == 1 and d == 1:   # moderate + moderate
        return "watching"
    if s >= 1 or d >= 1:    # one moderate+ signal, the other absent/weak
        return "watching"
    return "not_flagged"


# Pre-built trigger index for the Level-1 prefilter. Maps a lowercase trigger
# phrase -> signal code, longest phrases first so multi-word phrases win.
def trigger_index() -> list[tuple[str, str]]:
    pairs = [(t.lower(), s.code) for s in ALL_SIGNALS for t in s.triggers]
    pairs.sort(key=lambda p: len(p[0]), reverse=True)
    return pairs
