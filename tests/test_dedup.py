"""Cross-platform dedup: the same talk on YouTube + a podcast index must
collapse into one appearance, with YouTube chosen as the transcript source."""
from zone_b.fetchers import dedup


def test_same_talk_across_platforms_collapses():
    items = [
        dedup.RawItem(
            guest_id="sam-altman", show_name="Lex Fridman Podcast",
            title="Sam Altman: OpenAI, AGI, and the Future", published_date="2026-06-01",
            platform="podcastindex", external_id="guid-123",
            url="https://podcasts.example/abc"),
        dedup.RawItem(
            guest_id="sam-altman", show_name="Lex Fridman Podcast",
            title="Sam Altman: OpenAI, AGI and the Future | Lex Fridman Podcast",
            published_date="2026-06-02", platform="youtube", external_id="yt-xyz",
            url="https://youtube.com/watch?v=xyz"),
    ]
    appearances = dedup.dedup(items)
    assert len(appearances) == 1
    ap = appearances[0]
    assert len(ap.sources) == 2
    # YouTube preferred as primary (easiest free transcript)
    assert "youtube.com" in ap.primary_source


def test_different_guests_do_not_merge():
    items = [
        dedup.RawItem("sam-altman", "Show X", "Title A", "2026-06-01", "youtube", "1", "u1"),
        dedup.RawItem("dario-amodei", "Show X", "Title A", "2026-06-01", "youtube", "2", "u2"),
    ]
    assert len(dedup.dedup(items)) == 2


def test_far_apart_dates_do_not_merge():
    items = [
        dedup.RawItem("sam-altman", "All-In", "Sam Altman on AI", "2026-01-01", "youtube", "1", "u1"),
        dedup.RawItem("sam-altman", "All-In", "Sam Altman on AI", "2026-06-01", "youtube", "2", "u2"),
    ]
    assert len(dedup.dedup(items)) == 2


def test_stable_appearance_id():
    a = dedup.appearance_id("sam-altman", "Lex Fridman Podcast", "2026-06-01")
    b = dedup.appearance_id("sam-altman", "Lex Fridman  Podcast", "2026-06-01")
    assert a == b  # normalization makes the id robust to whitespace/noise
