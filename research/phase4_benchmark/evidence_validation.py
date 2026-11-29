# Vidify (Apache-2.0) — adapted from shepnerd/vidify
# Original: agent/extensions/skills/content_sufficiency.py
# Copyright 2026 Vidify Authors
# Licensed under Apache License 2.0
"""
Gameplay-first evidence quality validation for SIGNAL's Vidify-based pipeline.

Replaces ASR-first gating (which skipped visual processing when transcript was
sufficient) with gameplay-first validation: visual frames, audio RMS, and cut
events must ALL be present before Cutpoint candidate selection proceeds.

Reuses Vidify's content sufficiency pattern (heuristic, no LLM call) but with
gameplay-first thresholds appropriate for creative editing decisions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class EvidenceValidation:
    """Result of gameplay-first evidence quality validation."""

    valid: bool
    coverage_ratio: float      # fraction of duration with visual frame coverage
    audio_rms_count: int       # number of audio RMS samples
    cut_count: int             # number of cut/scene events
    visual_frame_count: int    # number of visual frame samples
    gap_max: float             # largest gap between consecutive evidence timestamps (s)
    reason: str


def validate_evidence_quality(evidence_rows: list[dict], duration: float,
                              min_coverage_ratio: float = 0.3,
                              min_audio_rms: int = 5,
                              min_cuts: int = 1,
                              min_visual_frames: int = 10,
                              max_gap_s: float = 60.0,
                              force_visual: bool = True,
                              scene_analysis_status: str | None = None) -> EvidenceValidation:
    """Validate evidence quality for gameplay-first candidate selection.

    Unlike ASR-first gating, this REQUIRES visual/audio/cut evidence. Transcript
    presence supports but never gates visual processing (force_visual=True).

    Condition 1: a scene_analysis_status of "success" with zero cuts is a
    legitimate outcome (uniform/no-cut video scanned successfully by ffmpeg) and
    does NOT fail the min_cuts requirement. Only a "failed" scene analysis or
    missing cuts when analysis was not attempted fails the gate.

    Returns EvidenceValidation with valid=True only when all thresholds are met.
    """
    if duration <= 0:
        return EvidenceValidation(
            valid=False, coverage_ratio=0.0, audio_rms_count=0, cut_count=0,
            visual_frame_count=0, gap_max=0.0,
            reason="Invalid duration: evidence validation cannot proceed.",
        )

    # Collect timestamps by modality
    visual_timestamps = []
    audio_rms_timestamps = []
    cut_timestamps = []
    failed_visual = 0

    for row in evidence_rows:
        modality = row.get("modality", "")
        kind = row.get("kind", "")
        ts = row.get("timestamp_s")
        if ts is None:
            continue
        if modality == "visual" and kind in ("frame", "observation", "inference", "uncertainty"):
            text = row.get("text")
            extraction = row.get("extraction_config") or {}
            if isinstance(extraction, str):
                import json
                extraction = json.loads(extraction)
            status = extraction.get("description_status")
            if not isinstance(text, str) or not text.strip() or status not in (None, "complete"):
                failed_visual += 1
                continue
            visual_timestamps.append(ts)
        elif modality == "audio" and kind == "rms":
            audio_rms_timestamps.append(ts)
        elif modality == "visual" and kind == "cut":
            cut_timestamps.append(ts)

    visual_timestamps = sorted(set(visual_timestamps))
    audio_rms_timestamps = sorted(set(audio_rms_timestamps))
    cut_timestamps = sorted(set(cut_timestamps))

    # Coverage ratio: fraction of duration covered by visual frames
    coverage_ratio = 0.0
    if visual_timestamps and duration > 0:
        covered = 0.0
        for ts in visual_timestamps:
            seg_end = min(duration, ts + 1.0)  # each frame covers ~1s
            seg_start = max(0.0, ts)
            covered += max(0.0, seg_end - seg_start)
        coverage_ratio = min(1.0, covered / duration)

    # Max gap between consecutive evidence timestamps (any modality)
    all_timestamps = sorted(set(visual_timestamps + audio_rms_timestamps + cut_timestamps))
    gap_max = 0.0
    if len(all_timestamps) >= 2:
        gaps = [all_timestamps[i + 1] - all_timestamps[i]
                for i in range(len(all_timestamps) - 1)]
        gap_max = max(gaps)

    # Evaluate thresholds (gameplay-first: all required)
    reasons = []
    valid = True

    if failed_visual:
        valid = False
        reasons.append(f"empty or failed visual descriptions ({failed_visual})")

    if force_visual:
        if coverage_ratio < min_coverage_ratio:
            valid = False
            reasons.append(
                f"low visual coverage ({coverage_ratio:.0%} < {min_coverage_ratio:.0%})"
            )
        if len(visual_timestamps) < min_visual_frames:
            valid = False
            reasons.append(
                f"insufficient visual frames ({len(visual_timestamps)} < {min_visual_frames})"
            )

    if len(audio_rms_timestamps) < min_audio_rms:
        valid = False
        reasons.append(
            f"insufficient audio RMS samples ({len(audio_rms_timestamps)} < {min_audio_rms})"
        )

    # Condition 1: zero cuts OK when scene analysis succeeded (legitimate no-cut video)
    cuts_required = min_cuts
    if scene_analysis_status == "success" and len(cut_timestamps) == 0:
        cuts_required = 0  # ffmpeg scanned successfully; no cuts is a valid outcome
    if len(cut_timestamps) < cuts_required:
        valid = False
        reasons.append(
            f"insufficient cut events ({len(cut_timestamps)} < {min_cuts})"
        )

    if gap_max > max_gap_s:
        valid = False
        reasons.append(
            f"evidence gap too large ({gap_max:.1f}s > {max_gap_s}s)"
        )

    if not reasons:
        parts = []
        parts.append(f"visual coverage {coverage_ratio:.0%}")
        parts.append(f"{len(visual_timestamps)} visual frames")
        parts.append(f"{len(audio_rms_timestamps)} audio RMS samples")
        parts.append(f"{len(cut_timestamps)} cut events")
        reason = "Evidence sufficient: " + ", ".join(parts) + "."
    else:
        reason = "Evidence insufficient: " + "; ".join(reasons) + "."

    return EvidenceValidation(
        valid=valid,
        coverage_ratio=round(coverage_ratio, 3),
        audio_rms_count=len(audio_rms_timestamps),
        cut_count=len(cut_timestamps),
        visual_frame_count=len(visual_timestamps),
        gap_max=round(gap_max, 3),
        reason=reason,
    )


def is_evidence_cache_defective(evidence_rows: list[dict]) -> tuple[bool, str]:
    """Detect if evidence comes from a defective legacy cache.

    Detects batch-midpoint substitution (evenly spaced timestamps ~31.9s apart),
    missing audio_rms, missing cuts — the defects found in the
    cutpoint-validation-02 audit.
    """
    if not evidence_rows:
        return True, "Empty evidence: no rows provided."

    modalities = {row.get("modality") for row in evidence_rows}
    kinds = {row.get("kind") for row in evidence_rows}

    has_audio_rms = any(r.get("modality") == "audio" and r.get("kind") == "rms"
                        for r in evidence_rows)
    has_cuts = any(r.get("modality") == "visual" and r.get("kind") == "cut"
                   for r in evidence_rows)

    defects = []
    if not has_audio_rms:
        defects.append("no_audio_rms")
    if not has_cuts:
        defects.append("no_cuts")

    # Check for evenly-spaced batch midpoints (defective sampling pattern)
    timestamps = sorted({r.get("timestamp_s") for r in evidence_rows if r.get("timestamp_s") is not None})
    if len(timestamps) >= 3:
        gaps = [timestamps[i + 1] - timestamps[i] for i in range(len(timestamps) - 1)]
        if gaps:
            avg_gap = sum(gaps) / len(gaps)
            gap_variance = max(gaps) - min(gaps)
            if gap_variance < 0.01 and avg_gap > 20.0:
                defects.append("batch_midpoint_timestamps")

    if defects:
        return True, "Defective legacy cache: " + ", ".join(defects) + "."

    return False, "Evidence cache is valid (actual source timestamps)."


__all__ = ["EvidenceValidation", "validate_evidence_quality", "is_evidence_cache_defective"]
