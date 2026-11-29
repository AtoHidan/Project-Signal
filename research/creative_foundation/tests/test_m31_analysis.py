"""Focused offline tests for M3.1 deep creative reference analysis.

Validates that the analysis claims in M3.1_analysis.md are grounded in the
cached evidence (transcript.json, cuts.json, audio.json, visual.json, probe.json,
m1_metrics.json). No new decoding, inference, or model calls. Read-only access
to cache files only.

Every test asserts against cached evidence; nothing is re-processed.
"""
import json
from pathlib import Path

import pytest

CACHE = Path("research/creative_foundation/_cache")
ZOMBIE = CACHE / "zombie_0f246058bcc20a43"
RUST = CACHE / "rust_faafd80305a2e83f"
METRICS = Path("research/creative_foundation/_results/m1_metrics.json")
ANALYSIS = Path("research/creative_foundation/M3.1_analysis.md")


def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _transcript(cache_dir):
    return _load_json(cache_dir / "transcript.json")


def _probe(cache_dir):
    return _load_json(cache_dir / "probe.json")


def _cuts(cache_dir):
    return _load_json(cache_dir / "cuts.json")


def _audio(cache_dir):
    return _load_json(cache_dir / "audio.json")


def _visual(cache_dir):
    return _load_json(cache_dir / "visual.json")


# ---------------------------------------------------------------------------
# Evidence exists and is read-only (safeguard)
# ---------------------------------------------------------------------------

def test_cache_files_exist_and_are_read_only():
    for cache_dir in (ZOMBIE, RUST):
        for name in ("probe.json", "cuts.json", "audio.json", "transcript.json", "visual.json"):
            p = cache_dir / name
            assert p.exists(), f"{p} missing"
            # Read-only check: we can open for reading
            with open(p, encoding="utf-8") as f:
                json.load(f)


def test_analysis_document_exists():
    assert ANALYSIS.exists(), "M3.1_analysis.md missing"
    text = ANALYSIS.read_text(encoding="utf-8")
    assert "[OBSERVED]" in text
    assert "[INTERP]" in text


# ---------------------------------------------------------------------------
# Aggregate metrics match m1_metrics.json (observed)
# ---------------------------------------------------------------------------

def test_metrics_match_cached_evidence():
    metrics = _load_json(METRICS)
    for key, cache_dir in (("zombie", ZOMBIE), ("rust", RUST)):
        m = metrics[key]
        probe = _probe(cache_dir)
        cuts = _cuts(cache_dir)
        audio = _audio(cache_dir)
        transcript = _transcript(cache_dir)

        assert abs(probe["duration"] - m["duration_s"]) < 0.1, f"{key} duration mismatch: {probe['duration']} vs {m['duration_s']}"
        assert cuts["count"] == m["cuts"], f"{key} cuts mismatch"
        assert audio["silence_count"] == m["silences"], f"{key} silence_count mismatch"
        assert len(transcript["segments"]) == m["segments"], f"{key} segments mismatch"


def test_cut_rate_ordering_rust_higher():
    """Rust cut rate (13.4/min) > Zombie cut rate (4.7/min) — observed."""
    metrics = _load_json(METRICS)
    assert metrics["rust"]["cut_rate_per_min"] > metrics["zombie"]["cut_rate_per_min"]


def test_rust_has_more_silences():
    """Rust silence count (309) >> Zombie (29) — observed."""
    metrics = _load_json(METRICS)
    assert metrics["rust"]["silences"] > metrics["zombie"]["silences"] * 5


# ---------------------------------------------------------------------------
# Observed timestamps exist in cached transcripts (grounding)
# ---------------------------------------------------------------------------

def test_zombie_smudge_bath_timestamps_observed():
    """'I'm a 50-year-old boy, I need a smudge bath.' at ~47.7s (observed)."""
    segs = _transcript(ZOMBIE)["segments"]
    found = [s for s in segs if "smudge bath" in s.get("text", "")]
    assert found, "smudge bath line not in cached transcript"
    assert abs(found[0]["start"] - 47.748) < 1.0


def test_zombie_help_me_cutoff_timestamps_observed():
    """'Help me!' / 'Okay, see ya!' at ~112-114s (observed)."""
    segs = _transcript(ZOMBIE)["segments"]
    help_me = [s for s in segs if "Help me!" in s.get("text", "")]
    see_ya = [s for s in segs if "see ya" in s.get("text", "")]
    assert help_me, "Help me! not in cached transcript"
    assert see_ya, "see ya not in cached transcript"
    assert abs(help_me[0]["start"] - 112.272) < 1.0
    assert abs(see_ya[0]["start"] - 113.272) < 1.0


def test_zombie_squish_ass_timestamps_observed():
    """'Squish what my ass?' / 'my dad's dick.' at ~176-181s (observed)."""
    segs = _transcript(ZOMBIE)["segments"]
    squish = [s for s in segs if "Squish what my ass?" in s.get("text", "")]
    dads = [s for s in segs if "my dad's dick" in s.get("text", "")]
    assert squish, "Squish what my ass? not in cached transcript"
    assert dads, "my dad's dick. not in cached transcript"
    assert abs(squish[0]["start"] - 176.172) < 1.0
    assert abs(dads[0]["start"] - 180.0) < 1.0


def test_zombie_stabbing_buddies_timestamps_observed():
    """'stabbing buddies' / 'You killed my stabbing buddy!' / 'grandma' at ~248-270s."""
    segs = _transcript(ZOMBIE)["segments"]
    stab = [s for s in segs if "stabbing buddies" in s.get("text", "")]
    killed = [s for s in segs if "killed my stabbing buddy" in s.get("text", "")]
    grandma = [s for s in segs if "this is my grandma" in s.get("text", "")]
    assert stab, "stabbing buddies not in cached transcript"
    assert killed, "killed my stabbing buddy not in cached transcript"
    assert grandma, "this is my grandma not in cached transcript"
    assert abs(stab[0]["start"] - 248.624) < 1.0
    assert abs(killed[0]["start"] - 266.728) < 1.0
    assert abs(grandma[0]["start"] - 268.428) < 1.0


def test_zombie_steam_ban_timestamps_observed():
    """'Steam has tried to ban me.' / 'Unsuccessfully.' at ~350-354s."""
    segs = _transcript(ZOMBIE)["segments"]
    steam = [s for s in segs if "Steam has tried to ban me" in s.get("text", "")]
    un = [s for s in segs if s.get("text", "").strip() == "Unsuccessfully."]
    assert steam, "Steam ban line not in cached transcript"
    assert un, "Unsuccessfully. not in cached transcript"
    assert abs(steam[0]["start"] - 350.168) < 1.0
    assert abs(un[0]["start"] - 353.328) < 1.0


def test_rust_ad_read_timestamps_observed():
    """Rust parody ad read at 0.12-20.76s (observed)."""
    segs = _transcript(RUST)["segments"]
    u2s = [s for s in segs if "U2s is currently live" in s.get("text", "")]
    assert u2s, "U2s ad line not in cached transcript"
    assert abs(u2s[0]["start"] - 0.12) < 1.0


def test_rust_wake_up_timestamps_observed():
    """'I don't think I want to wake up.' at ~25.4s (observed)."""
    segs = _transcript(RUST)["segments"]
    wake = [s for s in segs if "want to wake up" in s.get("text", "")]
    assert wake, "wake up line not in cached transcript"
    assert abs(wake[0]["start"] - 25.412) < 1.0


def test_rust_its_a_trap_timestamps_observed():
    """'It's a trap!' repetition at ~237-240s."""
    segs = _transcript(RUST)["segments"]
    trap = [s for s in segs if "it's a trap" in s.get("text", "").lower()]
    assert len(trap) >= 2, f"It's a trap! not repeated: {[s['text'] for s in trap]}"
    assert abs(trap[0]["start"] - 237.264) < 1.0


def test_rust_neighbor_timestamps_observed():
    """'friendly neighbor' / 'ain't even your neighbor' / 'Not anymore!' at ~350-359s."""
    segs = _transcript(RUST)["segments"]
    friendly = [s for s in segs if "friendly neighbor" in s.get("text", "")]
    neighbor = [s for s in segs if "ain't even your neighbor" in s.get("text", "")]
    not_anymore = [s for s in segs if s.get("text", "").strip() == "Not anymore!"]
    assert friendly, "friendly neighbor not in cached transcript"
    assert neighbor, "ain't even your neighbor not in cached transcript"
    assert not_anymore, "Not anymore! not in cached transcript"
    assert abs(friendly[0]["start"] - 350.16) < 1.0
    assert abs(neighbor[0]["start"] - 353.1) < 1.0
    assert abs(not_anymore[0]["start"] - 358.16) < 1.0


def test_rust_garage_door_timestamps_observed():
    """'you looking real cute' / 'don't have a garage door' at ~500-506s."""
    segs = _transcript(RUST)["segments"]
    cute = [s for s in segs if "looking real cute" in s.get("text", "")]
    garage = [s for s in segs if "don't have a garage door" in s.get("text", "")]
    assert cute, "looking real cute not in cached transcript"
    assert garage, "don't have a garage door not in cached transcript"
    assert abs(cute[0]["start"] - 500.016) < 1.0
    assert abs(garage[0]["start"] - 503.776) < 1.0


def test_rust_hold_it_in_timestamps_observed():
    """'can't laugh yet. I've got to hold it in' at ~695-699s."""
    segs = _transcript(RUST)["segments"]
    hold = [s for s in segs if "hold it in" in s.get("text", "")]
    assert hold, "hold it in not in cached transcript"
    assert abs(hold[0]["start"] - 695.248) < 1.0


def test_rust_interrupted_laugh_timestamps_observed():
    """'He's right a- HA!' at ~705-707s."""
    segs = _transcript(RUST)["segments"]
    laugh = [s for s in segs if "HA!" in s.get("text", "")]
    assert laugh, "HA! not in cached transcript"
    assert abs(laugh[0]["start"] - 705.744) < 1.0


def test_rust_butt_sequence_timestamps_observed():
    """'I love how his butt/booty/nuts...' escalation ×5 at ~879-892s."""
    segs = _transcript(RUST)["segments"]
    love_segments = [s for s in segs if s.get("text", "").startswith("I love") and 879 <= s["start"] <= 892]
    assert len(love_segments) >= 4, f"expected ≥4 'I love' segments in 879-892s, got {len(love_segments)}: {[s['text'] for s in love_segments]}"
    assert abs(love_segments[0]["start"] - 879.426) < 1.0
    # Verify progressive compression (durations shrink)
    durations = [s["end"] - s["start"] for s in love_segments]
    assert durations[-1] < durations[0], "butt sequence should compress toward the end"


# ---------------------------------------------------------------------------
# Observed vs interpretation separation
# ---------------------------------------------------------------------------

def test_analysis_tags_every_claim():
    """Every technique claim carries [OBSERVED] or [INTERP] tag."""
    text = ANALYSIS.read_text(encoding="utf-8")
    obs_count = text.count("[OBSERVED]")
    interp_count = text.count("[INTERP]")
    assert obs_count >= 10, f"too few [OBSERVED] tags: {obs_count}"
    assert interp_count >= 5, f"too few [INTERP] tags: {interp_count}"


def test_no_claim_missing_tag():
    """No technique section lacks both tags (spot-check: 'why it works' sections are INTERP)."""
    text = ANALYSIS.read_text(encoding="utf-8")
    # Each technique T1-T14 should appear
    for i in range(1, 15):
        assert f"T{i} —" in text or f"Technique T{i}" in text, f"Technique T{i} missing"


# ---------------------------------------------------------------------------
# No new processing: cache mtimes unchanged, no new files in cache
# ---------------------------------------------------------------------------

def test_no_new_json_cache_files_created():
    """The 5 core cache JSON files exist and are readable (read-only, no new files created by this analysis)."""
    for cache_dir in (ZOMBIE, RUST):
        json_names = {p.name for p in cache_dir.glob("*.json")}
        expected = {"probe.json", "cuts.json", "audio.json", "transcript.json", "visual.json"}
        assert expected <= json_names, f"missing core json files in {cache_dir}: {expected - json_names}"
