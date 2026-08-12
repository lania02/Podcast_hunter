# NP Guest Signal Intelligence

Watch a pre-defined roster of portfolio founders/execs. Whenever one newly
speaks on a podcast / YouTube fireside / conference, fetch the transcript, pull
out the **needles in a haystack** (genuinely new, sourcing-relevant statements),
map them onto NP's existing **Tier-1 supply/demand taxonomy**, and email each
**senior** a brief filtered to what they care about.

This is the missing "human/intent layer" of the NP Daily Intelligence System:
news monitoring tells you what already happened; a founder saying *"we're not in
a rush to IPO, but our early employees want liquidity"* on a podcast can surface
a supply signal **30–90 days earlier**.

> **Deployment shape (current): local deployment** on this Windows machine
> (the earlier hosted shape is retired). Roster = portfolio founders/execs. Needles = sourcing
> signals only. Transcripts fetched **directly in-process**
> (youtube-transcript-api, free — a residential IP is not blocked by YouTube),
> with **Supadata** kept only as a paid fallback. Database = local SQLite
> (`data/guest_intel.db`). Scheduling = run manually or via Windows Task
> Scheduler.
>
> Shipped 2026-07: ① channel-first discovery — curated whitelist + `channel_scout`
> ("about"-based vetting into `data/approved_channels.json`), episode polling via
> free channel RSS (≈0 quota); ② timestamped deep-links in every insight;
> ③ HN + Reddit community brief (`daily_brief.py`), independent of podcast
> search; ④ Telegram bot distribution (`--telegram`; email kept as fallback);
> ⑤ optional local video clip archiving (`--clips`).
> Possible next: Slack webhook channel for colleagues.

---

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env          # fill in your keys

# 1) offline smoke test — no keys. Prints ONE preview email per seeded senior,
#    so you can see the per-senior filtering.
python guest_pipeline.py --dry-run

# 2) initialise the DB + load seed roster / shows / recipients
python -m data.init_db

# 3) live run (needs .env keys); preview emails without sending:
python guest_pipeline.py --guest sam-altman --since 30
# actually email the seniors; archive video clips around each needle:
python guest_pipeline.py --since 7 --send --clips

# 4) HN + Reddit community brief (independent of the podcast pipeline)
python daily_brief.py                # last 24h
python daily_brief.py --since 7 --telegram   # weekly digest -> Telegram

# Telegram setup (one-time): create a bot with @BotFather, put the token in
# .env (TELEGRAM_BOT_TOKEN), message the bot once, then:
python tools/telegram_get_chat_id.py         # -> TELEGRAM_CHAT_ID for .env
python -m zone_b.reporter.telegram_push "smoke test"

# 5) scout new podcast channels by their YouTube "about" (100 quota/query)
python -m zone_b.fetchers.channel_scout -q "AI podcast interviews"
#    -> review data/approved_channels.json, flip status to "approved"

# tests (all offline)
python -m pytest -q          # 50 tests
```

### Database modes

Local development defaults to SQLite, so no database server is required:

```bash
python -m data.init_db
python guest_pipeline.py --dry-run
```

Production uses PostgreSQL when `DATABASE_URL` is set. To run the same backend
locally:

```bash
docker compose up -d db
export DATABASE_URL=postgresql://podcast_hunter:podcast_hunter_local@localhost:54329/podcast_hunter
python -m data.init_db --seed-if-empty
python guest_pipeline.py --guest sam-altman --since 7 --max 1
```

Unset `DATABASE_URL` to return to local SQLite. The `--seed-if-empty` mode is
safe for scheduled jobs: it creates the schema and seeds a fresh database, but
does not overwrite configuration edited directly in PostgreSQL.

### Railway cron deployment

The repository includes a Python 3.11 `Dockerfile`, `railway.toml`, and a safe
scheduled entry point at `tools/run_scheduled.py`. The default cron schedule is
daily at `00:00 UTC`. Add a Railway PostgreSQL service, reference its
`DATABASE_URL`, copy the required API variables from `.env`, and explicitly set:

```dotenv
TRANSCRIPT_PROVIDER=supadata
AGNES_MODEL=agnes-2.0-flash
SINCE_DAYS=1
SEND_TELEGRAM=true
SEND_EMAIL=false
```

Delivery defaults to off unless enabled. Keep `SEND_TELEGRAM=false` for the
first production smoke run, then enable it after the logs show eligible needles.

### YouTube quota budget
Weekly episode polling reads each approved channel's **RSS feed (0 quota)** and
spends ~1 unit per 50 matched videos on the duration check — effectively free
against the 10,000/day quota. Only `channel_scout` uses `search.list`
(100 units/query), so scouting is an explicit, budgeted action.

---

## Pipeline

```
discover ─┬─ approved channels via channel RSS (≈0 quota)   core
          │    whitelist = youtube_channels.py seed + channel_scout
          │    ("about"-vetted, human-reviewed approved_channels.json)
          ├─ Podcast Index API (audio side, free)
          └─ known-show RSS (config/known_shows.seed.json)
   │  dedup across platforms -> one `appearance`
   ▼
transcript ─ direct captions (youtube-transcript-api, local IP)  ◄ preferred, free
            ├ Supadata (hosted) fallback
            └ AssemblyAI ASR + diarization (audio-only, when host/guest must be split)
   │
speaker-align ─ Claude Haiku: which Speaker is the guest? -> confidence
   │
needle funnel ─ L1 keyword prefilter (free, cuts ~80%)
              ─ L2 vector dedup vs the guest's known statements (sqlite-vec)
              ─ L3 Claude Opus novelty pass -> map to supply/demand signal
   │
sentiment ─ per-senior filter (sector/company + min strength) ─ render ─ 📧 Resend
```

### Transcript strategy (local deployment)
YouTube blocks caption scraping from **cloud datacenter IPs** by ASN — that was
the whole reason the earlier hosted shape needed Supadata. Running locally on a
residential IP, `youtube-transcript-api` fetches captions **directly and for
free** (`TRANSCRIPT_PROVIDER=direct,supadata` keeps Supadata as fallback).
Trade-off: captions have no speaker diarization, so audio-only multi-speaker
talks still go through AssemblyAI (which labels speakers) and an LLM pass
decides which speaker is the guest.

---

## Hosting (local machine)

| Service | Role | ~$/mo |
|---|---|---|
| **This PC** | pipeline runs on demand / Task Scheduler; SQLite + reports on disk | 0 |
| **YouTube Data API** | discovery (10k units/day free) | 0 |
| **youtube-transcript-api** | direct caption fetch (residential IP) | 0 |
| **Supadata** | transcript fallback only | free→~9 |
| **AssemblyAI** | ASR + diarization fallback (audio-only) | ~5 |
| **AGNES / LLM** | needle extraction + speaker alignment | usage-based |
| **Resend** | email delivery (to be replaced by Telegram/Slack) | free (3k/mo) |

---

## Layout

```
guest_intel/
├── guest_pipeline.py          # podcast orchestrator (--dry-run | live; --send; --clips)
├── daily_brief.py             # HN + Reddit community brief (independent pipeline)
├── config/                    # guests / known_shows / recipients / communities seed JSON
├── shared/
│   ├── signal_map.py          # ★ supply/demand enums + Tier-1 classify() (from 03_tier1)
│   ├── sectors.py             # company -> sector map (for per-senior sector subscriptions)
│   ├── schemas.py             # SQLite DDL + Needle / Recipient dataclasses
│   ├── prompts.py             # LLM prompts (needles, speaker align, channel scout, community)
│   ├── dlp.py                 # outbound payload gate
│   └── db.py                  # connection + schema + optional sqlite-vec
├── zone_b/
│   ├── fetchers/              # youtube_channels (whitelist) + channel_scout ("about" vetting),
│   │                          #   youtube/podcastindex/rss discover, dedup, hn/reddit fetch,
│   │                          #   transcript_direct/hosted/local/asr, clip_fetch (yt-dlp)
│   ├── analyzers/             # prefilter, novelty, needle_extract, speaker_align, sentiment
│   └── reporter/              # founder_brief, community_brief, email_push (Resend)
├── data/                      # guest_intel.db, transcripts/, clips/, approved_channels.json
└── tests/                     # 50 offline tests
```

`★ signal_map.py` is the alpha: the only thing that decides whether a spoken line
maps to one of NP's existing signals, and how supply+demand combine into Tier-1.
Its enums are lifted verbatim from `../../CLAUDE_for_NP_Project/03_tier1_definition.md`.

> Note: the `zone_b` name is now just "the service" — the old Zone-A (personal PC)
> tier was removed when transcripts moved to Supadata. Kept the folder name to
> avoid churn; there is no longer an internal/external split here (this module
> only ever touches public podcast content, never client/demand data).

---

## Per-senior distribution

Each senior has a row in `config/recipients.seed.json` with a subscription:

```json
{ "name": "Defense Lead", "email": "...", "sectors": ["Defense & Aerospace"],
  "companies": [], "min_strength": "moderate" }
```

A needle reaches a senior only if it matches their sector/company **and** clears
their `min_strength` (weak<moderate<strong). Seniors with nothing this period are
**not emailed** (no empty briefs). `--dry-run` prints one preview per senior so
you can see the filtering — e.g. an Anduril (Defense) needle reaches the Defense
Lead and the all-sectors Managing Partner (strong-only), but is skipped for the
AI-Compute Lead.

---

## Status

- **Done & verified:** structure, DB + seeds (guests/shows/recipients), signal
  map, needle funnel (L1+rule-based), cross-platform dedup, per-senior filter +
  email renderer, direct/Supadata/local transcript chain, `--dry-run` previews,
  curated + scouted channel whitelist (RSS polling, ≈0 quota), timestamped
  deep-links, HN+Reddit community brief, `--clips` video archiving,
  **50 offline tests passing**.
- **To go live (local):** fill keys in `.env`, `pip install -r requirements.txt`,
  fill real senior emails in `config/recipients.seed.json`, then run
  `python guest_pipeline.py --since 7` manually or via Windows Task Scheduler
  for the daily run.
- **Next (Week 3–4):** live AssemblyAI ASR + Haiku speaker alignment, wire
  sqlite-vec dedup live, novelty-prompt tuning, **combination detection** (supply
  needle + demand needle on the same company within 30d → auto-upgrade to Tier-1;
  the dry-run already surfaces both halves for Anduril).
