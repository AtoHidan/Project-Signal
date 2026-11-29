# GPT-OSS 20B — Reasoning-Effort Comparison (Low / Medium / High)

Permanent record of the Phase 3 Task 5 reasoning-effort comparison. Source of record:
`research/model_reassessment/gpt_oss_20b_creative_evaluation/research_report.md`
(§6, §11, §14). Sanitized summary only; no private media or raw traces.

## Configuration (frozen core)

ctx 8192, `--n-cpu-moe 16`, KV f16, FA off, `-ngl 99`, `-np 1`, `--jinja`,
max_tokens 2048, temperature 0.2, seed 42, server-level
`--reasoning-effort {low|medium|high}`. High supplement: max_tokens 4096.
Endpoint `/v1/chat/completions`; `content` = final channel, `reasoning_content` = analysis.

## Overall results (0–4 evaluator averages)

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

High effort: **not evaluable at 2048** (4/4 empty finals — reasoning exhausted the
budget); at 4096 only **1/4** completed (C1/B). High4096 dimension averages are n=1
and must not be read as high-effort capability.

## Reasoning-effort comparison (§11)

- **Low:** fastest (22–58 s), all complete, concise, already strong on
  editorial/temporal/restraint. **Best cost/benefit.**
- **Medium:** richer reasoning, slightly better narrative/creative, but slower
  (30–81 s) and 3/14 truncated at 2048. Marginal quality gain at higher cost.
- **High:** thorough but impractical — 2048 yields empty finals (4/4); 4096 yields
  1/4 complete; ~150 s/run. Not recommended without a much larger output budget.

## Resources & reliability (§14)

Peak dedicated VRAM ~8.04 GB (of 16 GB); loaded RAM ~15.5–18 GB available; commit
>15 GB free; all safety headrooms satisfied; **0 aborts, 0 errors** across 36 runs;
generation ~22–27 tok/s (MoE CPU offload).

## Caveats

- Scores are single-rater self-evaluation (non-independent).
- Single evidence base (Rust 40–90 s); high effort impractical at tested budgets.
- Phase 4 Task 1: GPT-OSS 20B at **low** effort was an **unreliable tool-agent**
  (0 tool calls / empty content channel) — a controller-capability result, not a
  harness defect. See `research/active_investigation/phase4_task1/REPORT.md`.