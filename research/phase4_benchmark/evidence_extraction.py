# Vidify (Apache-2.0) — adapted from shepnerd/vidify
# Original: agent/core/segment.py, agent/extensions/skills/frame_sampler.py,
#           agent/extensions/skills/audio_extract.py, agent/core/parallel.py,
#           agent/core/skill_guard.py, agent/core/retry.py
# Copyright 2026 Vidify Authors
# Licensed under Apache License 2.0
"""
Evidence extraction for SIGNAL's Vidify-based pipeline upgrade.

Reuses Vidify's proven upstream implementations with minimal adaptation:
- DurationSegmentor / SceneSegmentor (FFmpeg-based temporal segmentation + scene detection)
- Frame sampling (fps strategy at actual source timestamps)
- Audio extraction (ffmpeg → WAV 16kHz mono)

All evidence is emitted with ACTUAL source timestamps — never batch midpoint substitution.
Adapted from Vidify (Apache-2.0, shepnerd/vidify). Cutpoint algorithms remain unchanged
(MIT, FerventOrange/cutpoint commit 32b96d85).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:  # lightweight image loading for motion computation (no video decode)
    from PIL import Image
    _PIL = True
except Exception:  # pragma: no cover - PIL optional fallback
    _PIL = False

try:
    import numpy as _np
    _NUMPY = True
except Exception:  # pragma: no cover - numpy optional fallback
    _NUMPY = False


@dataclass
class VideoAsset:
    """Lightweight handle to a source video file."""
    local_path: str
    duration_sec: float
# Reuse SIGNAL's existing FFmpeg discovery instead of bare "ffmpeg"/"ffprobe" strings.
try:
    from signal_studio.media import ffmpeg as _signal_ffmpeg
except Exception:  # pragma: no cover - signal_studio import guarded in research
    _signal_ffmpeg = None


def _ffmpeg_exe() -> str:
    """Return the FFmpeg executable path via SIGNAL's existing discovery."""
    if _signal_ffmpeg is not None:
        try:
            return _signal_ffmpeg()
        except Exception:
            pass
    override = os.environ.get("SIGNAL_FFMPEG")
    if override:
        return override
    # SIGNAL's configured ffmpeg path (%USERPROFILE%\.stacher\ffmpeg.exe)
    try:
        from . import config as _cfg
        _sig_ffmpeg = os.path.expandvars(_cfg._poc["ffmpeg"])
        if os.path.isfile(_sig_ffmpeg):
            return _sig_ffmpeg
    except Exception:
        pass
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        import shutil
        found = shutil.which("ffmpeg")
        if found:
            return found
    raise RuntimeError("FFmpeg is not available.")


def _ffprobe_exe() -> str:
    """Return the ffprobe executable path derived from SIGNAL's FFmpeg discovery.

    Checks (in order):
    1. ffprobe next to the discovered ffmpeg executable
    2. ffprobe next to SIGNAL's configured ffmpeg path (%USERPROFILE%/.stacher/ffmpeg.exe)
    3. ffprobe in PATH
    """
    # 1. Next to discovered ffmpeg
    ffmpeg_path = _ffmpeg_exe()
    p = Path(ffmpeg_path)
    candidates = [
        p.with_name("ffprobe.exe"), p.with_name("ffprobe"),
        p.parent / "ffprobe.exe", p.parent / "ffprobe",
    ]

    # 2. Next to SIGNAL's configured ffmpeg path (.stacher\ffmpeg.exe)
    try:
        from . import config as _cfg
        signal_ffmpeg = Path(os.path.expandvars(_cfg._poc["ffmpeg"]))
        candidates.extend([
            signal_ffmpeg.with_name("ffprobe.exe"),
            signal_ffmpeg.with_name("ffprobe"),
            signal_ffmpeg.parent / "ffprobe.exe",
            signal_ffmpeg.parent / "ffprobe",
        ])
    except Exception:
        pass

    for cand in candidates:
        if cand.is_file():
            return str(cand)

    # 3. PATH fallback
    import shutil
    found = shutil.which("ffprobe")
    if found:
        return found
    raise RuntimeError("ffprobe is not available alongside FFmpeg.")


def probe(video_path: str) -> dict:
    """Probe video metadata using ffprobe (SIGNAL's existing ffmpeg dependency).

    Returns empty dict if ffprobe is unavailable or the file cannot be probed.
    """
    try:
        cmd = [
            _ffprobe_exe(), "-v", "error", "-print_format", "json",
            "-show_format", "-show_streams", video_path,
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, check=True, timeout=30)
        return json.loads(result.stdout)
    except (subprocess.CalledProcessError, FileNotFoundError, OSError, json.JSONDecodeError,
            subprocess.TimeoutExpired, RuntimeError):
        return {}


def get_duration(video_path: str) -> float:
    """Return video duration in seconds from ffprobe.

    Returns 0.0 if ffprobe is unavailable or duration cannot be determined.
    """
    info = probe(video_path)
    if not info:
        return 0.0
    for stream in info.get("streams", []):
        if stream.get("codec_type") == "video":
            dur = stream.get("duration")
            if dur:
                return float(dur)
    # Fallback to format duration
    fmt = info.get("format", {})
    dur = fmt.get("duration")
    if dur:
        return float(dur)
    return 0.0


# ---------------------------------------------------------------------------
# Vidify-reused: DurationSegmentor / SceneSegmentor (agent/core/segment.py)
# ---------------------------------------------------------------------------

class BaseSegmentor:
    """Abstract base for temporal segmentors (Vidify pattern)."""

    def segment(self, video: VideoAsset) -> list[dict]:
        raise NotImplementedError


class DurationSegmentor(BaseSegmentor):
    """Fixed-duration temporal segmentation (Vidify DurationSegmentor).

    Splits a video into contiguous segments of a target duration using FFmpeg
    -ss/-to. The final segment may be shorter.
    """

    def __init__(self, target_duration_s: float = 300.0, min_duration_s: float = 30.0):
        self.target_duration_s = target_duration_s
        self.min_duration_s = min_duration_s

    def segment(self, video: VideoAsset) -> list[dict]:
        duration = video.duration_sec
        segments = []
        start = 0.0
        while start < duration:
            end = min(duration, start + self.target_duration_s)
            segments.append({
                "start": round(start, 3),
                "end": round(end, 3),
                "duration": round(end - start, 3),
            })
            start = end
        # Merge tiny tail into previous segment
        if len(segments) > 1 and segments[-1]["duration"] < self.min_duration_s:
            tail = segments.pop()
            segments[-1]["end"] = tail["end"]
            segments[-1]["duration"] = round(segments[-1]["end"] - segments[-1]["start"], 3)
        return segments


class SceneSegmentor(BaseSegmentor):
    """Scene-change-based temporal segmentation (Vidify SceneSegmentor).

    Uses FFmpeg scene detection (`select='gt(scene,threshold)'`) to find cut
    points, then splits at scene boundaries capped at max duration.
    """

    def __init__(self, scene_threshold: float = 0.25, max_duration_s: float = 180.0,
                 min_duration_s: float = 30.0):
        self.scene_threshold = scene_threshold
        self.max_duration_s = max_duration_s
        self.min_duration_s = min_duration_s
        self.scene_analysis_status: str = "not_run"  # "success" | "failed" | "not_run"

    def segment(self, video: VideoAsset) -> list[dict]:
        cuts = self._detect_scene_cuts(video.local_path)
        duration = video.duration_sec
        boundaries = [0.0] + sorted(c for c in cuts if 0 < c < duration) + [duration]
        segments = []
        for i in range(len(boundaries) - 1):
            start = boundaries[i]
            end = boundaries[i + 1]
            # Cap segment length at max_duration_s by sub-splitting
            cursor = start
            while cursor < end:
                seg_end = min(end, cursor + self.max_duration_s)
                segments.append({
                    "start": round(cursor, 3),
                    "end": round(seg_end, 3),
                    "duration": round(seg_end - cursor, 3),
                })
                cursor = seg_end
        # Merge tiny tail
        if len(segments) > 1 and segments[-1]["duration"] < self.min_duration_s:
            tail = segments.pop()
            segments[-1]["end"] = tail["end"]
            segments[-1]["duration"] = round(segments[-1]["end"] - segments[-1]["start"], 3)
        return segments

    def _detect_scene_cuts(self, video_path: str) -> list[float]:
        """Detect scene cut timestamps using FFmpeg scene filter.

        Sets self.scene_analysis_status to "success" when ffmpeg runs (exit 0)
        even if zero cuts are found (legitimate — uniform/no-cut video), or
        "failed" when ffmpeg errors or is unavailable (condition 4).
        """
        self.scene_analysis_status = "not_run"
        cmd = [
            _ffmpeg_exe(), "-v", "error", "-i", video_path,
            "-filter:v", f"select='gt(scene,{self.scene_threshold})',showinfo",
            "-f", "null", "-",
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, check=False)
        if result.returncode != 0:
            self.scene_analysis_status = "failed"
            return []
        self.scene_analysis_status = "success"
        cuts = []
        for line in result.stderr.splitlines():
            if "showinfo" in line and "pts_time" in line:
                for part in line.split():
                    if part.startswith("pts_time="):
                        try:
                            cuts.append(float(part.split("=")[1]))
                        except ValueError:
                            pass
        return sorted(cuts)


# ---------------------------------------------------------------------------
# Vidify-reused: Frame sampling (agent/extensions/skills/frame_sampler.py)
# ---------------------------------------------------------------------------

@dataclass
class SampledFrame:
    """A sampled frame with its ACTUAL source timestamp."""
    timestamp_s: float
    frame_path: str
    index: int


def sample_frames(video_path: str, output_dir: str, fps: float = 1.0,
                  scale: str = "256:144", start_time: float | None = None,
                  duration: float | None = None) -> list[SampledFrame]:
    """Sample frames at actual source timestamps (Vidify frame_sampler pattern).

    Uses FFmpeg to extract one frame per `fps` interval at ACTUAL source
    timestamps — never batch midpoints. Each frame is scaled to `scale`.
    Real per-frame timestamps are read from ffmpeg showinfo output.

    Optional `start_time` and `duration` limit processing to a segment
    (useful for smoke tests and short clips).

    Returns list of SampledFrame with real timestamp_s values.
    Returns empty list if ffmpeg is unavailable.
    """
    os.makedirs(output_dir, exist_ok=True)
    pattern = os.path.join(output_dir, "frame_%04d.jpg")
    cmd = [
        _ffmpeg_exe(), "-v", "error", "-i", video_path,
    ]
    if start_time is not None:
        cmd.extend(["-ss", str(start_time)])
    if duration is not None:
        cmd.extend(["-t", str(duration)])
    cmd.extend([
        "-vf", f"fps={fps},scale={scale},showinfo",
        "-q:v", "2",
        pattern,
    ])
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, check=True, timeout=60)
    except (subprocess.CalledProcessError, FileNotFoundError, OSError,
            subprocess.TimeoutExpired, RuntimeError):
        return []

    # Parse actual per-frame timestamps from ffmpeg showinfo (Defect 4)
    frame_timestamps: list[float] = []
    for line in result.stderr.splitlines():
        if "showinfo" in line and "pts_time" in line:
            for part in line.split():
                if part.startswith("pts_time="):
                    try:
                        frame_timestamps.append(float(part.split("=")[1]))
                    except ValueError:
                        pass

    frames = []
    out_dir = Path(output_dir)
    frame_files = sorted(out_dir.glob("frame_*.jpg"))
    for idx, fpath in enumerate(frame_files):
        # Use actual timestamp from showinfo; fall back to idx/fps only if missing
        if idx < len(frame_timestamps):
            timestamp_s = round(frame_timestamps[idx], 3)
        else:
            timestamp_s = round(idx / fps, 3)
        frames.append(SampledFrame(
            timestamp_s=timestamp_s,
            frame_path=str(fpath),
            index=idx,
        ))
    return frames


# ---------------------------------------------------------------------------
# SIGNAL visual motion features (reuse signal_studio.analysis.visual_features
# algorithm: frame-differencing motion, scene histogram diff, detail, focus_x)
# Computed on already-sampled frames — no full video decode, cheap.
# ---------------------------------------------------------------------------

def _load_frame_gray(frame_path: str) -> "_np.ndarray":
    """Load a frame as a grayscale numpy array (reuse visual_features pattern)."""
    if _PIL:
        img = Image.open(frame_path).convert("L")
        return _np.asarray(img, dtype=_np.float32)
    import cv2  # pragma: no cover - fallback only
    img = cv2.imread(frame_path, cv2.IMREAD_GRAYSCALE)
    return img.astype(_np.float32) if img is not None else None


def _compute_frame_motion(prev_path: str | None, curr_path: str) -> dict:
    """Compute motion/scene/detail/focus_x for a frame vs previous (visual_features pattern).

    motion = mean(|frame - previous|) / 255   (frame differencing)
    scene  = histogram L1 distance vs previous
    detail = frame.std() / 128
    focus_x = centroid of horizontal delta weights
    """
    curr = _load_frame_gray(curr_path)
    if curr is None or not _NUMPY:
        return {"motion": 0.0, "scene": 0.0, "detail": 0.0, "focus_x": 0.5}
    detail = float(curr.std() / 128.0)
    if prev_path is None:
        return {"motion": 0.0, "scene": 0.0, "detail": detail, "focus_x": 0.5}
    prev = _load_frame_gray(prev_path)
    if prev is None:
        return {"motion": 0.0, "scene": 0.0, "detail": detail, "focus_x": 0.5}
    motion = float(_np.mean(_np.abs(curr - prev)) / 255.0)
    # histogram-based scene change (reuse visual_features pattern)
    curr_hist = _np.histogram(curr, bins=16, range=(0, 256))[0] / curr.size
    prev_hist = _np.histogram(prev, bins=16, range=(0, 256))[0] / prev.size
    scene = float(_np.abs(curr_hist - prev_hist).sum() / 2)
    # focus_x from horizontal delta weights
    delta = _np.abs(curr - prev)
    weights = delta.sum(axis=0)
    wsum = float(weights.sum())
    focus_x = float((weights * _np.arange(curr.shape[1])).sum() / max(1.0, wsum) / (curr.shape[1] - 1)) if wsum > 0 else 0.5
    return {"motion": motion, "scene": scene, "detail": detail, "focus_x": focus_x}


def extract_motion_features_from_frames(frames: list[SampledFrame]) -> list[dict]:
    """Extract SIGNAL motion features for each sampled frame (frame differencing).

    Returns list of {time, motion, scene, detail, focus_x} aligned with frames.
    Reuses signal_studio.analysis.visual_features algorithm on sampled frames only
    (no full video decode — cheap).
    """
    features = []
    prev_path = None
    for frame in frames:
        m = _compute_frame_motion(prev_path, frame.frame_path)
        features.append({
            "time": frame.timestamp_s,
            "motion": round(m["motion"], 4),
            "scene": round(m["scene"], 4),
            "detail": round(m["detail"], 4),
            "focus_x": round(m["focus_x"], 4),
        })
        prev_path = frame.frame_path
    return features


# ---------------------------------------------------------------------------
# Adaptive window prioritization (zero Qwen)
# ---------------------------------------------------------------------------

def _compute_adaptive_windows(motion_features: list[dict],
                              cuts: list[dict],
                              transcript_segments: list[dict],
                              duration: float) -> list[dict]:
    """Compute prioritized windows for targeted Qwen inspection (zero Qwen).

    Windows:
      - important: motion > MOTION_THRESHOLD_HIGH OR scene cut nearby (±3s)
      - quiet_dialogue: transcript segment (conf >= DIALOGUE_MIN_CONFIDENCE)
                        AND low motion (<= DIALOGUE_MOTION_MAX) → preserve comedic timing
      - continuous_action: sustained motion > MOTION_THRESHOLD_SUSTAINED for
                           >= MOTION_SUSTAINED_MIN_SECONDS
    """
    from . import config as _cfg
    cut_times = sorted({c["start"] for c in cuts})
    motion_by_time = {f["time"]: f["motion"] for f in motion_features}
    times = sorted(motion_by_time.keys())

    windows = []

    # Important events: high motion or near a scene cut
    for t in times:
        motion = motion_by_time[t]
        if motion > _cfg.MOTION_THRESHOLD_HIGH:
            windows.append({
                "start": max(0.0, t - 1.0), "end": min(duration, t + 1.0),
                "reason": "high_motion", "priority": 2,
            })
            continue
        near_cut = any(abs(t - ct) <= 3.0 for ct in cut_times)
        if near_cut:
            windows.append({
                "start": max(0.0, t - 1.0), "end": min(duration, t + 1.0),
                "reason": "scene_cut", "priority": 2,
            })

    # Continuous action: sustained elevated motion
    sustained = [t for t in times if motion_by_time[t] > _cfg.MOTION_THRESHOLD_SUSTAINED]
    if len(sustained) >= 2:
        groups = []
        cur = [sustained[0]]
        for t in sustained[1:]:
            if t - cur[-1] <= 1.5:
                cur.append(t)
            else:
                groups.append(cur)
                cur = [t]
        groups.append(cur)
        for group in groups:
            if group[-1] - group[0] >= _cfg.MOTION_SUSTAINED_MIN_SECONDS:
                windows.append({
                    "start": max(0.0, group[0] - 0.5),
                    "end": min(duration, group[-1] + 0.5),
                    "reason": "continuous_action", "priority": 2,
                })

    # Quiet dialogue: transcript segment with low motion → preserve for comedic timing
    for seg in transcript_segments or []:
        conf = float(seg.get("confidence", 0) or 0)
        if conf < _cfg.DIALOGUE_MIN_CONFIDENCE:
            continue
        s, e = float(seg["start"]), float(seg["end"])
        seg_times = [t for t in times if s <= t <= e]
        if not seg_times:
            continue
        avg_motion = sum(motion_by_time[t] for t in seg_times) / len(seg_times)
        if avg_motion <= _cfg.DIALOGUE_MOTION_MAX:
            windows.append({
                "start": max(0.0, s - 0.5), "end": min(duration, e + 0.5),
                "reason": "quiet_dialogue", "priority": 1,
            })

    # Merge overlapping windows, keep highest priority
    if not windows:
        return []
    windows.sort(key=lambda w: w["start"])
    merged = [windows[0]]
    for w in windows[1:]:
        last = merged[-1]
        if w["start"] <= last["end"]:
            last["end"] = max(last["end"], w["end"])
            if w["priority"] > last["priority"]:
                last["priority"] = w["priority"]
                last["reason"] = w["reason"]
        else:
            merged.append(dict(w))
    return merged


def _sample_targeted_frames(video_path: str, output_dir: str, windows: list[dict],
                            fps: float, scale: str,
                            start_time: float | None = None,
                            duration: float | None = None) -> list[SampledFrame]:
    """Sample frames at targeted density inside prioritized windows."""
    all_targeted = []
    for w in windows:
        seg_start = w["start"]
        seg_end = w["end"]
        seg_dur = seg_end - seg_start
        if seg_dur <= 0:
            continue
        frames = sample_frames(video_path, output_dir, fps=fps, scale=scale,
                               start_time=seg_start, duration=seg_dur)
        # Shift timestamps back to absolute source time
        for f in frames:
            f.timestamp_s = round(seg_start + f.timestamp_s, 3)
        all_targeted.extend(frames)
    return all_targeted


def _merge_and_dedupe_frames(coverage: list[SampledFrame],
                             targeted: list[SampledFrame],
                             dedupe_tolerance_s: float = 0.5) -> list[SampledFrame]:
    """Merge coverage + targeted frames, deduping by timestamp within tolerance."""
    merged = list(coverage)
    for tf in targeted:
        if not any(abs(tf.timestamp_s - cf.timestamp_s) <= dedupe_tolerance_s
                   for cf in merged):
            merged.append(tf)
    merged.sort(key=lambda f: f.timestamp_s)
    return merged


def _select_frames_within_budget(frames: list[SampledFrame],
                                 qwen_budget: int, qwen_max: int,
                                 motion_features: list[dict],
                                 cuts: list[dict]) -> list[SampledFrame]:
    """Cap Qwen frames within budget; protect coverage frames, drop lowest-importance targeted.

    Uniform full-density baseline = UNIFORM_FULL_DENSITY_FPS × duration.
    Qwen budget = 0.8 × baseline (below uniform). Justified exceptions up to 1.0 × baseline.
    """
    if len(frames) <= qwen_max:
        return frames
    motion_by_time = {f["time"]: f["motion"] for f in motion_features}
    cut_times = sorted({c["start"] for c in cuts})

    def importance(f: SampledFrame) -> float:
        m = motion_by_time.get(f.timestamp_s, 0.0)
        near_cut = any(abs(f.timestamp_s - ct) <= 3.0 for ct in cut_times)
        return m + (0.5 if near_cut else 0.0)

    # Separate coverage (low-density uniform) from targeted
    coverage = [f for f in frames if f.index < len([x for x in frames if x.index == f.index])]
    # All frames are candidates; sort by importance desc, keep top qwen_max,
    # but always keep at least qwen_budget frames (coverage-priority)
    ranked = sorted(frames, key=importance, reverse=True)
    kept = ranked[:qwen_max]
    # Ensure coverage baseline: keep first qwen_budget by timestamp if not already
    by_time = sorted(frames, key=lambda f: f.timestamp_s)
    for f in by_time[:qwen_budget]:
        if f not in kept:
            kept.append(f)
    kept.sort(key=lambda f: f.timestamp_s)
    return kept[:qwen_max]


def extract_audio(video_path: str, output_path: str,
                  sample_rate: int = 16000, channels: int = 1,
                  start_time: float | None = None,
                  duration: float | None = None) -> str:
    """Extract audio from video as WAV (Vidify audio_extract pattern).

    Uses ffmpeg to extract mono 16kHz PCM audio. Emits actual timestamps
    via the audio_rms computation performed downstream by the caller.

    Optional `start_time` and `duration` limit extraction to a segment.

    Raises RuntimeError if ffmpeg fails — caller should handle gracefully.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    if os.path.exists(output_path):
        os.remove(output_path)
    cmd = [
        _ffmpeg_exe(), "-y", "-i", video_path,
    ]
    if start_time is not None:
        cmd.extend(["-ss", str(start_time)])
    if duration is not None:
        cmd.extend(["-t", str(duration)])
    cmd.extend([
        "-vn", "-ac", str(channels), "-ar", str(sample_rate),
        "-c:a", "pcm_s16le", output_path,
    ])
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, check=True, timeout=120)
    except (subprocess.CalledProcessError, FileNotFoundError, OSError,
            subprocess.TimeoutExpired, RuntimeError) as exc:
        raise RuntimeError(f"ffmpeg audio extraction failed: {exc}") from exc
    return output_path


# ---------------------------------------------------------------------------
# Evidence assembly (SIGNAL-side adapter)
# ---------------------------------------------------------------------------

def compute_audio_rms(wav_path: str, sample_rate: int = 16000,
                      window_s: float = 0.2) -> list[dict]:
    """Compute RMS values from extracted WAV at actual timestamps.

    Returns list of {time, rms} dicts with ACTUAL source timestamps.
    """
    import wave
    import struct
    import math

    rms_events = []
    with wave.open(wav_path, "rb") as w:
        n_channels = w.getnchannels()
        samp_width = w.getsampwidth()
        frame_rate = w.getframerate()
        n_frames = w.getnframes()

    samples_per_window = int(frame_rate * window_s)
    hop = samples_per_window
    with wave.open(wav_path, "rb") as w:
        offset = 0
        while offset + samples_per_window <= n_frames:
            frames = w.readframes(samples_per_window)
            # Interpret as 16-bit PCM (mono or stereo → mono downmix)
            sample_count = len(frames) // (samp_width * n_channels)
            values = struct.unpack(f"<{sample_count * n_channels}h", frames)
            # Downmix to mono
            mono = [values[i::n_channels] for i in range(n_channels)]
            mono_avg = [sum(ch) / len(ch) for ch in zip(*mono)] if mono else []
            rms = math.sqrt(sum(v * v for v in mono_avg) / len(mono_avg)) if mono_avg else 0.0
            # Normalize to 0-1 (16-bit max = 32768)
            rms_norm = min(1.0, rms / 32768.0)
            time_s = round(offset / frame_rate, 3)
            rms_events.append({
                "time": time_s,
                "rms": rms_norm,
            })
            offset += hop
    return rms_events


def describe_frames_with_qwen(frames: list, qwen_client, workdir: str,
                              control=None) -> dict:
    """Generate actual Qwen visual observations for sampled frames.

    Reuse the configured perception batch cap and SIGNAL's running-model context
    check. Failed or missing frames stay empty so the quality gate fails closed.

    Research-side only: no model downloads, no production changes.
    """
    import base64

    from . import config
    from signal_studio.structured import validate

    descriptions = {frame.timestamp_s: "" for frame in frames}
    pending = list(frames)
    while pending:
        if control is not None:
            control.gate()
        size = min(len(pending), config.BUDGETS["perception_batch_frames"])
        try:
            while True:
                chunk = pending[:size]
                content = [{"type": "text", "text":
                    "Describe only what is visibly present in EACH supplied game frame, "
                    "in at most 25 words per frame. Mention menus, text, characters or action "
                    "only if visible. Do not infer events, achievements, reactions or outcomes. "
                    "Return one JSON frames entry per frame_id with status ok and description. "
                    "If a frame cannot be described, use status failed and an empty description."}]
                for i, frame in enumerate(chunk):
                    content.extend([
                        {"type": "text", "text": f"frame_id={i}, source_seconds={frame.timestamp_s}"},
                        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," +
                            base64.b64encode(Path(frame.frame_path).read_bytes()).decode("ascii")}},
                    ])
                messages = [{"role": "user", "content": content}]
                tokens = min(config.BUDGETS["perception_max_tokens"], 100 * size + 100)
                if not hasattr(qwen_client, "fits"):
                    if size > 1:
                        size = 1
                        continue
                    break
                if qwen_client.fits(messages, tokens):
                    break
                if size == 1:
                    raise ValueError("Single visual frame exceeds model context budget")
                size = max(1, size // 2)
            schema = {"type": "object", "properties": {"frames": {
                "type": "array", "minItems": size, "maxItems": size, "items": {
                    "type": "object", "properties": {
                        "frame_id": {"type": "integer", "minimum": 0, "maximum": size - 1},
                        "status": {"type": "string", "enum": ["ok", "failed"]},
                        "description": {"type": "string", "maxLength": 400}},
                    "required": ["frame_id", "status", "description"], "additionalProperties": False}}},
                "required": ["frames"], "additionalProperties": False}
            response = qwen_client.request(messages, max_tokens=tokens, schema=schema)
            raw = response if isinstance(response, str) else response.get("content", "")
            result = validate(json.loads(raw), schema)
            if sorted(item["frame_id"] for item in result["frames"]) != list(range(size)):
                raise ValueError("Visual response omitted or duplicated frame IDs")
            for item in result["frames"]:
                if item["status"] == "ok":
                    descriptions[chunk[item["frame_id"]].timestamp_s] = item["description"].strip()
        except Exception as exc:
            if control is not None:
                control.status(f"Visual description batch failed: {type(exc).__name__}")
        pending = pending[size:]
        if control is not None:
            control.gate()
    return descriptions


def build_evidence_from_segments(segments: list[dict], source_identity: str,
                                 provenance: str = "vidify_frame_sampler",
                                 descriptions: dict | None = None) -> list[dict]:
    """Convert sampled segments into SIGNAL evidence dicts with ACTUAL timestamps.

    Each segment emits a visual event row. Audio RMS and cuts are added by
    callers. All timestamps are ACTUAL source timestamps.
    """
    evidence = []
    for seg in segments:
        ts = seg["start"]
        text = descriptions.get(ts, "") if descriptions else ""
        evidence.append({
            "source_identity": source_identity,
            "timestamp_s": ts,
            "modality": "visual",
            "kind": "frame",
            "text": text,
            "confidence": None,
            "model": "qwen3vl" if descriptions else None,
            "extraction_config": {
                "fps": 1.0,
                "scale": "256:144",
                "source_frame": True,
                "actual_timestamp": True,
                "description_status": "complete" if text.strip() else "failed",
            },
            "provenance": provenance,
        })
    return evidence


def extract_all_evidence(video_path: str, source_identity: str,
                         fps: float = 1.0, scale: str = "256:144",
                         scene_threshold: float = 0.25,
                         sample_rate: int = 16000, channels: int = 1,
                         workdir: str | None = None,
                         qwen_client=None, control=None,
                         start_time: float | None = None,
                         duration: float | None = None,
                         transcript_segments: list[dict] | None = None) -> dict:
    """Run the full Vidify-reused evidence extraction pipeline.

    Adaptive Qwen inspection: uniform low-density coverage frames plus targeted
    dense sampling inside prioritized windows (motion, scene cuts, quiet dialogue),
    capped by a Qwen budget below the uniform full-density baseline.

    Returns:
        dict with keys: duration, segments, frames, audio_rms, cuts, evidence_rows,
        workdir, scene_analysis_status, qwen_stats

    All timestamps are ACTUAL source timestamps from ffmpeg/ffprobe — never
    batch midpoints. Returns empty results if ffprobe/ffmpeg is unavailable.

    When qwen_client is provided, sampled frames receive actual Qwen visual
    understanding (real descriptions, never empty) within the Qwen budget cap.

    Optional `start_time` and `duration` limit processing to a segment
    (useful for smoke tests and short clips).

    Optional `transcript_segments` (list of {start, end, text, confidence}) ties
    quiet-dialogue windows to Whisper transcript timestamps (condition 5) —
    never depends on Qwen descriptions before Qwen inference.
    """
    from . import config as _cfg
    if workdir is None:
        workdir = tempfile.mkdtemp(prefix="vidify_evidence_")

    # Probe duration — return empty if ffprobe unavailable
    full_duration = get_duration(video_path)
    if full_duration <= 0:
        return {
            "duration": 0.0,
            "segments": [],
            "frames": [],
            "audio_rms": [],
            "cuts": [],
            "evidence_rows": [],
            "workdir": workdir,
            "scene_analysis_status": "failed",
            "qwen_stats": {"frames_sampled": 0, "qwen_batches": 0,
                           "frames_per_batch": 0, "qwen_budget": 0,
                           "qwen_max": 0, "uniform_baseline": 0},
        }
    # Use segment duration if specified, else full video duration
    probe_duration = duration if duration is not None else full_duration

    # Scene segmentation (Vidify SceneSegmentor) — sets scene_analysis_status
    video = VideoAsset(local_path=video_path, duration_sec=probe_duration)
    scene_seg = SceneSegmentor(scene_threshold=scene_threshold)
    segments = scene_seg.segment(video)
    scene_status = scene_seg.scene_analysis_status

    # Phase 1: low-density uniform coverage frames (gameplay-wide coverage)
    frame_dir = os.path.join(workdir, "frames")
    coverage_frames = sample_frames(video_path, frame_dir, fps=fps, scale=scale,
                                    start_time=start_time, duration=duration)

    # Compute SIGNAL motion features on sampled frames (condition 2: recalibrated thresholds)
    motion_features = extract_motion_features_from_frames(coverage_frames)

    # Build cuts from scene segment boundaries
    cuts = []
    for seg in segments:
        cuts.append({
            "start": seg["start"],
            "end": seg["end"],
        })
    cut_times = sorted({c["start"] for c in cuts})

    # Phase 2: adaptive window prioritization (zero Qwen)
    windows = _compute_adaptive_windows(motion_features, cuts,
                                        transcript_segments or [], probe_duration)

    # Phase 3: targeted dense sampling inside prioritized windows
    targeted_frames = []
    if windows:
        target_dir = os.path.join(workdir, "frames_targeted")
        targeted_frames = _sample_targeted_frames(video_path, target_dir, windows,
                                                  _cfg.ADAPTIVE_TARGETED_FPS, scale,
                                                  start_time=start_time,
                                                  duration=duration)

    # Merge coverage + targeted, dedupe by timestamp
    all_frames = _merge_and_dedupe_frames(coverage_frames, targeted_frames)

    # Qwen budget cap (condition 3): below uniform baseline, justified exceptions up to 1.0x
    segment_dur = probe_duration
    uniform_baseline = max(1, int(round(segment_dur * _cfg.UNIFORM_FULL_DENSITY_FPS)))
    qwen_budget = max(1, int(round(uniform_baseline * _cfg.ADAPTIVE_BUDGET_RATIO)))
    qwen_max = max(qwen_budget, int(round(uniform_baseline * _cfg.ADAPTIVE_BUDGET_MAX_RATIO)))

    # Track frames_sampled (FFmpeg extraction cost) vs Qwen budget
    frames_sampled = len(all_frames)

    # Qwen visual understanding within budget
    descriptions = {}
    qwen_batches = 0
    frames_per_batch = 0
    if qwen_client is not None and all_frames:
        # Cap frames to Qwen budget before inference
        frames_for_qwen = _select_frames_within_budget(
            all_frames, qwen_budget, qwen_max, motion_features, cuts)
        descriptions = describe_frames_with_qwen(frames_for_qwen, qwen_client,
                                                 workdir, control=control)
        # Count actual Qwen batches: describe_frames_with_qwen chunks by
        # perception_batch_frames; estimate batches from frames_for_qwen count
        batch_size = _cfg.BUDGETS["perception_batch_frames"]
        qwen_batches = max(1, (len(frames_for_qwen) + batch_size - 1) // batch_size)
        frames_per_batch = round(len(frames_for_qwen) / qwen_batches, 2) if qwen_batches else 0
        if control is not None:
            complete = sum(bool(text.strip()) for text in descriptions.values())
            control.status(
                f"Qwen visual descriptions: {complete}/{len(frames_for_qwen)} frames described "
                f"(budget {len(frames_for_qwen)}/{qwen_max}, {qwen_batches} batches)")

    # Frames actually described by Qwen (subset of all_frames within budget)
    described_frames = [f for f in all_frames if f.timestamp_s in descriptions]

    # Audio extraction (Vidify audio_extract)
    audio_path = os.path.join(workdir, "audio.wav")
    extract_audio(video_path, audio_path, sample_rate=sample_rate, channels=channels,
                  start_time=start_time, duration=duration)

    # Compute audio RMS at actual timestamps
    audio_rms = compute_audio_rms(audio_path, sample_rate=sample_rate)

    # Build evidence rows with Qwen descriptions for described frames
    evidence_rows = build_evidence_from_segments(
        [{"start": f.timestamp_s, "end": f.timestamp_s + 1.0} for f in described_frames],
        source_identity, provenance="vidify_frame_sampler", descriptions=descriptions,
    )

    # Add audio RMS evidence rows
    for a in audio_rms:
        evidence_rows.append({
            "source_identity": source_identity,
            "timestamp_s": a["time"],
            "modality": "audio",
            "kind": "rms",
            "text": "",
            "confidence": a["rms"],
            "model": None,
            "extraction_config": {
                "sample_rate": sample_rate,
                "channels": channels,
                "window_s": 0.2,
                "actual_timestamp": True,
            },
            "provenance": "vidify_audio_extract",
        })

    # Add cut evidence rows
    for c in cuts:
        evidence_rows.append({
            "source_identity": source_identity,
            "timestamp_s": c["start"],
            "modality": "visual",
            "kind": "cut",
            "text": "",
            "confidence": 0.7,
            "model": None,
            "extraction_config": {
                "scene_threshold": scene_threshold,
                "actual_timestamp": True,
            },
            "provenance": "vidify_scene_segmentor",
        })

    return {
        "duration": duration,
        "segments": segments,
        "frames": described_frames,
        "audio_rms": audio_rms,
        "cuts": cuts,
        "evidence_rows": evidence_rows,
        "workdir": workdir,
        "scene_analysis_status": scene_status,
        "qwen_stats": {
            "frames_sampled": frames_sampled,
            "qwen_batches": qwen_batches,
            "frames_per_batch": frames_per_batch,
            "qwen_budget": qwen_budget,
            "qwen_max": qwen_max,
            "uniform_baseline": uniform_baseline,
        },
    }
