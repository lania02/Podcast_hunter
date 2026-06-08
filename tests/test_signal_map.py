"""Signal mapping is the alpha; these lock the Tier-1 classification matrix and
the canonical 'spoken word -> NP signal' mappings from the plan."""
from shared import signal_map


def test_public_liquidity_commentary_is_moderate_supply():
    st = signal_map.get("moderate_supply:public_liquidity_commentary")
    assert st is not None
    assert st.klass == "supply"
    assert st.strength == "moderate"
    # the canonical example from the plan must be a trigger
    assert any("not in a rush to ipo" in t for t in st.triggers)


def test_founder_media_tour_is_moderate_demand():
    st = signal_map.get("moderate_demand:founder_media_tour")
    assert st is not None and st.klass == "demand" and st.strength == "moderate"


def test_classification_matrix():
    # strong supply + moderate demand -> Tier 1
    assert signal_map.classify(
        "strong_supply:ipo_path", "moderate_demand:founder_media_tour") == "tier1"
    # moderate supply + strong demand -> Tier 1
    assert signal_map.classify(
        "moderate_supply:public_liquidity_commentary", "strong_demand:customer_revenue") == "tier1"
    # moderate + moderate -> watching
    assert signal_map.classify(
        "moderate_supply:public_liquidity_commentary", "moderate_demand:founder_media_tour") == "watching"
    # strong supply alone -> watching (supply opportunity, demand TBD)
    assert signal_map.classify("strong_supply:ipo_path", None) == "watching"
    # nothing -> not flagged
    assert signal_map.classify(None, None) == "not_flagged"
    # weak only -> not flagged
    assert signal_map.classify("weak_supply:sentiment", "weak_demand:sector_hype") == "not_flagged"


def test_valid_codes_exported_for_llm_schema():
    assert "moderate_supply:public_liquidity_commentary" in signal_map.VALID_SUPPLY_CODES
    assert "strong_demand:customer_revenue" in signal_map.VALID_DEMAND_CODES


def test_trigger_index_longest_first():
    idx = signal_map.trigger_index()
    lengths = [len(p) for p, _ in idx]
    assert lengths == sorted(lengths, reverse=True)
