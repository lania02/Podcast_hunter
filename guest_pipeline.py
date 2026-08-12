"""NP Guest Signal Intelligence — main pipeline.

Stages: discover -> dedup -> transcript -> speaker-align -> prefilter ->
        vector-dedup -> needle-extract -> sentiment -> per-senior filter ->
        render -> email.

Local deployment:
  * transcripts are fetched in-process (youtube-transcript-api; free on a
    residential IP), with Supadata as a paid fallback and AssemblyAI for
    audio-only diarization.
  * each brief is filtered per recipient (sector/company + minimum signal
    strength) and delivered to Telegram (email kept as a fallback). SQLite
    lives on local disk (data/guest_intel.db).

Two modes:
  --dry-run   Run the funnel on data/fixtures/sample_transcript.json with the
              no-LLM extractor and PRINT one brief PER seeded recipient
              (shows the per-senior filtering). No keys needed.

  (live)      Full path. Requires .env keys (Supadata, AssemblyAI,
              AGNES/Anthropic, OpenAI, Telegram/Resend).

Examples:
    python guest_pipeline.py --dry-run
    python guest_pipeline.py --guest sam-altman --since 30
    python guest_pipeline.py --since 7 --send       # filter + email all seniors
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# the brief is emoji-rich; force UTF-8 stdout so it prints on Windows consoles
try:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
except Exception:
    pass

from shared.schemas import Recipient
from zone_b.analyzers import needle_extract, prefilter, sentiment
from zone_b.reporter import founder_brief

ROOT = Path(__file__).resolve().parent
REPORTS_DIR = ROOT / "reports"


def _today_str() -> str:
    return datetime.now().strftime("%a, %d %B %Y")


def _save_report(brief: str, needle_count: int, recipient_id: str) -> Path:
    """Save brief as a markdown file in reports/. Returns the file path."""
    REPORTS_DIR.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d_%H%M")
    filename = f"{ts}_{needle_count}signals_{recipient_id}.md"
    path = REPORTS_DIR / filename
    path.write_text(brief, encoding="utf-8")
    return path


def _merge_segments(
    segments: list[dict], window: int = 5, stride: int = 3
) -> list[dict]:
    """Merge adjacent caption segments into larger windows before prefiltering.

    Supadata splits transcripts into ~5-word chunks; signal phrases like
    "signed a 20-year power contract" end up split across boundaries.
    Sliding windows of `window` segments with `stride` step catch these.
    """
    if not segments:
        return []
    merged = []
    for i in range(0, len(segments), stride):
        chunk = segments[i : i + window]
        if not chunk:
            continue
        conf_vals = [s.get("attribution_confidence", 0.0) for s in chunk]
        merged.append(
            {
                "start": chunk[0].get("start"),
                "text": " ".join(s.get("text", "") for s in chunk if s.get("text")),
                "attribution_confidence": max(conf_vals) if conf_vals else 0.0,
            }
        )
    return merged


def _candidates_from(segments: list[dict]) -> list[dict]:
    """Merge adjacent segments into windows, then prefilter; carry attribution_confidence through."""
    windows = _merge_segments(segments)
    cands = prefilter.prefilter(
        [{"start": w.get("start"), "text": w.get("text")} for w in windows]
    )
    conf_by_text = {
        w.get("text"): w.get("attribution_confidence", 0.0) for w in windows
    }
    return [
        {
            "start": c.start,
            "text": c.text,
            "signal_codes": c.signal_codes,
            "has_figure": c.has_figure,
            "attribution_confidence": conf_by_text.get(c.text, 0.85),
        }
        for c in cands
    ]


def _load_recipients_seed() -> list[Recipient]:
    data = json.loads(
        (ROOT / "config" / "recipients.seed.json").read_text(encoding="utf-8")
    )
    return [
        Recipient(
            recipient_id=r["recipient_id"],
            name=r["name"],
            email=r["email"],
            sectors=r.get("sectors", []),
            companies=r.get("companies", []),
            min_strength=r.get("min_strength", "moderate"),
        )
        for r in data["recipients"]
    ]


def _distribute(
    needles,
    recipients,
    *,
    coverage_window,
    guest_names,
    appearance_meta,
    send: bool,
    telegram: bool = False,
    conn=None,
    now_iso: str = "",
):
    """Render a per-senior brief and print (dry/preview), email, and/or push it
    to Telegram. Seniors with no eligible needles this period are skipped."""
    date_str = _today_str()
    sent = 0
    for r in recipients:
        mine = founder_brief.filter_for_recipient(needles, r)
        if not founder_brief.eligible_needles(mine):
            counts = Counter(
                reason
                for needle in needles
                for reason in founder_brief.rejection_reasons(needle, r)
            )
            detail = "; ".join(
                f"{reason} ({count})" for reason, count in counts.most_common()
            )
            suffix = f" [{detail}]" if detail else ""
            print(
                f"  · {r.name} <{r.email}>: no signals this period — skipped{suffix}"
            )
            continue
        brief = founder_brief.render(
            mine,
            coverage_window=coverage_window,
            date_str=date_str,
            guest_names=guest_names,
            appearance_meta=appearance_meta,
        )
        subject = f"NP Founder Signals — {date_str}"
        eligible = founder_brief.eligible_needles(mine)
        # always save to reports/ for history
        report_path = _save_report(brief, len(eligible), r.recipient_id)
        print(f"  📄 Saved: {report_path.relative_to(ROOT)}")
        if telegram:
            # MVP: everything goes to the single TELEGRAM_CHAT_ID (your own
            # chat/group). Per-senior chat ids can come once colleagues onboard.
            from zone_b.reporter import telegram_push

            try:
                telegram_push.send(f"📬 {r.name}\n\n{brief}")
                print(f"  📨 {r.name}: telegram sent")
                if conn is not None:
                    conn.execute(
                        "INSERT INTO deliveries (recipient_id, sent_at, needle_count, channel) VALUES (?,?,?,'telegram')",
                        (r.recipient_id, now_iso, len(eligible)),
                    )
                    conn.commit()
                sent += 1
            except Exception as e:
                print(f"  [warn] telegram push failed for {r.name}: {e}")
        if send:
            from zone_b.reporter import email_push

            msg_id = email_push.send(r.email, subject, brief)
            print(f"  ✉  {r.name} <{r.email}>: sent ({msg_id})")
            if conn is not None:
                conn.execute(
                    "INSERT INTO deliveries (recipient_id, sent_at, needle_count, channel) VALUES (?,?,?,'email')",
                    (r.recipient_id, now_iso, len(eligible)),
                )
                conn.commit()
            sent += 1
        if not send and not telegram:
            print(f"\n===== EMAIL TO {r.name} <{r.email}>  [subject: {subject}] =====")
            print(brief)
    return sent


# ---------------------------------------------------------------------------
# Dry-run: one brief per seeded recipient (shows per-senior filtering)
# ---------------------------------------------------------------------------
def run_dry() -> None:
    fixture = json.loads(
        (ROOT / "data" / "fixtures" / "sample_transcript.json").read_text(
            encoding="utf-8"
        )
    )
    guest, appearance, segments = (
        fixture["guest"],
        fixture["appearance"],
        fixture["guest_segments"],
    )

    cands = _candidates_from(segments)
    conf = max((c["attribution_confidence"] for c in cands), default=0.0)
    needles = needle_extract.extract_rulebased(
        guest, appearance, cands, attribution_confidence=conf
    )
    for n in needles:
        sentiment.score(n)

    print(
        f"[dry-run] candidates={len(cands)} needles={len(needles)} "
        f"(fixture: {guest['name']} / {guest['company']})\n"
    )
    _distribute(
        needles,
        _load_recipients_seed(),
        coverage_window="past 7 days (DRY-RUN fixture)",
        guest_names={guest["guest_id"]: guest["name"]},
        appearance_meta={
            appearance["appearance_id"]: {
                "show_name": appearance["show_name"],
                "published_date": appearance["published_date"],
            }
        },
        send=False,
    )


# ---------------------------------------------------------------------------
# Live path
# ---------------------------------------------------------------------------
def run_live(
    guest_ids: list[str] | None,
    since_days: int,
    send: bool,
    *,
    max_appearances: int = 0,
    no_youtube: bool = False,
    clips: bool = False,
    telegram: bool = False,
    keyword_search: bool = False,
) -> None:
    import os  # noqa: F401  (kept for parity; Secrets injected as env vars)
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")

    from shared import db
    from zone_b.fetchers import (
        dedup,
        youtube_discover,
        podcastindex_discover,
        rss_discover,
    )
    from zone_b.fetchers import transcript_provider, transcript_asr
    from zone_b.fetchers.transcript_hosted import TranscriptUnavailable
    from zone_b.analyzers import speaker_align, novelty

    conn = db.connect()
    db.init_schema(conn)
    vec_on = db.try_load_vec(conn)
    now_iso = datetime.now(timezone.utc).isoformat()

    guests = [
        dict(r)
        for r in conn.execute("SELECT * FROM guests WHERE active = 1").fetchall()
    ]
    if guest_ids:
        guests = [g for g in guests if g["guest_id"] in guest_ids]
    shows = [
        dict(r)
        for r in conn.execute("SELECT * FROM known_shows WHERE active = 1").fetchall()
    ]

    # 1) discover — approved channels (RSS, ≈0 quota); optional per-guest
    #    keyword search for venues outside the whitelist (earnings calls,
    #    news interviews) at 100 quota units per query term
    raw: list = []
    if not no_youtube:
        try:
            raw += youtube_discover.discover_from_channels(
                guests, since_days=since_days, sectors=None
            )
        except Exception as e:
            print(f"[warn] youtube channel discover: {e}")
        if keyword_search:
            n_terms = sum(
                len(json.loads(g["yt_query_terms"] or "[]"))
                if isinstance(g.get("yt_query_terms"), str)
                else len(g.get("yt_query_terms") or [])
                for g in guests
            )
            print(f"[keyword-search] {len(guests)} guests, ~{n_terms * 100} quota units")
            for g in guests:
                try:
                    raw += youtube_discover.discover_for_guest(g, since_days=since_days)
                except Exception as e:
                    print(f"[warn] keyword search {g['guest_id']}: {e}")
    for g in guests:
        try:
            raw += podcastindex_discover.discover_for_guest(g, since_days=since_days)
        except Exception as e:
            print(f"[warn] podcastindex discover {g['guest_id']}: {e}")
    for s in shows:
        try:
            raw += rss_discover.discover_from_show(s, guests, since_days=since_days)
        except Exception as e:
            print(f"[warn] rss discover {s['show_id']}: {e}")

    appearances = dedup.dedup(raw)
    if max_appearances and max_appearances > 0:
        appearances = appearances[:max_appearances]
    print(f"[discover] raw={len(raw)} deduped appearances={len(appearances)}")

    guest_by_id = {g["guest_id"]: g for g in guests}
    all_needles, appearance_meta, minutes_today = [], {}, 0.0

    for ap in appearances:
        g = guest_by_id.get(ap.guest_id)
        if not g:
            continue
        appearance_meta[ap.appearance_id] = {
            "show_name": ap.show_name,
            "published_date": ap.published_date,
        }
        ap_dict = {
            "appearance_id": ap.appearance_id,
            "show_name": ap.show_name,
            "published_date": ap.published_date,
            "primary_source": ap.primary_source,
        }

        # 2) transcript — pluggable provider (Supadata or local IP) for video;
        #    AssemblyAI for audio-only diarization. Switch via TRANSCRIPT_PROVIDER env var.
        segments, conf = [], 0.0
        yt = next((s for s in ap.sources if s.platform == "youtube"), None)
        if yt:
            try:
                raw_segs = transcript_provider.fetch(ap.primary_source)
                segments = speaker_align.attribute_by_proximity(raw_segs, g)
                conf = 0.85  # YouTube caption: guest is the known interviewee
            except TranscriptUnavailable as e:
                print(f"[info] hosted transcript unavailable {ap.appearance_id}: {e}")
        if not segments:
            audio = next(
                (s for s in ap.sources if s.platform in ("rss", "podcastindex")),
                ap.sources[0],
            )
            try:
                res = transcript_asr.transcribe(
                    audio.url, minutes_spent_today=minutes_today
                )
                minutes_today += res["audio_minutes"]
                label, conf = speaker_align.align(g, ap.title, "", res["segments"])
                segments = speaker_align.guest_segments(res["segments"], label, conf)
            except Exception as e:
                print(f"[warn] asr {ap.appearance_id}: {e}")
                continue

        # 3) prefilter -> vector dedup -> needle extract
        cands = _candidates_from(segments)
        if not cands:
            continue
        novel = set(
            novelty.filter_novel(
                conn, g["guest_id"], [c["text"] for c in cands], vec_on=vec_on
            )
        )
        cands = [c for c in cands if c["text"] in novel]
        if not cands:
            continue

        needles = needle_extract.extract(
            g,
            ap_dict,
            [{"start": c["start"], "text": c["text"]} for c in cands],
            recent_news_titles=[],  # Phase-2: np_intel deals_raw last-30-days titles
            attribution_confidence=conf,
        )
        for n in needles:
            sentiment.score(n)
        # optional: archive a local video clip around each needle (--clips)
        if clips and yt:
            from zone_b.fetchers import clip_fetch

            for n in needles:
                clip_fetch.download_clip(
                    ap.primary_source, n.timestamp_sec, n.needle_id)
        all_needles += needles
        novelty.remember(
            conn,
            g["guest_id"],
            [n.quote for n in needles if n.quote],
            source="transcript",
            vec_on=vec_on,
            now_iso=now_iso,
        )

    # 4) per-senior filter -> email
    recipients = [
        Recipient(
            recipient_id=r["recipient_id"],
            name=r["name"],
            email=r["email"],
            sectors=json.loads(r["sectors"] or "[]"),
            companies=json.loads(r["companies"] or "[]"),
            min_strength=r["min_strength"],
        )
        for r in conn.execute("SELECT * FROM recipients WHERE active = 1").fetchall()
    ]

    print(f"\n[distribute] {len(all_needles)} needles -> {len(recipients)} recipients")
    _distribute(
        all_needles,
        recipients,
        coverage_window=f"past {since_days} days",
        guest_names={g["guest_id"]: g["name"] for g in guests},
        appearance_meta=appearance_meta,
        send=send,
        telegram=telegram,
        conn=conn,
        now_iso=now_iso,
    )
    conn.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="NP Guest Signal Intelligence pipeline")
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="offline funnel demo, per-recipient previews",
    )
    ap.add_argument("--guest", action="append", help="limit to guest_id(s); repeatable")
    ap.add_argument("--since", type=int, default=7, help="lookback window in days")
    ap.add_argument(
        "--send", action="store_true", help="actually email the seniors (else preview)"
    )
    ap.add_argument(
        "--max",
        type=int,
        default=0,
        help="limit to N appearances (0=all); useful for testing",
    )
    ap.add_argument(
        "--no-youtube",
        action="store_true",
        help="skip YouTube discovery, use RSS + PodcastIndex only",
    )
    ap.add_argument(
        "--clips",
        action="store_true",
        help="archive a local video clip (data/clips/) around each needle",
    )
    ap.add_argument(
        "--telegram",
        action="store_true",
        help="push each brief to Telegram (TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID)",
    )
    ap.add_argument(
        "--keyword-search",
        action="store_true",
        help="also run per-guest keyword search (100 quota/term; combine with --guest to bound cost)",
    )
    args = ap.parse_args()

    if args.dry_run:
        run_dry()
    else:
        run_live(
            args.guest,
            args.since,
            args.send,
            max_appearances=args.max,
            no_youtube=args.no_youtube,
            clips=args.clips,
            telegram=args.telegram,
            keyword_search=args.keyword_search,
        )


if __name__ == "__main__":
    main()
