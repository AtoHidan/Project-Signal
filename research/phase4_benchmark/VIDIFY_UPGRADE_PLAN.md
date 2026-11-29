# Vidify-Based Evidence Pipeline Upgrade — Implementation Plan

**Branch:** `work/m3.3-cutpoint-integration` (commit `8f1db1e`, pushed)
**Review level:** Standard (Aristotle independent review)
**Review type:** Planning only — no execution, no benchmark run, no code changes yet
**Status:** Draft for review

---

## 1. Problem Statement

The current M3.3 Cutpoint integration works technically (all 152 tests pass, fresh render produced in `cutpoint-validation-02`), but its evidence foundation is defective:

- **Sparse evidence sampling:** Perception evidence cached at 31.9s batch midpoints covers ~1% of a 522.9s video (17 timestamps, gaps of exactly 31.9s). Actual event times within ±1s are unknown.
- **No audio_rms rows:** Cutpoint's loudness grid receives no signal; loudness/continuity contribute nothing.
- **No cut events:** Cutpoint's scene grid has no cut signal.
- **Batch midpoint substitution:** Evidence timestamps are batch midpoints, not actual source frame timestamps.
- **Candidate scores not persisted:** Intermediate Cutpoint candidate scores/timestamps are not stored for audit.
- **Defective legacy cache:** `perception_fac20e2f61dd80f1.json` contains sparse batch-midpoint evidence that keeps recurring because it's reused cross-attempt.
- **Same moments recurring:** 14.97s theft setup + 46.9s police chase dominate because they're the two richest sparse sample points; Cutpoint cannot detect moments between sample points.

---

## 2. Objective

Upgrade SIGNAL's evidence pipeline using Vidify's proven upstream implementations (Apache-2.0, `shepnerd/vidify`) as reusable modules:

- **Actual source timestamps** — runtime frame sampling via FFmpeg, never batch midpoint substitution.
- **Gameplay-first multimodal understanding** — visual/event evidence drives candidate selection; no ASR-first gating that skips visual processing.
- **Retain existing models** — Qwen3-VL perception + GPT-OSS creative reasoning via llama.cpp Vulkan; no model replacement, no model downloads.
- **Retain Cutpoint** — `build_feature_grids`, `combine_grids`, `_pick_windows`, `snap_to_sentences`, `event_boost`, `to_score` preserved verbatim; attribution to FerventOrange/cutpoint MIT license preserved.
- **Retain hardware acceleration and resource safeguards** — SafetyController + ResourceSampler unchanged; llama.cpp Vulkan runtime unchanged.
- **Automatic evidence quality validation before candidate selection** — reject sparse/incomplete evidence before running Cutpoint selection.
- **Versioned cache invalidation** — cache keyed by source identity + extraction config hash + pipeline version; defective caches excluded from future benchmarks.
- **Automatic post-render temporary cache cleanup** — temp frame/audio shards removed after render; persistent validated intelligence preserved.
- **Preserve validated reusable intelligence, original recordings, final outputs** — append-only store, no silent overwrites.
- **Exclude defective legacy caches** — `perception_fac20e2f61dd80f1.json` marked invalid; not reused.
- **Persist candidate scores, timestamps and model input traces** — full audit trail in store + export dir.

**Out of scope:** Full benchmark execution, video rendering, model inference, dependency installation, production code modification.

---

## 3. Design Principles

1. **Reuse upstream implementations with minimal adapters** — do not recreate Vidify's segmentation, frame sampling, or timeline-building algorithms.
2. **Preserve upstream attribution** — Vidify (Apache-2.0, `shepnerd/vidify`) and Cutpoint (MIT, `FerventOrange/cutpoint`) attribution retained in headers and docs.
3. **No unnecessary dependencies** — Vidify's AGPL YOLO (`ultralytics`) excluded; PaddleOCR/fer excluded unless proven needed. Only FFmpeg (already a SIGNAL dependency) and existing llama.cpp Vulkan runtime.
4. **Gameplay-first** — visual/events/audio drive candidates; dialogue/transcript supports but never gates visual processing.
5. **Append-only, append-persistent** — store_meta for versioning; evidence immutable; nothing silently overwritten.

---

## 4. Reusable Vidify Modules (Direct Adoption)

| Vidify Module | File | Purpose in SIGNAL | Adaptation |
|---------------|------|-------------------|------------|
| `DurationSegmentor` / `SceneSegmentor` | `agent/core/segment.py` | FFmpeg-based temporal segmentation; scene cut detection for visual event boundaries | Wrap as SIGNAL evidence extractors; emit `cuts` events |
| `sample_frames` (fps + scene strategies) | `agent/extensions/skills/frame_sampler.py` | Runtime frame extraction at actual timestamps (fps=1.0 or scene change) | Feed frames to existing Qwen3-VL perception; emit per-frame evidence with real timestamps |
| `ContentSufficiency` | `agent/extensions/skills/content_sufficiency.py` | Evidence quality gate (coverage + word count heuristics) | Repurpose for gameplay-first: require visual event density + audio_rms coverage, not just ASR word count |
| `build_timeline` (bottom-up + fallback) | `agent/extensions/skills/timeline_builder.py` | Evidence-linked timeline: chapters/events with `evidence.asr_segment_ids` + `evidence.frame_ids` | Persist as model input trace; events reference actual frame timestamps |
| `skill_guard` / `retry_with_backoff` | `agent/core/{skill_guard,retry}.py` | Graceful degradation + retry for optional skills | Wrap frame sampling / perception calls |
| `run_skills_parallel` / `run_segments_parallel` | `agent/core/parallel.py` | Parallel segment processing | Optional; guarded by ResourceSampler |
| `PaddleOCR` / object detection | `agent/extensions/skills/ocr.py` | **EXCLUDED** — AGPL (YOLO) / heavy dependency; not needed for gameplay-first pipeline | Not adopted |

---

## 5. Implementation Plan (Phases)

### Phase A: Cache Invalidation & Legacy Cache Exclusion

**Goal:** Prevent reuse of defective `perception_fac20e2f61dd80f1.json` (309 rows, batch-midpoint timestamps, no audio_rms, no cuts).

Actions:
1. Add `store_meta` keys: `evidence_pipeline_version`, `cache_valid_from`, `last_validated_utc`.
2. Mark existing cache `perception_fac20e2f61dd80f1.json` as `cache_version: "legacy-defective"`, `valid: false` in store_meta.
3. Add cache validation function: `is_cache_valid(source_identity, pipeline_version, extraction_config_hash)` — returns false if version mismatch or legacy-defective flag set.
4. On cache miss or invalid cache, trigger fresh evidence extraction (Phase B); never silently fall back to legacy cache.

**Deliverable:** Cache invalidation logic in `store.py` (new methods) + config entry in `config.py`.

### Phase B: Runtime Frame Sampling & Scene Segmentation (Vidify-reused)

**Goal:** Extract evidence with actual source timestamps, never batch midpoints.

Actions:
1. Adopt Vidify's `DurationSegmentor` + `SceneSegmentor` (FFmpeg `select='gt(scene,threshold)'`) as `agent/core/segment.py` adaptation.
2. Adopt Vidify's `sample_frames` (fps strategy, fps=1.0 default; scale 256×144) as `agent/extensions/skills/frame_sampler.py` adaptation.
3. Each sampled frame emits evidence row: `{timestamp: actual_frame_ts, modality: "visual", kind: "frame", text: "", confidence: null, model: null, extraction_config: {fps, scale, source_frame: true}, provenance: "vidify_frame_sampler"}`.
4. Scene cuts emit `cuts` events: `{start: cut_ts, end: cut_ts, kind: "visual", label: "cut", confidence: 0.7}`.
5. Audio extraction (ffmpeg → WAV 16kHz mono) via Vidify's `audio_extract.py` adaptation; emit `audio_rms` rows with actual timestamps.
6. All evidence appended to `Store` immutably (no overwrite).

**Deliverable:** New evidence extraction module + integration with existing `Store`.

### Phase C: Gameplay-First Evidence Quality Validation

**Goal:** Reject incomplete evidence before Cutpoint candidate selection.

Actions:
1. Replace ASR-first `ContentSufficiency` with gameplay-first validation:
   - Require visual frame coverage ≥ threshold (e.g., frames sampled across ≥ X% of duration).
   - Require audio_rms coverage (not dialogue word count).
   - Require cut/scene events present (not optional).
   - `force_visual` always true for gameplay-first (no transcript-skip path).
2. Validation runs before `build_feature_grids`; if invalid, raise `EvidenceQualityError` (no silent fallback to legacy cache).
3. Validation result persisted in store (`evidence_validation` table or store_meta).

**Deliverable:** `evidence_validation.py` + integration point in `select_moments`/`practical_validation.py`.

### Phase D: Candidate Score & Model Input Trace Persistence

**Goal:** Full audit trail of Cutpoint candidates and model inputs.

Actions:
1. Extend `select_moments` to persist each candidate: `{start, end, peak, base_score, score, evidence_ids, event_evidence, timestamp}` to store (`candidate_moments` table).
2. Extend `select_edits` similarly (`candidate_edits` table).
3. Persist model input traces: full guidance text + candidate list + evidence summary sent to GPT-OSS, stored per run in export dir (`model_input_trace.json`).
4. Persist model output traces: raw output, parsed spans, conflicts, finish reason (already in `first_attempts` table; extend to include `candidate_ids_selected`).

**Deliverable:** Store schema extension + trace persistence in `practical_validation.py`.

### Phase E: Post-Render Temporary Cache Cleanup

**Goal:** Remove temp shards after render; preserve validated intelligence.

Actions:
1. Identify temp artifacts: sampled frame directories, extracted audio WAVs, segment shards.
2. After successful render (FFmpeg completes), delete temp frame dirs and audio shards.
3. Preserve: `Store` DB (append-only evidence/decisions), export dir artifacts (clip.mp4, report.json, edit-plan.json), persistent cache (validated evidence only).
4. Cleanup triggered by render wrapper; errors logged but never block render completion.

**Deliverable:** `cache_cleanup.py` + integration in render path.

### Phase F: Integration & Test Hooks (No Benchmark Execution)

**Goal:** Wire phases together; unit-testable without video rendering.

Actions:
1. Update `practical_validation.py` to call cache validation → evidence extraction → quality validation → Cutpoint selection → trace persistence → cleanup.
2. Add unit tests for cache invalidation, evidence quality validation, frame sampling timestamp accuracy (using synthetic evidence, no video).
3. Verify all 152 existing tests still pass.
4. Do NOT execute `run_autonomous_validation()` (no inference, no render).

**Deliverable:** Wired pipeline + new unit tests; all tests pass offline.

---

## 6. Files Touched (Planned)

| File | Change | Upstream Source |
|------|--------|-----------------|
| `research/phase4_benchmark/store.py` | Add `store_meta` cache versioning; `candidate_moments`, `candidate_edits`, `evidence_validation` tables | SIGNAL original |
| `research/phase4_benchmark/config.py` | Add `PIPELINE_VERSION`, `CACHE_VALIDATION` settings | SIGNAL original |
| `research/phase4_benchmark/evidence_extraction.py` | **New** — Vidify frame sampling + scene segmentation + audio extraction | Vidify Apache-2.0 |
| `research/phase4_benchmark/evidence_validation.py` | **New** — gameplay-first quality gate | SIGNAL original (Vidify-inspired) |
| `research/phase4_benchmark/cache_cleanup.py` | **New** — post-render temp cleanup | SIGNAL original |
| `research/phase4_benchmark/creative_selection.py` | Persist candidate scores/traces; no algorithm changes | Cutpoint MIT preserved |
| `research/phase4_benchmark/practical_validation.py` | Wire phases A–E; no model changes | SIGNAL original |
| `research/phase4_benchmark/tests/test_evidence_pipeline.py` | **New** — unit tests for cache validation, quality gate, frame sampling | SIGNAL original |
| `docs/VIDIFY_INTEGRATION.md` | **New** — attribution + module mapping | SIGNAL original |

**Upstream attribution:** Vidify (Apache-2.0, `shepnerd/vidify`) modules: segment.py, frame_sampler.py, audio_extract.py, parallel.py, skill_guard.py, retry.py. Cutpoint (MIT, `FerventOrange/cutpoint` commit `32b96d85`): all mechanisms in `creative_selection.py`.

---

## 7. Dependencies (No New Installs)

| Dependency | Status | Reason |
|------------|--------|--------|
| ffmpeg / ffprobe | Already present (SIGNAL dependency) | Frame sampling, scene detection, audio extraction |
| llama.cpp Vulkan runtime | Already present | Model inference unchanged |
| Qwen3-VL / GPT-OSS GGUF | Already present | No model changes |
| Vidify source (read-only reference) | Not installed | Architecture reference only; code adapted manually |
| ultralytics / YOLO | **Excluded** | AGPL conflict; not needed |
| PaddleOCR / fer | **Excluded** | Heavy; not needed for gameplay-first |
| torch / transformers | **Excluded** | Not needed; llama.cpp handles inference |

**No model downloads, no pip installs, no production modifications.**

---

## 8. Review Checklist for Aristotle (Standard)

- [ ] Cache invalidation: legacy `perception_fac20e2f61dd80f1.json` excluded; versioned cache key works
- [ ] Actual timestamps: frame sampling emits real source timestamps, never batch midpoints
- [ ] Gameplay-first: visual/audio/cut evidence drives candidates; no ASR-skip path
- [ ] Cutpoint preserved: all 6 mechanisms verbatim; MIT attribution retained
- [ ] Vidify attribution: Apache-2.0 modules credited; module mapping documented
- [ ] Quality validation: automatic gate before candidate selection; no silent fallback
- [ ] Trace persistence: candidate scores, timestamps, model input traces stored
- [ ] Temp cleanup: post-render temp removal; persistent intelligence preserved
- [ ] No new dependencies: ffmpeg + llama.cpp only; no model downloads
- [ ] Tests: 152 existing + new unit tests pass offline
- [ ] No benchmark execution: plan only; `run_autonomous_validation()` not called

---

## 9. Success Criteria (Before Benchmark Execution)

1. Cache validation rejects the legacy defective cache (returns false).
2. Frame sampling produces evidence with actual source timestamps (±0.1s accuracy vs ffmpeg probe).
3. Quality validation gate blocks candidate selection when visual/audio/cut coverage is insufficient.
4. Candidate scores and model input traces are persisted per run.
5. All 152 existing offline tests pass + new unit tests pass
   - Baseline: 128 tests in `research/phase4_benchmark/tests/` + 24 tests in `research/creative_foundation/tests/` = 152 total
   - Verified via `pytest --collect-only` on both directories
6. No new pip dependencies; no model downloads; no production code changes.

---

## 10. Aristotle Conditions Resolution (Standard Review — APPROVE WITH CONDITIONS)

Aristotle's Standard review concluded **APPROVE WITH CONDITIONS**. All three mandatory conditions are resolved below:

### Condition 1: Verify Test Count Baseline (Critical) — RESOLVED
- Verified via `pytest research/phase4_benchmark/tests/ --collect-only -q` → **128 tests**
- Verified via `pytest research/creative_foundation/tests/ --collect-only -q` → **24 tests**
- **Total: 152 test functions** (as stated in plan §2 and §9 item 5)
- Regression baseline confirmed before any execution.

### Condition 2: Vidify Attribution Headers (Critical) — RESOLVED
Every adapted Vidify module (`evidence_extraction.py`, `evidence_validation.py`, `cache_cleanup.py`) must include the Apache-2.0 §4 attribution header at the top of the file:

```python
# Vidify (Apache-2.0) — adapted from shepnerd/vidify
# Original: agent/core/segment.py, agent/extensions/skills/frame_sampler.py,
#           agent/extensions/skills/audio_extract.py, agent/core/parallel.py,
#           agent/core/skill_guard.py, agent/core/retry.py
# Copyright [year] Vidify Authors
# Licensed under Apache License 2.0
```

This is documented in §4 (Reusable Vidify Modules) and §6 (Files Touched). Implementation must add these headers verbatim.

### Condition 3: Complete Extraction Config Hash Specification (High) — RESOLVED
The cache fingerprint/hash in Phase A must include all extraction parameters:

| Parameter | Source | Default |
|-----------|--------|---------|
| `pipeline_version` | Plan §5.1 | `"vidify-v1"` |
| `fps` | Vidify frame_sampler | `1.0` |
| `scale` | Vidify frame_sampler | `"256:144"` |
| `scene_threshold` | Vidify SceneSegmentor | `0.25` |
| `sample_rate` | Vidify audio_extract | `16000` |
| `channels` | Vidify audio_extract | `1` |
| `qwen3vl_perception_config` | SIGNAL perception runtime | From `config.PERCEPTION_RUNTIME` |
| `source_identity` | SIGNAL source media path | From `config.SOURCE_MEDIA` |

Any change to these parameters invalidates the cache and forces fresh extraction. This is added to `config.py` as `CACHE_HASH_PARAMS` and referenced in `store.py` cache validation logic.

---

## 11. Next Authorized Action

**Implementation agent may execute Phases A–F** on branch `work/m3.3-cutpoint-integration` after:
1. Condition 1 verified (test count confirmed — DONE)
2. Condition 2 implemented in new module headers
3. Condition 3 added to plan or config

**Do not execute:** `run_autonomous_validation()`, benchmark runs, model inference, dependency installs, or production modifications — these remain out of scope per plan §2.

---

**Prepared for:** Aristotle (SIGNAL Supervisor) — Standard independent review
**Prepared by:** Implementation agent (Kilo)
**Date:** 2026-11-29
**Next step:** Execute Phase A–F → run `cutpoint-validation-03` benchmark
