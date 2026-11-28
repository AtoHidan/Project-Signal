"""Knowledge search and retrieval utilities for SIGNAL MCP server."""

import os
import re
from pathlib import Path
from typing import List, Dict, Optional


def search_text(query: str, search_dirs: List[Path], max_results: int = 20) -> List[Dict]:
    """Lightweight local text search across approved directories."""
    results = []
    query_lower = query.lower()
    terms = query_lower.split()
    if not terms:
        return results

    for search_dir in search_dirs:
        if not search_dir.exists():
            continue
        for root, dirs, files in os.walk(search_dir):
            # Skip hidden dirs and __pycache__
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
            for fname in files:
                if not fname.endswith((".md", ".txt", ".json", ".py", ".yaml", ".yml", ".toml", ".cfg", ".ini")):
                    continue
                fpath = Path(root) / fname
                try:
                    size = fpath.stat().st_size
                    if size > 5 * 1024 * 1024:
                        continue
                    content = fpath.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    continue
                lines = content.splitlines()
                for i, line in enumerate(lines):
                    line_lower = line.lower()
                    score = sum(1 for t in terms if t in line_lower)
                    if score > 0:
                        # Build excerpt with context
                        start = max(0, i - 2)
                        end = min(len(lines), i + 3)
                        excerpt = "\n".join(lines[start:end])
                        rel_path = str(fpath).replace("\\", "/")
                        results.append({
                            "path": rel_path,
                            "line": i + 1,
                            "score": score,
                            "excerpt": excerpt[:500],
                        })
                        if len(results) >= max_results * 3:
                            break
                if len(results) >= max_results * 3:
                    break
            if len(results) >= max_results * 3:
                break

    # Sort by score descending, then deduplicate by path
    results.sort(key=lambda r: r["score"], reverse=True)
    seen = set()
    unique = []
    for r in results:
        key = (r["path"], r["line"])
        if key not in seen:
            seen.add(key)
            unique.append(r)
    return unique[:max_results]


def list_research_artifacts(project_root: Path, phase: str = None, category: str = None, artifact_type: str = None) -> List[Dict]:
    """List research artifacts with optional filtering."""
    research_dir = project_root / "research"
    if not research_dir.exists():
        return []

    artifacts = []
    for root, dirs, files in os.walk(research_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fname in files:
            if not fname.endswith((".md", ".json", ".txt", ".csv")):
                continue
            fpath = Path(root) / fname
            rel = str(fpath.relative_to(project_root)).replace("\\", "/")
            # Apply filters
            if phase and phase.lower() not in rel.lower():
                continue
            if category and category.lower() not in rel.lower():
                continue
            if artifact_type and not fname.endswith(artifact_type):
                continue
            try:
                stat = fpath.stat()
                artifacts.append({
                    "path": rel,
                    "name": fname,
                    "size_bytes": stat.st_size,
                    "modified": stat.st_mtime,
                })
            except Exception:
                continue

    artifacts.sort(key=lambda a: a["modified"], reverse=True)
    return artifacts


def get_research_report(project_root: Path, report_id: str, offset: int = 0, limit: int = 100) -> Dict:
    """Retrieve a research report by ID or relative path with pagination."""
    # Try direct path first
    path = None
    if "/" in report_id or "\\" in report_id:
        try:
            path = validate_path_helper(report_id, project_root)
        except Exception:
            pass

    # Try as filename search
    if path is None:
        research_dir = project_root / "research"
        if research_dir.exists():
            for root, dirs, files in os.walk(research_dir):
                for fname in files:
                    if fname == report_id or fname.startswith(report_id):
                        path = Path(root) / fname
                        break
                if path:
                    break

    if path is None or not path.exists():
        raise FileNotFoundError(f"Report not found: {report_id}")

    content = path.read_text(encoding="utf-8", errors="replace")
    lines = content.splitlines()
    total_lines = len(lines)
    chunk = lines[offset:offset + limit]
    return {
        "path": str(path.relative_to(project_root)).replace("\\", "/"),
        "total_lines": total_lines,
        "offset": offset,
        "limit": limit,
        "content": "\n".join(chunk),
        "has_more": offset + limit < total_lines,
    }


def validate_path_helper(user_path: str, project_root: Path) -> Path:
    from .security import validate_path
    return validate_path(user_path, project_root)
