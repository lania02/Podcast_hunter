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

> **Deployment shape (approved):** company service, **all hosted on Replit**, no
> personal-PC dependency. Roster = portfolio founders/execs. Needles = sourcing
> signals only. Output = **per-senior email** (Resend). Transcripts via
> **Supadata** (hosted, dodges YouTube's cloud-IP block). Database = SQLite on
> the Reserved VM's persistent disk. Incremental cost ≈ **USD 45–65/mo**.

---

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env          # local; on Replit use Secrets instead

# 1) offline smoke test — no keys. Prints ONE preview email per seeded senior,
#    so you can see the per-senior filtering.
python guest_pipeline.py --dry-run

# 2) initialise the DB + load seed roster / shows / recipients
python -m data.init_db

# 3) live run (needs Secrets); preview emails without sending:
python guest_pipeline.py --guest sam-altman --since 30
# actually email the seniors:
python guest_pipeline.py --since 7 --send

# tests (all offline)
python -m pytest -q          # 24 tests
```

---

## Pipeline

```
discover ─┬─ YouTube Data API (per-guest search)        core
          ├─ Podcast Index API (audio side, free)
          └─ known-show RSS (config/known_shows.seed.json)
   │  dedup across platforms -> one `appearance`
   ▼
transcript ─ Supadata (hosted) for video/YouTube         ◄ preferred, no cloud-IP block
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

### Why Supadata (and not a residential proxy)
YouTube blocks caption scraping from **all cloud datacenter IPs** by ASN — and
Replit runs on Google Cloud, so scraping from Replit fails outright. Supadata
fetches from its own IP pool, so from Replit we just make one HTTPS call and get
text back. This removed the old "run captions on your PC" step entirely — **no
personal-PC dependency, no proxy to manage.** Trade-off: hosted transcript APIs
don't do speaker diarization, so audio-only multi-speaker talks still go through
AssemblyAI (which labels speakers) and Claude Haiku decides which one is the guest.

---

## Hosting (all on Replit)

| Replit / service | Role | ~$/mo |
|---|---|---|
| **Reserved VM** | one always-on process: APScheduler daily run + SQLite on persistent disk + sends email | ~20 |
| **Supadata** | hosted YouTube transcript (dodges cloud-IP block) | free→~9 |
| **AssemblyAI** | ASR + diarization fallback (audio-only) | ~5 |
| **Anthropic / OpenAI** | Claude analysis + embeddings (**company account**) | 15–30 |
| **Resend** | per-senior email delivery | free (3k/mo) |
| Replit **Secrets** | all API keys (no `.env` in prod) | — |

No personal PC, no residential proxy, no Postgres, no web server, no Telegram.

---

## Layout

```
guest_intel/
├── guest_pipeline.py          # orchestrator (--dry-run | live; --send to email)
├── config/                    # guests / known_shows / recipients seed JSON
├── shared/
│   ├── signal_map.py          # ★ supply/demand enums + Tier-1 classify() (from 03_tier1)
│   ├── sectors.py             # company -> sector map (for per-senior sector subscriptions)
│   ├── schemas.py             # SQLite DDL + Needle / Recipient dataclasses
│   ├── prompts.py             # Claude prompts (needle extraction, speaker align)
│   ├── dlp.py                 # outbound payload gate
│   └── db.py                  # connection + schema + optional sqlite-vec
├── zone_b/
│   ├── fetchers/              # youtube/podcastindex/rss discover, dedup,
│   │                          #   transcript_hosted (Supadata), transcript_asr (AssemblyAI)
│   ├── analyzers/             # prefilter, novelty, needle_extract, speaker_align, sentiment
│   └── reporter/              # founder_brief (+ per-senior filter), email_push (Resend)
├── data/                      # guest_intel.db, transcripts/ (<=30d), fixtures/
└── tests/                     # signal_map, dlp, dedup, attribution, recipients (24 tests)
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
  email renderer, Supadata + Resend modules, `--dry-run` per-senior previews,
  **24 offline tests passing**.
- **To go live:** put keys in Replit Secrets, `pip install -r requirements.txt`,
  fill real senior emails in `config/recipients.seed.json`, verify a Resend
  sender domain, deploy as a Replit Reserved VM, point APScheduler at the daily run.
- **Next (Week 3–4):** live AssemblyAI ASR + Haiku speaker alignment, wire
  sqlite-vec dedup live, novelty-prompt tuning, **combination detection** (supply
  needle + demand needle on the same company within 30d → auto-upgrade to Tier-1;
  the dry-run already surfaces both halves for Anduril).
