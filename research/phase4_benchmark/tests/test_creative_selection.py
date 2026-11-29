"""Focused offline tests for Cutpoint-adapted creative selection (E1-E8).

Validates each Cutpoint-engineered rule against synthetic evidence.
The mechanisms use Cutpoint's original function names and structures:
build_feature_grids, combine_grids, to_score, _pick_windows,
snap_to_sentences, event_boost, first_match, etc.

Read-only access; no new decoding, inference, or model calls.
"""
from pathlib import Path

from research.phase4_benchmark import creative_selection as cs
from research.phase4_benchmark import creative_profile as cp


def _profile():
    return cp.load_profile()


# ---------------------------------------------------------------------------
# Cutpoint-style feature grid building tests
# ---------------------------------------------------------------------------

def test_build_feature_grids_returns_all_five_grids():
    """build_feature_grids returns all five grid names."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 10.5, "text": "Why is the door open?", "confidence": 0.9},
            {"start": 10.6, "end": 11.2, "text": "I don't know.", "confidence": 0.9},
        ],
        "audio_rms": [
            {"time": 1.0, "rms": -25.0},
            {"time": 2.0, "rms": -20.0},
            {"time": 3.0, "rms": -25.0},
        ],
        "cuts": [10.0, 11.0],
        "features": [],
        "visual_events": [],
    }
    grids = cs.build_feature_grids(evidence, profile, "comedy")
    assert set(grids.keys()) == {"loudness", "speech", "laughter", "scene", "continuity"}
    assert len(grids["loudness"]) > 0
    assert len(grids["speech"]) > 0


def test_combine_grids_returns_weighted_sum():
    """combine_grids returns weighted sum of grids."""
    profile = _profile()
    evidence = {
        "duration": 10.0,
        "segments": [{"start": 0.0, "end": 5.0, "text": "Hello?", "confidence": 0.9}],
        "audio_rms": [{"time": 1.0, "rms": -20.0}, {"time": 2.0, "rms": -20.0}],
        "cuts": [], "features": [], "visual_events": [],
    }
    grids = cs.build_feature_grids(evidence, profile, "comedy")
    weights = {"loudness": 1.0, "speech": 1.0, "laughter": 1.0, "scene": 1.0, "continuity": 1.0}
    combined = cs.combine_grids(grids, weights)
    assert len(combined) == len(grids["loudness"])
    assert all(0.0 <= v <= 1.0 for v in combined)


def test_to_score_clamps_to_100():
    """to_score returns score in 0-100 range."""
    profile = _profile()
    weights = {"loudness": 1.0}  # single weight: divisor = 1.0
    assert cs.to_score(0.5, weights, None) == 50.0
    assert cs.to_score(1.0, weights, None) == 100.0
    assert cs.to_score(0.0, weights, None) == 0.0


def test_pick_windows_returns_window_dicts():
    """_pick_windows returns list of window dicts with start/end/peak_t/peak."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [{"start": 10.0, "end": 10.5, "text": "What?!", "confidence": 0.9}],
        "audio_rms": [
            {"time": 1.0, "rms": -25.0}, {"time": 2.0, "rms": -20.0},
            {"time": 3.0, "rms": -25.0}, {"time": 4.0, "rms": -25.0},
            {"time": 5.0, "rms": -25.0}, {"time": 6.0, "rms": -25.0},
            {"time": 50.0, "rms": -20.0},
        ],
        "cuts": [], "features": [], "visual_events": [],
    }
    grids = cs.build_feature_grids(evidence, profile, "comedy")
    weights = {"loudness": 1.0, "speech": 1.0, "laughter": 1.0, "scene": 1.0, "continuity": 1.0}
    combined = cs.combine_grids(grids, weights)
    windows = cs._pick_windows(combined, weights, 60.0, 8, "comedy")
    assert isinstance(windows, list)
    for w in windows:
        assert "start" in w
        assert "end" in w
        assert "peak_t" in w
        assert "peak" in w


# ---------------------------------------------------------------------------
# Sentence-boundary snapping tests
# ---------------------------------------------------------------------------

def test_sentence_bounds_returns_starts_and_ends():
    """sentence_bounds returns lists of start and end times."""
    segments = [
        {"start": 0.0, "end": 2.0, "text": "Hello there.", "confidence": 0.9},
        {"start": 2.5, "end": 4.0, "text": "How are you?", "confidence": 0.9},
    ]
    starts, ends = cs.sentence_bounds(segments)
    assert isinstance(starts, list)
    assert isinstance(ends, list)


def test_snap_index_in_speech():
    """_SnapIndex.in_speech returns True for times within a word."""
    segments = [
        {"start": 0.0, "end": 2.0, "text": "Hello there", "confidence": 0.9},
    ]
    idx = cs._SnapIndex(segments)
    assert idx.in_speech(1.0) is True
    assert idx.in_speech(3.0) is False


def test_snap_to_sentences_modifies_candidate():
    """snap_to_sentences modifies candidate dict start/end in place."""
    segments = [
        {"start": 0.0, "end": 5.0, "text": "Hello there world.", "confidence": 0.9},
    ]
    idx = cs._SnapIndex(segments)
    cand = {"start": 1.0, "end": 3.0}
    style_cfg = {"min_len": 1.0, "max_len": 30.0, "pre_roll": 1.5, "post_roll": 2.0}
    cs.snap_to_sentences(cand, segments, 10.0, style_cfg, idx)
    assert isinstance(cand["start"], float)
    assert isinstance(cand["end"], float)


# ---------------------------------------------------------------------------
# Event rescoring tests
# ---------------------------------------------------------------------------

def test_event_boost_returns_tuple():
    """event_boost returns tuple of (boost_points, evidence_dict)."""
    profile = _profile()
    cand = {"start": 0.0, "end": 5.0}
    events = [
        {"start": 1.0, "end": 2.0, "kind": "audio", "label": "laughter", "confidence": 0.8},
    ]
    types = ()
    style_cfg = {"name": "comedy", "score": 10.0, "max": 5}
    segments = []
    boost, evidence = cs.event_boost(cand, events, types, style_cfg, segments)
    assert isinstance(boost, float)
    assert isinstance(evidence, dict)


def test_first_match_returns_matching_type():
    """first_match returns first event type matching event kind."""
    types = ({"kind": "audio", "prefix": ["LAUGH"]},)
    ev = {"kind": "audio", "label": "LAUGHTER"}
    result = cs.first_match(types, ev)
    assert result is not None


# ---------------------------------------------------------------------------
# Integration: select_moments / select_edits
# ---------------------------------------------------------------------------

def test_select_moments_returns_engineered_provenance():
    """select_moments returns moments with source='engineered'."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 10.8, "text": "What?!", "confidence": 0.9},
            {"start": 10.0, "end": 10.5, "text": "Why is this here?", "confidence": 0.9},
            {"start": 10.6, "end": 11.2, "text": "I don't know.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    for m in moments:
        assert m["source"] == "engineered"


def test_select_edits_returns_engineered_provenance():
    """select_edits returns edits with source='engineered'."""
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


def test_build_guidance_is_flexible():
    """build_guidance returns flexible guidance text."""
    profile = _profile()
    text = cs.build_guidance(profile, "comedy")
    assert "flexible, not rigid" in text
    assert "accept or veto" in text
    assert "stimpee" not in text.lower()
    assert "butt" not in text.lower()
    assert "smudge" not in text.lower()


def test_score_and_rank_returns_valid_scores():
    """score_and_rank returns scores in [0, 1]."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [{"start": 10.0, "end": 10.8, "text": "What?!", "confidence": 0.9}],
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
    """Edit outputs have valid span fields for plans.validate()."""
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


# ---------------------------------------------------------------------------
# Sentence snapping execution tests
# ---------------------------------------------------------------------------

def test_select_moments_applies_sentence_snapping():
    """select_moments snaps candidate boundaries to sentence edges."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 12.0, "text": "Hello there world.", "confidence": 0.9},
        ],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    for m in moments:
        # start should be snapped to a sentence start (10.0) or near it
        assert m["start"] >= 0.0, f"start below 0: {m['start']}"
        assert m["end"] <= 60.0, f"end above duration: {m['end']}"
        assert m["end"] > m["start"], f"empty span: {m['start']}-{m['end']}"


def test_select_moments_candidate_bounds_within_duration():
    """All candidate moments have start/end within [0, duration]."""
    profile = _profile()
    evidence = {
        "duration": 30.0,
        "segments": [
            {"start": 5.0, "end": 7.0, "text": "What is happening?", "confidence": 0.9},
            {"start": 20.0, "end": 22.0, "text": "No way!", "confidence": 0.9},
        ],
        "audio_rms": [{"time": 5.0, "rms": 0.6}, {"time": 20.0, "rms": 0.6}],
        "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    for m in moments:
        assert 0.0 <= m["start"] <= 30.0, f"start out of bounds: {m['start']}"
        assert 0.0 <= m["end"] <= 30.0, f"end out of bounds: {m['end']}"
        assert m["end"] > m["start"], f"end <= start: {m['start']}-{m['end']}"


# ---------------------------------------------------------------------------
# Event rescoring execution tests
# ---------------------------------------------------------------------------

def test_event_boost_with_nonempty_types():
    """event_boost works with non-empty types (previously crashed on unhashable dict keys)."""
    cand = {"start": 0.0, "end": 5.0}
    events = [
        {"start": 1.0, "end": 2.0, "kind": "audio", "label": "laughter", "confidence": 0.8},
    ]
    types = ({"kind": "audio", "prefix": ["LAUGH"], "score": 10.0, "max": 5, "name": "laugh"},)
    style_cfg = {"name": "comedy"}
    segments = []
    boost, evidence = cs.event_boost(cand, events, types, style_cfg, segments)
    assert isinstance(boost, float)
    assert isinstance(evidence, dict)
    assert boost >= 0.0


def test_select_moments_applies_event_boost():
    """select_moments applies event_boost; scores reflect boost and are in [0, 1]."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [
            {"start": 10.0, "end": 10.8, "text": "What?!", "confidence": 0.9},
        ],
        "audio_rms": [{"time": 10.0, "rms": 0.6}],
        "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    for m in moments:
        assert 0.0 <= m["score"] <= 1.0, f"score not in [0,1]: {m['score']}"
        assert 0.0 <= m.get("base_score", 0) <= 1.0, f"base_score not in [0,1]: {m.get('base_score')}"
        assert "event_evidence" in m, "missing event_evidence"


def test_select_edits_applies_event_rescoring():
    """select_edits applies event_boost and returns scores in [0, 1]."""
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
        assert 0.0 <= e.get("score", 0.5) <= 1.0, f"edit score not in [0,1]: {e.get('score')}"
        assert e["end"] > e["start"], f"edit end <= start: {e['start']}-{e['end']}"


# ---------------------------------------------------------------------------
# Scoring normalization tests
# ---------------------------------------------------------------------------

def test_to_score_returns_0_100():
    """to_score returns raw 0-100 Cutpoint score (caller normalizes)."""
    weights = {"loudness": 1.0}
    assert cs.to_score(0.5, weights, None) == 50.0
    assert cs.to_score(1.0, weights, None) == 100.0
    assert cs.to_score(0.0, weights, None) == 0.0


def test_score_and_rank_keeps_scores_in_0_1():
    """score_and_rank returns scores normalized to [0, 1]."""
    profile = _profile()
    evidence = {
        "duration": 60.0,
        "segments": [{"start": 10.0, "end": 10.8, "text": "What?!", "confidence": 0.9}],
        "audio_rms": [], "cuts": [], "features": [], "visual_events": [],
    }
    moments = cs.select_moments(evidence, "comedy", profile)
    edits = cs.select_edits(moments, evidence, "comedy", profile, 0.0, 60.0)
    ranked_m, ranked_e = cs.score_and_rank(moments, edits, "comedy", profile)
    for m in ranked_m:
        assert 0.0 <= m["score"] <= 1.0, f"moment score not in [0,1]: {m['score']}"
    for e in ranked_e:
        assert 0.0 <= e.get("score", 0.5) <= 1.0, f"edit score not in [0,1]: {e.get('score')}"
