"""Print the chat_id(s) your bot can see — run AFTER messaging the bot once.

Steps:
  1. In Telegram, open your new bot (or add it to a group) and send any message
     (e.g. "hi"). For groups: disable the bot's privacy mode via @BotFather
     (/setprivacy -> Disable) or make it an admin, so it can see messages.
  2. python tools/telegram_get_chat_id.py
  3. Put the printed id in .env as TELEGRAM_CHAT_ID.

Group ids are negative numbers — that's normal, copy them as-is.
"""
from __future__ import annotations

import os
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

token = os.environ.get("TELEGRAM_BOT_TOKEN")
if not token:
    raise SystemExit("Set TELEGRAM_BOT_TOKEN in .env first (get it from @BotFather).")

resp = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=30)
data = resp.json()
if not data.get("ok"):
    raise SystemExit(f"getUpdates failed: {data.get('description')}")

seen: dict[int, str] = {}
for upd in data.get("result", []):
    msg = upd.get("message") or upd.get("channel_post") or {}
    chat = msg.get("chat") or {}
    if "id" in chat:
        name = chat.get("title") or chat.get("username") or chat.get("first_name") or "?"
        seen[chat["id"]] = f"{chat.get('type', '?')}: {name}"

if not seen:
    print("No chats found yet — send your bot a message first, then re-run.")
else:
    print("Chats the bot can see (use the id as TELEGRAM_CHAT_ID):\n")
    for cid, desc in seen.items():
        print(f"  TELEGRAM_CHAT_ID={cid}    ({desc})")
