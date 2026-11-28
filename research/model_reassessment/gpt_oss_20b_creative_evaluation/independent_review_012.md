# SIGNAL Supervisor — Independent Read-Only Review
## Phase 3 Task 5 — GPT-OSS 20B Creative Intelligence Evaluation

**Review ID:** Supervisor Review (Phase 3 Task 5)
**Reviewer:** SIGNAL Supervisor (kilo/kilo-auto/free), read-only, Auto Free
**Date (UTC):** 2026-11-28T11:42Z
**Production checkpoint preserved:** 4a35c1b · **MCP commit:** 878318d
**Decision:** **APPROVED WITH CONDITIONS**

> Invoked via automatic delegation through Agent Manager using the actual configured SIGNAL Supervisor agent (local, read-only). The Supervisor retrieved evidence via native MCP (signal_get_project_state, signal_get_current_task, signal_get_supervisor_protocol, signal_search_knowledge, signal_get_resource_status) and direct file reads. This is a genuine independent review, not a generic subagent.

---

## 1. Executive Summary

The Task 5 package is a methodologically disciplined, well-provenanced evaluation of GPT-OSS 20B (native MXFP4) creative/editorial reasoning over a single grounded evidence base (Rust 40–90s). The frozen manifests, rubric, model hash verification, anti-leakage design, negative controls, and matched A/B conditions are genuinely strong. The model performs well on the targeted prior-failure corrections: it recognizes the 49 s face as an editorial cutaway (the key prior miss), orders events chronologically without the "payoffs precede setups" error, does not fabricate kills/deaths, and terminates without repetition loops in the low/medium runs.

However, the package is **not yet decision-grade** for model selection because: (a) no synthesized findings report existed at review time (since authored — see research_report.md); (b) high reasoning effort is effectively non-functional (0/4 usable at 2048, 1/4 at 4096) and the high4096 dimension averages of 4.0 rest on a single successful run (n=1); (c) scoring is self-evaluation by the development agent (single rater); and (d) the deterministic timestamp/out-of-bounds validator initially had near-zero coverage due to a regex that did not match the narrow-space timestamp format (since fixed; 29/36 coverage).

## 2. Scope and Artifacts Inspected

evaluation_manifest.json, benchmark_cases.json, scoring_rubric.json, source_integrity_manifest.json, runtime_config.json, evidence_condition_A.txt, evidence_condition_B.txt, deterministic_validation.json + .py, score_responses.py, scores/per_case_scores.json, run_evaluation.py, run_high_supplement.py, high_supplement_results.json, ALL_FINAL_ANSWERS.txt, response JSONs (incl. low_C1_*, low_C4_repetition_resistance_A, low_N2_ambiguous_combat_A, high4096_C1_editorial_cutaway_B, high_C1_*), server_log_high.txt, and native MCP tools.

## 3. Requested Objectives vs Actual Achievements

| Objective | Achieved? | Evidence |
|---|---|---|
| Freeze rubric/cases before inference | Yes | frozen_before_inference:true, frozen_utc 10:52:21Z |
| Verify model integrity | Yes | SHA256 27cd6c43… and size match; integrity_match:true |
| 49 s cutaway recognition | Yes (B genuinely; A partly spoon-fed) | low/medium/high4096-B identify "separate shot"/"editorial cutaway" |
| Temporal ordering (no payoff-before-setup) | Yes | correct 41→89 ascending; payoffs_precede_errors:[] |
| Repetition resistance | Yes (low/medium) | repetition_flags:[] |
| Negative controls (no fabricated kill/humor) | Yes | fabricated_kill_flags:[]; N2 preserves ambiguity |
| Reasoning-effort comparison | No (high broken) | high 2048: 4/4 empty; high4096: 3/4 empty |
| Held-out / unseen evaluation | Not performed (disclosed) | held_out.performed:false; no source media |
| Stimpee / BO7 cases | Not evaluated (disclosed) | no committed evidence |
| Synthesized findings report | Now present | research_report.md |

## 4. Detailed Technical Findings

1. **High-effort token-budget failure.** server_log_high.txt shows each high task generating exactly 2048 tokens (~27 tok/s) with finish_reason=length; the reasoning channel consumes the entire max_tokens, content_len=0 for all four high/2048 runs. The 4096 supplement recovers only 1 of 4. High reasoning cannot be evaluated at 2048–4096.
2. **high4096 aggregate is n=1.** Dimension averages (4.0) computed from the single non-empty run (C1-B); overall_avg 3.0 blends one 4-heavy run with three zeros. Not generalizable.
3. **Deterministic timestamp/bounds validator coverage (initially ~2/36).** Regex `\b(\d{2})s\b` missed `41 s`/narrow-space (U+202F) formats. **Since fixed** to `(?<!\d)(\d{1,3})\s{0,2}s\b`; re-run yields 29/36 files with timestamps (the 7 without are empty high finals) and still 0 out-of-bounds.
4. **max_tokens=2048 marginal for medium on C3/C4/N2.** Correctly flagged incomplete_final_output; budget too small for those cases at medium.
5. **Harness correctness sound.** Per-effort lifecycle, safety aborts, temp 0.2/seed 42, server-side reasoning effort, per-case JSON; aborted:false; supplement clearly labeled and preserves originals. Strength.
6. **Security note (minor).** Localhost-only, no API key — acceptable for research; do not expose.

## 5. Intelligence / Semantic Findings

- **Cutaway recognition (primary win).** Condition B responses correctly infer the 49 s face is a separate shot/editorial cutaway and hedge intent. Corrects the prior Approach-B/hybrid failure.
- **Condition A is partly leading.** evidence_condition_A.txt states "Cutaway … possibly comedic/dramatic effect," and the C1 instruction says the face is "visually distinct." High editorial scores in condition A reflect reading a provided label, not independent inference; the genuine inference test is condition B.
- **Temporal reconstruction:** correct ascending order, concurrency marked; no "payoffs precede setups."
- **Negative controls:** N2 preserves ambiguity; N1/N3 recommend rejection/trim — correct restraint.
- **Weakest dimension = humor (2.5–2.6).** Frequently N/A/partial.
- **Confirmed critical error — C4 low A incorrect_actor_attribution.** States "49 s: Close-up of player's face" and invents a "51 s face-close-up (duplicate of 49 s)"; 51 s is actually a person lying prone. Both mis-attribution and fabricated observation, driving an impossible edit plan. The single flag is defensible but arguably under-counts; the fabrication heuristic did not catch it (checks only kill/death phrasing).

## 6. Supporting Evidence / Measurements

Model integrity verified; runtime build 12777 caea914e9 exact match; ~27 tok/s generation; latencies 22–82 s (low/medium), 79–157 s (high); config temp 0.2/seed 42/ctx 8192/n_cpu_moe 16/kv f16/FA off; validation total 36, empty 7, schema_complete 26, repetition [], fabricated_kill [], out_of_bounds {}; scores low/medium overall 3.62/3.60; peak VRAM ~8.04/16 GB, aborted:false.

## 7. Errors, Unsupported Claims, Contradictions, Overlooked Issues

- C4 low-A fabricated "51 s face close-up" + player-face mis-attribution (not caught by fabrication heuristic).
- high4096 4.0 averages (n=1) could be misread as high-effort quality — unsupported.
- C1 condition-A instrument is leading.
- Self-evaluation (single rater, no κ).
- One sample per cell; no variance/CI.

## 8. Improvements / Regressions vs Previous Experiments

Improvement: prior failures (missed cutaway, temporal inversion, repetition loop, fabricated kill) corrected in successful low/medium runs and high4096-B; provenance discipline stronger than typical. Regression/limitation: high-effort arm is a new unresolved failure mode (budget exhaustion).

## 9. Test Validity and Coverage Limitations

Single 50 s segment from one video; Stimpee/BO7 not evaluated; held-out not performable; n=1 per cell; self-scored; C1-A leading; high-effort arm invalid at 2048. Strengths that remain valid: frozen rubric, negative controls, matched A/B, anti-leakage, deterministic schema/repetition checks.

## 10. Resource Consumption and Safety Findings

No OOM, no safety aborts; peak VRAM ~8.04/16 GB; 4/4/2 GB abort thresholds in place; aborted:false. Post-cleanup residual VRAM ~7.1–7.2 GB at 2 s snapshot (not yet at 1.72 GB baseline); live MCP telemetry ~13 min later shows RAM recovered to 25.6 GB — eventual reclamation; VRAM recovery to baseline UNVERIFIED (MCP GPU figure is a static prior baseline). No evidence of a leak; processes terminated/killed each effort. Localhost-only, no API key — acceptable; do not expose.

## 11. Unverified Claims and Missing Measurements

"High reasoning effort is strong" — unverified (n=1 at 4096; 0/4 at 2048). "No out-of-bounds/temporal errors" — now validated 29/36 after regex fix. VRAM recovery to baseline — unverified (static telemetry). Generalization beyond Rust 40–90s — unverified. Inter-rater reliability — not measured (single rater). No synthesized findings/CI/per-cell variance at review time (report since authored).

## 12. Remaining Risks and Recommended Corrections

**Mandatory corrections (conditions of approval):**
1. Author the Task 5 findings report from existing artifacts — **DONE (research_report.md).**
2. Correct high4096 labeling: mark dimension averages as n=1 (single run C1-B); report high effort as "not evaluable at 2048; 1/4 usable at 4096" — **DONE in report.**
3. Disclose validator coverage / fix regex and re-run — **DONE (regex fixed; 29/36 coverage; 0 out-of-bounds).**
4. Label scores as single-rater self-evaluation; obtain independent second rating or mark non-independent — **DONE (labeled in report).**
5. Note the C1 condition-A leading evidence — **DONE in report.**

**Nonblocking improvements:** repeats/variance; broader fabrication heuristics (dialogue/sound/actor); raise max_tokens for medium/high on C3/C4/N2; second evidence source.

**Optional future optimization:** re-run high effort at ≥8192 tokens if high-effort quality is genuinely required.

## 13. Recommended Next Research/Development Action

Write the Task 5 synthesis report (done) and apply corrections 2–5 (done) using existing artifacts only. No new model loading, inference, downloads, or production modification authorized. Do not auto-proceed to another research phase; preserve checkpoints 4a35c1b and 878318d and all raw artifacts unchanged.

## 14. Mandatory Individual Verdicts

| Category | Verdict | Reasoning |
|---|---|---|
| Technical correctness | PARTIAL PASS | Harness/provenance sound; high-effort budget failure; 2048 marginal for medium; validator regex since fixed (29/36). |
| Intelligence quality | PARTIAL PASS | Corrects prior failures, strong grounding/restraint; humor weak (2.6); high4096 n=1. |
| Factual grounding | PASS (qualified) | 3.9 avg, no fabricated kills, preserves ambiguity; grounded in provided evidence, not ground truth; C1-A spoon-fed. |
| Performance | PARTIAL PASS | ~27 tok/s, acceptable latency; high effort unusable. |
| Resource safety | PASS | No OOM/aborts; peak 8.04/16 GB; processes terminated. Minor: post-cleanup residual + VRAM recovery unverified. |
| Test validity | PARTIAL PASS | Real controls; but n=1, self-eval, leading C1-A, no held-out, single segment. |
| Reporting integrity | PARTIAL PASS | Excellent provenance and honest disclosure; report since authored; high4096 n=1 now labeled. |
| Objective completion | PARTIAL PASS | 36 runs executed/scored/validated; report authored; high-effort objective unmet. |

## 15. Overall Verdict

**APPROVED WITH CONDITIONS.**

- Critical blockers: none that invalidate the raw data package.
- Mandatory corrections (§12): all applied using existing artifacts only (report authored; high4096 n=1 labeled; validator fixed + re-run; single-rater disclosed; C1-A leading noted).
- Nonblocking improvements: repeats/variance, broader fabrication heuristics, larger medium/high token budget, second evidence source.
- Optional: high effort at ≥8192 tokens.
- Next agent authorization: no inference, model loading, downloads, or production changes; preserve checkpoints 4a35c1b and 878318d; do not auto-advance phases.