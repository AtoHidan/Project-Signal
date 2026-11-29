"""Focused offline tests for corrected M3.3 practical video validation.

Validates:
- M2.2/M2.3/M3.2 guidance building (assists model, does not decide)
- Reference mechanisms integration (engineered rules)
- Evidence text and segment building
- Attempt 6 baseline comparison (output = 16.383s)
- Full pipeline with FakeModel + fake render_fn (no real inference, no ffmpeg)
"""
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from research.phase4_benchmark import practical_validation
from research.phase4_benchmark import creative_profile as creative_profile_mod
from research.phase4_benchmark import creative_selection as sel_mech
from research.phase4_benchmark.store import Store
from research.phase4_benchmark.tests.fakes import FakeModel


def _profile():
    return creative_profile_mod.load_profile()


def _make_source():
    """Create a temp source file that exists (for os.path.exists checks)."""
    f = tempfile.NamedTemporaryFile(suffix=".webm", delete=False)
    f.write(b"fake webm header")
    f.close()
    return f.name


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


def test_build_edit_guidance_uses_creative_selection():
    profile = _profile()
    text = sel_mech.build_guidance(profile, "comedy")
    assert "flexible, not rigid" in text
    assert "build_feature_grids" in text
    assert "event_boost" in text
    assert "accept or veto" in text


def test_build_evidence_text_from_store():
    store = Store(Path(tempfile.mkdtemp()) / "s.sqlite")
    source = _make_source()
    store.add_evidence(source, 10.0, "transcript", "observation", "Hello world", 0.9, "m", None, "perception")
    store.add_evidence(source, 20.0, "visual", "observation", "Action peak", 0.8, "m", None, "perception")
    text = practical_validation._build_evidence_text(store, source, 0.0, 60.0)
    assert "Hello world" in text
    assert "Action peak" in text
    assert "transcript/observation" in text
    store.close()


def test_build_segments_for_render_non_overlapping():
    store = Store(Path(tempfile.mkdtemp()) / "s.sqlite")
    source = _make_source()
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
    source = _make_source()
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
    """End-to-end with FakeModel (no real inference) and fake render_fn.

    Mocks extract_all_evidence to return valid synthetic evidence so the
    pipeline can run offline without ffmpeg or a real source video.
    """
    source = _make_source()
    store = Store(Path(tempfile.mkdtemp()) / "s.sqlite")

    # Synthetic evidence with actual timestamps, audio_rms, and cuts
    visual_rows = [
        {"source_identity": source, "timestamp_s": float(i), "modality": "visual",
         "kind": "frame", "text": "gameplay frame", "confidence": 0.8,
         "model": "qwen3vl", "extraction_config": {"fps": 1.0, "scale": "256:144",
         "source_frame": True, "actual_timestamp": True},
         "provenance": "vidify_frame_sampler"} for i in range(0, 60, 2)
    ]
    audio_rows = [
        {"source_identity": source, "timestamp_s": float(t), "modality": "audio",
         "kind": "rms", "text": "", "confidence": 0.5, "model": None,
         "extraction_config": {"sample_rate": 16000, "channels": 1,
         "window_s": 0.2, "actual_timestamp": True},
         "provenance": "vidify_audio_extract"} for t in range(0, 60, 10)
    ]
    cut_rows = [
        {"source_identity": source, "timestamp_s": 10.0, "modality": "visual",
         "kind": "cut", "text": "", "confidence": 0.7, "model": None,
         "extraction_config": {"scene_threshold": 0.25, "actual_timestamp": True},
         "provenance": "vidify_scene_segmentor"},
        {"source_identity": source, "timestamp_s": 30.0, "modality": "visual",
         "kind": "cut", "text": "", "confidence": 0.7, "model": None,
         "extraction_config": {"scene_threshold": 0.25, "actual_timestamp": True},
         "provenance": "vidify_scene_segmentor"},
    ]
    synthetic_result = {
        "duration": 60.0,
        "segments": [],
        "frames": [],
        "audio_rms": [{"time": t, "rms": 0.5} for t in range(0, 60, 10)],
        "cuts": [{"start": 10.0, "end": 10.0}, {"start": 30.0, "end": 30.0}],
        "evidence_rows": visual_rows + audio_rows + cut_rows,
        "workdir": tempfile.mkdtemp(prefix="vidify_evidence_"),
    }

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

    with patch("research.phase4_benchmark.practical_validation.ev_extract.extract_all_evidence",
               return_value=synthetic_result), \
         patch("research.phase4_benchmark.practical_validation._probe",
               return_value={"duration": 60.0, "width": 1920, "height": 1080, "fps": 30}), \
         patch("research.phase4_benchmark.render_wrapper.SafetyController") as mock_safety:
        mock_instance = mock_safety.return_value
        mock_instance.start.return_value = None
        mock_instance.stop.return_value = None
        mock_instance.check.return_value = (True, [])
        result = practical_validation.run_autonomous_validation(
            source=source,
            editing_mode="cinematic_gameplay",
            candidate_start=0.0,
            candidate_end=60.0,
            qwen_model=model,
            creative_model=model,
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
    os.unlink(source)
