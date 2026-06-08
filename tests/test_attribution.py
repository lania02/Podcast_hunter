"""Attribution gating: a needle whose attribution confidence is below threshold
must NOT reach the brief (don't publish the host's words as the guest's).
Also covers the brief renderer's empty-state and the supply/demand path."""
from shared.schemas import Needle
from zone_b.reporter import founder_brief


def _needle(**kw) -> Needle:
    base = dict(
        needle_id="n1", guest_id="palmer-luckey", appearance_id="ap_1",
        company="Anduril", quote="We just closed a very large defense contract.",
        paraphrase="Anduril signed a large contract.", attribution_confidence=0.95,
        novelty_score=75, is_public_already=False, signal_class="demand",
        demand_signal_type="strong_demand:customer_revenue", tier1_relevance=70,
        classification="watching", composite_score=62,
        why_it_matters="Revenue milestone strengthens buyer demand for Anduril secondary.",
        source_url="https://youtube.com/watch?v=abc",
    )
    base.update(kw)
    return Needle(**base)


def test_high_confidence_needle_renders():
    out = founder_brief.render(
        [_needle()], coverage_window="past 7 days", date_str="Mon, 08 June 2026",
        guest_names={"palmer-luckey": "Palmer Luckey"},
        appearance_meta={"ap_1": {"show_name": "Acquired", "published_date": "2026-06-05"}},
    )
    assert "Palmer Luckey" in out
    assert "Strong Demand" in out
    assert "Why it matters" in out


def test_low_attribution_confidence_is_withheld():
    out = founder_brief.render(
        [_needle(attribution_confidence=0.5)],
        coverage_window="past 7 days", date_str="Mon, 08 June 2026",
    )
    assert "No new founder signals this period." in out


def test_neither_class_is_dropped():
    out = founder_brief.render(
        [_needle(signal_class="neither", supply_signal_type=None, demand_signal_type=None)],
        coverage_window="past 7 days", date_str="Mon, 08 June 2026",
    )
    assert "No new founder signals this period." in out


def test_already_public_is_dropped():
    out = founder_brief.render(
        [_needle(is_public_already=True)],
        coverage_window="past 7 days", date_str="Mon, 08 June 2026",
    )
    assert "No new founder signals this period." in out
