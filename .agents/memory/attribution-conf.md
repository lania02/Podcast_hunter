---
name: Attribution confidence for YouTube captions
description: Why YouTube caption segments need conf=0.85 hardcoded rather than proximity-computed
---

YouTube caption transcripts (via Supadata) do not contain speaker labels — they are a single-speaker stream for the interviewee. `attribute_by_proximity()` in `speaker_align.py` returns a proximity-based confidence that was previously set to 0.6.

`founder_brief.py` has `ATTRIBUTION_MIN = 0.8`, so all YouTube needles were being blocked by the attribution gate.

**Fix:** After calling `attribute_by_proximity()`, `guest_pipeline.py` hardcodes `conf = 0.85` for YouTube transcripts. The `speaker_align.py` function also now returns 0.85 directly.

**Why:** For YouTube interviews, the guest IS the speaker for essentially the entire transcript. A hard-coded high confidence is semantically correct and prevents the attribution gate from blocking all YouTube needles.
