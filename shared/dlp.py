"""DLP — last gate before any payload leaves for an external API (NP rule #2).

This module's guests are public figures, so the *normal* payload is safe. The
gate exists anyway, as a habit and a backstop: if a prompt is ever mis-wired to
splice in client / demand context, this aborts the call rather than leaking it.

The denylist of client identifiers is loaded from a local, gitignored file
(default: data/client_denylist.txt, one identifier per line). It never ships in
the repo and is the only client-derived data this module is aware of.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

_DENYLIST_PATH = os.environ.get(
    "DLP_DENYLIST_PATH",
    str(Path(__file__).resolve().parent.parent / "data" / "client_denylist.txt"),
)


class DLPViolation(Exception):
    """Raised when an outbound payload appears to contain client identity."""


def _load_denylist(path: str = _DENYLIST_PATH) -> list[str]:
    p = Path(path)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        term = line.strip()
        if term and not term.startswith("#"):
            out.append(term.lower())
    return out


# Generic identity patterns that should never appear in an outbound transcript
# payload (a transcript snippet has no business carrying an email or phone).
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# Phone regex is intentionally specific: requires real phone formatting (dashes,
# parentheses, or international + prefix) to avoid false-positives on the large
# numbers / timestamps that naturally appear in podcast transcripts.
_PHONE = re.compile(
    r"(?<!\d)"
    r"(?:"
    r"\+\d{1,3}[\s\-]\(?\d{1,4}\)?[\s\-]\d{3,4}[\s\-]\d{3,4}"  # international: +1 415 555 0199
    r"|"
    r"\(?\d{3}\)?[\s\-.]\d{3}[\s\-.]\d{4}"  # US/CA: (415) 555-0199 or 415-555-0199
    r")"
    r"(?!\d)"
)


def assert_clean(payload: str, *, denylist: list[str] | None = None) -> None:
    """Abort (raise DLPViolation) if `payload` looks like it carries client identity.

    Call this immediately before every external API request that includes
    free text we assembled.
    """
    terms = denylist if denylist is not None else _load_denylist()
    low = payload.lower()
    for term in terms:
        if term and term in low:
            raise DLPViolation(f"payload contains denylisted client identifier: {term!r}")
    if _EMAIL.search(payload):
        raise DLPViolation("payload contains an email address")
    if _PHONE.search(payload):
        raise DLPViolation("payload contains a phone-number-like string")


def is_clean(payload: str, *, denylist: list[str] | None = None) -> bool:
    try:
        assert_clean(payload, denylist=denylist)
        return True
    except DLPViolation:
        return False
