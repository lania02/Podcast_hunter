"""Render the standalone HN/Reddit "Community Brief".

Independent of the podcast/needle funnel: takes normalized community items
(from hn_fetch / reddit_fetch) plus a selection (LLM or fallback) and renders
the same NP report style as founder_brief. Pure-Python, offline-testable.
"""
from __future__ import annotations

import re

DISCLAIMER = (
    "⚠️ Community chatter is unverified. Treat as leads for further research, "
    "not as facts."
)


def build_watch_patterns(terms: list[str]) -> list[tuple[str, re.Pattern]]:
    """Compile word-boundary matchers; skips blank/too-generic terms (e.g. 'AI')."""
    pats = []
    for t in terms:
        t = (t or "").strip()
        if len(t) < 3:  # 'AI' etc. would match everything
            continue
        pats.append((t, re.compile(rf"\b{re.escape(t)}\b", re.IGNORECASE)))
    return pats


def tag_watchlist(items: list[dict], patterns: list[tuple[str, re.Pattern]]) -> None:
    """Annotate each item in place with watch_hits = [matched terms]."""
    for it in items:
        hay = f"{it.get('title', '')} {it.get('snippet', '')}"
        it["watch_hits"] = [term for term, pat in patterns if pat.search(hay)]


def select_fallback(items: list[dict], *, max_items: int) -> list[dict]:
    """No-LLM selection: watchlist hits first (by score), then top score."""
    hits = [i for i in items if i.get("watch_hits")]
    rest = [i for i in items if not i.get("watch_hits")]
    picked = hits[:max_items] + rest[: max(0, max_items - len(hits))]
    return [{
        "id": i["id"],
        "category": "watchlist" if i.get("watch_hits") else "tech_pulse",
        "why_it_matters": ("mentions " + ", ".join(i["watch_hits"])
                           if i.get("watch_hits") else "high community traction"),
        "companies": i.get("watch_hits", []),
    } for i in picked]


def render(items: list[dict], selection: list[dict], *,
           window_label: str, date_str: str) -> str:
    by_id = {i["id"]: i for i in items}
    watchlist = [s for s in selection if s.get("category") == "watchlist" and s.get("id") in by_id]
    pulse = [s for s in selection if s.get("category") == "tech_pulse" and s.get("id") in by_id]

    lines = [
        "📰 NP Community Brief (HN + Reddit)",
        f"📅 {date_str}",
        f"🎯 Coverage window: {window_label}",
        "",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "",
    ]
    if not watchlist and not pulse:
        lines.append("No notable community signals this period.")

    def _section(title: str, rows: list[dict]) -> None:
        if not rows:
            return
        lines.append(title)
        lines.append("")
        for s in rows:
            it = by_id[s["id"]]
            stats = f"{it['score']}👍 {it['num_comments']}💬 · {it['community']}"
            lines.append(f"• [{it['title']}]({it['url']})  ({stats})")
            if it["url"] != it.get("discussion_url"):
                lines.append(f"  💬 [discussion]({it['discussion_url']})")
            lines.append(f"  → {s.get('why_it_matters', '')}")
            lines.append("")

    _section("🎯 Watchlist mentions", watchlist)
    _section("🔥 Tech pulse", pulse)

    lines += ["━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━", "", DISCLAIMER]
    return "\n".join(lines)
