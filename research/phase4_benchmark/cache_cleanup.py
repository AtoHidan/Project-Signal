# Vidify (Apache-2.0) — adapted from shepnerd/vidify
# Original: agent/core/parallel.py (cleanup patterns), agent/core/skill_guard.py
# Copyright [year] Vidify Authors
# Licensed under Apache License 2.0
"""
Post-render temporary cache cleanup for SIGNAL's Vidify-based pipeline.

Removes ONLY job-owned temporary extraction artifacts after a successful
render. Never scans system temp directories or removes artifacts not
explicitly owned by the current job.

Preserves:
- Store DB (append-only evidence/decisions)
- Export dir artifacts (clip.mp4, report.json, edit-plan.json)
- Persistent validated cache (cache_valid entries in store_meta)
- Any artifact not created by this job

Temporary artifacts are identified by exact workdir paths passed by the
caller — never discovered by scanning arbitrary directories.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Prefixes identifying temporary extraction workdirs (Phase B)
TEMP_WORKDIR_PREFIXES = ("vidify_evidence_", "signal_extract_")


def _is_job_owned_artifact(path: Path, job_workdirs: list[Path]) -> bool:
    """Return True if path is under one of the job-owned workdirs."""
    path_str = str(path.resolve())
    for jw in job_workdirs:
        try:
            path.relative_to(jw.resolve())
            return True
        except ValueError:
            continue
    return False


def discover_temp_artifacts(job_workdirs: list[str]) -> list[Path]:
    """Scan ONLY job-owned workdirs for temporary extraction artifacts.

    Does NOT scan system temp directories or any directory not explicitly
    owned by the current job.

    Args:
        job_workdirs: Exact workdir paths owned by this job.

    Returns:
        list of Path objects pointing to temp subdirs within job workdirs.
    """
    artifacts = []
    for jw in job_workdirs:
        jw_path = Path(jw)
        if not jw_path.exists():
            continue
        for entry in jw_path.rglob("*"):
            if entry.is_dir() and entry.name.startswith(TEMP_WORKDIR_PREFIXES):
                # Only include if it's under a job-owned workdir
                if _is_job_owned_artifact(entry, [jw_path]):
                    artifacts.append(entry)
    return artifacts


def cleanup_temp_artifacts(job_workdirs: list[str],
                           preserve_prefixes: list[str] | None = None) -> dict[str, Any]:
    """Remove temporary extraction artifacts owned by this job after render.

    Args:
        job_workdirs: Exact workdir paths owned by this job. Only artifacts
            under these directories are eligible for cleanup.
        preserve_prefixes: Path prefixes to never delete (defensive safety).

    Returns:
        dict with keys: cleaned (list of paths), errors (list of str),
        bytes_freed (int).
    """
    preserve_prefixes = preserve_prefixes or []
    cleaned = []
    errors = []
    bytes_freed = 0

    job_paths = [Path(jw) for jw in job_workdirs]
    artifacts = discover_temp_artifacts(job_workdirs)
    for artifact in artifacts:
        # Defensive: never delete preserve-listed paths
        artifact_str = str(artifact)
        if any(artifact_str.startswith(p) for p in preserve_prefixes):
            logger.debug("[cache_cleanup] preserving %s", artifact_str)
            continue

        # Only delete job-owned inactive artifacts
        if not _is_job_owned_artifact(artifact, job_paths):
            logger.debug("[cache_cleanup] skipping non-job-owned %s", artifact_str)
            continue

        try:
            size = _dir_size(artifact)
            shutil.rmtree(artifact, ignore_errors=False)
            cleaned.append(artifact_str)
            bytes_freed += size
            logger.info("[cache_cleanup] removed %s (%d bytes)", artifact_str, size)
        except Exception as exc:  # noqa: BLE001
            err = f"{artifact_str}: {exc}"
            errors.append(err)
            logger.warning("[cache_cleanup] failed to remove %s", err)

    return {"cleaned": cleaned, "errors": errors, "bytes_freed": bytes_freed}


def _dir_size(path: Path) -> int:
    """Return total byte size of a directory tree."""
    total = 0
    try:
        for f in path.rglob("*"):
            if f.is_file():
                try:
                    total += f.stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total


def cleanup_after_render(job_workdirs: list[str],
                         render_output_dir: str | None = None,
                         preserve_prefixes: list[str] | None = None) -> dict:
    """Convenience wrapper: cleanup job-owned temp artifacts after render.

    Only cleans up artifacts under the explicitly provided job workdirs.
    Never scans system temp directories.

    Args:
        job_workdirs: Workdir paths owned by this job (e.g. extract workdir).
        render_output_dir: Render output directory to preserve (never deleted).
        preserve_prefixes: Additional path prefixes to never delete.

    Returns:
        dict with keys: cleaned, errors, bytes_freed.
    """
    preserve = list(preserve_prefixes or [])
    if render_output_dir:
        preserve.append(render_output_dir)

    result = cleanup_temp_artifacts(job_workdirs, preserve_prefixes=preserve)
    logger.info(
        "[cache_cleanup] post-render cleanup: cleaned=%d, errors=%d, bytes_freed=%d",
        len(result["cleaned"]), len(result["errors"]), result["bytes_freed"],
    )
    return result


__all__ = ["discover_temp_artifacts", "cleanup_temp_artifacts", "cleanup_after_render"]
