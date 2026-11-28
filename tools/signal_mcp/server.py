"""SIGNAL MCP Server v1 — read-only project knowledge server.

Usage:
    python server.py

Environment:
    SIGNAL_PROJECT_ROOT  Override project root (default: auto-detected)
"""

import json
import os
import sys
from pathlib import Path

# Ensure sibling modules are importable
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp.server.mcpserver import MCPServer
from security import (
    get_project_root, validate_path, safe_read_file,
    MAX_SEARCH_RESULTS, MAX_RESPONSE_SIZE,
)
from knowledge import search_text, list_research_artifacts, get_research_report
from telemetry import get_resource_status

PROJECT_ROOT = get_project_root()

mcp = MCPServer("signal-mcp")


# ---- Tool: signal_get_project_state ----
@mcp.tool()
def signal_get_project_state() -> str:
    """Return current project development state: phase, task, branch, commit, blockers."""
    import subprocess
    state = {
        "current_phase": "Phase 3 (Model and Architecture Reassessment)",
        "active_task": "Phase 3 Task 5 — GPT-OSS 20B Creative Intelligence Evaluation (COMPLETE — approved with conditions)",
        "current_branch": None,
        "latest_commit": None,
        "working_tree_status": None,
        "last_approved_checkpoint": "4a35c1b",
        "known_blockers": [],
        "mcp_connectivity": {
            "native_mcp_validated": True,
            "conditions": [
                "Validated via successful signal_get_project_state invocation in a fresh Kilo session",
                "Automatic Supervisor delegation with MCP reported successful during Task 5 (independent review 012)",
                "Linux MCP CI and outstanding Windows regression evidence remain pending",
            ],
        },
        "pending_decisions": [
            "Phase 3 Task 5 complete and approved with conditions; GPT-OSS 20B retained as primary creative reasoning research candidate",
            "Maximum-Capability Pipeline Reassessment is the next research priority (source-code investigation; not yet performed)",
            "Linux MCP CI and outstanding Windows regression evidence remain pending",
        ],
        "recorded_vs_live": {
            "phase": "recorded",
            "task": "recorded",
            "branch": "live",
            "commit": "live",
            "working_tree": "live",
        },
    }
    try:
        state["current_branch"] = subprocess.check_output(
            ["git", "branch", "--show-current"], cwd=str(PROJECT_ROOT), text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        state["current_branch"] = "unavailable"
    try:
        state["latest_commit"] = subprocess.check_output(
            ["git", "log", "--oneline", "-1"], cwd=str(PROJECT_ROOT), text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        state["latest_commit"] = "unavailable"
    try:
        status = subprocess.check_output(
            ["git", "status", "--short"], cwd=str(PROJECT_ROOT), text=True, stderr=subprocess.DEVNULL
        ).strip()
        state["working_tree_status"] = status if status else "clean"
    except Exception:
        state["working_tree_status"] = "unavailable"
    return json.dumps(state, indent=2)


# ---- Tool: signal_get_current_task ----
@mcp.tool()
def signal_get_current_task() -> str:
    """Return the current authorized task scope, constraints and progress."""
    task = {
        "task_id": "phase3_task5_gpt_oss_creative_evaluation",
        "title": "GPT-OSS 20B Creative Intelligence Evaluation",
        "scope": "Research-only evaluation of GPT-OSS 20B as a dedicated creative reasoning model over grounded multimodal evidence",
        "constraints": [
            "Auto Free exclusively",
            "Zero additional cost",
            "No paid API calls",
            "No additional model downloads",
            "No production integration",
            "No training or fine-tuning",
            "No recording, playback or native media engine modifications",
            "No rendered video outputs",
            "Preserve checkpoints 4a35c1b and 878318d",
        ],
        "acceptance_criteria": [
            "Runtime acceptance validated (slots, context, offload, KV cache, Harmony, memory, shutdown)",
            "Matched evidence conditions A and B constructed without answer leakage",
            "Frozen benchmark cases and 0-4 scoring rubric before inference",
            "Low/medium/high reasoning effort compared on identical evidence",
            "Deterministic validation and critical error ledger produced",
            "Independent Supervisor review attempted via configured agent",
            "Sanitized research artifacts committed to work/native-media",
        ],
        "progress": "Complete — approved with conditions (Review 012). GPT-OSS 20B retained as primary creative reasoning research candidate. Next priority: Maximum-Capability Pipeline Reassessment (not yet performed).",
    }
    return json.dumps(task, indent=2)


# ---- Tool: signal_search_knowledge ----
@mcp.tool()
def signal_search_knowledge(query: str, max_results: int = 10) -> str:
    """Search project documentation and research. Returns excerpts with source paths."""
    if not query or not isinstance(query, str):
        return json.dumps({"error": "query must be a non-empty string"})
    max_results = min(max(max_results, 1), MAX_SEARCH_RESULTS)
    search_dirs = [
        PROJECT_ROOT / "research",
        PROJECT_ROOT / "docs",
    ]
    # Also include root docs
    for f in ["HANDOVER.md", "README.md", "ROADMAP.md", "PROJECT_VISION.md", "AGENTS.md"]:
        p = PROJECT_ROOT / f
        if p.exists():
            search_dirs.append(PROJECT_ROOT)  # will dedup via os.walk
            break
    results = search_text(query, search_dirs, max_results)
    # Redact secrets from excerpts
    from security import redact_secrets
    for r in results:
        r["excerpt"] = redact_secrets(r["excerpt"])
    response = json.dumps({"query": query, "results": results, "count": len(results)}, indent=2)
    if len(response) > MAX_RESPONSE_SIZE:
        response = response[:MAX_RESPONSE_SIZE] + "\n... [truncated]"
    return response


# ---- Tool: signal_list_research_artifacts ----
@mcp.tool()
def signal_list_research_artifacts(phase: str = None, category: str = None, artifact_type: str = None) -> str:
    """List research artifacts with optional filtering by phase, category, type."""
    artifacts = list_research_artifacts(PROJECT_ROOT, phase, category, artifact_type)
    return json.dumps({"artifacts": artifacts, "count": len(artifacts)}, indent=2)


# ---- Tool: signal_get_research_report ----
@mcp.tool()
def signal_get_research_report(report_id: str, offset: int = 0, limit: int = 100) -> str:
    """Retrieve a research report by ID or relative path with pagination."""
    if not report_id or not isinstance(report_id, str):
        return json.dumps({"error": "report_id must be a non-empty string"})
    offset = max(0, offset)
    limit = min(max(limit, 1), 500)
    try:
        result = get_research_report(PROJECT_ROOT, report_id, offset, limit)
        from security import redact_secrets
        result["content"] = redact_secrets(result["content"])
        return json.dumps(result, indent=2)
    except FileNotFoundError as e:
        return json.dumps({"error": str(e)})
    except Exception as e:
        return json.dumps({"error": f"Failed to retrieve report: {e}"})


# ---- Tool: signal_get_benchmark_results ----
@mcp.tool()
def signal_get_benchmark_results() -> str:
    """Retrieve existing benchmark measurements and model comparisons."""
    # Search for benchmark-related research artifacts
    artifacts = list_research_artifacts(PROJECT_ROOT)
    benchmark_files = [a for a in artifacts if "benchmark" in a["path"].lower() or "comparison" in a["path"].lower()]
    results = {"benchmark_artifacts": benchmark_files, "count": len(benchmark_files),
               "note": "Results are from existing research artifacts. No benchmarks executed by this tool."}
    return json.dumps(results, indent=2)


# ---- Tool: signal_get_validation_results ----
@mcp.tool()
def signal_get_validation_results() -> str:
    """Retrieve existing test results, validation reports and independent reviews."""
    artifacts = list_research_artifacts(PROJECT_ROOT)
    validation_files = [a for a in artifacts if "validation" in a["path"].lower() or "review" in a["path"].lower() or "test" in a["path"].lower()]
    results = {"validation_artifacts": validation_files, "count": len(validation_files),
               "note": "Results are from existing research artifacts. No tests executed by this tool."}
    return json.dumps(results, indent=2)


# ---- Tool: signal_get_resource_status ----
@mcp.tool()
def signal_get_resource_status() -> str:
    """Return lightweight current hardware and resource information."""
    status = get_resource_status(PROJECT_ROOT)
    return json.dumps(status, indent=2)


# ---- Tool: signal_get_supervisor_protocol ----
@mcp.tool()
def signal_get_supervisor_protocol() -> str:
    """Return the Supervisor review protocol, permissions and decision categories."""
    protocol = {
        "agent": "SIGNAL Supervisor",
        "model": "kilo/kilo-auto/free",
        "mode": "primary",
        "permissions": {"bash": "deny", "edit": "deny", "write": "deny"},
        "decision_categories": ["APPROVED", "APPROVED WITH CONDITIONS", "BLOCKED"],
        "verdict_categories": ["PASS", "PARTIAL PASS", "FAIL", "UNVERIFIED", "NOT APPLICABLE"],
        "review_categories": [
            "technical correctness", "intelligence quality", "factual grounding",
            "performance", "resource safety", "test validity", "reporting integrity",
            "objective completion",
        ],
        "reporting_requirements": [
            "Executive summary", "Scope and artifacts inspected",
            "Requested objectives vs actual achievements", "Detailed technical findings",
            "Actual supporting evidence, measurements, excerpts",
            "Errors, unsupported claims, contradictions, overlooked issues",
            "Resource consumption and safety findings",
            "Unverified claims and missing measurements",
            "Remaining risks and recommended corrections",
        ],
        "restrictions": [
            "Auto Free exclusively", "No paid model fallback",
            "Read-only reviewer", "No model loading or inference",
            "No downloads or production modifications",
            "No recursive agent delegation", "No background polling",
        ],
        "checkpoint": "4a35c1b",
    }
    # Try to read the actual supervisor agent file
    supervisor_path = Path.home() / ".config" / "kilo" / "agent" / "SIGNAL-Supervisor.md"
    if supervisor_path.exists():
        try:
            content = supervisor_path.read_text(encoding="utf-8")
            protocol["supervisor_config_source"] = str(supervisor_path)
            protocol["supervisor_config_lines"] = len(content.splitlines())
        except Exception:
            pass
    return json.dumps(protocol, indent=2)


def main():
    """Run the MCP server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
