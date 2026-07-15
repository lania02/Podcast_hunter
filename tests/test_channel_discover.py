"""Channel discovery / scouting helpers — all offline."""
import json

from zone_b.fetchers import channel_scout, youtube_channels
from zone_b.fetchers.youtube_discover import _iso_duration_seconds


# --- ISO-8601 duration parsing (full-episode filter) -------------------------
def test_duration_hours_minutes_seconds():
    assert _iso_duration_seconds("PT1H23M4S") == 3600 + 23 * 60 + 4


def test_duration_minutes_only():
    assert _iso_duration_seconds("PT19M59S") == 19 * 60 + 59


def test_duration_unparseable_is_none():
    assert _iso_duration_seconds("") is None
    assert _iso_duration_seconds(None) is None
    assert _iso_duration_seconds("P1D") is None  # day-granularity: not a video


# --- scout heuristic ----------------------------------------------------------
def test_heuristic_flags_tech_podcast():
    is_pod, is_tech, sector = channel_scout.heuristic_check(
        "The AI Podcast", "Weekly interviews with founders building AI startups.")
    assert is_pod and is_tech and sector == "ai"


def test_heuristic_rejects_cooking_vlog():
    is_pod, is_tech, _ = channel_scout.heuristic_check(
        "Maria's Kitchen", "Easy weeknight recipes and baking tips.")
    assert not is_tech
    assert not is_pod


def test_heuristic_sector_defense():
    _, _, sector = channel_scout.heuristic_check(
        "Frontline Podcast", "Conversations on defense and national security tech.")
    assert sector == "defense_aero"


# --- approved_channels.json merge into the whitelist --------------------------
def test_scouted_approved_channels_merge(tmp_path, monkeypatch):
    path = tmp_path / "approved_channels.json"
    path.write_text(json.dumps({"channels": [
        {"handle": "@newpod", "channel_id": "UCnew", "sector": "ai", "status": "approved"},
        {"handle": "@pendingpod", "channel_id": "UCpend", "sector": "ai", "status": "pending"},
        {"handle": "@badpod", "channel_id": "UCbad", "sector": "ai", "status": "rejected"},
    ]}), encoding="utf-8")
    monkeypatch.setenv("YT_APPROVED_CHANNELS", str(path))

    handles = youtube_channels.approved_handles()
    assert "@newpod" in handles          # approved -> merged
    assert "@pendingpod" not in handles  # pending -> excluded
    assert "@badpod" not in handles      # rejected -> excluded
    assert "@lexfridman" in handles      # curated seed list still there


def test_missing_scout_file_is_harmless(monkeypatch):
    monkeypatch.setenv("YT_APPROVED_CHANNELS", "does/not/exist.json")
    assert "@lexfridman" in youtube_channels.approved_handles()


# --- merge_save keeps human decisions ------------------------------------------
def test_merge_save_preserves_existing_status(tmp_path):
    path = tmp_path / "approved_channels.json"
    path.write_text(json.dumps({"channels": [
        {"handle": "@x", "channel_id": "UC1", "subs": 10, "status": "approved",
         "sector": "ai", "scouted_at": "2026-01-01"},
    ]}), encoding="utf-8")

    new, existing = channel_scout.merge_save([
        {"handle": "@x", "channel_id": "UC1", "subs": 999, "status": "rejected",
         "sector": "other", "title": "t", "reason": "", "about_excerpt": "",
         "scouted_at": "2026-07-15"},
        {"handle": "@y", "channel_id": "UC2", "subs": 5, "status": "pending",
         "sector": "ai", "title": "t2", "reason": "", "about_excerpt": "",
         "scouted_at": "2026-07-15"},
    ], path)

    assert (new, existing) == (1, 1)
    data = json.loads(path.read_text(encoding="utf-8"))
    by_id = {c["channel_id"]: c for c in data["channels"]}
    assert by_id["UC1"]["status"] == "approved"  # human decision NOT overwritten
    assert by_id["UC1"]["subs"] == 999           # stats refreshed
    assert by_id["UC2"]["status"] == "pending"   # new row added
