"""Pluggable transcript provider — selects backend at runtime via env var.

Set TRANSCRIPT_PROVIDER to switch backends without touching any other code.

  TRANSCRIPT_PROVIDER=supadata     (default) — call Supadata hosted API
  TRANSCRIPT_PROVIDER=local        — call a colleague's local proxy server
  TRANSCRIPT_PROVIDER=local,supadata  — try local first, fall back to Supadata
  TRANSCRIPT_PROVIDER=supadata,local  — try Supadata first, fall back to local

The canonical exception is TranscriptUnavailable — all backends raise it,
so the caller never needs to know which provider was used.

Env vars consumed here (none are mandatory if defaults suffice):
  TRANSCRIPT_PROVIDER         comma-separated priority list, default "supadata"
  TRANSCRIPT_LOCAL_URL        base URL of the local proxy, default http://localhost:8765
"""
from __future__ import annotations

import os

from .transcript_hosted import fetch as _supadata_fetch, TranscriptUnavailable


def _local_fetch(url: str, *, lang: str = "en") -> list[dict]:
    from .transcript_local import fetch as _loc_fetch
    return _loc_fetch(url, lang=lang)


_BACKENDS: dict[str, callable] = {
    "supadata": _supadata_fetch,
    "local": _local_fetch,
}


def fetch(url: str, *, lang: str = "en") -> list[dict]:
    """Fetch a transcript using the configured provider chain.

    Returns [{'start': float_seconds, 'text': str}, ...].
    Raises TranscriptUnavailable if every provider in the chain fails.
    """
    raw = os.environ.get("TRANSCRIPT_PROVIDER", "supadata")
    providers = [p.strip() for p in raw.split(",") if p.strip()]
    if not providers:
        providers = ["supadata"]

    errors: list[str] = []
    for name in providers:
        fn = _BACKENDS.get(name)
        if fn is None:
            errors.append(f"{name}: unknown provider (check TRANSCRIPT_PROVIDER)")
            continue
        try:
            segments = fn(url, lang=lang) if name == "supadata" else _local_fetch(url, lang=lang)
            print(f"[transcript] provider={name} url={url[:60]}")
            return segments
        except TranscriptUnavailable as e:
            errors.append(f"{name}: {e}")
            print(f"[transcript] {name} failed, trying next — {e}")
        except Exception as e:
            errors.append(f"{name}: unexpected error — {e}")
            print(f"[transcript] {name} error — {e}")

    raise TranscriptUnavailable(
        f"all transcript providers failed for {url}: " + " | ".join(errors)
    )
