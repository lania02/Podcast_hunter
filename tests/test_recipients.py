"""Per-senior distribution: each recipient only gets needles matching their
sector/company subscription AND meeting their minimum signal strength."""
from shared.schemas import Needle, Recipient
from zone_b.reporter import founder_brief


def _n(company, supply=None, demand=None, **kw):
    base = dict(
        needle_id="n", guest_id="g", appearance_id="ap", company=company,
        quote="q", paraphrase="p", attribution_confidence=0.95,
        novelty_score=70, tier1_relevance=70, composite_score=60,
        supply_signal_type=supply, demand_signal_type=demand,
        signal_class="supply" if supply else "demand",
        why_it_matters="w", source_url="u",
    )
    base.update(kw)
    return Needle(**base)


ANDURIL = _n("Anduril", demand="strong_demand:sovereign_capital")          # Defense, strong
OPENAI = _n("OpenAI", supply="moderate_supply:public_liquidity_commentary")  # Foundation, moderate


def test_defense_senior_gets_only_defense():
    r = Recipient("d", "Defense", "d@x.com", sectors=["Defense & Aerospace"])
    got = founder_brief.filter_for_recipient([ANDURIL, OPENAI], r)
    assert got == [ANDURIL]


def test_compute_senior_excludes_anduril():
    r = Recipient("c", "Compute", "c@x.com", sectors=["AI Compute & Infrastructure"])
    got = founder_brief.filter_for_recipient([ANDURIL, OPENAI], r)
    assert ANDURIL not in got


def test_company_subscription_overrides_sector():
    r = Recipient("x", "Anduril watcher", "x@x.com", sectors=[], companies=["Anduril"])
    got = founder_brief.filter_for_recipient([ANDURIL, OPENAI], r)
    assert got == [ANDURIL]


def test_min_strength_strong_drops_moderate():
    r = Recipient("p", "Partner", "p@x.com", sectors=[], companies=[], min_strength="strong")
    got = founder_brief.filter_for_recipient([ANDURIL, OPENAI], r)
    assert got == [ANDURIL]  # moderate OpenAI needle filtered out


def test_empty_subscription_means_all():
    r = Recipient("all", "Everyone", "a@x.com", sectors=[], companies=[], min_strength="moderate")
    got = founder_brief.filter_for_recipient([ANDURIL, OPENAI], r)
    assert len(got) == 2


def test_eligible_needles_public_helper():
    assert founder_brief.eligible_needles([ANDURIL]) == [ANDURIL]


def test_rejection_reasons_explain_quality_gate():
    weak = _n(
        "OpenAI",
        supply="moderate_supply:public_liquidity_commentary",
        novelty_score=42,
        tier1_relevance=35,
    )
    r = Recipient("all", "Everyone", "a@x.com", min_strength="weak")
    assert founder_brief.rejection_reasons(weak, r) == [
        "novelty 42 < 50",
        "relevance 35 < 40",
    ]


def test_rejection_reasons_explain_unknown_signal_code():
    unknown = _n("OpenAI", supply="supply:made-up-code")
    r = Recipient("all", "Everyone", "a@x.com", min_strength="weak")
    assert "signal code/strength below recipient minimum" in (
        founder_brief.rejection_reasons(unknown, r)
    )
