# Phase 4 Task 1 — Active Evidence Investigation Proof of Concept

**Status:** Complete. Mechanism validated; semantic-improvement question **inconclusive** due to a controller-capability limitation (documented below).
**Foundation:** Alternative A from `research/pipeline_reassessment/08_architecture_synthesis.md`.
**Segment:** Rust 40–90 s. **Source media:** `Don't play Rust during School Holiday's.webm` (sha256 prefix `ab4b8952`).
**Branch:** `work/native-media`. Checkpoints preserved: `4a35c1b` (production), `878318d` (MCP), `453c165` (research). `origin/main` = `ef5d1d2` (untouched).

## 1. Objective

Determine, in isolation, whether **bounded, model-directed active investigation of the original media** improves grounded understanding versus **passive one-pass reasoning** over an identical initial evidence timeline — and whether the required mechanism (controller tool-loop, genuine new perception, persistent typed evidence, resource safety) is valid.

Two conditions over **identical** initial evidence (45 timestamped entries from `semantic_coverage_v2/evidence_timeline.json`):
- **A (passive):** GPT-OSS 20B reasons once.
- **B (active):** GPT-OSS 20B may call `query_evidence` and `inspect_media` under declared limits; `inspect_media` performs **genuine new perception** via Qwen3-VL on the model-chosen interval (sequential load/unload; never simultaneous).

## 2. Declared limits (fixed before run)

`max_tool_calls=4`, `max_inspect_media_calls=3`, `max_cumulative_inspected_seconds=30`, `max_frames_per_inspect=12`, `max_total_completion_tokens=8192`, `max_wall_clock_seconds=1200`, `max_invalid_action_retries_per_step=2`, `max_loop_steps=8`, `controller_max_tokens_per_step=2048`, `perception_max_tokens=1536`. Sequential model loading enforced; simultaneous GPT-OSS + Qwen3-VL = false. Safety controller aborts on memory pressure / device loss / timeout / invalid tool behavior (pattern reused from `run_coverage_v2.py` / `run_evaluation.py`).

## 3. Results

### 3.1 Primary A/B (matched comparison)
| | A (passive) | B (active) |
|---|---|---|
| Final length | 4684 chars | 6065 chars |
| Contract sections | 10/10 | 10/10 |
| Tool calls | — | **0** |
| Loop steps | 1 | 1 |
| Invalid action retries | — | 0 |
| Forced final | — | no |
| Wall clock | 54.6 s | 70.7 s |

Both answers are complete 10-section grounded analyses. **B autonomously declined to investigate** (finalized at step 1, judged initial evidence sufficient). Therefore the active path was **not exercised by the controller**, and the matched semantic comparison is **A ≈ B (inconclusive)**.

### 3.2 B2 mechanism-exercise diagnostic
Objective reworded to make "resolve the most significant uncertainty via the original media" the task, **without naming any event or interval**. Result: **0 tool calls, 2 invalid-action retries, then forced final.** The controller's first turn produced an **empty `content` channel** (63 completion tokens of reasoning, no parseable JSON action). This is a genuine, important negative finding about the controller, not the harness.

### 3.3 Tool-level validation (capability, separate from controller)
To verify `inspect_media` itself performs genuine new perception and that new evidence persists (independent of whether the controller chooses to call it), a harness-chosen interval (50–56 s) was investigated directly:
- 12 fresh frames extracted at ~2 fps (48.0–57.17 s, with 2 s wider context); per-frame source timestamps passed in the prompt.
- Qwen3-VL 8B ran on Vulkan0: **~53 s latency, ~6500 tokens, strict-JSON parsed OK.**
- **19 new evidence rows** written (8 observations, 5 inferences, 4 uncertainties, 1 transcript-alignment + 1 extra), all `provenance=inspect_media`, **each grounded to a source `timestamp_s`** (explicit `NNs` token if present, else interval midpoint — never `None`).
- Store count **45 → 64**; **all 19 persisted after `reopen()`.**
- New perception surfaced detail beyond the timeline (e.g., "character lying on a wooden platform, then getting up and running away", "STARVING bar low", inventory character name "Joseph", lighthouse in distance) and correctly flagged what the frames could **not** resolve.

This proves the **tool + persistence mechanism is valid**. The interval was chosen by the test harness solely to exercise the tool; it is **not** a controller decision and is **not** part of the A/B comparison. **Note:** visual accuracy of these observations was not independently verified by a human/vision reviewer in this run (see §9); "tool capability valid" here means "produced parseable, temporally-grounded, persisted output," not "observations confirmed true."

### 3.4 Persistence, conflicts, resources
- Initial evidence persisted across reopen: **45 rows** (primary A/B DB). The tool-validation run used a **separate DB** (45 → 64 rows); the two counts must not be conflated.
- Conflict groups linked (no silent overwrite): 6 groups in the primary DB (e.g., `cg_rust_40_90s_60_inference_inference` = 3 linked rows). **Scope caveat:** conflict linking is **source-identity-scoped (intra-source only)** — a new `inspect_media` observation that contradicts an *initial* observation (different `source_identity`) is **not** auto-linked into a conflict group. Cross-provenance contradiction detection is a known gap, not a silent overwrite (both rows are retained; only the link is missing).
- Peak VRAM **13.8 GB**, peak RAM used **22.9 GB**; no safety abort; sequential swap enforced (derived from `execution_trace.json` swap events where an inspect occurred; the primary run had no inspect, so swap is evidenced by the tool-validation path).

## 4. Scoring (deterministic; `scorecard.json`)

The scorer is **presence-only** (keyword + timestamp-density heuristics); it measures grounding/presence, **not truth or accuracy**. Values below are copied verbatim from `scorecard.json` (regenerate with `python evaluate.py`).

| Subscore | A | B |
|---|---|---|
| Factual grounding (presence) | 1.0 | 1.0 |
| Temporal | 1.0 | 1.0 |
| Actor/viewpoint | 1.0 | 1.0 |
| Narrative | 1.0 | 1.0 |
| Humor handling (incl. N/A restraint) | 1.0 | 1.0 |
| Editorial | 1.0 | 1.0 |
| Uncertainty preserved | 1.0 | 1.0 |
| Unsupported fabrication | 0.0 (none) | 0.0 (none) |
| Usefulness (recommendation present) | 1.0 | 1.0 |

Deltas A→B are within noise. **Semantic verdict: INCONCLUSIVE.** (Both answers hit every presence check; the scorer cannot distinguish correctness, so equal scores do not imply equal quality — only equal surface grounding.)

## 5. Separation of gains (as required)

- **Retrieval of existing evidence (`query_evidence`):** 0 calls in primary B → **0 gain observed** (tool exists and is wired; never exercised by the controller).
- **Genuine new perception (`inspect_media` → Qwen3-VL):** proven at **tool level** (18 persisted rows), but **NOT integrated into any controller answer** because the controller never called it. **In-answer semantic gain: NOT MEASURED.**
- **Mechanism validity:** VALID (budget guard, structured parse, persistence-across-reopen, conflict-linking without overwrite, sequential model swap, resource safety).
- **Semantic improvement:** NOT DEMONSTRATED in this run.

## 6. Key finding — controller capability (confirms Task 6.8 unknown #2)

**GPT-OSS 20B at low reasoning effort is an unreliable tool-agent.** In the matched run it autonomously finalized without investigating; under a diagnostic objective that demanded investigation it emitted an **empty content channel** (reasoning only) and failed action-parse twice before a forced final. The harness, tools, budget, and persistence all worked correctly; the blocker is the controller's willingness/ability to emit valid tool-action JSON at low effort. This is a model-capability result, not a harness defect, and directly answers the open question from the architecture synthesis.

## 7. Artifacts

- `config.json` — frozen limits + runtimes.
- `evidence_store.py` — immutable, contradiction-linked, reopen-persistent SQLite store.
- `prototype.py` — controller + 2 tools + budget guard + sequential swap + tracing.
- `tool_validation.py` — tool-capability validation (harness-chosen interval).
- `evaluate.py` — deterministic scorer → `scorecard.json`.
- `run_results.json`, `traces/execution_trace.json` — primary A/B.
- `B2_diagnostic/` — diagnostic run outputs.
- `primary_AB/` — backed-up primary artifacts.
- `tool_validation_result.json`, `tool_validation_store.sqlite` — tool-capability evidence.
- Large media/frames and raw server logs are **not** committed (regenerable).

## 8. Reproduction

```
cd research/active_investigation/phase4_task1
python prototype.py both      # primary A/B
python prototype.py B2        # diagnostic
python tool_validation.py     # tool-capability
python evaluate.py            # scorecard.json
```
Requires already-installed local runtimes/models only (no downloads/installs/training). Windows + AMD Vulkan (RX 6800 XT) host.

## 9. Limitations

- Single segment, single seed (42), temperature 0.2, low effort — not a distribution.
- Qwen3-VL perception validated on one harness-chosen interval only; **observations not independently visually verified** (no human/vision review of the frames in this run) — "tool capability valid" means parseable + temporally-grounded + persisted, not confirmed-true.
- New evidence is temporally grounded via explicit token or interval midpoint; it is **not** frame-exact per observation (midpoint fallback is interval-level).
- Conflict linking is **intra-source only**; cross-provenance (initial vs inspect_media) contradictions are retained but not auto-linked.
- `perception_max_tokens=1536` can truncate a long `transcript_alignment` field mid-sentence while still parsing as valid JSON (observed once); flagged as a data-quality issue, not silently accepted as complete.
- Semantic scoring is deterministic/heuristic (string + timestamp density), not model-judged; it measures presence/grounding, not truth.
- Active-path semantic gain remains **unmeasured** pending a controller that reliably drives the tool loop (e.g., a different controller model or higher reasoning effort — out of scope for this task).
- Sequential-swap enforcement is evidenced by trace events on the tool-validation path (the primary run had no inspect call); it is not a continuous runtime assertion.