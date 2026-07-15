"""NP Community Brief — HN + Reddit daily/weekly digest.

Independent of the podcast pipeline (guest_pipeline.py): no roster required,
no transcripts, no email. Fetch top community items, tag roster/watchlist
mentions, let the LLM pick what an investor should read (fallback: score +
watchlist ranking), render, and save to reports/.

Examples:
    python daily_brief.py                 # last 24h
    python daily_brief.py --since 7      # weekly digest
    python daily_brief.py --no-llm       # skip LLM selection (free)
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
except Exception:
    pass

ROOT = Path(__file__).resolve().parent
REPORTS_DIR = ROOT / "reports"

GENERIC_COMPANIES = {"AI"}  # roster 'company' values too generic to watch for


def _load_config() -> dict:
    return json.loads(
        (ROOT / "config" / "communities.seed.json").read_text(encoding="utf-8")
    )


def _watch_terms() -> list[str]:
    """Roster companies + guest names + configured extra keywords."""
    cfg = _load_config()
    terms = list(cfg.get("watch_keywords", []))
    try:
        guests = json.loads(
            (ROOT / "config" / "guests.seed.json").read_text(encoding="utf-8")
        )["guests"]
        for g in guests:
            terms.append(g["name"])
            if g.get("company") and g["company"] not in GENERIC_COMPANIES:
                terms.append(g["company"])
    except Exception as e:
        print(f"[warn] roster watchlist unavailable: {e}")
    return sorted(set(terms))


def _llm_select(items: list[dict], *, window_label: str, max_items: int) -> list[dict] | None:
    """LLM pass over the top items. None -> caller falls back to scoring."""
    from shared import prompts
    from zone_b.analyzers.needle_extract import _call_llm

    listing = "\n".join(
        f"{i['id']} | {i['community']} | {i['score']} pts | {i['title']}"
        for i in items
    )
    prompt = prompts.community_brief_prompt(
        window=window_label, items=listing, max_items=max_items)
    try:
        text = _call_llm(prompt).strip()
    except Exception as e:
        print(f"[warn] LLM selection unavailable: {e}")
        return None
    if text.startswith("```"):
        text = "\n".join(l for l in text.splitlines()
                         if not l.strip().startswith("```")).strip()
    try:
        rows = json.loads(text)
    except json.JSONDecodeError:
        print(f"[warn] LLM returned non-JSON: {text[:150]}")
        return None
    valid_ids = {i["id"] for i in items}
    return [r for r in rows if r.get("id") in valid_ids][:max_items]


def run(since_days: int, *, use_llm: bool = True, telegram: bool = False,
        max_input_items: int = 80) -> Path:
    from zone_b.fetchers import hn_fetch, reddit_fetch
    from zone_b.reporter import community_brief

    cfg = _load_config()
    weekly = since_days >= 7
    window = "week" if weekly else "day"
    window_label = f"past {since_days} day(s)"
    min_points = cfg["hn_min_points"]["weekly" if weekly else "daily"]

    items: list[dict] = []
    try:
        items += hn_fetch.fetch(since_days=since_days, min_points=min_points)
    except Exception as e:
        print(f"[warn] hn fetch: {e}")
    items += reddit_fetch.fetch(
        cfg.get("subreddits", []), window=window,
        limit=cfg.get("reddit_post_limit", 25))
    # dedup cross-posts by outbound URL, keep the higher-scored copy
    seen: dict[str, dict] = {}
    for it in sorted(items, key=lambda x: -x["score"]):
        seen.setdefault(it["url"], it)
    items = sorted(seen.values(), key=lambda x: -x["score"])[:max_input_items]
    print(f"[fetch] {len(items)} community items (HN + {len(cfg.get('subreddits', []))} subreddits)")

    patterns = community_brief.build_watch_patterns(_watch_terms())
    community_brief.tag_watchlist(items, patterns)

    max_items = cfg.get("max_brief_items", 15)
    selection = _llm_select(items, window_label=window_label,
                            max_items=max_items) if use_llm else None
    if selection is None:
        selection = community_brief.select_fallback(items, max_items=max_items)

    brief = community_brief.render(
        items, selection,
        window_label=window_label,
        date_str=datetime.now().strftime("%a, %d %B %Y"),
    )

    REPORTS_DIR.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d_%H%M")
    path = REPORTS_DIR / f"{ts}_community-brief.md"
    path.write_text(brief, encoding="utf-8")
    print(f"📄 Saved: {path.relative_to(ROOT)}\n")
    if telegram:
        from zone_b.reporter import telegram_push

        try:
            telegram_push.send(brief)
            print("📨 telegram sent")
        except Exception as e:
            print(f"[warn] telegram push failed: {e}")
    print(brief)
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description="NP Community Brief (HN + Reddit)")
    ap.add_argument("--since", type=int, default=1, help="lookback window in days")
    ap.add_argument("--no-llm", action="store_true",
                    help="skip LLM selection, rank by watchlist+score only")
    ap.add_argument("--telegram", action="store_true",
                    help="push the brief to Telegram (TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID)")
    args = ap.parse_args()

    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    run(args.since, use_llm=not args.no_llm, telegram=args.telegram)


if __name__ == "__main__":
    main()
