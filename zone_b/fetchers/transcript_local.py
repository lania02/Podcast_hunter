"""Local-IP transcript fetcher — calls a colleague's local proxy server.

Why this exists:
  YouTube blocks caption scraping from cloud datacenter IPs. A residential/office
  IP is not blocked. If this pipeline ever runs somewhere blocked, a machine on a
  clean IP can run `tools/local_transcript_server.py` and the pipeline calls that
  proxy instead of fetching directly.

  Set TRANSCRIPT_PROVIDER=supadata,local to try Supadata first with the local
  proxy as fallback, or vice versa. For a normal local run the default
  `direct,supadata` chain never needs this module.

Env vars:
  TRANSCRIPT_LOCAL_URL   base URL of the local proxy (default http://localhost:8765)
                         e.g. http://192.168.1.42:8765
                         Expose via ngrok/tailscale if the colleague is not on LAN.

The proxy server must implement:
  GET /transcript?url=<encoded_url>&lang=<lang>
  Response: {"segments": [{"start": float, "text": str}, ...]}
  Error:    {"error": "message"} with a non-200 status

See tools/local_transcript_server.py for the reference implementation.

requests import is lazy.
"""
from __future__ import annotations

import os
import urllib.parse

from .transcript_hosted import TranscriptUnavailable

_DEFAULT_LOCAL_URL = "http://localhost:8765"


def fetch(url: str, *, lang: str = "en",
          base_url: str | None = None) -> list[dict]:
    """Return [{'start': float_seconds, 'text': str}, ...] or raise TranscriptUnavailable."""
    import requests  # lazy
    base = (base_url or os.environ.get("TRANSCRIPT_LOCAL_URL", _DEFAULT_LOCAL_URL)).rstrip("/")

    try:
        resp = requests.get(
            f"{base}/transcript",
            params={"url": url, "lang": lang},
            timeout=90,
        )
    except Exception as e:
        raise TranscriptUnavailable(f"local proxy unreachable at {base}: {e}")

    if resp.status_code != 200:
        body = resp.text[:200]
        raise TranscriptUnavailable(f"local proxy {resp.status_code} for {url}: {body}")

    data = resp.json()
    if "error" in data:
        raise TranscriptUnavailable(f"local proxy error for {url}: {data['error']}")

    segments = data.get("segments")
    if not segments:
        raise TranscriptUnavailable(f"local proxy returned no segments for {url}")

    return [{"start": float(s.get("start", 0)), "text": s.get("text", "")}
            for s in segments]


def health_check(base_url: str | None = None) -> bool:
    """Returns True if the local proxy is reachable. Useful for diagnostics."""
    import requests
    base = (base_url or os.environ.get("TRANSCRIPT_LOCAL_URL", _DEFAULT_LOCAL_URL)).rstrip("/")
    try:
        resp = requests.get(f"{base}/health", timeout=5)
        return resp.status_code == 200
    except Exception:
        return False
