"""Video clip archiving — save the ±90s around each needle locally.

yt-dlp's --download-sections fetches ONLY the requested time range (it does not
download the whole video), so a clip is a few MB and a few seconds of work.
Runs on the local residential IP, same as the direct caption fetch.

Requirements: yt-dlp (pip) + ffmpeg on PATH. Both are checked up front and a
missing tool degrades to a warning — clip archiving must never break the
pipeline. Internal-research use only: clips stay on local disk, and the brief
keeps linking to the original source.

Files land in data/clips/{needle_id}.mp4 — needle_id is deterministic, so a
clip can always be joined back to its needle without a DB column.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_CLIPS_DIR = Path(__file__).resolve().parents[2] / "data" / "clips"
PRE_SECONDS = 15   # context before the quoted moment
POST_SECONDS = 75  # the quote + following context


def clips_available() -> tuple[bool, str]:
    """(ok, reason). Checks yt-dlp module and ffmpeg binary."""
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        return False, "yt-dlp not installed — pip install yt-dlp"
    if not shutil.which("ffmpeg"):
        return False, "ffmpeg not on PATH — winget install Gyan.FFmpeg"
    return True, ""


def clip_window(timestamp_sec: int, *, pre: int = PRE_SECONDS,
                post: int = POST_SECONDS) -> tuple[int, int]:
    """(start, end) seconds around a needle timestamp, clamped at 0."""
    start = max(0, int(timestamp_sec) - pre)
    return start, int(timestamp_sec) + post


def build_cmd(url: str, needle_id: str, start: int, end: int,
              out_dir: Path) -> list[str]:
    """yt-dlp command for one clip (pure — offline-testable)."""
    return [
        sys.executable, "-m", "yt_dlp",
        "--download-sections", f"*{start}-{end}",
        "--force-keyframes-at-cuts",              # re-encode at cuts: accurate boundaries
        "-f", "bv*[height<=720]+ba/b[height<=720]/b",  # 720p is plenty for a quote clip
        "--merge-output-format", "mp4",
        "--no-playlist",
        "--quiet", "--no-warnings",
        "-o", str(out_dir / f"{needle_id}.%(ext)s"),
        url,
    ]


def download_clip(url: str, timestamp_sec: int | None, needle_id: str, *,
                  out_dir: Path = DEFAULT_CLIPS_DIR,
                  timeout: int = 300) -> Path | None:
    """Save the clip around timestamp_sec. Returns the file path, or None
    (missing tools / no timestamp / download failure — all non-fatal)."""
    if timestamp_sec is None:
        return None
    ok, reason = clips_available()
    if not ok:
        print(f"[clip] skipped: {reason}")
        return None

    out_dir.mkdir(parents=True, exist_ok=True)
    existing = next(iter(out_dir.glob(f"{needle_id}.*")), None)
    if existing:
        return existing  # idempotent re-runs

    start, end = clip_window(timestamp_sec)
    cmd = build_cmd(url, needle_id, start, end, out_dir)
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        print(f"[clip] timeout after {timeout}s: {url}")
        return None
    if res.returncode != 0:
        print(f"[clip] failed ({url}): {(res.stderr or '').strip()[:200]}")
        return None

    path = next(iter(out_dir.glob(f"{needle_id}.*")), None)
    if path:
        print(f"[clip] saved {path.name} ({start}s-{end}s, {path.stat().st_size // 1024} KB)")
    return path
