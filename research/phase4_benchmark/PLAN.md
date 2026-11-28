# Phase 4 — Experimental Creative Editing Benchmark — Revised Plan (v2)

**Status:** DELIVERABLE ONLY. No implementation begins until this revised plan is independently re-reviewed by **Aristotle (SIGNAL-Supervisor)** and approved, and the **research director** authorizes implementation.
**Branch:** `work/native-media` (no new commits for this plan). **Revision:** incorporates Aristotle review corrections 1–10 and research-director requirements 1–7.

---

## 1. Repository and checkpoint status

- Working tree clean; Phase 4 Task 1 committed `88e95a1` and pushed (`453c165..88e95a1`).
- Checkpoints intact: `4a35c1b`, `878318d`, `453c165`, `88e95a1`. `origin/main`=`ef5d1d2` (untouched). Only tag `rollback-94f08197` (no v0.5/v0.6 tags). No force-push/merge/reset.
- Runtime re-verification of checkpoint objects and footage metadata is a pre-implementation step (§10, Corr 10).

## 2. Source footage metadata (verified read-only; re-verify at runtime)

`C:\Users\mitso\Desktop\GTA 6 – CRAZY 5-Star Police Chase & Rampage at Vice Ocean Beach!.webm` — 349,216,264 bytes; 522.901 s; 1920×1080; 19001/317 ≈ 59.94 fps; **AV1** video; **Opus** 48 kHz stereo; ~5.34 Mbps. Original never modified. **Action (Corr 10):** confirm via `signal_studio.media.probe()` before any render; record the probe result in the transparency log.

## 3. Available research components (read-only reuse)

- `research/semantic_coverage_v2/` — validated Qwen3-VL 8B perception + timeline assembler; source of launch args and safety-controller pattern.
- `research/active_investigation/phase4_task1/` — working PoC: `prototype.py` (controller + `query_evidence` + `inspect_media` genuine new perception + budget guard + sequential swap), `evidence_store.py` (immutable, contradiction-linked, reopen-persistent; `investigation_log`), `evaluate.py`.
- `research/model_reassessment/gpt_oss_20b_creative_evaluation/` — GPT-OSS 20B low-effort validated launch + output contract + deterministic scorer.
- `signal_studio/render.py` — headless importable renderer `render(source, info, candidate, segments, options, destination, control, translation)`; executes a validated `candidate.plan` via one ffmpeg filtergraph. **Deterministic execution seam only.**
- `signal_studio/plans.py` (`validate`/`make_plan`/`align_frames`/`remap_segments`), `media.py` (`probe` PyAV, `ffmpeg`, `run`, `ensure_space`), `preferences.py::normalize`, `config.py`, `director.py` (`resolve`/`propose_sequence`).
- Local runtimes/models already installed (no download): GPT-OSS 20B MXFP4, Qwen3-VL 8B (+mmproj), `llama-server.exe` (Vulkan), `.stacher\ffmpeg.exe`.

## 4. Missing integration components (research-side only; no production edits)

All under a new `research/phase4_benchmark/` (uncommitted until authorized). None modify `signal_studio`.

1. **Perception pass (cached, single-pass)** — uniform deterministic coverage (e.g. 1 frame / 2 s, ~261 frames) → Qwen3-VL → timestamped evidence timeline. **One pass only; results cached and reused** (req 6: avoid repeated perception). Uniform sampling is engineering coverage, not a creative choice.
2. **GTA6 transcript (optional)** — local Whisper on the Opus track, or subtitles disabled; captions degrade gracefully.
3. **Creative-reasoning orchestrator** — GPT-OSS 20B low (**no tuning/optimization/replacement**), strict-JSON concept + edit decision, using the Phase 4 Task 1 tool loop for investigation.
4. **Intent-preserving translator (Corr 1, 2, 7)** — maps model JSON → `candidate.plan` + `options` with **minimal schema-forced changes only**. Every deviation logged as `{field, model_value, schema_forced_value, reason, stage}` (model-intent-vs-schema conflict). **Never** silently corrects, reorders, or "improves" intent. Enables via `options` only the features the model uses.
5. **Autonomous-path render wrapper (req 1, 2, 3; Corr 7)** — pre-validates the model plan with `plans.validate` in a wrapper that **never calls `make_plan`**. If the model plan is empty/invalid/unrenderable and cannot be made renderable by minimal logged clamping, the wrapper **does not call `render()` for the autonomous path**; it records and reports the failure. `candidate` always carries a `plan` key on the autonomous path so `render.py:146` takes the `validate` branch, never the `make_plan` branch. Production `render.py`/`plans.py` are **not modified**.
6. **Isolated fallback/diagnostic path (req 2)** — any deterministic fallback (e.g., `make_plan`, or a diagnostic render) runs **separately**, in a distinct labeled output dir (`*__ENGINEERING_DIAGNOSTIC__`), explicitly excluded from autonomous creative-performance claims.
7. **Decision/evidence logger (Corr 6)** — append-only JSONL reusing `evidence_store.investigation_log` plus a schema-conflict log; records (a) model-intent-vs-schema conflicts, (b) the complete first attempt incl. failures, (c) model go-finer decisions, (d) tool invocations, evidence, fallbacks, per-stage timing, resources.
8. **Options/info/control builders** — `info` via `media.probe()`; `options` via `preferences.normalize()` (`creative_mode='AI decides'`, `output_aspect='16:9'`, enable only used features); research `control` object (`.status()`, `.gate()`).
9. **Evaluation harness (req 5)** — scores the seven axes in §7 separately; a technical render never auto-satisfies creative criteria.

## 5. Proposed pipeline (strict autonomous benchmark)

```
[0] Deterministic setup: probe GTA6 (media.probe) → info; build options; init store + logger; declare budgets (§9).
[1] Perception (Qwen3-VL, uniform 1/2s, CACHED single pass): timestamped evidence timeline.
[2] Investigation (GPT-OSS 20B low + query_evidence/inspect_media, declared budgets): MODEL chooses intervals; genuine new perception on model-chosen intervals; go-finer decision {interval,focus,reason,step} logged.
[3] Creative reasoning (GPT-OSS 20B low, NO tuning): concept + edit decision JSON grounded in evidence.
[4] Intent-preserving translation (deterministic): model JSON → candidate.plan + options; minimal schema-forced changes only, each logged as a conflict.
[5] AUTONOMOUS render: wrapper validates plan; if valid → render() (validate branch) → clip.mp4 + captions + audio + QA + thumbnail. If empty/invalid/unrenderable → RECORD FAILURE, report, DO NOT render a substitute.
[6] (Separate, labeled) ENGINEERING DIAGNOSTIC fallback: only if needed, run make_plan/diagnostic render in a distinct dir; excluded from autonomous claims.
[7] Evaluation (7 axes) + transparency record (full JSONL).
```

**Intelligence vs deterministic boundary:** model = what is interesting, intervals to investigate, go-finer decisions, concept, span selection/order, pacing, effects/audio intent, rationale. Deterministic = uniform coverage sampling, ffmpeg graph, schema validation, minimal logged translation, encode, QA, logging, and any explicitly-labeled diagnostic fallback. The filename is never a perception substitute.

## 6. Binding contracts (research-director requirements 1–7 + Corr 1–10)

- **Req 1 (strict autonomous):** empty/invalid/unrenderable model plan → preserved and reported as a failure; **no heuristic substitution** manufactures a successful autonomous result.
- **Req 2 (fallback isolation):** deterministic fallback runs separately, labeled `ENGINEERING DIAGNOSTIC`, excluded from autonomous creative claims.
- **Req 3 (renderer integrity):** research-side wrapper prevents silent `make_plan()` substitution; production untouched.
- **Req 4 (creative freedom):** 180 s cap and other renderer limits are engineering limitations, not creative objectives; any resulting loss of model intent is recorded as a conflict.
- **Req 5 (evaluation):** seven separate criteria (§7); technical render ≠ creative success.
- **Req 6 (resource mgmt):** explicit budgets + monitoring + safe abort (§9); single cached perception pass, no repeated passes.
- **Req 7 (scope control):** no controller optimization, model replacement, reference learning, production modifications, or additional research objectives.
- **Corr 1/2:** intent-preserving translator; no heuristic override of model intent; `make_plan` only as labeled diagnostic fallback.
- **Corr 3/4:** first autonomous attempt preserved in full incl. failures; no silent retries/manual corrections; failed first plan recorded+reported before any fallback; PoC retry patterns (`prototype.py:485-493`, `director.py:272`) not carried into the first attempt.
- **Corr 5:** go-finer is the model's decision, logged; engineering never pre-selects intervals; if the model never inspects, report as a limitation (do not fabricate).
- **Corr 6:** logger extended (conflicts, first attempt/failures, go-finer).
- **Corr 7:** spans reconciled with `validate()` via minimal logged clamping; rejection → record+report, never silent `make_plan` as model intent.
- **Corr 8:** v0.5 unavailable limitation; v0.6 only in fully isolated temp profile, else report limitation.
- **Corr 9/10:** render-side resource/time budget + safety abort; runtime footage re-verify.

## 7. Benchmark evaluation criteria (req 5; scored separately)

1. **Autonomous creative-plan generation** — did the model produce a valid, non-empty, renderable plan on the first autonomous attempt? (fail = failure, not a fallback success).
2. **Evidence-grounded footage understanding** — are the plan's spans/claims supported by perceived evidence (traceable to evidence ids/timestamps)?
3. **Independent investigation** — did the model itself elect investigations (go-finer), with what yield? (no election = reported limitation).
4. **Intent→render fidelity** — does the rendered `edit-plan.json`/clip match the model's intent, modulo logged schema-forced conflicts?
5. **Technical rendering success** — playable clip, dimension/duration/audio-integrity QA pass. (Necessary, **not** sufficient for creative success.)
6. **Human entertainment assessment** — owner/blind human review (the only arbiter of "better editor").
7. **Improvement over v0.6** — only if a valid isolated baseline exists; otherwise "not assessed."

## 8. Baseline comparison feasibility (Corr 8)

- **v0.5:** unavailable (no artifact; HANDOVER confirms removal) → report limitation; do not reconstruct.
- **v0.6:** source + `dist/v0.6`/`releases/SIGNAL-0.6.0.dev0-*` exist; feasible only in a fully isolated temp profile (temp export dir, throwaway store, explicit `SIGNAL_FFMPEG`, no owner DB writes, no GUI/auto-capture). NeMo path removed (HANDOVER.md:7) → v0.6 depends on Qwen3-VL + store DB. If isolation cannot be guaranteed, report limitation.

## 9. Resource/time budgets + safety abort (Corr 9, req 6)

- Perception: single cached pass, ~261 frames @1/2s; per-inspect ~53 s / ~6500 tokens; sequential model swap; peak VRAM ~13.8 GB / RAM ~22.9 GB observed (RX 6800 XT 16 GB).
- Render: AV1→H.264 re-encode; `ensure_space` ≈ 3 MB per edited second + 2 GB reserve; 180 s short-form cap (engineering limit, logged if it clips intent).
- Declared caps: max perception frames, max inspect calls, max cumulative inspected seconds, max completion tokens, max wall-clock; **safe abort** on RAM free <4 GB, commit free <4 GB, VRAM free <2 GB, device loss, timeout, invalid tool behavior (PoC pattern `prototype.py:125-136`). No repeated perception passes.

## 10. Risks and limitations

- **Controller unreliability (top risk):** GPT-OSS 20B low is an unreliable tool-agent/planner (PoC). Strict `validate()` + strict-autonomous policy means the first attempt may fail → recorded as failure (req 1), not engineered away (req 7).
- Perception cost over 522 s; AV1/59.94 fps/long source; no GTA6 transcript unless Whisper run; effects/audio feature-gating; baseline contamination; single seed/low effort (one sample).
- Unverified-in-review items (footage metadata, checkpoint objects) re-verified at runtime (§2, §1).
- Scope guard enforced (req 7): no prod/UI/recording/playback edits, no controller optimization, no reference learning, no heuristic substitution for model intelligence.

## 11. Correction coverage map

| Correction | Where addressed |
|---|---|
| 1 intent-preserving translator + conflict log | §4.4, §6, §5 step 4 |
| 2 no heuristic substitution; make_plan = labeled fallback | §4.5, §4.6, §6, §5 step 6 |
| 3 first attempt preserved incl failures; no silent retries | §4.7, §6, §5 step 5 |
| 4 record/report failed first plan before fallback | §5 step 5, §6, §7.1 |
| 5 go-finer model-made + logged | §5 step 2, §6, §7.3 |
| 6 logger extended | §4.7 |
| 7 reconcile spans w/ validate; rejection→record | §4.4, §4.5, §6 |
| 8 baseline v0.5/v0.6 | §8 |
| 9 render resource/time budget + abort | §9 |
| 10 runtime footage re-verify | §2, §1 |

## 12. Decision gate

Approved **subject to re-review**. Implementation (the nine components in §4) may begin **only** after Aristotle's re-review approval **and** explicit research-director authorization. No production code, commits, model downloads, or agent changes at this stage.