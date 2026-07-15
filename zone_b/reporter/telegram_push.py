"""Deliver briefs to Telegram via the Bot API — one HTTPS POST, no webhook.

Push-only bots need no server: sendMessage/sendVideo are plain POSTs. The
briefs are markdown-ish (`[title](url)` links); Telegram's MarkdownV2 needs
aggressive escaping, so we convert to HTML instead (escape everything, then
turn markdown links into <a> anchors) and send with parse_mode=HTML.

Env:
  TELEGRAM_BOT_TOKEN   from @BotFather
  TELEGRAM_CHAT_ID     default destination (your DM with the bot, or a group)

CLI smoke test:
  python -m zone_b.reporter.telegram_push "hello from the pipeline"

requests import is lazy.
"""
from __future__ import annotations

import html
import os
import re
from pathlib import Path

_API = "https://api.telegram.org/bot{token}/{method}"
MAX_MESSAGE_LEN = 4096
MAX_VIDEO_BYTES = 50 * 1024 * 1024  # Bot API upload cap

_MD_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def to_telegram_html(text: str) -> str:
    """Escape HTML, then convert markdown [text](url) links to <a> anchors."""
    escaped = html.escape(text, quote=False)
    # the URL inside the escaped text may contain &amp; — unescape it in href
    def _link(m: re.Match) -> str:
        label, url = m.group(1), m.group(2).replace("&amp;", "&")
        return f'<a href="{html.escape(url, quote=True)}">{label}</a>'
    return _MD_LINK.sub(_link, escaped)


def split_chunks(text: str, limit: int = MAX_MESSAGE_LEN) -> list[str]:
    """Split on line boundaries so no chunk exceeds Telegram's message cap."""
    if len(text) <= limit:
        return [text]
    chunks, current = [], ""
    for line in text.split("\n"):
        while len(line) > limit:  # single pathological line
            chunks.append(line[:limit])
            line = line[limit:]
        if len(current) + len(line) + 1 > limit:
            chunks.append(current.rstrip("\n"))
            current = ""
        current += line + "\n"
    if current.strip():
        chunks.append(current.rstrip("\n"))
    return chunks


def _post(method: str, payload: dict, *, token: str | None = None,
          files: dict | None = None) -> dict:
    import requests  # lazy

    token = token or os.environ["TELEGRAM_BOT_TOKEN"]
    resp = requests.post(_API.format(token=token, method=method),
                         data=payload, files=files, timeout=60)
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"telegram {method} failed: {data.get('description', resp.text[:200])}")
    return data["result"]


def send(text: str, *, chat_id: str | None = None,
         token: str | None = None) -> list[int]:
    """Send a brief (splitting if >4096 chars). Returns Telegram message ids."""
    chat_id = chat_id or os.environ["TELEGRAM_CHAT_ID"]
    ids = []
    for chunk in split_chunks(to_telegram_html(text)):
        res = _post("sendMessage", {
            "chat_id": chat_id,
            "text": chunk,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }, token=token)
        ids.append(res["message_id"])
    return ids


def send_video(path: str | Path, *, caption: str = "",
               chat_id: str | None = None, token: str | None = None) -> int:
    """Send a local clip (<=50MB, Bot API cap). Returns the message id."""
    path = Path(path)
    if path.stat().st_size > MAX_VIDEO_BYTES:
        raise ValueError(f"{path.name} exceeds Telegram's 50MB bot upload cap")
    chat_id = chat_id or os.environ["TELEGRAM_CHAT_ID"]
    with path.open("rb") as fh:
        res = _post("sendVideo", {
            "chat_id": chat_id,
            "caption": to_telegram_html(caption)[:1024],
            "parse_mode": "HTML",
        }, files={"video": (path.name, fh)}, token=token)
    return res["message_id"]


if __name__ == "__main__":
    import sys
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    msg = sys.argv[1] if len(sys.argv) > 1 else "✅ telegram_push smoke test — [NP pipeline](https://github.com)"
    print("sent, message ids:", send(msg))
