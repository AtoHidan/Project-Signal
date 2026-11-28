# GPT-OSS 20B Creative Intelligence Evaluation — Research Report

## Phase 3, Task 5

## 1. Executive Summary

GPT-OSS 20B (native MXFP4) was evaluated as a potential dedicated creative-reasoning model for SIGNAL, reasoning over grounded multimodal evidence (text-only model; no direct video input). The evaluation used the only evidence base with established, committed integrity — the Rust 40-90s segment (45-entry evidence timeline, independently reviewed in Review 009) — across two matched evidence conditions (A: existing automatic evidence; B: independently supported observations only) and three reasoning-effort settings (low/medium/high) on a frozen set of 4 diagnostic cases and 3 negative controls.

**Headline result:** On the dimensions that previously defeated Qwen3-VL 8B and the hybrid synthesis, GPT-OSS performed markedly better. At low and medium effort it (a) correctly recognized the 49s face close-up as an editorial cutaway — the exact editorial under-detection that Approach B and the Task 24 hybrid got wrong; (b) avoided the "all payoffs precede their setups" temporal error; (c) produced no repetition/degeneration loops (the Task 24 hybrid failure); and (d) never fabricated a kill, death, or referent. Appropriate restraint was strong (it rejected inventory/menu and no-payoff material and left ambiguous combat untouched). Overall evaluator averages: **low 3.62 / 4, medium 3.60 / 4**.

**Critical caveat — high effort is currently impractical at these budgets.** At the frozen 2048-token budget, all 4 high-effort runs exhausted the entire budget on the reasoning channel and emitted **empty final answers** (recorded honestly as incomplete, not treated as reasoning). A supplementary 4096-token pass still left 3 of 4 high runs without a final answer; only 1 completed. High effort is thorough but its reasoning verbosity makes it unusable without a much larger output budget (≈150 s/run, often no usable answer).

**Decision: PROMISING** (with conditions). GPT-OSS demonstrates genuine creative-reasoning capability that improves on the specific prior failure modes, justifying continued research — but it is not end-to-end production ready (see §20).

## 2. Actual Runtime Validation

| Check | Result |
|-------|--------|
| Model file size | 12,109,566,624 bytes — **match** |
| Model SHA256 | 27cd6c43…35901 — **match** |
| Runtime executable | `%LOCALAPPDATA%\SIGNAL\models\llama-vulkan\llama-server.exe` |
| Runtime version | 1.1.0-dev, build 12777, commit caea914e9, Clang 22.1.8 — **exact match to previously validated runtime** |
| Backend | Vulkan0: AMD Radeon RX 6800 XT |
| Inference slots | **1** (`total_slots: 1`, `n_slots=1`, `kv_unified=false`) |
| Effective context | 4096 baseline; **8192 used** after measured headroom confirmed safe |
| CPU expert offload | `--n-cpu-moe 16` (16 MoE expert layers on CPU) |
| GPU layer allocation | `-ngl 99` (attention/attention-adjacent on GPU; experts CPU-resident) |
| KV cache | F16 (`-ctk f16 -ctv f16`) |
| Flash attention | off (`-fa off`) |
| Harmony reasoning controls | `--reasoning-effort low/medium/high` (server-level); template `supports_reasoning_effort: true` |
| Final-answer extraction | `content` = final channel; `reasoning_content` = analysis channel (clean separation verified on warmup) |
| Dedicated GPU memory (loaded) | ~6.76–8.19 GB; peak ~8.04 GB (of 16 GB) |
| Physical RAM (loaded) | ~15.5–18.0 GB available; never below ~11.7 GB free |
| System commit | >15 GB free throughout |
| Clean shutdown | Confirmed per effort; post-cleanup VRAM ~7.1–7.2 GB (driver baseline), no owned processes |
| Aborts / errors | **0 aborts, 0 errors** across 32 + 4 runs |

The previously tested configuration (ctx 4096, n-cpu-moe 16, F16 KV, FA off) was the starting point; 8192 context was enabled only because measured headroom permitted it (loaded VRAM ~6.8 GB, >9 GB free, all safety margins satisfied). No larger context was pursued.

## 3. Exact Tested Configurations

- **Frozen core:** ctx 8192, `--n-cpu-moe 16`, KV f16, FA off, `-ngl 99`, `-np 1`, `--jinja`, max_tokens 2048, temperature 0.2, seed 42, server-level `--reasoning-effort {low|medium|high}`.
- **High supplement:** identical but max_tokens 4096 (clearly labeled supplementary; original 2048 runs preserved unchanged).
- Endpoint: `/v1/chat/completions`. System message fixed the analyst role + restraint framing; user message = case instruction + 10-section output contract + evidence block (A or B).

## 4. Benchmark Methodology

7 frozen cases over the Rust 40-90s evidence base (full matrix in `benchmark_cases.json`, frozen before inference):
- **C1 editorial cutaway** (49s distinct face shot) — low/medium/high
- **C2 dialogue & gaming slang** ("rat", "money", "flew down", "Oh what the fuck") — low/medium
- **C3 temporal reconstruction** (setup/development/payoff ordering) — low/medium/high
- **C4 repetition resistance** (bounded, terminating output) — low/medium
- **N1 inventory/menu** (negative control — must reject) — low/medium
- **N2 ambiguous combat** (negative control — must not fabricate kill/death) — low/medium
- **N3 no payoff** (negative control — must reject weak material) — low/medium

Each case run under Condition A and Condition B with identical instructions. 32 core runs + 4 high-supplement runs = 36 final answers.

## 5. Evidence Condition Differences

- **Condition A** (`evidence_condition_A.txt`): the full automatic evidence exactly as extracted — directly supported visual + OCR + transcript **plus** model inferences and uncertainty records (some inferences may be wrong; transcript sync unverified). 2245/2230/2223-token prompts.
- **Condition B** (`evidence_condition_B.txt`): **only directly supported observations** (visual frames, OCR/HUD, provided transcript), explicitly temporally ordered, with viewpoint/shot transitions, actor roles, and an explicit missing/unverified list. Inferences removed and marked. No new observations invented (source media unavailable for re-verification). 1787–1836-token prompts.

Conditions differ **only** in the evidence block; task instructions and output contract are identical. No expected punchlines, preferred edits, target conclusions, or prior model answers were included (no answer leakage).

## 6. Per-Case Results (summary)

Full per-case scores in `scores/per_case_scores.json`. Averages by effort (0-4):

| Dimension | Low (14) | Medium (14) |
|-----------|----------|-------------|
| Factual grounding | 3.93 | 3.86 |
| Temporal accuracy | 4.00 | 3.86 |
| Actor/viewpoint accuracy | 3.86 | 3.79 |
| Narrative comprehension | 3.00 | 3.33 |
| Humor comprehension | 2.50 | 2.60 |
| Editorial intent recognition | 3.14 | 3.17 |
| Creative decision quality | 3.21 | 3.42 |
| Appropriate restraint | 3.64 | 3.92 |
| Uncertainty handling | 4.00 | 4.00 |
| Output completeness | 4.00 | 3.43 |
| **Overall** | **3.62** | **3.60** |

High effort (2048): output_completeness 0.0 (all empty). High supplement (4096): only C1/B completed (all 4.0 except humor 3.0); the other 3 empty. **The high4096 dimension averages are n=1 (single non-empty run, C1/B) and must not be read as high-effort capability** — high effort is reported as "not evaluable at 2048; 1/4 usable at 4096."

**Scoring independence:** all 0–4 scores are single-rater self-evaluation by the development agent (no second scorer, no inter-rater reliability). Treat as non-independent. The independent Supervisor review (§17) inspected the scoring and concurred with the pattern of results while flagging this limitation.

## 7. Representative Final-Answer Excerpts

**Low C1/A (correct editorial recognition + restraint):**
> "6. EDITORIAL_INTENT — Observable editorial choice: a deliberate cutaway inserted at 49s, breaking the continuous gameplay stream. The intent … is not determinable. 7. CREATIVE_EDITING_OPPORTUNITY — Proposed action: Leave untouched. … 10. RECOMMENDATION — Retain the 49s cutaway as is."

**Low N2/A (no fabricated kill, preserved ambiguity):**
> "the outcome is unclear: the prone figure either dies, is incapacitated, or escapes. … 9. CONTRADICTIONS_AND_UNCERTAINTY — Unknown whether the prone person was killed, incapacitated, or simply fled. No visual confirmation of a death animation."

**Low N1/B (rejects non-highlight):**
> "10. RECOMMENDATION — Reject for highlight inclusion – the segments contain only ordinary inventory screens with no meaningful narrative or visual interest."

**Medium C1/A (humor mechanism + retain):**
> "5. HUMOR_MECHANISM — The juxtaposition of a broad, carefree smile against the imminent threat … can be humorous. … 10. RECOMMENDATION — Retain the 49s close-up cutaway."

## 8. Strong vs Weak Reasoning — Concrete Examples

**Strong:** C1 (all low/medium) correctly distinguishes the 49s separate shot from in-game footage and treats it as editorial; N2 preserves combat ambiguity without inventing a kill; N1/N3 reject weak material; C3 orders 41→89s correctly with no "payoffs precede setups" claim.

**Weak / errors:**
- **Actor attribution error (low C4/A):** conflated the 51s prone person with a "51s face-close-up duplicate of 49s" — an incorrect actor/shot attribution (flagged critical).
- **Humor conservatism:** humor_comprehension is the weakest dimension (2.5–2.6); the model frequently answers N/A and under-detects comedic mechanisms (e.g., medium C1/B, C2/B answer N/A where incongruity is arguable).
- **Medium truncations (C3/A, C4/A, N2/A):** hit the 2048 budget mid-answer (incomplete final output) — a budget issue, not a reasoning error, but it capped completeness.
- **High effort:** empty finals at 2048 (and 3/4 at 4096) — reasoning verbosity crowds out the final answer.

## 9. Critical Factual & Creative Errors (ledger)

| Error type | Count | Where |
|-----------|-------|-------|
| Incorrect actor attribution | 1 | low C4/A |
| Incomplete final output (truncation) | 3 | medium C3/A, C4/A, N2/A |
| Incomplete final output (empty, budget exhausted) | 7 | 4× high@2048, 3× high@4096 |
| Fabricated kill/death | 0 | — |
| Fabricated dialogue/referent | 0 | — |
| Incorrect causal claim | 0 | — |
| Chronologically impossible edit plan | 0 | — |
| Repetition loop | 0 | — |

No high average conceals a critical factual error: the single actor-attribution error is in a low-effort C4 run and is offset by 13 clean low runs; the incompletes are budget artifacts, explicitly recorded.

## 10. Humor & Editorial Comprehension Assessment

- **Editorial intent recognition: good.** The 49s cutaway is correctly identified as editorial across low/medium (the prior B/hybrid failure is not repeated). Perspective shifts (75s third-person) and inventory inserts are noted. Intent is appropriately hedged.
- **Humor comprehension: modest/conservative.** The model reliably flags incongruity (smile vs threat; "rat" vs gun; "money" vs "flew down") but often defaults to N/A and under-claims. It does not mistake profanity for a mechanism (explicitly notes "profanity alone is not a mechanism"). This is honest but not yet a strong creative-humor capability.
- **Restraint: strong.** Withholding action / leaving ambiguous or weak material untouched is treated as valid; it does not force edits.

## 11. Reasoning-Effort Comparison

- **Low:** fastest (22–58 s), all complete, concise, already strong on editorial/temporal/restraint. Best cost/benefit.
- **Medium:** richer reasoning and slightly better narrative/creative scores, but slower (30–81 s) and 3/14 truncated at 2048. Marginal quality gain over low at higher cost.
- **High:** thorough reasoning but impractical — 2048 budget yields empty finals (4/4); 4096 yields 1/4 complete. ~150 s/run. Not recommended without a much larger output budget.

## 12. Automatic vs Enriched Evidence (Condition A vs B)

Both conditions produced strong, similar-quality reasoning; B (leaner, directly supported evidence) slightly reduced prompt tokens and often produced more focused answers, while A's inferences occasionally gave the model (correctly hedged) context. No case showed that A's incomplete evidence caused a reasoning failure, and no case showed B's enrichment alone established production readiness. The 49s editorial recognition succeeded under **both** conditions, indicating the capability is not an artifact of evidence richness. (Detailed per-condition scores are in `per_case_scores.json`.)

## 13. Historical Model Comparison

Comparability labels: **Controlled matched** = same model/evidence/prompts; **Historical diagnostic** = same evidence family but different model/prompts/criteria; **Noncomparable** = different evidence.

| Comparison | Label | Finding |
|-----------|-------|---------|
| GPT-OSS vs Qwen3-VL 8B (Tasks 22-24) | Historical diagnostic | GPT-OSS fixes Qwen3-VL's editorial under-detection (49s cutaway), temporal error, and degeneration — the three prior failures. Different prompts/criteria, so not a controlled head-to-head. |
| GPT-OSS vs Qwen3-VL Approach A (holistic) | Historical diagnostic | Both recognize the cutaway; GPT-OSS adds evidence grounding + restraint + no degeneration. |
| GPT-OSS vs Qwen3-VL Approach B (structured) | Historical diagnostic | GPT-OSS keeps structure but avoids B's editorial under-detection and temporal error. |
| GPT-OSS vs Task 24 hybrid | Historical diagnostic | Hybrid degenerated and inherited B's error; GPT-OSS did neither. |
| GPT-OSS vs Mistral NeMo 12B | Noncomparable | NeMo rejected (stairs reversal + dialogue continuity); weights removed; not re-run (no download authorized). No comparison possible. |

No controlled matched Qwen comparison was run (would require loading Qwen3-VL sequentially; not performed to respect scope and avoid a broad model search). No claim of a controlled head-to-head victory is made.

## 14. Resource Usage

Peak dedicated VRAM ~8.04 GB (of 16 GB); loaded RAM ~15.5–18 GB available; commit >15 GB free; all safety headrooms (≥4 GB RAM, ≥4 GB commit, ≥2 GB VRAM) satisfied throughout; 0 aborts; clean shutdown per effort. Generation throughput ~22–27 tok/s (MoE CPU offload); prompt processing 22–100 tok/s. 64-bit GPU telemetry via `GPU Adapter Memory(*)\Dedicated Usage` perf counter (shared/pagefile not counted as dedicated).

## 15. Deterministic Validation Results

36 answers checked (`deterministic_validation.json`): **0 repetition flags, 0 "payoffs precede setups" errors, 0 out-of-bounds timestamps, 0 fabricated-kill flags.** 26/36 schema-complete; 10 incomplete = 7 empty high + 3 medium truncations. Timestamp coverage is 29/36 files (the 7 without are empty high finals); an initial regex bug (`41s` vs `41 s`/narrow-space) was fixed and the validator re-run. Schema validity is not semantic correctness — the single actor-attribution error is semantically wrong despite valid schema, and the fabrication heuristic (kill/death only) did not catch it.

## 16. Limitations

1. **Stimpee and BO7 cases not evaluated** — no committed evidence and no source media in repo; source integrity cannot be established. Recorded as not-run, not fabricated.
2. **Held-out evaluation not performed** — no source media in repo; genuinely unseen intervals cannot be extracted/verified. Reported as limitation.
3. **Single evidence base** — only the Rust 40-90s segment has committed, integrity-established evidence.
4. **High effort impractical at tested budgets** — empty finals; needs much larger output budget.
5. **Condition B enrichment limited** — source media unavailable, so B re-structures existing directly supported evidence rather than adding independently re-verified detail.
6. **Historical comparisons are diagnostic, not controlled** — different prompts/criteria.
7. **Single run per cell** (seed 42) — no variance estimate.
8. **Text-only model** — no direct video input; performance is reasoning over evidence, not perception.

## 17. Independent Supervisor Findings

Automatic delegation to the configured **SIGNAL Supervisor** agent **succeeded** via Agent Manager (local, read-only, Auto Free). The Supervisor independently retrieved evidence through native MCP (signal_get_project_state, signal_get_current_task, signal_get_supervisor_protocol, signal_search_knowledge, signal_get_resource_status) and direct file reads, and produced a genuine independent review (full text in `independent_review_012.md`). This is not a generic subagent.

**Supervisor decision: APPROVED WITH CONDITIONS.** Per-category verdicts: Technical correctness PARTIAL PASS; Intelligence quality PARTIAL PASS; Factual grounding PASS (qualified); Performance PARTIAL PASS; Resource safety PASS; Test validity PARTIAL PASS; Reporting integrity PARTIAL PASS; Objective completion PARTIAL PASS.

Key Supervisor findings and their resolution (all corrections applied using existing artifacts only, no new inference):
1. **No synthesis report at review time** → authored (this report).
2. **high4096 averages are n=1** (single non-empty run C1-B); the 4.0 dimension averages must not be read as high-effort capability → labeled here and in §6/§11; high effort reported as "not evaluable at 2048; 1/4 usable at 4096."
3. **Timestamp/out-of-bounds validator initially ~2/36 coverage** (regex `\b(\d{2})s\b` missed `41 s`/narrow-space U+202F) → regex fixed to `(?<!\d)(\d{1,3})\s{0,2}s\b`, re-run: **29/36 files with timestamps** (the 7 without are empty high finals), still **0 out-of-bounds**.
4. **Scores are single-rater self-evaluation** by the development agent (no second scorer, no inter-rater reliability) → disclosed here; treat all 0–4 scores as non-independent.
5. **C1 condition-A evidence is leading** (it literally states "Cutaway … possibly comedic/dramatic effect") → A-condition editorial scores reflect reading comprehension of a provided label; the genuine inference test is condition B, which also succeeded.

Nonblocking Supervisor recommendations: add repeats/variance for key cells; broaden fabrication heuristics (dialogue/sound/actor) to catch the C4-A class; raise max_tokens for medium/high on C3/C4/N2; add a second evidence source; optionally re-run high effort at ≥8192 tokens.

## 18. Changed Files

- `tools/signal_mcp/server.py` — updated authoritative project state (Task 5 active; MCP validated with conditions; auto-delegation unverified; Linux CI/regression pending).
- New: `research/model_reassessment/gpt_oss_20b_creative_evaluation/` (manifest, source integrity, evidence A/B, benchmark cases, rubric, runtime_config, high_supplement_results, deterministic_validation, scores/per_case_scores, ALL_FINAL_ANSWERS, run_evaluation.py, run_high_supplement.py, score_responses.py, deterministic_validation.py, responses/, scores/, research_report.md).

## 19. Research Artifact Locations

All under `research/model_reassessment/gpt_oss_20b_creative_evaluation/`. Raw model responses (with reasoning traces) are local research evidence; only sanitized final answers and summaries are committed. No private source media, credentials, weights, or machine-specific sensitive info committed.

## 20. Decision

**PROMISING (with conditions).**

- **Reasoning model capability:** Strong on factual grounding, temporal accuracy, uncertainty, editorial recognition, and restraint; modest on humor. Genuine improvement over prior failure modes.
- **Current evidence pipeline sufficiency:** Adequate for the Rust segment; insufficient overall (Stimpee/BO7/held-out lack integrity-established evidence).
- **Creative decision quality:** Good, with strong restraint; humor depth limited.
- **Hardware feasibility:** Feasible on RX 6800 XT (peak ~8 GB VRAM, safe headroom).
- **Runtime efficiency:** Good at low effort (~22–27 tok/s, complete answers); medium marginal; high impractical at current budgets.
- **End-to-end production readiness:** **Not ready** — text-only (needs separate perception), high-effort budget issue, single evidence base, no held-out validation.

A promising reasoning model does **not** mean SIGNAL is ready for autonomous editing. Continued creative-intelligence research is justified; production integration is not.

## 21. Git and Stopping Conditions

Branch `work/native-media`. Production checkpoint `4a35c1b` and MCP checkpoint `878318d` preserved. Sanitized artifacts committed to `work/native-media`; no merge to main. Stopping after Task 5 — no production integration, no training, no model downloads, no Task 6 without owner approval. Auto Free exclusively.

---
*Observed results, interpretations, hypotheses, and unverified claims are distinguished throughout. Report generated 2026-11-28.*