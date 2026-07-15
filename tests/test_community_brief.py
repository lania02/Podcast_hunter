"""Community brief: parsers, watchlist tagging, fallback selection, renderer — offline."""
from zone_b.fetchers import hn_fetch, reddit_fetch
from zone_b.reporter import community_brief


def _item(id_, title, score=100, snippet=""):
    return {"id": id_, "source": "hn", "community": "Hacker News", "title": title,
            "url": f"https://x.com/{id_}", "discussion_url": f"https://news.ycombinator.com/item?id={id_}",
            "score": score, "num_comments": 10, "snippet": snippet}


# --- parsers -----------------------------------------------------------------
def test_hn_parse_builds_discussion_url():
    items = hn_fetch.parse_hits([
        {"objectID": "1", "title": "T", "points": 55, "num_comments": 3, "url": None},
        {"objectID": "2", "title": None},  # dropped: no title
    ])
    assert len(items) == 1
    assert items[0]["url"] == "https://news.ycombinator.com/item?id=1"
    assert items[0]["score"] == 55


def test_reddit_rss_parse_strips_html():
    items = reddit_fetch.parse_rss_entries([
        {"id": "t3_zz9", "link": "https://www.reddit.com/r/x/zz9", "title": "New chip",
         "summary": "<p>submitted by <a href='u'>bob</a> — GPU news</p>"},
    ], "x")
    assert items[0]["id"] == "rd_zz9"
    assert "<" not in items[0]["snippet"]
    assert items[0]["score"] == 0  # RSS carries no scores


def test_reddit_parse_skips_stickied():
    items = reddit_fetch.parse_children([
        {"data": {"id": "a", "title": "Post", "score": 9, "num_comments": 1,
                  "permalink": "/r/x/a", "url": "https://ext.com"}},
        {"data": {"id": "b", "title": "Rules", "stickied": True}},
    ], "x")
    assert [i["id"] for i in items] == ["rd_a"]
    assert items[0]["community"] == "r/x"
    assert items[0]["discussion_url"] == "https://www.reddit.com/r/x/a"


# --- watchlist tagging ---------------------------------------------------------
def test_watchlist_word_boundary():
    pats = community_brief.build_watch_patterns(["ARK", "OpenAI", "AI"])
    # "AI" is too generic -> skipped entirely
    assert all(term != "AI" for term, _ in pats)
    items = [_item("hn_1", "Stock market rally continues"),       # 'market' != ARK
             _item("hn_2", "OpenAI ships new model"),
             _item("hn_3", "ARK buys more shares")]
    community_brief.tag_watchlist(items, pats)
    assert items[0]["watch_hits"] == []
    assert items[1]["watch_hits"] == ["OpenAI"]
    assert items[2]["watch_hits"] == ["ARK"]


# --- fallback selection ---------------------------------------------------------
def test_fallback_puts_watchlist_first():
    items = [_item("hn_1", "big story", score=900),
             _item("hn_2", "Anduril wins contract", score=50)]
    community_brief.tag_watchlist(items, community_brief.build_watch_patterns(["Anduril"]))
    sel = community_brief.select_fallback(items, max_items=2)
    assert sel[0]["id"] == "hn_2" and sel[0]["category"] == "watchlist"
    assert sel[1]["id"] == "hn_1" and sel[1]["category"] == "tech_pulse"


# --- renderer -------------------------------------------------------------------
def test_render_sections_and_links():
    items = [_item("hn_2", "Anduril wins contract", score=50)]
    sel = [{"id": "hn_2", "category": "watchlist",
            "why_it_matters": "supply signal", "companies": ["Anduril"]}]
    out = community_brief.render(items, sel, window_label="past 1 day(s)", date_str="today")
    assert "🎯 Watchlist mentions" in out
    assert "[Anduril wins contract](https://x.com/hn_2)" in out
    assert "supply signal" in out


def test_render_empty_period():
    out = community_brief.render([], [], window_label="past 1 day(s)", date_str="today")
    assert "No notable community signals" in out
