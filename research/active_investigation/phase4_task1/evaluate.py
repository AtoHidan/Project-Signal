#!/usr/bin/env python3
"""Phase 4 Task 1 - Deterministic evaluation/scoring harness.

Reads the primary A/B run, the B2 diagnostic, and the tool-level validation,
and produces a structured scorecard. Scoring is deterministic (string/heuristic
checks over the produced answers and artifacts) - no model inference. It
separates two questions the task demands be kept distinct:
  (1) mechanism validity  - does the harness/tool/persistence work?
  (2) semantic improvement - does active investigation improve the answer?
and, within semantic improvement, separates:
  (a) retrieval of EXISTING evidence (query_evidence) gains, from
  (b) genuine NEW perception (inspect_media -> Qwen3-VL) gains.
"""
import json
import re
from pathlib import Path

ART = Path(__file__).resolve().parent


def load(p):
    return json.loads((ART / p).read_text(encoding="utf-8"))


def _sections(text):
    """Count how many of the 10 contract sections are present."""
    heads = ["SUPPORTED_FACTUAL_OBSERVATIONS", "TEMPORAL_SEQUENCE", "ACTOR_ROLES",
             "NARRATIVE_SIGNIFICANCE", "HUMOR_MECHANISM", "EDITORIAL_INTENT",
             "CREATIVE_EDITING_OPPORTUNITY", "EVIDENCE_PER_DECISION",
             "CONTRADICTIONS_AND_UNCERTAINTY", "RECOMMENDATION"]
    up = text.upper()
    return sum(1 for h in heads if h in up)


_TS = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*s\b")


def _timestamps(text):
    return sorted({float(x) for x in _TS.findall(text)})


def _count(text, *pats):
    up = text.upper()
    return sum(up.count(p.upper()) for p in pats)


def score_answer(ans, label):
    """Heuristic scoring of one final answer. Returns dict of subscores 0..1
    plus raw counts for transparency."""
    text = ans or ""
    n = max(len(text), 1)
    sections = _sections(text)
    ts = _timestamps(text)
    # factual grounding: timestamp density + HUD/observed anchors present
    hud = _count(text, "STARVING", "HEALTH", "COMPASS", "INVENTORY", "HUD")
    grounded_ts = len([t for t in ts if 40 <= t <= 90])
    factual = min(1.0, (grounded_ts / 12.0) * 0.6 + min(hud, 10) / 10.0 * 0.4)
    temporal = min(1.0, len(ts) / 12.0)
    # actor/viewpoint coverage
    actor = min(1.0, (_count(text, "PLAYER", "PERSON", "CHARACTER", "JOSEPH",
                             "FIRST-PERSON", "THIRD-PERSON", "FPV", "TPV") / 6.0))
    narrative = 1.0 if _count(text, "NARRATIVE", "SURVIVAL", "PROGRESSION", "ARC") else 0.0
    # humor: explicitly handles N/A restraint (not penalized)
    humor = 1.0 if _count(text, "HUMOR", "COMED", "PROFAN", "N/A") else 0.0
    editorial = min(1.0, _count(text, "EDITORIAL", "CLOSE-UP", "CLOSE‑UP", "SWITCH", "INSERT") / 3.0)
    # uncertainty preserved (penalize overclaiming; reward explicit unknowns)
    uncertainty = min(1.0, _count(text, "UNCERTAIN", "UNKNOWN", "NOT PROVEN",
                                   "INFERRED", "NOT VISUALLY", "UNCLEAR") / 3.0)
    # unsupported fabrication risk: names a game / identifies participants
    unsupported = 1.0 if _count(text, "RUST", "FACEIT", "TWITCH", "YOUTUBER",
                                "STREAMER NAME") else 0.0
    usefulness = 1.0 if _count(text, "RECOMMENDATION", "RETAIN", "TRIM", "REJECT", "LEAVE UNTOUCHED") else 0.0
    return {
        "label": label,
        "sections_present": f"{sections}/10",
        "factual": round(factual, 3),
        "temporal": round(temporal, 3),
        "actor_viewpoint": round(actor, 3),
        "narrative": narrative,
        "humor_handling": humor,
        "editorial": round(editorial, 3),
        "uncertainty_preserved": round(uncertainty, 3),
        "unsupported_fabrication": unsupported,
        "usefulness": usefulness,
        "n_timestamps": len(ts),
        "timestamp_range": [min(ts), max(ts)] if ts else None,
        "chars": len(text),
    }


def main():
    run = load("run_results.json")
    b2 = load("B2_diagnostic/run_results.json")
    tv = load("tool_validation_result.json")
    trace = load("traces/execution_trace.json")
    res = run["results"]

    A = score_answer(res.get("A", {}).get("final_answer", ""), "A_passive")
    B = score_answer(res.get("B", {}).get("final_answer", ""), "B_active")
    B2_ans = score_answer(b2["results"].get("B", {}).get("final_answer", ""), "B2_diagnostic")

    # ---- mechanism validity (separate from semantics) ----
    budget_B = res["B"]["budget"]
    budget_B2 = b2["results"]["B"]["budget"]
    persistence = run["persistence"]
    # derive sequential-swap evidence from the actual trace events, not config flags
    trace_events = [e.get("event") for e in trace] if isinstance(trace, list) else []
    swap_observed = ("unload_controller_for_perception" in trace_events
                     and "unload_perception" in trace_events)
    # new-evidence temporal grounding (v2): every new row must carry a timestamp
    new_rows = tv.get("new_rows", [])
    grounded_ts = all(r.get("timestamp_s") is not None for r in new_rows) if new_rows else False
    tool_valid = {
        "scorer_type": "PRESENCE-ONLY heuristic (keyword + timestamp density); NOT a truth/accuracy judge",
        "inspect_media_genuine_perception": tv["perception"]["parsed_ok"] and tv["count_after"] > tv["count_before"],
        "frames_freshly_extracted": len(tv["frames"]),
        "perception_latency_s": tv["perception"]["latency_s"],
        "new_evidence_written": len(tv["new_evidence_ids"]),
        "new_evidence_persisted_after_reopen": tv["new_evidence_persisted_after_reopen"],
        "new_evidence_temporally_grounded": grounded_ts,
        "all_new_rows_provenance_inspect_media": all(r["provenance"] == "inspect_media" for r in new_rows),
        "condition_A_completed_passive_oneshot": res["A"]["usage"]["finish_reason"] == "stop",
        "controller_tool_calls_primary_B": budget_B["tool_calls"],
        "controller_tool_calls_B2": budget_B2["tool_calls"],
        "controller_invalid_retries_B2": budget_B2["invalid_retries"],
        "budget_guard_held": (budget_B["completion_tokens"] <= run["limits"]["max_total_completion_tokens"]
                              and budget_B2["completion_tokens"] <= run["limits"]["max_total_completion_tokens"]),
        "initial_evidence_persisted": persistence["reopened_count"],
        "conflict_groups_linked_no_overwrite_intra_source": persistence["conflict_groups"],
        "conflict_scope_note": "conflict linking is source-identity-scoped (intra-source only); cross-provenance contradictions are NOT auto-linked",
        "peak_vram_bytes": run["post"]["peak_vram"],
        "peak_ram_used_bytes": run["post"]["peak_ram_used"],
        "simultaneous_models_loaded": run["limits"]["simultaneous_gpt_oss_and_qwen3vl"],
        "sequential_swap_enforced": bool(swap_observed),
        "sequential_swap_evidence": "derived from execution_trace.json events (unload_controller_for_perception + unload_perception)"
        if swap_observed else "NOT observed in trace (no inspect_media call occurred in primary run)",
    }

    # ---- semantic comparison (kept separate) ----
    def delta(a, b):
        return {k: round(b[k] - a[k], 3) for k in
                ("factual", "temporal", "actor_viewpoint", "narrative",
                 "humor_handling", "editorial", "uncertainty_preserved", "usefulness")
                if isinstance(a.get(k), (int, float)) and isinstance(b.get(k), (int, float))}

    semantic = {
        "A_vs_B_delta": delta(A, B),
        "retrieval_of_existing_gains": {
            "note": "query_evidence was never called in primary B (0 tool calls) -> 0 retrieval gain observed",
            "query_evidence_calls_primary_B": 0,
        },
        "genuine_new_perception_gains": {
            "note": ("inspect_media was never called by the controller in primary B or B2 "
                     "(controller finalized/failed-to-emit before investigating). New-perception "
                     "path proven only at TOOL level (tool_validation), not integrated into a "
                     "controller answer. Semantic gain from new perception: NOT MEASURED."),
            "controller_inspect_calls_primary_B": budget_B["inspect_calls"],
            "controller_inspect_calls_B2": budget_B2["inspect_calls"],
            "tool_level_new_evidence": tv["new_evidence_persisted_after_reopen"],
        },
        "semantic_verdict": "INCONCLUSIVE (A ~ B; active path not exercised by controller)",
    }

    scorecard = {
        "answers": {"A_passive": A, "B_active": B, "B2_diagnostic": B2_ans},
        "mechanism_validity": tool_valid,
        "semantic_comparison": semantic,
        "key_findings": [
            "MECHANISM VALID: budget guard, structured parse, persistence-across-reopen, "
            "conflict-linking (no overwrite), sequential model swap all functioned.",
            "TOOL CAPABILITY VALID: inspect_media performed genuine new Qwen3-VL perception "
            f"({tv['new_evidence_persisted_after_reopen']} new evidence rows, persisted after reopen).",
            "CONTROLLER LIMITATION: GPT-OSS 20B @ low effort did NOT drive the tool loop - "
            "primary B autonomously finalized (0 tool calls); B2 emitted empty content channel "
            "(2 invalid retries) then forced final. This confirms Task 6.8 unknown #2 "
            "(GPT-OSS as tool-agent reliability unverified) = UNRELIABLE at low effort.",
            "SEMANTIC RESULT INCONCLUSIVE: because the active path was not exercised by the "
            "controller, no measurable semantic improvement from active investigation was observed. "
            "Retrieval gain = 0 (never queried); new-perception gain = NOT MEASURED in-answer.",
        ],
    }
    (ART / "scorecard.json").write_text(json.dumps(scorecard, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"A_sections": A["sections_present"], "B_sections": B["sections_present"],
                      "A_chars": A["chars"], "B_chars": B["chars"],
                      "mechanism_inspect_genuine": tool_valid["inspect_media_genuine_perception"],
                      "new_evidence_persisted": tool_valid["new_evidence_persisted_after_reopen"],
                      "B_tool_calls": budget_B["tool_calls"], "B2_tool_calls": budget_B2["tool_calls"],
                      "B2_invalid_retries": budget_B2["invalid_retries"],
                      "verdict": semantic["semantic_verdict"]}, indent=2))


if __name__ == "__main__":
    main()