"""Uniform, cached, single-pass perception (PLAN.md v2 4.1, req 6).

Deterministic uniform sampling (engineering coverage) -> Qwen3-VL (model
perception). One pass only; results cached in the store and reused. The
perception CLIENT and FRAME EXTRACTOR are injectable so the pipeline is testable
offline without model inference or ffmpeg.
"""
import base64
import subprocess
from pathlib import Path

from . import config


class PerceptionClient:
    """Interface: perceive(frames, transcript_text) -> parsed dict with keys
    directly_observed / inferences / uncertainties / transcript_alignment."""

    def perceive(self, frames, transcript_text=""):
        raise NotImplementedError


def extract_uniform_frames(source, duration, interval, max_frames, out_dir, ffmpeg=None):
    """Deterministic uniform coverage across the whole source (no creative
    selection). Returns [(timestamp, path)]."""
    ffmpeg = ffmpeg or config.FFMPEG
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    n = max(1, min(max_frames, int(duration // interval) + 1))
    step = duration / n if n else interval
    frames = []
    for i in range(n):
        t = round(i * step, 2)
        fp = out / f"perc_{i:04d}.jpg"
        subprocess.run([ffmpeg, "-ss", f"{t:.2f}", "-i", source, "-frames:v", "1", str(fp), "-y"],
                       capture_output=True, timeout=60)
        if fp.exists():
            frames.append((t, str(fp)))
    return frames


def _default_extractor(source, info, interval, max_frames, out_dir):
    return extract_uniform_frames(source, info["duration"], interval, max_frames, out_dir)


def perception_pass(source, info, store, logger, client, transcript_text="",
                    sample_interval=None, max_frames=None, out_dir=None,
                    frame_extractor=None, source_identity=None):
    """Run (or reuse cached) uniform perception. Returns number of evidence rows
    added this call (0 if cached)."""
    sample_interval = sample_interval or config.BUDGETS["perception_sample_interval_s"]
    max_frames = max_frames or config.BUDGETS["max_perception_frames"]
    source_identity = source_identity or str(source)
    out_dir = out_dir or (config.export_dir("perception"))

    cached = store.perception_cached(source_identity)
    if cached:
        if logger:
            logger.log("perception_cached", actor="engineering", rows=cached)
        return 0

    extractor = frame_extractor or _default_extractor
    frames = extractor(source, info, sample_interval, max_frames, out_dir)
    if logger:
        logger.log("perception_start", actor="engineering", frames=len(frames),
                   sample_interval=sample_interval)
    parsed = client.perceive(frames, transcript_text)
    parsed = parsed or {}
    cfg = {"model": "Qwen3VL-8B-Instruct-Q4_K_M", "sample_interval": sample_interval,
           "frames": len(frames), "uniform": True}
    n = 0
    for x in parsed.get("directly_observed", []) or []:
        store.add_evidence(source_identity, _ts(x), "visual", "observation", x,
                           "directly supported", cfg["model"], cfg, "perception"); n += 1
    for x in parsed.get("inferences", []) or []:
        store.add_evidence(source_identity, _ts(x), "visual", "inference", x,
                           "inferred", cfg["model"], cfg, "perception"); n += 1
    for x in parsed.get("uncertainties", []) or []:
        store.add_evidence(source_identity, _ts(x), "visual", "uncertainty", x,
                           "unknown", cfg["model"], cfg, "perception"); n += 1
    ta = parsed.get("transcript_alignment")
    if ta:
        store.add_evidence(source_identity, _ts(ta), "transcript", "observation", ta,
                           "transcript provided", cfg["model"], cfg, "perception"); n += 1
    if logger:
        logger.log("perception_done", actor="model", rows=n, frames=len(frames))
    return n


def _ts(text, default=0.0):
    import re
    m = re.search(r"(\d{1,3}(?:\.\d+)?)\s*s\b", text or "")
    if m:
        try:
            return float(m.group(1))
        except Exception:
            pass
    return default