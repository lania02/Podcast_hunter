"""Channel scouting — find and vet podcast channels via their YouTube "about".

Two-stage funnel, quota-aware:
  1. candidate discovery — search.list(type=channel) at 100 units/query, so the
     query list is small and explicit (cost is printed up front);
  2. vetting — channels.list(id=...) batch-fetches about/subscribers at 1 unit
     per 50 channels, then a keyword heuristic + optional LLM verdict decides
     "is this a tech/VC/startup podcast channel?".

Verdicts land in data/approved_channels.json as status=pending|approved|rejected
for human review; youtube_channels merges status=approved rows into the
discovery whitelist. Re-scouting never overwrites an existing row's status
(human decisions stick); it only refreshes subscriber counts.

CLI:
    python -m zone_b.fetchers.channel_scout                       # default queries
    python -m zone_b.fetchers.channel_scout -q "ai podcast" -q "vc podcast"
    python -m zone_b.fetchers.channel_scout --auto-approve --min-subs 20000
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

SEARCH_COST_UNITS = 100  # per search.list call

DEFAULT_QUERIES = [
    "AI podcast interviews",
    "tech startup founder podcast",
    "venture capital podcast",
    "semiconductor industry podcast",
    "defense technology podcast",
]

# cheap keyword prefilter over title+about (lowercased)
PODCAST_HINTS = ("podcast", "interview", "episode", "conversation",
                 "conversations", "show", "fireside", "guests")
TECH_HINTS = ("ai", "artificial intelligence", "machine learning", "startup",
              "tech", "venture", "vc", "founder", "semiconductor", "chip",
              "robotics", "defense", "aerospace", "deep tech", "investing")

_SECTOR_HINTS = {
    "ai": ("ai", "artificial intelligence", "machine learning", "llm", "agi"),
    "defense_aero": ("defense", "military", "aerospace", "space", "national security"),
    "vc_general": ("venture", "vc", "investing", "investor", "capital"),
}


def _approved_json_path() -> Path:
    return Path(os.environ.get("YT_APPROVED_CHANNELS", "data/approved_channels.json"))


def heuristic_check(title: str, about: str) -> tuple[bool, bool, str]:
    """Free prefilter: (looks_like_podcast, looks_like_tech, sector_guess)."""
    hay = f"{title} {about}".lower()
    is_podcast = any(h in hay for h in PODCAST_HINTS)
    is_tech = any(h in hay for h in TECH_HINTS)
    sector = "frontier_tech"
    best = 0
    for sec, hints in _SECTOR_HINTS.items():
        hits = sum(1 for h in hints if h in hay)
        if hits > best:
            best, sector = hits, sec
    return is_podcast, is_tech, sector


def _llm_verdict(title: str, subs: int, about: str) -> dict | None:
    """LLM classification via the shared AGNES client. None if unavailable/unparseable."""
    from shared import prompts
    from zone_b.analyzers.needle_extract import _call_llm
    prompt = prompts.channel_scout_prompt(title=title, subs=str(subs), about=about[:1500])
    try:
        text = _call_llm(prompt).strip()
    except Exception as e:
        print(f"[scout] LLM unavailable ({e}); falling back to heuristic")
        return None
    if text.startswith("```"):
        text = "\n".join(l for l in text.splitlines() if not l.strip().startswith("```")).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        print(f"[scout] LLM returned non-JSON for {title!r}: {text[:120]}")
        return None


def find_candidates(yt, queries: list[str], *, max_per_query: int = 10) -> list[str]:
    """search.list(type=channel) per query. Returns unique channelIds."""
    seen: dict[str, None] = {}
    for q in queries:
        resp = yt.search().list(
            q=q, part="snippet", type="channel", maxResults=max_per_query
        ).execute()
        for it in resp.get("items", []):
            seen.setdefault(it["id"]["channelId"], None)
    return list(seen)


def fetch_details(yt, channel_ids: list[str]) -> list[dict]:
    """channels.list batch (1 unit / 50 ids) -> about (description), subs, handle."""
    out: list[dict] = []
    for i in range(0, len(channel_ids), 50):
        resp = yt.channels().list(
            part="snippet,statistics", id=",".join(channel_ids[i:i + 50])
        ).execute()
        for ch in resp.get("items", []):
            sn, st = ch["snippet"], ch.get("statistics", {})
            out.append({
                "channel_id": ch["id"],
                "handle": sn.get("customUrl", ""),  # "@handle", lowercase
                "title": sn.get("title", ""),
                "about": sn.get("description", ""),
                "subs": int(st.get("subscriberCount", 0) or 0),
            })
    return out


def vet(details: list[dict], *, min_subs: int = 10_000, use_llm: bool = True,
        auto_approve: bool = False) -> list[dict]:
    """Classify each channel; returns rows ready for approved_channels.json."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rows: list[dict] = []
    for d in details:
        pod_h, tech_h, sector_h = heuristic_check(d["title"], d["about"])
        verdict = _llm_verdict(d["title"], d["subs"], d["about"]) if use_llm else None
        if verdict:
            is_podcast = bool(verdict.get("is_podcast"))
            is_tech = bool(verdict.get("is_tech"))
            sector = verdict.get("sector") if verdict.get("sector") in (
                "ai", "frontier_tech", "defense_aero", "vc_general") else sector_h
            reason = verdict.get("reason", "")
        else:
            is_podcast, is_tech, sector = pod_h, tech_h, sector_h
            reason = "heuristic only (no LLM verdict)"

        if not (is_podcast and is_tech):
            status = "rejected"
        elif d["subs"] < min_subs:
            status = "pending"  # promising but small — human call
        else:
            status = "approved" if auto_approve else "pending"

        rows.append({
            "handle": d["handle"],
            "channel_id": d["channel_id"],
            "title": d["title"],
            "subs": d["subs"],
            "sector": sector,
            "status": status,
            "reason": reason,
            "about_excerpt": " ".join(d["about"].split())[:300],
            "scouted_at": today,
        })
    return rows


def merge_save(rows: list[dict], path: Path | None = None) -> tuple[int, int]:
    """Merge into approved_channels.json. Existing rows keep their status/sector
    (human decisions stick); only subs/scouted_at are refreshed. Returns (new, existing)."""
    path = path or _approved_json_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        data = {"channels": []}
    by_id = {c["channel_id"]: c for c in data["channels"] if c.get("channel_id")}

    new = existing = 0
    for r in rows:
        old = by_id.get(r["channel_id"])
        if old:
            old["subs"] = r["subs"]
            old["scouted_at"] = r["scouted_at"]
            existing += 1
        else:
            by_id[r["channel_id"]] = r
            new += 1

    data["channels"] = sorted(by_id.values(), key=lambda c: (-c.get("subs", 0)))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return new, existing


def scout(queries: list[str] | None = None, *, api_key: str | None = None,
          max_per_query: int = 10, min_subs: int = 10_000, use_llm: bool = True,
          auto_approve: bool = False) -> list[dict]:
    from .youtube_discover import _client
    from . import youtube_channels

    queries = queries or DEFAULT_QUERIES
    print(f"[scout] {len(queries)} queries x {SEARCH_COST_UNITS} units = "
          f"{len(queries) * SEARCH_COST_UNITS} quota units (daily free quota: 10,000)")
    yt = _client(api_key)

    cids = find_candidates(yt, queries, max_per_query=max_per_query)
    known = set(youtube_channels.load_channel_id_cache().values())
    cids = [c for c in cids if c not in known]  # skip channels already whitelisted
    print(f"[scout] {len(cids)} new candidate channels")
    if not cids:
        return []

    details = fetch_details(yt, cids)
    rows = vet(details, min_subs=min_subs, use_llm=use_llm, auto_approve=auto_approve)
    new, existing = merge_save(rows)

    # remember channel ids so RSS discovery never re-resolves approved handles
    cache = youtube_channels.load_channel_id_cache()
    for r in rows:
        if r["status"] == "approved" and r["handle"]:
            youtube_channels.remember_channel_id(r["handle"], r["channel_id"], cache)

    for r in sorted(rows, key=lambda x: -x["subs"]):
        print(f"  [{r['status']:8s}] {r['handle'] or r['channel_id']:35s} "
              f"{r['title'][:40]:40s} subs={r['subs']:>9,}  {r['sector']}")
    print(f"[scout] saved: {new} new, {existing} refreshed -> {_approved_json_path()}")
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description="Scout tech/VC podcast channels via YouTube 'about'")
    ap.add_argument("-q", "--query", action="append", help="search query; repeatable")
    ap.add_argument("--max-per-query", type=int, default=10)
    ap.add_argument("--min-subs", type=int, default=10_000)
    ap.add_argument("--no-llm", action="store_true", help="heuristic only, skip LLM verdict")
    ap.add_argument("--auto-approve", action="store_true",
                    help="mark passing channels approved (default: pending for human review)")
    args = ap.parse_args()

    from dotenv import load_dotenv
    load_dotenv()
    scout(args.query, max_per_query=args.max_per_query, min_subs=args.min_subs,
          use_llm=not args.no_llm, auto_approve=args.auto_approve)


if __name__ == "__main__":
    main()
