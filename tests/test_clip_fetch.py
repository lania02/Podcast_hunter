"""Clip archiving helpers — pure logic only (no network, no ffmpeg)."""
from pathlib import Path

from zone_b.fetchers import clip_fetch


def test_clip_window_default():
    assert clip_fetch.clip_window(100) == (85, 175)


def test_clip_window_clamps_at_zero():
    assert clip_fetch.clip_window(5) == (0, 80)


def test_build_cmd_sections_and_output():
    cmd = clip_fetch.build_cmd(
        "https://www.youtube.com/watch?v=abc", "nd_123", 85, 175, Path("clips"))
    assert "--download-sections" in cmd
    assert "*85-175" in cmd
    assert cmd[-1] == "https://www.youtube.com/watch?v=abc"
    assert any("nd_123" in c for c in cmd)


def test_download_clip_none_without_timestamp(tmp_path):
    assert clip_fetch.download_clip("https://x", None, "nd_1", out_dir=tmp_path) is None


def test_download_clip_idempotent(tmp_path):
    existing = tmp_path / "nd_1.mp4"
    existing.write_bytes(b"fake")
    got = clip_fetch.download_clip("https://x", 100, "nd_1", out_dir=tmp_path)
    assert got == existing  # already archived -> no re-download attempted
