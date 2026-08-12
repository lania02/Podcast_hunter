"""Render the standalone "Founder Signals" brief.

Reuses NP's report conventions verbatim (05_report_templates.md): standard
header, sentiment emoji, the `📎 Source` + `→ Why it matters to NP` pattern, a
`Watch:` closer, and the standard disclaimer. Copyright discipline: only the
<=25-word quote is reproduced, always linked back to the source.

Pure-Python and offline-testable (takes Needle objects, returns a string).
"""
from __future__ import annotations

from shared import sectors, signal_map
from shared.schemas import Needle, Recipient

DISCLAIMER = (
    "⚠️ This brief is directional intelligence, not investment or sourcing advice.\n"
    "All sourcing decisions require independent verification of supply availability."
)


def source_link(url: str | None, timestamp_sec: int | None) -> str | None:
    """YouTube links get a t=<sec>s deep-link so the quoted moment is one click away."""
    if not url or timestamp_sec is None:
        return url
    if "youtube.com" not in url and "youtu.be" not in url:
        return url
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}t={int(timestamp_sec)}s"


def sentiment_emoji(score: int) -> str:
    if score >= 80:
        return "🔥"
    if score >= 60:
        return "📈"
    if score >= 40:
        return "➖"
    if score >= 20:
        return "⚠️"
    return "🚨"


def _signal_label(n: Needle) -> str:
    parts = []
    for code in (n.supply_signal_type, n.demand_signal_type):
        st = signal_map.get(code) if code else None
        if st:
            parts.append(st.label)
    return " + ".join(parts) if parts else "—"


# a needle attributed to the guest with < this confidence is held back as
# "to verify" rather than published (avoids surfacing the host's words as the
# guest's — the #1 failure mode).
ATTRIBUTION_MIN = 0.8


def _eligible(n: Needle) -> bool:
    """Sourcing-only brief: keep needles that map to a supply/demand signal and
    clear a modest novelty/relevance bar. Boilerplate, `neither`, already-public,
    and low-attribution-confidence needles are dropped."""
    if n.signal_class == "neither":
        return False
    if n.is_public_already:
        return False
    if not (n.supply_signal_type or n.demand_signal_type):
        return False
    if n.attribution_confidence < ATTRIBUTION_MIN:
        return False
    return n.novelty_score >= 50 and n.tier1_relevance >= 40


# classification sort: tier1 first, then watching; then by relevance
_CLASS_RANK = {"tier1": 0, "watching": 1, "not_flagged": 2}

_STRENGTH_RANK = {"weak": 0, "moderate": 1, "strong": 2}


def _needle_strength(n: Needle) -> int:
    """Strongest signal carried by the needle (0=weak .. 2=strong)."""
    best = -1
    for code in (n.supply_signal_type, n.demand_signal_type):
        st = signal_map.strength_of(code)
        if st is not None:
            best = max(best, _STRENGTH_RANK.get(st, -1))
    return best


def rejection_reasons(n: Needle, r: Recipient | None = None) -> list[str]:
    """Explain why a needle would not reach a recipient."""
    reasons: list[str] = []
    if r is not None:
        floor = _STRENGTH_RANK.get(r.min_strength, 1)
        if _needle_strength(n) < floor:
            reasons.append("signal code/strength below recipient minimum")
        if r.sectors or r.companies:
            sec = sectors.sector_of(n.company)
            if not ((sec and sec in r.sectors) or (n.company and n.company in r.companies)):
                reasons.append("company/sector not subscribed")
    if n.signal_class == "neither":
        reasons.append("signal class is neither")
    if n.is_public_already:
        reasons.append("already public")
    if not (n.supply_signal_type or n.demand_signal_type):
        reasons.append("missing signal code")
    if n.attribution_confidence < ATTRIBUTION_MIN:
        reasons.append(
            f"attribution {n.attribution_confidence:.0%} < {ATTRIBUTION_MIN:.0%}"
        )
    if n.novelty_score < 50:
        reasons.append(f"novelty {n.novelty_score} < 50")
    if n.tier1_relevance < 40:
        reasons.append(f"relevance {n.tier1_relevance} < 40")
    return reasons


def filter_for_recipient(needles: list[Needle], r: Recipient) -> list[Needle]:
    """Keep only needles a given senior subscribed to: matching sector/company
    AND meeting their minimum signal strength. Empty sectors+companies = all."""
    floor = _STRENGTH_RANK.get(r.min_strength, 1)
    out = []
    for n in needles:
        if _needle_strength(n) < floor:
            continue
        if r.sectors or r.companies:
            sec = sectors.sector_of(n.company)
            if not ((sec and sec in r.sectors) or (n.company and n.company in r.companies)):
                continue
        out.append(n)
    return out


def eligible_needles(needles: list[Needle]) -> list[Needle]:
    """Public: the needles that would actually appear in a brief (passes quality
    gates). Lets callers skip emailing a recipient who has nothing this period."""
    return [n for n in needles if _eligible(n)]


def render(needles: list[Needle], *, coverage_window: str, date_str: str,
           guest_names: dict[str, str] | None = None,
           appearance_meta: dict[str, dict] | None = None) -> str:
    guest_names = guest_names or {}
    appearance_meta = appearance_meta or {}

    kept = [n for n in needles if _eligible(n)]
    kept.sort(key=lambda n: (_CLASS_RANK.get(n.classification, 9), -n.tier1_relevance))

    lines: list[str] = [
        "📊 NP Founder Signals",
        f"📅 {date_str}",
        f"🎯 Coverage window: {coverage_window}",
        "👥 Audience: Capital Markets / Sourcing",
        "",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "",
    ]

    if not kept:
        lines.append("No new founder signals this period.")
        lines += ["", "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━", "", DISCLAIMER]
        return "\n".join(lines)

    for n in kept:
        gname = guest_names.get(n.guest_id, n.guest_id)
        meta = appearance_meta.get(n.appearance_id, {})
        show = meta.get("show_name", "")
        pub = meta.get("published_date", "")
        header = f"👤 {gname}"
        if show:
            header += f" on {show}"
        if pub:
            header += f", {pub}"
        tier_tag = ""
        if n.classification == "tier1":
            tier_tag = "   🎯 Tier 1 candidate"
        elif n.classification == "watching":
            tier_tag = "   👁️ Watching"

        emoji = sentiment_emoji(n.composite_score)
        lines += [
            header + tier_tag,
            f'"{n.quote}" 📎 [{show or "Source"}]({source_link(n.source_url, n.timestamp_sec)})',
            f"→ Why it matters to NP: {n.why_it_matters}",
            f"Signal: {_signal_label(n)}",
            (f"Sentiment: {emoji} {n.composite_score}   "
             f"Novelty: {n.novelty_score}   "
             f"Attribution: {n.attribution_confidence:.0%}"),
            "",
        ]

    # Watch closer: name the highest-relevance company to track next
    top = kept[0]
    watch_co = top.company or guest_names.get(top.guest_id, top.guest_id)
    lines += [
        f"Watch: {watch_co} — verify supply availability against the signal above.",
        "",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "",
        DISCLAIMER,
    ]
    return "\n".join(lines)
