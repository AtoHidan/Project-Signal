# SIGNAL MCP v1 — Documentation

## Architecture

SIGNAL MCP is a lightweight, read-only Model Context Protocol server that provides standardized access to PROJECT SIGNAL's existing knowledge, research, validation results, and Supervisor protocols.

- **Transport**: Local stdio (no network ports, no HTTP)
- **Language**: Python 3.12
- **SDK**: mcp 2.3.0 (official Python MCP SDK)
- **Location**: `tools/signal_mcp/`

## Purpose and Limitations

- Provides read-only access to approved project directories
- Does NOT execute benchmarks, tests, or inference
- Does NOT modify files or execute commands
- Does NOT provide AI model intelligence (MCP is a tool interface, not an agent)
- Optional development capability — not required to run SIGNAL

## Installation

### Windows

```powershell
cd "PROJECT SIGNAL"
python -m venv tools\signal_mcp\.venv
tools\signal_mcp\.venv\Scripts\pip.exe install -r tools\signal_mcp\requirements.txt
```

### Linux

```bash
cd "PROJECT SIGNAL"
python3 -m venv tools/signal_mcp/.venv
tools/signal_mcp/.venv/bin/pip install -r tools/signal_mcp/requirements.txt
```

## Kilo Configuration

Project-scoped config at `.kilo/kilo.jsonc`:

```json
{
  "mcp": {
    "signal-mcp": {
      "type": "local",
      "command": ["python", "tools/signal_mcp/server.py"],
      "enabled": true,
      "timeout": 10000
    }
  }
}
```

Both primary Clanka and SIGNAL Supervisor can discover and invoke tools.

## Available Tools (9)

1. `signal_get_project_state` — Current phase, task, branch, commit, blockers
2. `signal_get_current_task` — Current authorized task scope and constraints
3. `signal_search_knowledge` — Search docs and research (bounded results)
4. `signal_list_research_artifacts` — List research files with filtering
5. `signal_get_research_report` — Retrieve report by ID/path with pagination
6. `signal_get_benchmark_results` — Existing benchmark measurements
7. `signal_get_validation_results` — Existing test/validation results
8. `signal_get_resource_status` — Current RAM, disk, GPU info
9. `signal_get_supervisor_protocol` — Supervisor review protocol and permissions

## Security Boundaries

- Read-only: no file modifications, no command execution
- Filesystem restricted to approved roots only
- Path traversal rejected
- Absolute paths rejected
- Symlink/junction escapes detected
- Secret/credential content redacted
- Max file size: 10 MB, max response: 500 KB
- No network access, no HTTP server
- No model loading or GPU inference

## Approved Roots

- `research/`, `docs/`, `validation/`
- Root files: HANDOVER.md, README.md, ROADMAP.md, PROJECT_VISION.md, AGENTS.md, VALIDATION.md, DEVELOPMENT.md, MODEL_SETUP.md, PROGRESS.md, THIRD_PARTY.md

## Disable/Uninstall

1. Set `"enabled": false` in `.kilo/kilo.jsonc`
2. Or remove the `signal-mcp` entry from config
3. Delete `tools/signal_mcp/` directory to fully remove
4. Rollback: restore `.kilo/kilo.jsonc` from git

## Dependency Maintenance

- Pinned: mcp 2.3.0, anyio 4.16.0, pydantic 2.14.4, jsonschema 4.26.0
- Isolated in `tools/signal_mcp/.venv/` (not in production requirements)
- Update via: `pip install --upgrade mcp` in the venv
