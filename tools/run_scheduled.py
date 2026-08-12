"""Production entry point for a Railway cron job.

The schema is initialized on every run, while seed files only populate empty
configuration tables. Delivery is opt-in so local container smoke tests cannot
accidentally message recipients.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from data.init_db import main as init_db
from guest_pipeline import run_live


def _flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def main() -> None:
    load_dotenv(ROOT / ".env")
    init_db(seed_if_empty=True)

    guest_ids = [
        value.strip()
        for value in os.environ.get("GUEST_IDS", "").split(",")
        if value.strip()
    ] or None
    since_days = int(os.environ.get("SINCE_DAYS", "1"))
    max_appearances = int(os.environ.get("MAX_APPEARANCES", "0"))
    send_email = _flag("SEND_EMAIL")
    send_telegram = _flag("SEND_TELEGRAM")

    print(
        "[scheduled] "
        f"since={since_days}d guests={guest_ids or 'all'} max={max_appearances or 'all'} "
        f"telegram={send_telegram} email={send_email}"
    )
    run_live(
        guest_ids,
        since_days,
        send_email,
        max_appearances=max_appearances,
        clips=_flag("ENABLE_CLIPS"),
        telegram=send_telegram,
        keyword_search=_flag("ENABLE_KEYWORD_SEARCH"),
    )


if __name__ == "__main__":
    main()
