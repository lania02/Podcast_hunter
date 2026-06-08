"""Deliver a brief to a senior by email via Resend.

One email per recipient (each gets a brief filtered to their subscription). Plain
text — the brief is already human-readable. requests import is lazy.

Env:
  RESEND_API_KEY   Resend API key
  EMAIL_FROM       verified sender, e.g. "NP Founder Signals <signals@np.example>"
"""
from __future__ import annotations

import os

_ENDPOINT = "https://api.resend.com/emails"


def send(to_email: str, subject: str, body_text: str, *,
         api_key: str | None = None, sender: str | None = None) -> str:
    """Send one email. Returns the Resend message id."""
    import requests  # lazy
    api_key = api_key or os.environ["RESEND_API_KEY"]
    sender = sender or os.environ.get("EMAIL_FROM", "NP Founder Signals <onboarding@resend.dev>")

    resp = requests.post(
        _ENDPOINT,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"from": sender, "to": [to_email], "subject": subject, "text": body_text},
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json().get("id", "")
