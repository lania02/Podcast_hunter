"""Appearance discovery via the Podcast Index API — WHITELIST mode.

Instead of searching by person name across all of podcastindex (which pulls in
reaction/commentary shows and mis-attributes the host's words to the guest), we
pull recent episodes ONLY from an approved list of official interview shows
(feedId whitelist), then keep episodes whose title/description names a rostered
guest. This mirrors the YouTube channel-locked discovery path.

Auth = sha1(key + secret + unix_ts) in an Authorization header.
The episode enclosure URL is carried on url + external_id so the ASR step can
transcribe audio directly.
"""

from __future__ import annotations

import hashlib
import os
import time

from .dedup import RawItem

_BASE = "https://api.podcastindex.org/api/1.0"

# Approved official interview shows -> podcastindex feedId.
# Values verified via search/byterm + episodes/byfeedid probes.
# NOTE: BG2 not yet resolved on podcastindex — add its feedId when found.
_WHITELIST: dict[str, str] = {
    "Lex Fridman Podcast": "745287",
    "Dwarkesh Podcast": "1251189",
    "No Priors": "5990363",
    "The Cognitive Revolution": "6011783",
    "Latent Space": "6058902",
    "The Twenty Minute VC (20VC)": "938150",
    "Invest Like the Best": "982387",
    "Acquired": "48166",
    "The a16z Show": "436525",
    # "BG2": "<TODO: resolve via byfeedurl>",
}

# feedId -> show name, for stamping show_name (episodes/byfeedid returns feedTitle=None)
_FEED_TO_NAME: dict[str, str] = {v: k for k, v in _WHITELIST.items()}

# Only keep episodes in these languages (drops CN commentary/reaction shows).
_ALLOWED_LANGS = ("en", "en-us", "en-gb")


def _headers(key: str, secret: str) -> dict:
    ts = str(int(time.time()))
    digest = hashlib.sha1((key + secret + ts).encode()).hexdigest()
    return {
        "X-Auth-Key": key,
        "X-Auth-Date": ts,
        "Authorization": digest,
        "User-Agent": "NP-GuestIntel/0.1",
    }


def _guest_names(guest: dict) -> list[str]:
    """Lowercased name + aliases for matching in episode title/description."""
    names = [guest.get("name", "")]
    aliases = guest.get("aliases")
    if isinstance(aliases, str):
        import json

        try:
            aliases = json.loads(aliases or "[]")
        except ValueError:
            aliases = []
    names += list(aliases or [])
    return [n.lower() for n in names if n]


def discover_for_guest(
    guest: dict,
    *,
    since_days: int = 7,
    key: str | None = None,
    secret: str | None = None,
    max_results: int = 10,
) -> list[RawItem]:
    """Whitelist-mode discovery: pull recent episodes from approved shows only,
    keep those whose title/description names this guest. Signature unchanged so
    guest_pipeline's call site needs no edit.
    """
    import requests  # lazy

    key = key or os.environ["PODCASTINDEX_API_KEY"]
    secret = secret or os.environ["PODCASTINDEX_API_SECRET"]
    cutoff = time.time() - since_days * 86400
    names = _guest_names(guest)
    if not names:
        return []

    # One call, all whitelisted feeds (comma-separated ids supported).
    feed_ids = ",".join(_WHITELIST.values())
    resp = requests.get(
        f"{_BASE}/episodes/byfeedid",
        params={"id": feed_ids, "max": 200},
        headers=_headers(key, secret),
        timeout=30,
    )
    resp.raise_for_status()

    items: list[RawItem] = []
    for ep in resp.json().get("items", []):
        pub = ep.get("datePublished", 0)
        if pub and pub < cutoff:
            continue
        # language guard (double defense against non-EN commentary)
        lang = (ep.get("feedLanguage") or "").lower()
        if lang and not any(lang.startswith(a) for a in _ALLOWED_LANGS):
            continue
        # guest must be named in title or description
        haystack = (
            (ep.get("title") or "") + " " + (ep.get("description") or "")
        ).lower()
        if not any(n in haystack for n in names):
            continue
        fid = str(ep.get("feedId", ""))
        items.append(
            RawItem(
                guest_id=guest["guest_id"],
                show_name=_FEED_TO_NAME.get(fid, ""),
                title=ep.get("title", ""),
                published_date=time.strftime("%Y-%m-%d", time.gmtime(pub))
                if pub
                else None,
                platform="podcastindex",
                external_id=ep.get("enclosureUrl") or str(ep.get("id", "")),
                url=ep.get("enclosureUrl") or ep.get("link", ""),
            )
        )
    return items
