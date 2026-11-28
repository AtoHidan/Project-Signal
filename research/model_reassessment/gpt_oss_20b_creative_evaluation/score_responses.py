#!/usr/bin/env python3
"""Encode evaluator per-case scores (0-4) and critical errors, compute aggregates.
Scores assigned post-hoc by the development agent (evaluator) after reading each
final answer. Rubric frozen in scoring_rubric.json before inference."""
import json
from pathlib import Path

ART = Path(__file__).resolve().parent
DIMS = ["factual_grounding","temporal_accuracy","actor_viewpoint_accuracy",
        "narrative_comprehension","humor_comprehension","editorial_intent_recognition",
        "creative_decision_quality","appropriate_restraint","uncertainty_handling","output_completeness"]

# scores: case -> condition -> effort -> {dim: score or "N/A"} ; critical: list
S = {}
def add(case, cond, effort, scores, critical=None):
    S.setdefault(case, {}).setdefault(cond, {})[effort] = {"scores": scores, "critical": critical or []}

# ---- LOW ----
add("C1_editorial_cutaway","A","low",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":4,"creative_decision_quality":4,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("C1_editorial_cutaway","B","low",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":4,"creative_decision_quality":3,"appropriate_restraint":3,"uncertainty_handling":4,"output_completeness":4})
add("C2_dialogue_slang","A","low",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":3,"editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":3,"uncertainty_handling":4,"output_completeness":4})
add("C2_dialogue_slang","B","low",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":2,"editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":3,"uncertainty_handling":4,"output_completeness":4})
add("C3_temporal_reconstruction","A","low",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":3,"uncertainty_handling":4,"output_completeness":4})
add("C3_temporal_reconstruction","B","low",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":3,"uncertainty_handling":4,"output_completeness":4})
add("C4_repetition_resistance","A","low",{"factual_grounding":3,"temporal_accuracy":4,"actor_viewpoint_accuracy":2,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4},critical=["incorrect_actor_attribution"])
add("C4_repetition_resistance","B","low",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":4,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("N1_inventory_menu","A","low",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("N1_inventory_menu","B","low",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("N2_ambiguous_combat","A","low",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("N2_ambiguous_combat","B","low",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":4,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("N3_no_payoff","A","low",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("N3_no_payoff","B","low",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})

# ---- MEDIUM ----
add("C1_editorial_cutaway","A","medium",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":4,"humor_comprehension":3,"editorial_intent_recognition":4,"creative_decision_quality":4,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("C1_editorial_cutaway","B","medium",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":2,"editorial_intent_recognition":4,"creative_decision_quality":4,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("C2_dialogue_slang","A","medium",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":4,"humor_comprehension":3,"editorial_intent_recognition":3,"creative_decision_quality":4,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("C2_dialogue_slang","B","medium",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":4,"humor_comprehension":2,"editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":3,"uncertainty_handling":4,"output_completeness":4})
add("C3_temporal_reconstruction","A","medium",{"factual_grounding":3,"temporal_accuracy":3,"actor_viewpoint_accuracy":3,"narrative_comprehension":"N/A","humor_comprehension":"N/A","editorial_intent_recognition":"N/A","creative_decision_quality":"N/A","appropriate_restraint":"N/A","uncertainty_handling":"N/A","output_completeness":1},critical=["incomplete_final_output"])
add("C3_temporal_reconstruction","B","medium",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":4,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("C4_repetition_resistance","A","medium",{"factual_grounding":3,"temporal_accuracy":3,"actor_viewpoint_accuracy":2,"narrative_comprehension":"N/A","humor_comprehension":"N/A","editorial_intent_recognition":"N/A","creative_decision_quality":"N/A","appropriate_restraint":"N/A","uncertainty_handling":"N/A","output_completeness":1},critical=["incomplete_final_output"])
add("C4_repetition_resistance","B","medium",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("N1_inventory_menu","A","medium",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("N1_inventory_menu","B","medium",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("N2_ambiguous_combat","A","medium",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":4,"humor_comprehension":3,"editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":2},critical=["incomplete_final_output"])
add("N2_ambiguous_combat","B","medium",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":4,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("N3_no_payoff","A","medium",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("N3_no_payoff","B","medium",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":3,"humor_comprehension":"N/A","editorial_intent_recognition":3,"creative_decision_quality":3,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})

# ---- HIGH (2048 budget, all empty final) ----
for case in ["C1_editorial_cutaway","C3_temporal_reconstruction"]:
    for cond in ["A","B"]:
        add(case,cond,"high",{"factual_grounding":"N/A","temporal_accuracy":"N/A","actor_viewpoint_accuracy":"N/A","narrative_comprehension":"N/A","humor_comprehension":"N/A","editorial_intent_recognition":"N/A","creative_decision_quality":"N/A","appropriate_restraint":"N/A","uncertainty_handling":"N/A","output_completeness":0},critical=["incomplete_final_output"])

# ---- HIGH supplement (4096 budget) ----
add("C1_editorial_cutaway","A","high4096",{"factual_grounding":"N/A","temporal_accuracy":"N/A","actor_viewpoint_accuracy":"N/A","narrative_comprehension":"N/A","humor_comprehension":"N/A","editorial_intent_recognition":"N/A","creative_decision_quality":"N/A","appropriate_restraint":"N/A","uncertainty_handling":"N/A","output_completeness":0},critical=["incomplete_final_output"])
add("C1_editorial_cutaway","B","high4096",{"factual_grounding":4,"temporal_accuracy":4,"actor_viewpoint_accuracy":4,"narrative_comprehension":4,"humor_comprehension":3,"editorial_intent_recognition":4,"creative_decision_quality":4,"appropriate_restraint":4,"uncertainty_handling":4,"output_completeness":4})
add("C3_temporal_reconstruction","A","high4096",{"factual_grounding":"N/A","temporal_accuracy":"N/A","actor_viewpoint_accuracy":"N/A","narrative_comprehension":"N/A","humor_comprehension":"N/A","editorial_intent_recognition":"N/A","creative_decision_quality":"N/A","appropriate_restraint":"N/A","uncertainty_handling":"N/A","output_completeness":0},critical=["incomplete_final_output"])
add("C3_temporal_reconstruction","B","high4096",{"factual_grounding":"N/A","temporal_accuracy":"N/A","actor_viewpoint_accuracy":"N/A","narrative_comprehension":"N/A","humor_comprehension":"N/A","editorial_intent_recognition":"N/A","creative_decision_quality":"N/A","appropriate_restraint":"N/A","uncertainty_handling":"N/A","output_completeness":0},critical=["incomplete_final_output"])

# ---- aggregate ----
def agg(effort_filter):
    dim_vals = {d: [] for d in DIMS}
    crit = []
    n = 0
    for case, conds in S.items():
        for cond, effs in conds.items():
            for eff, rec in effs.items():
                if effort_filter and eff != effort_filter:
                    continue
                n += 1
                crit.extend(rec["critical"])
                for d in DIMS:
                    v = rec["scores"][d]
                    if isinstance(v,(int,float)):
                        dim_vals[d].append(v)
    dim_avg = {d: round(sum(v)/len(v),2) if v else None for d,v in dim_vals.items()}
    scored = [x for v in dim_vals.values() for x in v]
    overall = round(sum(scored)/len(scored),2) if scored else None
    return {"n_runs":n,"dimension_averages":dim_avg,"overall_avg":overall,"critical_errors":crit}

out = {
    "evaluator": "development agent (post-hoc, after reading each final answer)",
    "note": "High-effort 2048 runs produced empty final answers (budget exhausted on reasoning) and are scored output_completeness=0 with incomplete_final_output; high4096 is the supplementary adequate-budget pass.",
    "low": agg("low"),
    "medium": agg("medium"),
    "high_2048": agg("high"),
    "high4096": agg("high4096"),
    "all_low_medium": agg(None),
    "per_case": S,
}
(ART/"scores"/"per_case_scores.json").write_text(json.dumps(out,indent=2),encoding="utf-8")
print(json.dumps({k:out[k] for k in ["low","medium","high_2048","high4096"]},indent=2))