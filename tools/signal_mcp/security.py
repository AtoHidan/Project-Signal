"""Security and path validation utilities for SIGNAL MCP server."""

import os
import re
from pathlib import Path, PurePosixPath

# Approved roots (relative to project root). These are the ONLY directories
# the MCP server may read from.
APPROVED_ROOTS = [
    "research",
    "docs",
    "validation",
    "HANDOVER.md",
    "README.md",
    "ROADMAP.md",
    "PROJECT_VISION.md",
    "AGENTS.md",
    "VALIDATION.md",
    "DEVELOPMENT.md",
    "MODEL_SETUP.md",
    "PROGRESS.md",
    "THIRD_PARTY.md",
]

# Maximum file size to read (10 MB)
MAX_FILE_SIZE = 10 * 1024 * 1024

# Maximum search results
MAX_SEARCH_RESULTS = 50

# Maximum response size (500 KB)
MAX_RESPONSE_SIZE = 500 * 1024

# Patterns that indicate credential/secret content
SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|secret|token|password|credential)\s*[:=]\s*\S+", re.IGNORECASE),
    re.compile(r"(?i)sk-[a-zA-Z0-9]{20,}"),
    re.compile(r"(?i)ghp_[a-zA-Z0-9]{36,}"),
    re.compile(r"(?i)AKIA[0-9A-Z]{16}"),
]


def get_project_root() -> Path:
    """Resolve project root from environment or default."""
    env_root = os.environ.get("SIGNAL_PROJECT_ROOT")
    if env_root:
        return Path(env_root).resolve()
    # Default: two levels up from this file (tools/signal_mcp -> project root)
    return Path(__file__).resolve().parent.parent.parent


def validate_path(user_path: str, project_root: Path) -> Path:
    """Validate that a path is within approved roots. Raises ValueError on violation."""
    if not user_path or not isinstance(user_path, str):
        raise ValueError("Path must be a non-empty string")

    # Reject absolute paths
    p = Path(user_path)
    if p.is_absolute():
        raise ValueError("Absolute paths are not allowed")

    # Reject path traversal
    parts = PurePosixPath(user_path.replace("\\", "/")).parts
    if ".." in parts:
        raise ValueError("Path traversal ('..') is not allowed")

    # Resolve against project root
    resolved = (project_root / user_path).resolve()

    # Check it stays within project root
    try:
        resolved.relative_to(project_root)
    except ValueError:
        raise ValueError("Path escapes project root")

    # Check against approved roots
    rel = resolved.relative_to(project_root)
    rel_str = str(rel).replace("\\", "/")
    approved = False
    for root in APPROVED_ROOTS:
        if rel_str == root or rel_str.startswith(root + "/"):
            approved = True
            break
    if not approved:
        raise ValueError(f"Path not in approved roots: {rel_str}")

    # Check symlink/junction escape
    if resolved.exists():
        real = resolved.resolve()
        try:
            real.relative_to(project_root.resolve())
        except ValueError:
            raise ValueError("Symlink or junction escape detected")

    return resolved


def is_secret_content(text: str) -> bool:
    """Check if text appears to contain secrets."""
    for pattern in SECRET_PATTERNS:
        if pattern.search(text):
            return True
    return False


def redact_secrets(text: str) -> str:
    """Redact lines that appear to contain secrets."""
    lines = text.splitlines()
    result = []
    for line in lines:
        if is_secret_content(line):
            result.append("[REDACTED: potential secret detected]")
        else:
            result.append(line)
    return "\n".join(result)


def safe_read_file(path: Path, max_size: int = MAX_FILE_SIZE) -> str:
    """Read a file safely with size limits and secret redaction."""
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    if not path.is_file():
        raise ValueError(f"Not a file: {path}")
    size = path.stat().st_size
    if size > max_size:
        raise ValueError(f"File too large ({size} bytes, max {max_size})")
    # Read with encoding fallback
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        content = path.read_text(encoding="latin-1")
    return redact_secrets(content)


def check_file_size(path: Path, max_size: int = MAX_FILE_SIZE) -> int:
    """Return file size, raising if too large."""
    size = path.stat().st_size
    if size > max_size:
        raise ValueError(f"File too large ({size} bytes)")
    return size
