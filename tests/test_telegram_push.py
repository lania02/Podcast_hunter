"""Telegram formatting/splitting — pure helpers, no network."""
from zone_b.reporter import telegram_push


def test_markdown_links_become_anchors():
    out = telegram_push.to_telegram_html(
        '"quote" 📎 [All-In](https://www.youtube.com/watch?v=abc&t=754s)')
    assert '<a href="https://www.youtube.com/watch?v=abc&amp;t=754s">All-In</a>' in out
    assert "[All-In]" not in out


def test_html_specials_escaped():
    out = telegram_push.to_telegram_html("supply <30d & demand")
    assert "&lt;30d" in out
    assert "& demand" in out or "&amp; demand" in out


def test_short_message_single_chunk():
    assert telegram_push.split_chunks("hello") == ["hello"]


def test_long_message_splits_on_lines():
    text = "\n".join(f"line {i} " + "x" * 100 for i in range(60))
    chunks = telegram_push.split_chunks(text, limit=1000)
    assert all(len(c) <= 1000 for c in chunks)
    # nothing lost
    assert "".join(chunks).replace("\n", "") == text.replace("\n", "")
