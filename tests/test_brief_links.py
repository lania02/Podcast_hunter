"""Timestamp deep-links: YouTube sources jump straight to the quoted moment."""
from shared.schemas import Needle
from zone_b.reporter import founder_brief


def test_youtube_url_gets_timestamp():
    url = "https://www.youtube.com/watch?v=abc123def45"
    assert founder_brief.source_link(url, 754) == url + "&t=754s"


def test_youtu_be_url_uses_question_mark():
    assert (founder_brief.source_link("https://youtu.be/abc123def45", 90)
            == "https://youtu.be/abc123def45?t=90s")


def test_non_youtube_url_untouched():
    url = "https://example.com/episode.mp3"
    assert founder_brief.source_link(url, 754) == url


def test_missing_timestamp_untouched():
    url = "https://www.youtube.com/watch?v=abc123def45"
    assert founder_brief.source_link(url, None) == url


def test_render_embeds_deep_link():
    n = Needle(
        needle_id="n", guest_id="g", appearance_id="ap", company="Anduril",
        quote="q", paraphrase="p", timestamp_sec=754,
        attribution_confidence=0.95, novelty_score=70, tier1_relevance=70,
        composite_score=60, demand_signal_type="strong_demand:sovereign_capital",
        signal_class="demand", why_it_matters="w",
        source_url="https://www.youtube.com/watch?v=abc123def45",
    )
    brief = founder_brief.render([n], coverage_window="test", date_str="today")
    assert "watch?v=abc123def45&t=754s" in brief
