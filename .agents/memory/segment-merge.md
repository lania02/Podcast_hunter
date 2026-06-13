---
name: Segment merge for prefilter
description: Why and how to merge Supadata caption chunks before running the L1 keyword prefilter
---

Supadata's YouTube transcript API returns captions cut into ~5-word fragments (e.g. "we signed a" / "major enterprise" / "contract worth"). The L1 prefilter (`zone_b/analyzers/prefilter.py`) does exact phrase matching, so multi-word signal phrases like "enterprise contract", "power purchase agreement", or "going public" get split across boundaries and are never matched.

**Fix:** `_merge_segments()` in `guest_pipeline.py` slides a window of 5 consecutive segments with stride 3 before passing to `prefilter.prefilter()`. This was the primary reason 0 needles were produced despite valid business content in videos.

**Why:** Without merging, even videos with strong signals (Alex Karp "$1 billion DHS contract") produced 0 candidates. After merging, the same video produces 2+ candidates and AGNES extracts 3-4 needles.

**How to apply:** Any time transcript segments are added/changed, ensure `_candidates_from()` calls `_merge_segments()` first. Window=5, stride=3 is the tuned default.
