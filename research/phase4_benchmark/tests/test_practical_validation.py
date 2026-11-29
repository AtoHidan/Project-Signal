"""Focused offline tests for corrected M3.3 practical video validation.

Validates:
- M2.2/M2.3/M3.2 guidance building (assists model, does not decide)
- Reference mechanisms integration (E1-E8 engineered rules)
- Cached evidence loading from persistent perception cache
- Evidence text and segment building
- Attempt 6 baseline comparison (output = 16.383s)
- Full pipeline with FakeModel + fake render_fn (no real inference, no ffmpeg)
"""
import json
import os
import tempfile
from pathlib import Path

from research.phase4_benchmark import practical_validation
from research.phase4_benchmark import creative_profile as creative_profile_mod
from research.phase4_benchmark import reference_mechanisms as ref_mech
from research.phase4_benchmark.store import Store
from research.phase4_benchmark.tests.fakes import FakeModel


def _profile():
    return creative_profile_mod.load_profile()


def _source():
    return r"C:\Users\mitso\Desktop\GTA 6 – CRAZY 5-Star Police Chase & Rampage at Vice Ocean Beach!.webm"


def test_build_profile_guidance_presents_flexible_rules():
    profile = _profile()
    text = practical_validation._build_profile_guidance(profile)
    assert "flexible, not rigid rules" in text
    assert profile["schema"] in text
    assert profile["parameter_policy"] in text
    assert "conversational_humor" in text or "transitions" in text


def test_build_moment_guidance_uses_m22_module():
    profile = _profile()
    text = practical_validation._build_moment_guidance(profile, "cinematic_gameplay")
    assert "Moment selection" in text or "moment" in text.lower()
    assert "flexible guidance, not rigid rules" in text


def test_build_edit_guidance_uses_reference_mechanisms():
    profile = _profile()
    text = ref_mech.build_reference_guidance(profile, "comedy")
    assert "flexible, not rigid" in text
    assert "E1 cut-on-absurdity" in text
    assert "E8 emotional-release-into-absurdity" in text
    assert "accept or veto" in text


def test_load_cached_evidence_returns_rows():
    store = Store(Path(tempfile.mkdtemp()) / "s.sqlite")
    added = practical_validation._load_cached_evidence(store, _source())
    assert added > 0, "should load cached GTA gameplay evidence rows"
    store.close()


def test_load_cached_evidence_unknown_source_returns_zero():
    store = Store(Path(tempfile.mkdtemp()) / "s.sqlite")
    added = practical_validation._load_cached_evidence(store, "nonexistent.webm")
    assert added == 0
    store.close()


def test_build_evidence_text_from_store():
    store = Store(Path(tempfile.mkdtemp()) / "s.sqlite")
    source = _source()
    store.add_evidence(source, 10.0, "transcript", "observation", "Hello world", 0.9, "m", None, "perception")
    store.add_evidence(source, 20.0, "visual", "observation", "Action peak", 0.8, "m", None, "perception")
    text = practical_validation._build_evidence_text(store, source, 0.0, 60.0)
    assert "Hello world" in text
    assert "Action peak" in text
    assert "transcript/observation" in text
    store.close()


def test_build_segments_for_render_non_overlapping():
    store = Store(Path(tempfile.mkdtemp()) / "s.sqlite")
    source = _source()
    store.add_evidence(source, 10.0, "transcript", "observation", "Segment one", 0.9, "m", None, "perception")
    store.add_evidence(source, 11.0, "transcript", "observation", "Segment two", 0.8, "m", None, "perception")
    segments = practical_validation._build_segments_for_render(store, source, 0.0, 30.0)
    assert len(segments) == 2
    # Non-overlapping: second starts at or after first ends
    assert segments[1]["start"] >= segments[0]["end"] - 0.01
    for s in segments:
        assert s["end"] - s["start"] >= 0.1
    store.close()


def test_build_evidence_dict_from_store():
    """evidence_dict should have segments, audio_rms, cuts, features, visual_events."""
    profile = _profile()
    store = Store(Path(tempfile.mkdtemp()) / "s.sqlite")
    source = _source()
    store.add_evidence(source, 10.0, "transcript", "observation", "Hello world", 0.9, "m", None, "perception")
    store.add_evidence(source, 20.0, "visual", "observation", "Action peak", 0.8, "m", None, "perception")
    info = {"duration": 60.0, "width": 1920, "height": 1080, "fps": 30}
    ev = practical_validation._build_evidence_dict(store, source, info)
    assert "segments" in ev
    assert "audio_rms" in ev
    assert "cuts" in ev
    assert "features" in ev
    assert "visual_events" in ev
    assert len(ev["segments"]) == 1
    assert ev["segments"][0]["text"] == "Hello world"
    store.close()


def test_compare_against_baseline_uses_16_383s():
    comparison = practical_validation._compare_against_baseline(
        rendered=None, model_json=None, model_spans=[],
        info={"duration": 522.9}, control=None,
    )
    assert comparison["baseline_available"] is True
    assert comparison["baseline_job_id"] == 4
    assert comparison["attempt_6"]["output_seconds"] == 16.383
    assert comparison["m3.3"]["subtitles_disabled"] is True
    assert comparison["m3.3"]["has_provenance"] is True


def test_compare_baseline_duration_delta():
    comparison = practical_validation._compare_against_baseline(
        rendered=None, model_json=None, model_spans=[],
        info={"duration": 522.9}, control=None,
    )
    # With no rendered video, m3.3 duration is 0
    delta = comparison["comparison"]["duration_delta_seconds"]
    assert delta == -16.383  # 0 - 16.383


def test_full_pipeline_with_fake_model():
    """End-to-end with FakeModel (no real inference) and fake render_fn."""
    store = Store(Path(tempfile.mkdtemp()) / "s.sqlite")
    source = _source()
    added = practical_validation._load_cached_evidence(store, source)
    assert added > 0

    # FakeModel returns a valid creative plan JSON
    good_plan = json.dumps({
        "concept": "A fast-paced gaming montage with key moments",
        "kind": "action",
        "spans": [
            {"start": 0.0, "end": 5.0, "speed": 1.0, "replay": False,
             "freeze": 0.0, "zoom": 1.0, "reason": "Cold-open hook"},
            {"start": 20.0, "end": 25.0, "speed": 0.8, "replay": True,
             "freeze": 0.0, "zoom": 1.05, "reason": "Skilled gameplay replay"},
        ],
        "zoom": 1.0,
        "focus_x": 0.5,
        "reason": "Montage of gameplay highlights",
        "audio_intent": "music and sfx",
        "effects": ["transition", "visual", "sfx"],
        "model_evidence": {
            "applied_profile": "signal.creative_profile/v1",
            "applied_foundations": ["transitions", "sound_design"],
            "source": "ai",
        },
    })
    model = FakeModel([good_plan])

    # Fake render_fn — no actual ffmpeg
    rendered_path = str(Path(tempfile.mkdtemp()) / "clip.mp4")
    render_calls = []
    def fake_render_fn(source, info, candidate, segments, options, destination, control):
        render_calls.append((source, info, candidate, segments, options, destination, control))
        return rendered_path

    result = practical_validation.run_autonomous_validation(
        source=source,
        editing_mode="cinematic_gameplay",
        candidate_start=0.0,
        candidate_end=60.0,
        model=model,
        render_fn=fake_render_fn,
    )

    assert result["ok"] is True, f"run failed: {result.get('reason')}"
    assert result["video_path"] == rendered_path
    assert len(render_calls) == 1, "render should be called exactly once"
    # Verify subtitles disabled in options passed to render
    call_opts = render_calls[0][4]
    assert call_opts["features"]["subtitles"] is False, "subtitles should be disabled"
    # Verify provenance
    assert result["provenance"]["subtitles_disabled"] is True
    assert result["provenance"]["has_provenance"] is True
    assert "reference_moments" in result["provenance"]
    assert "reference_edits" in result["provenance"]
    # Verify baseline comparison uses 16.383s
    assert result["comparison"]["attempt_6"]["output_seconds"] == 16.383
    # Verify model was called once (no silent retries)
    assert model.calls == 1, f"model should be called once, got {model.calls}"
    store.close()
