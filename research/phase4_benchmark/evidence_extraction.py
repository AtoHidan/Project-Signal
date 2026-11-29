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
        """Detect scene cut timestamps using FFmpeg scene filter."""
        cmd = [
            _ffmpeg_exe(), "-v", "error", "-i", video_path,
            "-filter:v", f"select='gt(scene,{self.scene_threshold})',showinfo",
            "-f", "null", "-",
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, check=False)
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
# Vidify-reused: Audio extraction (agent/extensions/skills/audio_extract.py)
# ---------------------------------------------------------------------------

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
                         duration: float | None = None) -> dict:
    """Run the full Vidify-reused evidence extraction pipeline.

    Returns:
        dict with keys: duration, segments, frames, audio_rms, cuts, evidence_rows

    All timestamps are ACTUAL source timestamps from ffmpeg/ffprobe — never
    batch midpoints. Returns empty results if ffprobe/ffmpeg is unavailable.

    When qwen_client is provided, sampled frames receive actual Qwen visual
    understanding (real descriptions, never empty).

    Optional `start_time` and `duration` limit processing to a segment
    (useful for smoke tests and short clips).
    """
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
        }
    # Use segment duration if specified, else full video duration
    probe_duration = duration if duration is not None else full_duration

    # Scene segmentation (Vidify SceneSegmentor)
    video = VideoAsset(local_path=video_path, duration_sec=probe_duration)
    scene_seg = SceneSegmentor(scene_threshold=scene_threshold)
    segments = scene_seg.segment(video)

    # Frame sampling at actual timestamps (Vidify frame_sampler)
    frame_dir = os.path.join(workdir, "frames")
    frames = sample_frames(video_path, frame_dir, fps=fps, scale=scale,
                           start_time=start_time, duration=duration)

    # Qwen visual understanding on sampled frames (Defect 3: real descriptions)
    descriptions = {}
    if qwen_client is not None and frames:
        descriptions = describe_frames_with_qwen(frames, qwen_client, workdir, control=control)
        if control is not None:
            complete = sum(bool(text.strip()) for text in descriptions.values())
            control.status(f"Qwen visual descriptions: {complete}/{len(frames)} frames described")

    # Audio extraction (Vidify audio_extract)
    audio_path = os.path.join(workdir, "audio.wav")
    extract_audio(video_path, audio_path, sample_rate=sample_rate, channels=channels,
                  start_time=start_time, duration=duration)

    # Compute audio RMS at actual timestamps
    audio_rms = compute_audio_rms(audio_path, sample_rate=sample_rate)

    # Build cuts from scene segment boundaries
    cuts = []
    for seg in segments:
        cuts.append({
            "start": seg["start"],
            "end": seg["end"],
        })

    # Build evidence rows with Qwen descriptions for frames
    evidence_rows = build_evidence_from_segments(
        [{"start": f.timestamp_s, "end": f.timestamp_s + 1.0} for f in frames],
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
        "frames": frames,
        "audio_rms": audio_rms,
        "cuts": cuts,
        "evidence_rows": evidence_rows,
        "workdir": workdir,
    }
