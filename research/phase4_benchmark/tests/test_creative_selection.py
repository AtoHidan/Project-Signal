"""Focused offline tests for Cutpoint-adapted creative selection (E1-E8).

Validates each engineered rule against synthetic evidence (not reference-specific
content). The mechanisms use generic linguistic and structural markers -- no
joke keywords or timestamps are hardcoded.

Read-only access; no new decoding, inference, or model calls.
"""
from pathlib import Path

from research.phase4_benchmark import creative_selection as cs
from research.phase4_benchmark import creative_profile as cp


def _profile():
    return cp.load_profile()


# ---------------------------------------------------------------------------
# E1 -- Cut on absurdity (via select_moments)
# ---------------------------------------------------------------------------

def test_e1_cut_on_absurdity_short_fragment_with_exclamation():
    """Short absurdist fragment with exclamation triggers E1."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 10.8, "text": "What?!", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    absurd = [m for m in moments if m["technique"] == "cut_on_absurdity"]
    assert absurd, "E1 should fire on short absurdist fragment with exclamation"
    assert absurd[0]["source"] == "engineered"
    assert absurd[0]["type"] == "payoff"


def test_e1_no_false_positive_on_normal_dialogue():
    """Normal question-ending dialogue should not trigger E1."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 12.0, "text": "Hello, how are you today?", "confidence": 0.9},
            {"start": 12.0, "end": 14.0, "text": "I am doing well, thank you.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    assert not moments, "E1 should not fire on normal question-ending dialogue"


def test_e1_no_false_positive_on_long_segment():
    """Long segment (>3.0s) should not trigger E1 even with exclamation."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 15.0, "text": "This is a very long sentence with explanation!", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    assert not moments, "E1 should not fire on long segment (>3.0s)"


def test_e1_edits_produce_valid_spans():
    """E1 edit decisions should have valid span fields."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 10.8, "text": "What?!", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    edits = cs.select_edits(moments, evidence, "comedy", profile, 0.0, 60.0)
    assert edits, "E1 should produce edit"
    for e in edits:
        assert e["end"] - e["start"] >= 0.1
        assert e["speed"] == 1.0
        assert e["replay"] is False
        assert 1.0 <= e["zoom"] <= 1.12
        assert e["source"] == "engineered"
        assert e["technique"] == "cut_on_absurdity"


# ---------------------------------------------------------------------------
# E2 -- Chaos cutting during emotional peaks
# ---------------------------------------------------------------------------

def test_e2_chaos_cutting_rms_surge_with_emotion():
    """RMS surge above median + emotional dialogue triggers E2."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 50.0, "end": 51.0, "text": "No! Stop!", "confidence": 0.9},
        ],
        "audio_rms": [
            {"time": 1.0, "rms": -25.0}, {"time": 2.0, "rms": -25.0},
            {"time": 3.0, "rms": -25.0}, {"time": 4.0, "rms": -25.0},
            {"time": 5.0, "rms": -25.0}, {"time": 6.0, "rms": -25.0},
            {"time": 50.0, "rms": -20.0},
        ],
        "cuts": [], "features": [], "visual_events": [],
    }
    edits = cs.select_edits([], evidence, "comedy", profile, 0.0, 60.0)
    assert edits, "E2 should fire on RMS surge + emotional dialogue"
    assert any(e["technique"] == "chaos_cutting" for e in edits)
    assert edits[0]["source"] == "engineered"


def test_e2_no_false_positive_on_quiet_audio():
    """Quiet audio without emotional dialogue should not trigger E2."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 12.0, "text": "Hello, how are you?", "confidence": 0.9},
        ],
        "audio_rms": [{"time": 10.0, "rms": -25.0}, {"time": 11.0, "rms": -25.0},
                      {"time": 12.0, "rms": -25.0}],
        "cuts": [], "features": [], "visual_events": [],
    }
    edits = cs.select_edits([], evidence, "comedy", profile, 0.0, 60.0)
    assert not edits, "E2 should not fire on quiet audio without emotional dialogue"


# ---------------------------------------------------------------------------
# E3 -- Frame-establish-before-setup (suppression rule)
# ---------------------------------------------------------------------------

def test_e3_frame_establish_marks_setup_window():
    """Setup segment following cut by <1s is marked as protected window."""
    profile = _profile()
    evidence = {
        "duration": 100.0,
        "segments": [
            {"start": 350.0, "end": 352.0, "text": "This is a serious setup line about something important.", "confidence": 0.9},
        ],
        "cuts": [349.5],
        "audio_rms": [], "features": [], "visual_events": [],
    }
    moments = []
    cs._e3_frame_establish_before_setup(moments, evidence, profile, 0.0, 100.0)
    setup_windows = evidence.get("_setup_windows", [])
    assert setup_windows, "E3 should mark setup window"
    assert setup_windows[0]["start"] == 350.0


def test_e3_suppression_prevents_cut_during_setup():
    """E3 suppression check: cuts within setup window are suppressed."""
    profile = _profile()
    evidence = {
        "duration": 100.0,
        "segments": [
            {"start": 350.0, "end": 352.0, "text": "This is a serious setup line.", "confidence": 0.9},
        ],
        "cuts": [349.5],
        "audio_rms": [], "features": [], "visual_events": [],
    }
    moments = []
    cs._e3_frame_establish_before_setup(moments, evidence, profile, 0.0, 100.0)
    sw = evidence.get("_setup_windows", [])
    assert cs._is_in_setup_window(351.0, sw)
    assert not cs._is_in_setup_window(360.0, sw)


# ---------------------------------------------------------------------------
# E4 -- Dialogue-led pacing
# ---------------------------------------------------------------------------

def test_e4_dialogue_led_pacing_banter():
    """Q&A back-and-forth with gap <1s and question density >=15% triggers E4."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 10.5, "text": "Why is the door open?", "confidence": 0.9},
            {"start": 10.6, "end": 11.2, "text": "I don't know.", "confidence": 0.9},
            {"start": 11.3, "end": 11.8, "text": "Who left it?", "confidence": 0.9},
            {"start": 11.9, "end": 12.4, "text": "Not me.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    assert moments, "E4 should detect banter span"
    assert any(m["technique"] == "dialogue_led_pacing" for m in moments)
    assert moments[0]["source"] == "engineered"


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
    moments = cs.select_moments(evidence, "comedy", profile)
    assert not moments, "E4 should not fire on sparse dialogue"


# ---------------------------------------------------------------------------
# E5 -- Reaction window
# ---------------------------------------------------------------------------

def test_e5_reaction_window_confusion_to_absurdist():
    """Confusion line followed by absurdist punchline triggers E5."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 11.0, "text": "What?", "confidence": 0.9},
            {"start": 11.5, "end": 12.0, "text": "Impossible!", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    assert moments, "E5 should fire on confusion -> absurdist punchline"
    assert any(m["technique"] == "reaction_window" for m in moments)
    assert moments[0]["source"] == "engineered"


def test_e5_no_reaction_on_normal_qa():
    """Normal Q&A without confusion -> absurdist should not trigger E5."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 12.0, "text": "What time is it?", "confidence": 0.9},
            {"start": 12.5, "end": 14.5, "text": "It is noon.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    assert not moments, "E5 should not fire on normal Q&A"


# ---------------------------------------------------------------------------
# E6 -- Cut-density escalation
# ---------------------------------------------------------------------------

def test_e6_cut_density_escalation_compressed_frames():
    """Progressively compressed repeated-frame sequence triggers E6."""
    profile = _profile()
    evidence = {
        "duration": 20.0,
        "segments": [
            {"start": 0.0, "end": 3.0, "text": "I love this moment.", "confidence": 0.9},
            {"start": 3.5, "end": 5.0, "text": "I love this moment.", "confidence": 0.9},
            {"start": 5.5, "end": 6.8, "text": "I love this moment.", "confidence": 0.9},
            {"start": 7.2, "end": 8.2, "text": "I love this moment.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    edits = cs.select_edits([], evidence, "comedy", profile, 0.0, 20.0)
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
    edits = cs.select_edits([], evidence, "comedy", profile, 0.0, 60.0)
    assert not edits, "E6 should not fire on non-compressed frame durations"


# ---------------------------------------------------------------------------
# E7 -- Silence buffer after format violation
# ---------------------------------------------------------------------------

def test_e7_silence_buffer_format_violation():
    """Long monologue followed by gap <1s triggers E7 silence buffer."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 0.0, "end": 20.0, "text": "A very long monologue that goes on and on.", "confidence": 0.9},
            {"start": 20.5, "end": 22.0, "text": "Now the gameplay starts.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    edits = cs.select_edits([], evidence, "comedy", profile, 0.0, 60.0)
    buffer = [e for e in edits if e["technique"] == "silence_buffer_after_violation"]
    assert buffer, "E7 should detect silence buffer need after format violation"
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
    edits = cs.select_edits([], evidence, "comedy", profile, 0.0, 60.0)
    assert not edits, "E7 should not fire on normal gameplay start"


# ---------------------------------------------------------------------------
# E8 -- Emotional release into absurdity
# ---------------------------------------------------------------------------

def test_e8_emotional_release_shout_to_absurdist():
    """Shout/exclamation followed by absurdist segment triggers E8."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 11.0, "text": "NO!", "confidence": 0.9},
            {"start": 11.5, "end": 12.0, "text": "Impossible!", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    assert moments, "E8 should fire on shout -> absurdist"
    assert any(m["technique"] == "emotional_release_into_absurdity" for m in moments)
    assert moments[0]["source"] == "engineered"


def test_e8_no_release_on_quiet_dialogue():
    """Quiet dialogue without exclamation -> absurd should not trigger E8."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 12.0, "text": "Hello there.", "confidence": 0.9},
            {"start": 13.0, "end": 15.0, "text": "Impossible!", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    # "Impossible!" is itself an absurdist fragment (E1 catches it), but
    # E8 (shout -> absurdist) should NOT fire because there's no preceding shout
    e8_moments = [m for m in moments if m["technique"] == "emotional_release_into_absurdity"]
    assert not e8_moments, "E8 should not fire without preceding shout/exclamation"


# ---------------------------------------------------------------------------
# Integration: select_moments / select_edits
# ---------------------------------------------------------------------------

def test_select_moments_returns_engineered_provenance():
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 10.8, "text": "What?!", "confidence": 0.9},
            {"start": 10.0, "end": 10.5, "text": "Why is this here?", "confidence": 0.9},
            {"start": 10.6, "end": 11.2, "text": "I don't know.", "confidence": 0.9},
            {"start": 11.3, "end": 11.8, "text": "Who left it?", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    assert moments, "select_moments should return candidates"
    for m in moments:
        assert m["source"] == "engineered"
        assert m["technique"] in ("cut_on_absurdity", "dialogue_led_pacing",
                                   "reaction_window", "cut_density_escalation",
                                   "emotional_release_into_absurdity")


def test_select_edits_returns_engineered_provenance():
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 10.8, "text": "What?!", "confidence": 0.9},
            {"start": 50.0, "end": 51.0, "text": "No! Stop!", "confidence": 0.9},
        ],
        "audio_rms": [{"time": 50.0, "rms": 0.5}, {"time": 1.0, "rms": 0.02}],
        "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    edits = cs.select_edits(moments, evidence, "comedy", profile, 0.0, 60.0)
    for e in edits:
        assert e["source"] == "engineered"
        assert e["technique"] in ("cut_on_absurdity", "chaos_cutting",
                                   "silence_buffer_after_violation")


def test_build_guidance_is_flexible():
    profile = _profile()
    text = cs.build_guidance(profile, "comedy")
    assert "flexible, not rigid" in text
    assert "cut-on-absurdity" in text
    assert "emotional-release-into-absurdity" in text
    assert "accept or veto" in text
    # No reference-specific content
    assert "stimpee" not in text.lower()
    assert "butt" not in text.lower()
    assert "smudge" not in text.lower()


def test_score_and_rank_returns_valid_scores():
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 10.8, "text": "What?!", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    edits = cs.select_edits(moments, evidence, "comedy", profile, 0.0, 60.0)
    ranked_m, ranked_e = cs.score_and_rank(moments, edits, "comedy", profile)
    for m in ranked_m:
        assert 0.0 <= m["score"] <= 1.0
    for e in ranked_e:
        assert 0.0 <= e.get("score", 0.5) <= 1.0


def test_output_spans_pass_plans_constraints():
    """Reference edit outputs should have valid span fields for plans.validate()."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 10.8, "text": "What?!", "confidence": 0.9},
            {"start": 50.0, "end": 51.0, "text": "No! Stop!", "confidence": 0.9},
        ],
        "audio_rms": [{"time": 50.0, "rms": 0.5}],
        "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    edits = cs.select_edits(moments, evidence, "comedy", profile, 0.0, 60.0)
    for e in edits:
        assert e["end"] - e["start"] >= 0.1, f"span too short: {e['start']}-{e['end']}"
        assert 0.75 <= e["speed"] <= 1.25
        assert 1.0 <= e["zoom"] <= 1.12
        assert 0.0 <= e["freeze"] <= 2.0
        assert isinstance(e["replay"], bool)
        assert isinstance(e["reason"], str) and len(e["reason"]) <= 1000
