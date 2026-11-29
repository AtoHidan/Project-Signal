"""Focused offline tests for reference mechanisms (E1-E8).

Validates each engineered rule against verified cached evidence from both
Stimpee reference videos (zombie + rust). Read-only access to cache files;
no new decoding, inference, or model calls.

Every rule must:
- Fire on its verified timestamped example
- NOT fire on non-matching evidence (no false positives)
- Tag provenance source='engineered' with correct technique id
- Emit candidates (not mandates) - model retains veto
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research.phase4_benchmark import reference_mechanisms as rm
from research.phase4_benchmark import creative_profile as cp


def _profile():
    return cp.load_profile()


def _zombie_evidence():
    """Build evidence dict from cached zombie transcript + cuts + audio."""
    cache = Path("research/creative_foundation/_cache/zombie_0f246058bcc20a43")
    transcript = json.loads((cache / "transcript.json").read_text(encoding="utf-8"))
    cuts = json.loads((cache / "cuts.json").read_text(encoding="utf-8"))
    audio = json.loads((cache / "audio.json").read_text(encoding="utf-8"))
    probe = json.loads((cache / "probe.json").read_text(encoding="utf-8"))

    segments = [{"start": s["start"], "end": s["end"], "text": s.get("text", ""),
                 "confidence": s.get("confidence", 0.5)} for s in transcript["segments"]]
    audio_rms = [{"time": a["t"], "rms": a["rms_db"]} for a in audio.get("rms_env", [])
                 if a.get("rms_db") is not None]
    cut_list = [{"start": t, "end": t} for t in cuts["scene_times"]]

    return {
        "duration": probe["duration"],
        "segments": segments,
        "audio_rms": audio_rms,
        "cuts": cut_list,
        "features": [],
        "visual_events": [],
    }


def _rust_evidence():
    """Build evidence dict from cached rust transcript + cuts + audio."""
    cache = Path("research/creative_foundation/_cache/rust_faafd80305a2e83f")
    transcript = json.loads((cache / "transcript.json").read_text(encoding="utf-8"))
    cuts = json.loads((cache / "cuts.json").read_text(encoding="utf-8"))
    audio = json.loads((cache / "audio.json").read_text(encoding="utf-8"))
    probe = json.loads((cache / "probe.json").read_text(encoding="utf-8"))

    segments = [{"start": s["start"], "end": s["end"], "text": s.get("text", ""),
                 "confidence": s.get("confidence", 0.5)} for s in transcript["segments"]]
    audio_rms = [{"time": a["t"], "rms": a["rms_db"]} for a in audio.get("rms_env", [])
                 if a.get("rms_db") is not None]
    cut_list = [{"start": t, "end": t} for t in cuts["scene_times"]]

    return {
        "duration": probe["duration"],
        "segments": segments,
        "audio_rms": audio_rms,
        "cuts": cut_list,
        "features": [],
        "visual_events": [],
    }


# ---------------------------------------------------------------------------
# E1 — Cut on absurdity
# ---------------------------------------------------------------------------

def test_e1_cut_on_absurdity_rust_butt():
    """Rust cut at 879.417s = start of absurdist butt segment (879.426s)."""
    profile = _profile()
    evidence = _rust_evidence()
    moments = rm._e1_cut_on_absurdity(evidence, profile)
    absurd = [m for m in moments if m["technique"] == "cut_on_absurdity"
              and abs(m["start"] - 879.426) < 0.1]
    assert absurd, "E1 should fire on Rust absurdist butt segment at 879.426s"
    assert absurd[0]["source"] == "engineered"
    assert absurd[0]["type"] == "payoff"


def test_e1_cut_on_absurdity_zombie_lizard_not_e1():
    """Zombie lizard segment is 4.76s (>3.0s E1 threshold); E1 correctly does NOT fire.
    The 502s cut cluster is E2 chaos-cutting territory (RMS surge + absurdist content)."""
    profile = _profile()
    evidence = _zombie_evidence()
    moments = rm._e1_cut_on_absurdity(evidence, profile)
    lizard = [m for m in moments if m["technique"] == "cut_on_absurdity"
              and 501.0 <= m["start"] <= 503.0]
    assert not lizard, "E1 should NOT fire on 4.76s lizard segment (above 3.0s threshold); E2 handles it"


def test_e2_chaos_cutting_zombie_lizard_cluster():
    """Zombie cuts at 501.817-502.917s (4 cuts in 1.1s) during absurdist lizard confession."""
    profile = _profile()
    evidence = _zombie_evidence()
    edits = rm._e2_chaos_cutting(evidence, profile, 0.0, 900.0)
    chaos = [e for e in edits if e["technique"] == "chaos_cutting"
             and 500.0 <= e["start"] <= 503.0]
    assert chaos, "E2 should fire on Zombie lizard cut cluster at ~502s"
    assert chaos[0]["source"] == "engineered"


def test_e1_no_false_positive_on_normal_dialogue():
    """Normal non-absurdist dialogue should not trigger E1."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 12.0, "text": "Hello, how are you today?", "confidence": 0.9},
            {"start": 12.0, "end": 14.0, "text": "I am doing well, thank you.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = rm._e1_cut_on_absurdity(evidence, profile)
    assert not moments, "E1 should not fire on normal dialogue"


def test_e1_edits_produce_valid_spans():
    """E1 edit decisions should have valid span fields."""
    profile = _profile()
    evidence = _rust_evidence()
    edits = rm._e1_cut_on_absurdity_edits(evidence, profile, 0.0, 900.0)
    for e in edits:
        assert e["end"] - e["start"] >= 0.1
        assert e["speed"] == 1.0
        assert e["replay"] is False
        assert 1.0 <= e["zoom"] <= 1.12
        assert e["source"] == "engineered"
        assert e["technique"] == "cut_on_absurdity"


# ---------------------------------------------------------------------------
# E2 — Chaos cutting during emotional peaks
# ---------------------------------------------------------------------------

def test_e2_chaos_cutting_rust_emotional_breakdown():
    """Rust cuts at 608.683s & 608.767s during emotional breakdown."""
    profile = _profile()
    evidence = _rust_evidence()
    edits = rm._e2_chaos_cutting(evidence, profile, 0.0, 900.0)
    chaos = [e for e in edits if e["technique"] == "chaos_cutting"
             and 608.0 <= e["start"] <= 609.0]
    assert chaos, "E2 should fire on Rust emotional breakdown at ~608.7s"
    assert chaos[0]["source"] == "engineered"


def test_e2_no_false_positive_on_quiet_audio():
    """Quiet audio without emotional dialogue should not trigger E2."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 12.0, "text": "Hello, how are you?", "confidence": 0.9},
        ],
        "audio_rms": [{"time": 10.0, "rms": -25.0}, {"time": 11.0, "rms": -24.0},
                      {"time": 12.0, "rms": -25.0}],
        "cuts": [], "features": [], "visual_events": [],
    }
    edits = rm._e2_chaos_cutting(evidence, profile, 0.0, 60.0)
    assert not edits, "E2 should not fire on quiet audio without emotional dialogue"


# ---------------------------------------------------------------------------
# E3 — Frame-establish-before-setup (suppression rule)
# ---------------------------------------------------------------------------

def test_e3_frame_establish_zombie_steam_ban():
    """Zombie cut at 349.533s → setup at 350.168s (0.63s gap)."""
    profile = _profile()
    evidence = _zombie_evidence()
    moments = []
    rm._e3_frame_establish_before_setup(moments, evidence, profile, 0.0, 900.0)
    setup_windows = evidence.get("_setup_windows", [])
    steam_setup = [w for w in setup_windows if 349.0 <= w["start"] <= 351.0]
    assert steam_setup, "E3 should mark Steam ban setup as a protected window"


def test_e3_suppression_prevents_cut_during_setup():
    """E3 marks setup windows; cuts within them should be suppressed."""
    profile = _profile()
    evidence = _zombie_evidence()
    moments = []
    rm._e3_frame_establish_before_setup(moments, evidence, profile, 0.0, 900.0)
    setup_windows = evidence.get("_setup_windows", [])
    # Verify the suppression check function works
    for w in setup_windows:
        assert rm._is_in_setup_window(w["start"] + 0.5, setup_windows)
        assert not rm._is_in_setup_window(w["end"] + 5.0, setup_windows)


# ---------------------------------------------------------------------------
# E4 — Dialogue-led pacing (suppress cuts during banter)
# ---------------------------------------------------------------------------

def test_e4_dialogue_led_pacing_zombie_banter():
    """Zombie NO cuts 15.767-98.333s (82s continuous banter)."""
    profile = _profile()
    evidence = _zombie_evidence()
    moments = rm._e4_dialogue_led_pacing(evidence, profile)
    banter = [m for m in moments if m["technique"] == "dialogue_led_pacing"
              and m["start"] >= 15.0 and m["end"] <= 100.0]
    assert banter, "E4 should detect Zombie banter span 15.767-98.333s"
    assert banter[0]["source"] == "engineered"


def test_e4_no_banter_on_sparse_dialogue():
    """Sparse dialogue (few segments, low question ratio) should not trigger E4."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 0.0, "end": 5.0, "text": "Hello there.", "confidence": 0.9},
            {"start": 30.0, "end": 35.0, "text": "Goodbye.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = rm._e4_dialogue_led_pacing(evidence, profile)
    assert not moments, "E4 should not fire on sparse dialogue"


# ---------------------------------------------------------------------------
# E5 — Reaction window
# ---------------------------------------------------------------------------

def test_e5_reaction_window_zombie_squish():
    """Zombie "Squish what my ass?" (176.172s) → "my dad's dick." (180.0s)."""
    profile = _profile()
    evidence = _zombie_evidence()
    moments = rm._e5_reaction_window(evidence, profile)
    reaction = [m for m in moments if m["technique"] == "reaction_window"
                and 176.0 <= m["start"] <= 181.0]
    assert reaction, "E5 should fire on Zombie reaction window at ~176-181s"
    assert reaction[0]["source"] == "engineered"
    assert reaction[0]["type"] == "payoff"


def test_e5_no_reaction_on_normal_dialogue():
    """Normal Q&A without confusion → absurdist should not trigger E5."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 12.0, "text": "What time is it?", "confidence": 0.9},
            {"start": 12.5, "end": 14.5, "text": "It is noon.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = rm._e5_reaction_window(evidence, profile)
    assert not moments, "E5 should not fire on normal Q&A"


# ---------------------------------------------------------------------------
# E6 — Cut-density escalation
# ---------------------------------------------------------------------------

def test_e6_cut_density_escalation_compressed_frames():
    """Progressively compressed 'I love' frames trigger E6."""
    profile = _profile()
    evidence = {
        "duration": 20.0,
        "segments": [
            {"start": 0.0, "end": 3.0, "text": "I love when his butt fills my hands.", "confidence": 0.9},
            {"start": 3.5, "end": 5.5, "text": "I love how the nuts swing.", "confidence": 0.9},
            {"start": 6.0, "end": 7.5, "text": "I love how his booty takes my screen.", "confidence": 0.9},
            {"start": 8.0, "end": 9.0, "text": "I love his peach-shaped booty.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    edits = rm._e6_cut_density_escalation(evidence, profile)
    escalation = [e for e in edits if e["technique"] == "cut_density_escalation"]
    assert escalation, "E6 should detect progressively compressed frame sequence"
    assert escalation[0]["source"] == "engineered"


def test_e6_no_escalation_on_non_compressed_frames():
    """Frames without progressive compression should not trigger E6."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 0.0, "end": 5.0, "text": "I love cats.", "confidence": 0.9},
            {"start": 6.0, "end": 11.0, "text": "I love dogs.", "confidence": 0.9},
            {"start": 12.0, "end": 17.0, "text": "I love birds.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    edits = rm._e6_cut_density_escalation(evidence, profile)
    assert not edits, "E6 should not fire on non-compressed frame durations"


# ---------------------------------------------------------------------------
# E7 — Silence buffer after format violation
# ---------------------------------------------------------------------------

def test_e7_silence_buffer_rust_ad_read():
    """Rust ad read ends 20.76s → gap → gameplay 25.412s."""
    profile = _profile()
    evidence = _rust_evidence()
    edits = rm._e7_silence_buffer_after_violation(evidence, profile, 0.0, 900.0)
    buffer = [e for e in edits if e["technique"] == "silence_buffer_after_violation"]
    assert buffer, "E7 should detect Rust ad-read silence buffer need"
    assert buffer[0]["source"] == "engineered"
    assert buffer[0]["audio_intent"] == "silence_buffer"


def test_e7_no_buffer_on_normal_start():
    """Normal gameplay start (not format violation) should not trigger E7."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 0.0, "end": 3.0, "text": "Let's play the game.", "confidence": 0.9},
            {"start": 5.0, "end": 8.0, "text": "Here we go.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    edits = rm._e7_silence_buffer_after_violation(evidence, profile, 0.0, 60.0)
    assert not edits, "E7 should not fire on normal gameplay start"


# ---------------------------------------------------------------------------
# E8 — Emotional release into absurdity
# ---------------------------------------------------------------------------

def test_e8_emotional_release_rust_shout():
    """Rust shout "I'M SORRY, WILDNESS!" (877.384s) → absurdist butt (879.426s)."""
    profile = _profile()
    evidence = _rust_evidence()
    moments = rm._e8_emotional_release_into_absurdity(evidence, profile)
    release = [m for m in moments if m["technique"] == "emotional_release_into_absurdity"
               and 877.0 <= m["start"] <= 880.0]
    assert release, "E8 should fire on Rust shout→absurd at ~877-879s"
    assert release[0]["source"] == "engineered"
    assert release[0]["type"] == "payoff"


def test_e8_no_release_on_quiet_dialogue():
    """Quiet dialogue without exclamation → absurd should not trigger E8."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 12.0, "text": "Hello there.", "confidence": 0.9},
            {"start": 13.0, "end": 15.0, "text": "I love when his butt fills my hands.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = rm._e8_emotional_release_into_absurdity(evidence, profile)
    assert not moments, "E8 should not fire without preceding shout/exclamation"


# ---------------------------------------------------------------------------
# Integration: select_reference_moments / select_reference_edits
# ---------------------------------------------------------------------------

def test_select_reference_moments_returns_engineered_provenance():
    profile = _profile()
    evidence = _rust_evidence()
    moments = rm.select_reference_moments(evidence, "comedy", profile)
    assert moments, "select_reference_moments should return candidates"
    for m in moments:
        assert m["source"] == "engineered"
        assert m["technique"] in ("cut_on_absurdity", "dialogue_led_pacing",
                                   "reaction_window", "cut_density_escalation",
                                   "emotional_release_into_absurdity")


def test_select_reference_edits_returns_engineered_provenance():
    profile = _profile()
    evidence = _rust_evidence()
    moments = rm.select_reference_moments(evidence, "comedy", profile)
    edits = rm.select_reference_edits(moments, evidence, "comedy", profile, 0.0, 900.0)
    for e in edits:
        assert e["source"] == "engineered"
        assert e["technique"] in ("cut_on_absurdity", "chaos_cutting",
                                   "silence_buffer_after_violation")


def test_build_reference_guidance_is_flexible():
    profile = _profile()
    text = rm.build_reference_guidance(profile, "comedy")
    assert "flexible, not rigid" in text
    assert "E1 cut-on-absurdity" in text
    assert "E8 emotional-release-into-absurdity" in text
    assert "accept or veto" in text


def test_score_and_rank_returns_valid_scores():
    profile = _profile()
    evidence = _rust_evidence()
    moments = rm.select_reference_moments(evidence, "comedy", profile)
    edits = rm.select_reference_edits(moments, evidence, "comedy", profile, 0.0, 900.0)
    ranked_m, ranked_e = rm.score_and_rank(moments, edits, "comedy", profile)
    for m in ranked_m:
        assert 0.0 <= m["score"] <= 1.0
    for e in ranked_e:
        assert 0.0 <= e.get("score", 0.5) <= 1.0


def test_output_spans_pass_plans_constraints():
    """Reference edit outputs should have valid span fields for plans.validate()."""
    profile = _profile()
    evidence = _rust_evidence()
    moments = rm.select_reference_moments(evidence, "comedy", profile)
    edits = rm.select_reference_edits(moments, evidence, "comedy", profile, 0.0, 900.0)
    for e in edits:
        assert e["end"] - e["start"] >= 0.1, f"span too short: {e['start']}-{e['end']}"
        assert 0.75 <= e["speed"] <= 1.25
        assert 1.0 <= e["zoom"] <= 1.12
        assert 0.0 <= e["freeze"] <= 2.0
        assert isinstance(e["replay"], bool)
        assert isinstance(e["reason"], str) and len(e["reason"]) <= 1000
