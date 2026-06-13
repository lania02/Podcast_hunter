---
name: YouTube query terms for business content
description: Why generic "Name interview" queries surface lifestyle/personal content, not business signals
---

YouTube search with generic terms like "Jensen Huang interview" or "Jensen Huang podcast" surfaces personal/lifestyle content (religion, family, philosophy) rather than business/company interviews. The L1 prefilter correctly returns 0 candidates from such videos.

**Fix:** `config/guests.seed.json` now uses company+year-focused terms for all guests, e.g.:
- "Jensen Huang NVIDIA chips 2025" (not "Jensen Huang interview")
- "Alex Karp Palantir revenue 2025" (not "Alex Karp podcast")

**Why:** Business-signal videos (earnings commentary, contract announcements, revenue milestones) are labeled with company/product names, not generic "interview" tags. Adding company name + business keyword + year dramatically improves yield of signal-bearing videos.

**How to apply:** When adding new guests, always set `yt_query_terms` to `["<Name> <Company> <business_keyword> <year>", ...]`. The first term is used for primary search.
