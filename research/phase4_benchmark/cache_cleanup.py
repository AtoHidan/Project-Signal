# Vidify (Apache-2.0) — adapted from shepnerd/vidify
# Original: agent/core/parallel.py (cleanup patterns), agent/core/skill_guard.py
# Copyright [year] Vidify Authors
# Licensed under Apache License 2.0
"""
Post-render temporary cache cleanup for SIGNAL's Vidify-based pipeline.

Removes temporary frame directories, audio shards, and segment shards after a
successful render. Preserves:
- Store DB (append-only evidence/decisions)
- Export dir artifacts (clip.mp4, report.json, edit-plan.json)
- Persistent validated cache (cache_valid entries in store_meta)

Temporary artifacts are identified by workdir prefix and cleaned up after
render completion. Errors are logged but never block render completion.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Prefixes identifying temporary extraction workdirs (Phase B)
TEMP_WORKDIR_PREFIXES = ("vidify_evidence_", "signal_extract_")


def discover_temp_artifacts(root_dirs: list[str]) -> list[Path]:
    """Scan root directories for temporary extraction artifacts.

    Returns list of Path objects pointing to temp workdirs that are safe to
    delete after a successful render.
    """
    artifacts = []
    for root in root_dirs:
        root_path = Path(root)
        if not root_path.exists():
            continue
        for entry in root_path.iterdir():
            if entry.is_dir() and entry.name.startswith(TEMP_WORKDIR_PREFIXES):
                artifacts.append(entry)
    return artifacts


def cleanup_temp_artifacts(root_dirs: list[str],
                           preserve: list[str] | None = None) -> dict[str, Any]:
    """Remove temporary extraction artifacts after render.

    Args:
        root_dirs: Directories to scan for temp workdirs (e.g., tempdir, cache dir).
        preserve: Path prefixes to never delete (defensive safety).

    Returns:
        dict with keys: cleaned (list of paths), errors (list of str),
        bytes_freed (int).
    """
    preserve = preserve or []
    cleaned = []
    errors = []
    bytes_freed = 0

    artifacts = discover_temp_artifacts(root_dirs)
    for artifact in artifacts:
        # Defensive: never delete preserve-listed paths
        artifact_str = str(artifact)
        if any(artifact_str.startswith(p) for p in preserve):
            logger.debug("[cache_cleanup] preserving %s", artifact_str)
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


def cleanup_after_render(render_output_dir: str,
                         temp_roots: list[str] | None = None,
                         preserve_prefixes: list[str] | None = None) -> dict:
    """Convenience wrapper: cleanup temp artifacts after a successful render.

    This is the entry point called by the render wrapper after FFmpeg completes.
    Never raises; errors are logged and returned in the result dict.
    """
    if temp_roots is None:
        import tempfile
        temp_roots = [tempfile.gettempdir()]
    if preserve_prefixes is None:
        preserve_prefixes = [render_output_dir]

    result = cleanup_temp_artifacts(temp_roots, preserve=preserve_prefixes)
    logger.info(
        "[cache_cleanup] post-render cleanup: cleaned=%d, errors=%d, bytes_freed=%d",
        len(result["cleaned"]), len(result["errors"]), result["bytes_freed"],
    )
    return result


__all__ = ["discover_temp_artifacts", "cleanup_temp_artifacts", "cleanup_after_render"]
