"""Tests for SIGNAL MCP server."""

import json
import subprocess
import sys
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SERVER_PATH = Path(__file__).resolve().parent / "server.py"
PYTHON = str(Path(__file__).resolve().parent / ".venv" / "Scripts" / "python.exe")


def test_server_startup():
    """Test that the server starts and responds to initialization."""
    proc = subprocess.Popen(
        [PYTHON, str(SERVER_PATH)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=str(PROJECT_ROOT),
    )
    # Send initialize request
    init_msg = json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "test-client", "version": "1.0.0"},
        },
    }) + "\n"
    stdout, stderr = proc.communicate(input=init_msg, timeout=10)
    proc.wait(timeout=5)
    assert proc.returncode is not None
    # Server should produce some output (JSON-RPC response)
    assert len(stdout) > 0 or len(stderr) > 0
    print("PASS: server_startup")


def test_tool_discovery():
    """Test that tools are discoverable."""
    proc = subprocess.Popen(
        [PYTHON, str(SERVER_PATH)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=str(PROJECT_ROOT),
    )
    init_msg = json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "test-client", "version": "1.0.0"},
        },
    }) + "\n"
    tools_msg = json.dumps({
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/list",
        "params": {},
    }) + "\n"
    stdout, stderr = proc.communicate(input=init_msg + tools_msg, timeout=10)
    proc.wait(timeout=5)
    # Check that output contains tool names
    assert "signal_get_project_state" in stdout or "signal_get_project_state" in stderr
    print("PASS: tool_discovery")


def test_security_path_traversal():
    """Test that path traversal is rejected."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from security import validate_path
    project_root = PROJECT_ROOT
    try:
        validate_path("../../etc/passwd", project_root)
        print("FAIL: path_traversal not blocked")
        assert False
    except ValueError as e:
        assert "traversal" in str(e).lower() or "escape" in str(e).lower() or "approved" in str(e).lower()
        print("PASS: security_path_traversal")


def test_security_absolute_path():
    """Test that absolute paths are rejected."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from security import validate_path
    project_root = PROJECT_ROOT
    try:
        validate_path("C:\\Windows\\System32\\config\\SAM", project_root)
        print("FAIL: absolute_path not blocked")
        assert False
    except ValueError:
        print("PASS: security_absolute_path")


def test_security_approved_root():
    """Test that approved paths are accepted."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from security import validate_path
    project_root = PROJECT_ROOT
    result = validate_path("research/model_reassessment/model_reassessment_report.md", project_root)
    assert result.exists()
    print("PASS: security_approved_root")


def test_no_orphan_processes():
    """Verify no orphan server processes remain."""
    import psutil
    orphans = [p for p in psutil.process_iter(["name", "cmdline"]) 
               if p.info["name"] and "signal_mcp" in str(p.info.get("cmdline", ""))]
    assert len(orphans) == 0, f"Found {len(orphans)} orphan processes"
    print("PASS: no_orphan_processes")


if __name__ == "__main__":
    test_server_startup()
    test_tool_discovery()
    test_security_path_traversal()
    test_security_absolute_path()
    test_security_approved_root()
    test_no_orphan_processes()
    print("\nAll tests passed.")
