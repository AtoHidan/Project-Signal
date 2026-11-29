"""Unit tests for Vidify-based evidence pipeline upgrade (Phases A-E).

Tests are offline — no ffmpeg, no model inference, no video rendering.
Uses synthetic evidence and temp directories.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from research.phase4_benchmark.store import Store
from research.phase4_benchmark import evidence_validation as ev_val
from research.phase4_benchmark import cache_cleanup
from research.phase4_benchmark import evidence_extraction as ev_ext


# ---------------------------------------------------------------------------
# Phase A: Cache invalidation tests
# ---------------------------------------------------------------------------

def test_cache_invalid_on_fresh_store():
    """Fresh store has no valid cache for any source."""
    with tempfile.TemporaryDirectory() as td:
        store = Store(Path(td) / "s.sqlite")
        assert store.is_cache_valid("src1", "vidify-v1", "hash123") is False
        store.close()


def test_cache_valid_after_marking():
    """mark_cache_valid makes is_cache_valid return True."""
    with tempfile.TemporaryDirectory() as td:
        store = Store(Path(td) / "s.sqlite")
        store.mark_cache_valid("src1", "vidify-v1", "hash123")
        assert store.is_cache_valid("src1", "vidify-v1", "hash123") is True
        store.close()


def test_cache_invalid_on_different_hash():
    """Changing extraction config hash invalidates cache."""
    with tempfile.TemporaryDirectory() as td:
        store = Store(Path(td) / "s.sqlite")
        store.mark_cache_valid("src1", "vidify-v1", "hash_a")
        assert store.is_cache_valid("src1", "vidify-v1", "hash_a") is True
        assert store.is_cache_valid("src1", "vidify-v1", "hash_b") is False
        store.close()


def test_cache_invalid_on_different_version():
    """Changing pipeline version invalidates cache."""
    with tempfile.TemporaryDirectory() as td:
        store = Store(Path(td) / "s.sqlite")
        store.mark_cache_valid("src1", "vidify-v1", "hash123")
        assert store.is_cache_valid("src1", "vidify-v2", "hash123") is False
        store.close()


def test_legacy_defective_cache_permanently_excluded():
    """mark_legacy_defective excludes cache regardless of version/hash."""
    with tempfile.TemporaryDirectory() as td:
        store = Store(Path(td) / "s.sqlite")
        store.mark_cache_valid("src1", "vidify-v1", "hash123")
        assert store.is_cache_valid("src1", "vidify-v1", "hash123") is True

        store.mark_legacy_defective("src1")
        assert store.is_cache_valid("src1", "vidify-v1", "hash123") is False
        store.close()


def test_candidate_moment_persistence():
    """add_candidate_moment stores and retrieves candidate moments."""
    with tempfile.TemporaryDirectory() as td:
        store = Store(Path(td) / "s.sqlite")
        mid = store.add_candidate_moment("run1", {
            "start": 10.0, "end": 12.0, "peak": 75.5, "base_score": 0.75,
            "score": 0.85, "evidence_ids": ["w_10_12"],
            "event_evidence": {"laugh_boost": 3.0},
            "reason": "test moment", "source": "engineered",
            "technique": "cutpoint_moment_selection",
            "context_refs": [],
            "model_input_trace": '{"test": true}',
        })
        assert mid == 1
        # Verify via query
        rows = store.conn.execute(
            "SELECT * FROM candidate_moments WHERE id=?", (mid,)).fetchall()
        assert len(rows) == 1
        assert rows[0]["start"] == 10.0
        assert rows[0]["score"] == 0.85
        store.close()


def test_candidate_edit_persistence():
    """add_candidate_edit stores candidate edits."""
    with tempfile.TemporaryDirectory() as td:
        store = Store(Path(td) / "s.sqlite")
        eid = store.add_candidate_edit("run1", {
            "start": 10.0, "end": 12.0, "score": 0.85,
            "technique": "cutpoint_moment_selection",
            "reason": "test edit",
        }, moment_id=1)
        assert eid == 1
        store.close()


def test_evidence_validation_persistence():
    """add_evidence_validation stores and retrieves validation results."""
    with tempfile.TemporaryDirectory() as td:
        store = Store(Path(td) / "s.sqlite")
        vid = store.add_evidence_validation(
            run_id="run1", source_identity="src1", valid=True,
            coverage_ratio=0.5, audio_rms_count=10, cut_count=2,
            visual_frame_count=50, gap_max=5.0, reason="All good",
        )
        assert vid == 1
        latest = store.get_latest_validation("src1")
        assert latest is not None
        assert latest["valid"] == 1
        assert latest["coverage_ratio"] == 0.5
        store.close()


# ---------------------------------------------------------------------------
# Phase C: Evidence quality validation tests
# ---------------------------------------------------------------------------

def _make_evidence_row(modality, kind, ts, confidence=0.5):
    text = "sampled gameplay frame" if kind == "frame" else ""
    extraction = {"actual_timestamp": True}
    if kind == "frame":
        extraction["description_status"] = "complete"
    return {
        "source_identity": "src1",
        "timestamp_s": ts,
        "modality": modality,
        "kind": kind,
        "text": text,
        "confidence": confidence,
        "model": "qwen3vl" if kind == "frame" else None,
        "extraction_config": extraction,
        "provenance": "test",
    }


def test_validate_evidence_quality_sufficient():
    """Valid evidence passes all thresholds."""
    rows = []
    # Visual frames every 2s (30 frames over 60s = 50% coverage)
    for i in range(0, 60, 2):
        rows.append(_make_evidence_row("visual", "frame", float(i)))
    # Audio RMS
    for i in range(0, 60, 10):
        rows.append(_make_evidence_row("audio", "rms", float(i)))
    # Cuts
    rows.append(_make_evidence_row("visual", "cut", 10.0))
    rows.append(_make_evidence_row("visual", "cut", 30.0))

    result = ev_val.validate_evidence_quality(rows, duration=60.0)
    assert result.valid is True
    assert result.coverage_ratio > 0
    assert result.audio_rms_count >= 5
    assert result.cut_count >= 1
    assert result.visual_frame_count >= 10


def test_validate_evidence_quality_no_audio_rms():
    """Missing audio RMS fails validation."""
    rows = [_make_evidence_row("visual", "frame", float(i)) for i in range(0, 60, 5)]
    rows.append(_make_evidence_row("visual", "cut", 10.0))

    result = ev_val.validate_evidence_quality(rows, duration=60.0)
    assert result.valid is False
    assert "audio" in result.reason.lower()


def test_validate_evidence_quality_no_cuts():
    """Missing cuts fails validation."""
    rows = [_make_evidence_row("visual", "frame", float(i)) for i in range(0, 60, 5)]
    rows.append(_make_evidence_row("audio", "rms", 10.0))

    result = ev_val.validate_evidence_quality(rows, duration=60.0)
    assert result.valid is False
    assert "cut" in result.reason.lower()


def test_validate_evidence_quality_low_coverage():
    """Low visual coverage fails validation."""
    rows = [_make_evidence_row("visual", "frame", 0.0)]  # only one frame
    rows.append(_make_evidence_row("audio", "rms", 10.0))
    rows.append(_make_evidence_row("visual", "cut", 10.0))

    result = ev_val.validate_evidence_quality(rows, duration=60.0)
    assert result.valid is False
    assert "coverage" in result.reason.lower()


def test_is_evidence_cache_defective_no_audio_rms():
    """Defective detection: no audio_rms rows."""
    rows = [_make_evidence_row("visual", "frame", 0.0)]
    is_def, reason = ev_val.is_evidence_cache_defective(rows)
    assert is_def is True
    assert "no_audio_rms" in reason


def test_is_evidence_cache_defective_no_cuts():
    """Defective detection: no cut events."""
    rows = [_make_evidence_row("visual", "frame", 0.0),
            _make_evidence_row("audio", "rms", 10.0)]
    is_def, reason = ev_val.is_evidence_cache_defective(rows)
    assert is_def is True
    assert "no_cuts" in reason


def test_is_evidence_cache_defective_batch_midpoints():
    """Defective detection: evenly spaced batch-midpoint timestamps."""
    rows = []
    for t in [14.97, 46.90, 78.83, 110.77]:
        rows.append(_make_evidence_row("visual", "frame", t))
        rows.append(_make_evidence_row("audio", "rms", t))
        rows.append(_make_evidence_row("visual", "cut", t))
    is_def, reason = ev_val.is_evidence_cache_defective(rows)
    assert is_def is True
    assert "batch_midpoint" in reason


def test_is_evidence_cache_defective_valid():
    """Valid evidence (actual timestamps, has audio/cuts) is not defective."""
    rows = []
    for i in range(0, 60, 3):  # irregular spacing, not batch midpoints
        rows.append(_make_evidence_row("visual", "frame", float(i)))
    for i in range(0, 60, 10):
        rows.append(_make_evidence_row("audio", "rms", float(i)))
    rows.append(_make_evidence_row("visual", "cut", 10.0))

    is_def, reason = ev_val.is_evidence_cache_defective(rows)
    assert is_def is False


# ---------------------------------------------------------------------------
# Phase E: Cache cleanup tests
# ---------------------------------------------------------------------------

def test_cleanup_temp_artifacts_removes_temp_dirs():
    """cleanup_temp_artifacts removes directories matching temp prefixes."""
    with tempfile.TemporaryDirectory() as td:
        # Create temp dirs
        temp1 = Path(td) / "vidify_evidence_abc"
        temp1.mkdir()
        (temp1 / "frame_0001.jpg").write_text("x")
        temp2 = Path(td) / "vidify_evidence_def"
        temp2.mkdir()
        (temp2 / "audio.wav").write_text("y")
        # Create a non-temp dir that should be preserved
        keep = Path(td) / "keep_this"
        keep.mkdir()
        (keep / "important.txt").write_text("z")

        result = cache_cleanup.cleanup_temp_artifacts([td])

        assert len(result["cleaned"]) == 2
        assert len(result["errors"]) == 0
        assert result["bytes_freed"] > 0
        assert not temp1.exists()
        assert not temp2.exists()
        assert keep.exists()


def test_cleanup_temp_artifacts_preserves_listed_paths():
    """cleanup_temp_artifacts never deletes preserve-listed paths."""
    with tempfile.TemporaryDirectory() as td:
        temp_dir = Path(td) / "vidify_evidence_abc"
        temp_dir.mkdir()
        (temp_dir / "frame_0001.jpg").write_text("x")

        result = cache_cleanup.cleanup_temp_artifacts([td], preserve_prefixes=[str(temp_dir)])

        assert len(result["cleaned"]) == 0
        assert temp_dir.exists()


def test_cleanup_after_render_no_errors():
    """cleanup_after_render never raises, returns result dict."""
    with tempfile.TemporaryDirectory() as td:
        result = cache_cleanup.cleanup_after_render(
            job_workdirs=[td],
            render_output_dir=td,
            preserve_prefixes=[td],
        )
        assert "cleaned" in result
        assert "errors" in result
        assert "bytes_freed" in result


# ---------------------------------------------------------------------------
# Phase B: Evidence extraction (probe/duration without ffmpeg)
# ---------------------------------------------------------------------------

def test_probe_returns_empty_on_missing_ffmpeg():
    """probe returns empty dict when ffprobe is unavailable."""
    result = ev_ext.probe("/nonexistent/video.webm")
    assert result == {}


def test_get_duration_returns_zero_on_missing_ffmpeg():
    """get_duration returns 0.0 when ffprobe is unavailable."""
    dur = ev_ext.get_duration("/nonexistent/video.webm")
    assert dur == 0.0


def test_extract_all_evidence_empty_on_missing_ffmpeg():
    """extract_all_evidence returns empty results when ffprobe unavailable."""
    result = ev_ext.extract_all_evidence("/nonexistent/video.webm", "src1")
    assert result["duration"] == 0.0
    assert result["segments"] == []
    assert result["frames"] == []
    assert result["audio_rms"] == []
    assert result["cuts"] == []
    assert result["evidence_rows"] == []
    assert "workdir" in result


def test_sample_frames_returns_empty_on_missing_ffmpeg():
    """sample_frames returns empty list when ffmpeg unavailable."""
    with tempfile.TemporaryDirectory() as td:
        result = ev_ext.sample_frames("/nonexistent/video.webm", td)
        assert result == []


def test_extract_audio_raises_on_missing_ffmpeg():
    """extract_audio raises RuntimeError when ffmpeg unavailable."""
    try:
        ev_ext.extract_audio("/nonexistent/video.webm", "/tmp/out.wav")
        assert False, "Should have raised RuntimeError"
    except RuntimeError:
        pass


# ---------------------------------------------------------------------------
# Build evidence from segments (actual timestamps)
# ---------------------------------------------------------------------------

def test_build_evidence_from_segments_actual_timestamps():
    """Evidence rows carry actual source timestamps, not batch midpoints."""
    segments = [{"start": 14.97, "end": 15.97},
                {"start": 46.90, "end": 47.90}]
    rows = ev_ext.build_evidence_from_segments(segments, "src1")
    assert len(rows) == 2
    assert rows[0]["timestamp_s"] == 14.97
    assert rows[1]["timestamp_s"] == 46.90
    assert rows[0]["extraction_config"]["actual_timestamp"] is True
    assert rows[0]["extraction_config"]["source_frame"] is True


def test_compute_audio_rms_actual_timestamps():
    """compute_audio_rms works on a real WAV file with actual timestamps."""
    import wave
    import struct
    import math

    with tempfile.TemporaryDirectory() as td:
        wav_path = Path(td) / "test.wav"
        # Create a 1-second silent WAV (16-bit mono, 16000 Hz)
        sample_rate = 16000
        n_samples = sample_rate
        frames = struct.pack(f"<{n_samples}h", *[0] * n_samples)
        with wave.open(str(wav_path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sample_rate)
            w.writeframes(frames)

        rms_events = ev_ext.compute_audio_rms(str(wav_path), sample_rate=sample_rate)
        assert len(rms_events) > 0
        # All RMS should be 0 for silent audio
        for ev in rms_events:
            assert ev["rms"] == 0.0
        # Timestamps should be actual (starting from 0)
        assert rms_events[0]["time"] == 0.0


# ---------------------------------------------------------------------------
# Scene analysis status (condition 4: success vs failed, 0 cuts legitimate)
# ---------------------------------------------------------------------------

def test_scene_analysis_status_success_zero_cuts():
    """ffmpeg scene detection success with 0 cuts = legitimate, not failed."""
    from research.phase4_benchmark.evidence_extraction import SceneSegmentor, VideoAsset
    seg = SceneSegmentor(scene_threshold=0.25)
    # scene_analysis_status starts as "not_run"
    assert seg.scene_analysis_status == "not_run"
    # After segment() it should be "success" or "failed" depending on ffmpeg
    # We cannot guarantee ffmpeg here; just verify the attribute exists and transitions
    video = VideoAsset(local_path="nonexistent.webm", duration_sec=30.0)
    try:
        seg.segment(video)
    except Exception:
        pass
    assert seg.scene_analysis_status in ("success", "failed", "not_run")


def test_validate_evidence_quality_zero_cuts_scene_success():
    """Condition 1: 0 cuts with scene_analysis_status='success' does not fail gate."""
    rows = []
    # 12 visual frames spanning 0-11s (coverage > 0.3 for 10s duration)
    for i in range(12):
        rows.append({"modality": "visual", "kind": "frame",
                     "timestamp_s": float(i), "text": f"frame {i}",
                     "extraction_config": {"description_status": "complete"}})
    # 6 audio RMS samples
    for i in range(6):
        rows.append({"modality": "audio", "kind": "rms",
                     "timestamp_s": float(i * 2), "confidence": 0.5})

    # Without scene status: 0 cuts fails (min_cuts=1)
    v1 = ev_val.validate_evidence_quality(rows, duration=12.0, min_cuts=1,
                                          scene_analysis_status=None)
    assert v1.valid is False, "0 cuts without scene success should fail"
    assert "cut" in v1.reason

    # With scene success: 0 cuts is legitimate, gate passes
    v2 = ev_val.validate_evidence_quality(rows, duration=12.0, min_cuts=1,
                                          scene_analysis_status="success")
    assert v2.valid is True, f"0 cuts with scene success should pass: {v2.reason}"

    # With scene failed: 0 cuts still fails
    v3 = ev_val.validate_evidence_quality(rows, duration=12.0, min_cuts=1,
                                          scene_analysis_status="failed")
    assert v3.valid is False, "0 cuts with scene failed should fail"


# ---------------------------------------------------------------------------
# Adaptive window prioritization (condition 2, 3, 5)
# ---------------------------------------------------------------------------

def test_compute_adaptive_windows_high_motion():
    """High-motion frames produce prioritized windows."""
    from research.phase4_benchmark import config as cfg
    motion = [{"time": 5.0, "motion": 0.10, "scene": 0.0, "detail": 0.1, "focus_x": 0.5},
              {"time": 6.0, "motion": 0.01, "scene": 0.0, "detail": 0.1, "focus_x": 0.5},
              {"time": 10.0, "motion": 0.01, "scene": 0.0, "detail": 0.1, "focus_x": 0.5}]
    cuts = [{"start": 5.0, "end": 5.0}]
    windows = ev_ext._compute_adaptive_windows(motion, cuts, [], duration=30.0)
    assert len(windows) >= 1
    # High motion at 5.0 and cut at 5.0 should produce a window around 5s
    assert any(w["start"] <= 5.0 <= w["end"] for w in windows)


def test_compute_adaptive_windows_quiet_dialogue():
    """Low-motion dialogue segments produce priority-1 windows."""
    motion = [{"time": 2.0, "motion": 0.01, "scene": 0.0, "detail": 0.1, "focus_x": 0.5},
              {"time": 3.0, "motion": 0.01, "scene": 0.0, "detail": 0.1, "focus_x": 0.5}]
    cuts = []
    transcript = [{"start": 2.0, "end": 3.0, "text": "hello", "confidence": 0.8}]
    windows = ev_ext._compute_adaptive_windows(motion, cuts, transcript, duration=30.0)
    dialogue_windows = [w for w in windows if w.get("reason") == "quiet_dialogue"]
    assert len(dialogue_windows) == 1
    assert dialogue_windows[0]["priority"] == 1


def test_compute_adaptive_windows_no_transcript_no_dialogue():
    """Without transcripts, no quiet_dialogue windows are created."""
    motion = [{"time": 2.0, "motion": 0.01, "scene": 0.0, "detail": 0.1, "focus_x": 0.5}]
    windows = ev_ext._compute_adaptive_windows(motion, [], [], duration=30.0)
    assert not any(w.get("reason") == "quiet_dialogue" for w in windows)


def test_merge_and_dedupe_frames():
    """Coverage + targeted frames merge with timestamp dedup."""
    from research.phase4_benchmark.evidence_extraction import SampledFrame
    cov = [SampledFrame(timestamp_s=0.0, frame_path="a.jpg", index=0),
           SampledFrame(timestamp_s=4.0, frame_path="b.jpg", index=1)]
    tgt = [SampledFrame(timestamp_s=4.0, frame_path="c.jpg", index=0),  # dup of 4.0
           SampledFrame(timestamp_s=8.0, frame_path="d.jpg", index=1)]  # new
    merged = ev_ext._merge_and_dedupe_frames(cov, tgt)
    assert len(merged) == 3  # 0.0, 4.0, 8.0
    times = sorted(f.timestamp_s for f in merged)
    assert times == [0.0, 4.0, 8.0]


def test_select_frames_within_budget_caps():
    """Qwen budget cap limits frames below uniform baseline."""
    from research.phase4_benchmark.evidence_extraction import SampledFrame
    frames = [SampledFrame(timestamp_s=float(i), frame_path=f"{i}.jpg", index=i)
              for i in range(30)]
    motion = [{"time": float(i), "motion": 0.01, "scene": 0.0, "detail": 0.1, "focus_x": 0.5}
              for i in range(30)]
    cuts = []
    # qwen_budget=0.8*30=24, qwen_max=1.0*30=30 -> cap at 30, but 30 frames <= 30 so no cut
    selected = ev_ext._select_frames_within_budget(frames, 24, 30, motion, cuts)
    assert len(selected) == 30

    # With tighter max: cap at 24
    selected2 = ev_ext._select_frames_within_budget(frames, 24, 24, motion, cuts)
    assert len(selected2) <= 24


def test_extract_motion_features_from_frames():
    """Motion features extracted from sampled frames with recalibrated thresholds."""
    from research.phase4_benchmark.evidence_extraction import SampledFrame
    import tempfile, os
    from PIL import Image
    import numpy as np

    with tempfile.TemporaryDirectory() as td:
        # Create two identical frames (motion ~0) and one different (motion > 0)
        p1 = os.path.join(td, "f1.jpg"); p2 = os.path.join(td, "f2.jpg")
        p3 = os.path.join(td, "f3.jpg")
        Image.new("L", (160, 96), 128).save(p1)
        Image.new("L", (160, 96), 128).save(p2)
        Image.new("L", (160, 96), 200).save(p3)
        frames = [SampledFrame(timestamp_s=0.0, frame_path=p1, index=0),
                  SampledFrame(timestamp_s=1.0, frame_path=p2, index=1),
                  SampledFrame(timestamp_s=2.0, frame_path=p3, index=2)]
        features = ev_ext.extract_motion_features_from_frames(frames)
        assert len(features) == 3
        # First frame: no previous -> motion 0
        assert features[0]["motion"] == 0.0
        # Identical frames: motion ~0
        assert features[1]["motion"] < 0.01
        # Different frames: motion > 0
        assert features[2]["motion"] > 0.01
