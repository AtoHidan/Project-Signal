"""Cross-platform launcher for SIGNAL MCP server."""

import os
import sys
from pathlib import Path

# Determine venv Python path based on platform
project_root = Path(__file__).resolve().parent.parent.parent
venv_dir = project_root / "tools" / "signal_mcp" / ".venv"

if sys.platform == "win32":
    venv_python = venv_dir / "Scripts" / "python.exe"
else:
    venv_python = venv_dir / "bin" / "python"

if not venv_python.exists():
    print(f"ERROR: venv Python not found at {venv_python}", file=sys.stderr)
    sys.exit(1)

# Re-exec with venv Python if not already using it
if Path(sys.executable).resolve() != venv_python.resolve():
    os.execv(str(venv_python), [str(venv_python), str(Path(__file__).resolve().parent / "server.py")] + sys.argv[1:])

# If we get here, we're already running under venv Python
server_path = Path(__file__).resolve().parent / "server.py"
os.execv(str(venv_python), [str(venv_python), str(server_path)] + sys.argv[1:])
