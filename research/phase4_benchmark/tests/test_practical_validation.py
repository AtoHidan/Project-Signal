"""Focused offline tests for M2.4 practical video validation (no model inference).

Validates evidence dict building, rendering options, segment building,
baseline comparison, and plan span generation without executing a full ffmpeg
render.
"""
import json
import os
import tempfile
from pathlib import Path

from research.phase4_benchmark import practical_validation
from research.phase4_benchmark import moment_selection
from research.phase4_benchmark import editing_decisions
from research.phase4_benchmark.store import Store
from research.phase4_benchmark import creative_profile


def _profile():
    return creative_profile.load_profile()


def _evidence_dict(duration=120.0):
    return {
        "duration": duration,
        "cuts": [],
        "segments": [
            {"start": 0.0, "end": 2.0, "text": "Why is the door open?", "confidence": 0.9},
            {"start": 10.0, "end": 12.0, "text": "Get ready!", "confidence": 0.9},
            {"start": 30.0, "end": 32.0, "text": "Did you see that?", "confidence": 0.9},
        ],
        "audio_rms": [],
        "visual_events": [
            {"timestamp": 15.0, "description": "Close-up of player face reacting", "kind": "reaction", "confidence": 0.85},
            {"timestamp": 25.0, "description": "Wide shot of gameplay", "kind": "gameplay", "confidence": 0.7},
        ],
        "features": [
            {"time": 5.0, "motion": 0.8, "focus_x": 0.5},
            {"time": 6.0, "motion": 0.85, "focus_x": 0.5},
            {"time": 7.0, "motion": 0.82, "focus_x": 0.5},
            {"time": 20.0, "motion": 0.9, "focus_x": 0.5},
            {"time": 21.0, "motion": 0.92, "focus_x": 0.5},
            {"time": 22.0, "motion": 0.88, "focus_x": 0.5},
        ],
    }


def test_load_cached_evidence_returns_count(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    # Manually add a row matching the cached source identity
    source = "C:\\Users\\mitso\\Desktop\\GTA 6 – CRAZY 5-Star Police Chase & Rampage at Vice Ocean Beach!.webm"
    store.add_evidence(source, 15.0, "visual", "observation", "test observation", "directly supported", "model", None, "perception")
    added = practical_validation._load_cached_evidence(store, source)
    assert added > 0, "should load cached evidence rows"
    store.close()


def test_load_cached_evidence_unknown_source_returns_zero(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    added = practical_validation._load_cached_evidence(store, "nonexistent_source.webm")
    assert added == 0, "unknown source should return 0"
    store.close()


def test_build_evidence_dict_structure():
    evidence = _evidence_dict()
    assert evidence["duration"] == 120.0
    assert isinstance(evidence["segments"], list)
    assert isinstance(evidence["visual_events"], list)
    assert isinstance(evidence["features"], list)
    assert len(evidence["segments"]) == 3
    assert len(evidence["visual_events"]) == 2
    assert len(evidence["features"]) == 6


def test_build_options_normalizable():
    with tempfile.TemporaryDirectory() as td:
        options = practical_validation._build_options(Path(td))
        # normalize should accept it without raising
        from signal_studio.preferences import normalize
        normalized = normalize(options)
        assert normalized["schema_version"] == 5
        assert "features" in normalized
        assert isinstance(normalized["features"], dict)


def test_build_segments_for_render():
    store = Store(Path(tempfile.mkdtemp()) / "s.sqlite")
    source = "test_source.webm"
    store.add_evidence(source, 10.0, "transcript", "observation", "Hello world", 0.9, "model", None, "perception")
    store.add_evidence(source, 30.0, "transcript", "observation", "Goodbye world", 0.8, "model", None, "perception")
    segments = practical_validation._build_segments_for_render(store, source, 0.0, 120.0)
    assert len(segments) == 2
    assert segments[0]["text"] == "Hello world"
    assert segments[1]["text"] == "Goodbye world"
    assert segments[0]["start"] < segments[0]["end"]
    assert segments[1]["start"] < segments[1]["end"]
    store.close()


def test_compare_against_baseline_structure():
    comparison = practical_validation._compare_against_baseline(
        rendered={"ok": True, "reason": "model plan rendered"},
        moments=[{"type": "setup", "source": "engineered", "technique": "t"}],
        edits=[{"type": "cut", "source": "engineered", "technique": "t", "reason": "r"}],
        spans=[{"start": 0.0, "end": 10.0, "reason": "setup (engineered, source=engineered): r"}],
        info={"duration": 522.9},
        control=None,
    )
    assert comparison["baseline_available"] is True
    assert comparison["baseline_job_id"] == 4
    assert "narrative_coherence" in comparison
    assert "editing_rhythm" in comparison
    assert "creative_appropriateness" in comparison
    assert "provenance_traceability" in comparison
    assert "processing_efficiency" in comparison


def test_provenance_traceability_m24_wins_over_baseline():
    comparison = practical_validation._compare_against_baseline(
        rendered={"ok": True, "reason": "ok"},
        moments=[{"source": "engineered"}],
        edits=[{"source": "engineered"}],
        spans=[{"reason": "x (engineered, source=engineered): y"}],
        info={"duration": 522.9},
        control=None,
    )
    pt = comparison["provenance_traceability"]
    assert pt["m2.4"]["moments_with_source"] >= 1
    assert pt["m2.4"]["edits_with_source"] >= 1
    assert pt["attempt_6"]["moments_with_source"] == 0
    assert pt["attempt_6"]["edits_with_source"] == 0


def test_processing_efficiency_no_inference():
    comparison = practical_validation._compare_against_baseline(
        rendered={"ok": True, "reason": "ok"},
        moments=[], edits=[], spans=[],
        info={"duration": 522.9},
        control=None,
    )
    pe = comparison["processing_efficiency"]
    assert pe["m2.4"]["deterministic_only"] is True
    assert pe["m2.4"]["no_model_inference"] is True
    assert pe["attempt_6"]["model_inference"] is True


def test_end_to_end_moments_and_edits_produce_valid_spans():
    profile = _profile()
    evidence = _evidence_dict()
    moments = moment_selection.select_moments(evidence, "cinematic_gameplay", profile, max_moments=8)
    edits = editing_decisions.select_edits(
        moments, "cinematic_gameplay", profile, 0.0, 120.0, max_edits=8
    )
    spans = editing_decisions.edits_to_plan_spans(edits, 0.0, 120.0)

    # All spans should have valid fields
    allowed = {'start', 'end', 'speed', 'replay', 'freeze', 'zoom', 'reason'}
    for s in spans:
        assert set(s) <= allowed, f"disallowed fields: {set(s) - allowed}"
        assert s["end"] - s["start"] >= 0.1
        assert 0.75 <= s["speed"] <= 1.25
        assert 1.0 <= s["zoom"] <= 1.12
        assert 0.0 <= s["freeze"] <= 2.0
        assert isinstance(s["replay"], bool)

    # Chronology preserved
    for i in range(1, len(spans)):
        assert spans[i]["start"] >= spans[i - 1]["start"] - 0.01

    # Provenance present in reasons
    for s in spans:
        assert "source=" in s["reason"]
        assert "engineered" in s["reason"] or "ai" in s["reason"]
