# Task 6.4 - StreamOV Continuous Video Intelligence Source-Code Investigation

**Inspected repository:** `https://github.com/PatrickXM/StreamOV`
**Official-identity verification:** Confirmed official. `git remote -v` reports `origin https://github.com/PatrickXM/StreamOV.git`. README names the authors (Xie et al., Fudan), arXiv 2605.25621, and the SOVBench dataset under `PatrickMing/StreamOV` on Hugging Face. This is the official public repo.
**Exact inspected revision:** `3decd08ac36e4e9f1e5c918a4dd28d9a2cd63455` (shallow clone of default branch `main`; commit retrieved 2026-11-28).
**Method:** Source retrieval + static inspection only. No model downloads, no dependency installation, no third-party code execution, no inference, no training, no production changes. The repository was cloned read-only into a temp directory and read with file tools; nothing was run.
**Comparison baseline:** `research/pipeline_reassessment/01_existing_pipeline_audit.md` (SIGNAL, `90df346`), `02_videorag_source_analysis.md` (VideoRAG, `c412a09`), `03_wemm_video_source_analysis.md` (WeMM-Video, `53628c0`).

---

## 0. BLOCKER (determinative)

**The StreamOV model implementation is NOT published in this repository. The relevant source is unavailable. Per the task's scope restriction, this is documented as a blocker and the investigation stops here; no other repository was consulted.**

Evidence (all from the pinned revision):
- README badge: `Code-Coming Soon` (`README.md:8`).
- README News: "Code, SOVBench benchmark data, evaluation scripts, and VLMEvalKit integration are on the release plan." (`README.md:45`).
- README Release Plan (`README.md:115-121`): SOVBench-T data `[x]`, SOVBench-O `[x]`, VLMEvalKit integration `[x]`, evaluation scripts `[ ]`, **"Release StreamOV code" `[ ]` (unchecked)** (`README.md:121`).
- The repository contains exactly three non-binary files: `README.md`, `streamov_bench/streaming_omni.py`, `streamov_bench/streamov_bench.jsonl`, plus paper figures in `assets/` (`framework.png/pdf`, `teaser.png/pdf`, `data_statis.png/pdf`). Full file listing at `3decd08` confirms no model/training/inference source tree.
- A search of the only Python file (`streaming_omni.py`) for `memory|trigger|evidence|long_short|evict|compress|hidden_state` returns **zero matches**. None of the three claimed StreamOV components (Multimodal Evidence Construction, Long-Short Term Memory, MLLM-as-a-Trigger) exist as code here.

**Consequence for the completion gate:** The task requires establishing whether StreamOV's *actual implementation* offers reusable techniques for continuous temporal understanding and memory management, and states "Paper descriptions alone are insufficient to establish implementation claims." Because the implementation is unpublished, **no implementation claim about StreamOV's memory/temporal mechanisms can be verified.** The paper abstract (`README.md:49`) and Method Overview (`README.md:53-57`) describe the intended design, but these are paper descriptions, not source, and are explicitly out of scope for establishing implementation claims.

The remainder of this document records (a) exactly what *is* present and runnable, and (b) the limited, source-grounded observations that can be made about the only code available - the benchmark harness - so the owner has a complete and honest record. It does **not** attribute any memory/temporal mechanism to StreamOV.

---

## 1. What the repository actually contains

```
StreamOV/                              (root; NO LICENSE file present at this revision)
  README.md                            paper abstract + method overview + release plan
  assets/                              paper figures only (framework/teaser/data_statis .png/.pdf)
  streamov_bench/
    streaming_omni.py                  VLMEvalKit dataset adapter for SOVBench (698 lines)
    streamov_bench.jsonl               SOVBench-O benchmark data (172 session lines)
```

Source permalinks (at `3decd08`):
- `streamov_bench/streaming_omni.py` - the only executable source; a VLMEvalKit `VideoBaseDataset` subclass.
- `streamov_bench/streamov_bench.jsonl` - benchmark data (not code).
- `README.md` - paper description + release plan.

There is **no** `LICENSE` file at this revision (license status unverified from source; see §5).

---

## 2. What the only code (the benchmark harness) actually does

`streamov_bench/streaming_omni.py` defines `class StreamingOmni(VideoBaseDataset)` (`streaming_omni.py:134`). It is an **evaluation dataset adapter** for the SOVBench benchmark inside VLMEvalKit. It does not implement StreamOV; it feeds accumulated media to an *external* VLM supplied by VLMEvalKit and scores multiple-choice answers. Verified behaviors:

- **Session model:** loads a JSONL where each line is a session of alternating user/assistant messages plus a `videos` list and `entry_metadata` (`streaming_omni.py:195-269`). The bundled `streamov_bench.jsonl` has 172 session lines (data, e.g. first line is an esports "Unicorns of Love" MCQ).
- **"Continuous" context = concatenation, not memory:** `_context_video_paths` returns all chronological clips up to the current turn (`streaming_omni.py:528-531`); `_build_merged_context_media` **ffmpeg-concatenates** those clips into a single MP4 (stream-copy, re-encode fallback) and optionally extracts 16 kHz mono audio (`streaming_omni.py:404-476`). Each turn is therefore answered by **re-reading the entire accumulated, concatenated media from scratch** via the underlying VLM - there is no carried state, no memory object, no incremental update.
- **Dialogue history as text:** prior turns' questions/choices/answers are rendered into the prompt as plain text (`_history_text`, `streaming_omni.py:551-570`; `_history_turn_indices`, `:533-541`). History scope is "entire session" (`sample_level_multi_turn`) or "current group" (`group_level_multi_turn`).
- **Frame sampling (non-video-LLM path):** decord samples frames at `nframe` or `fps` (`_save_clip_frames`, `streaming_omni.py:494-526`); the video-LLM path passes the merged MP4 directly (`build_prompt`, `:596-617`).
- **Prompt assembly:** system message + "clips ordered chronologically... use all clips as context" + media + history + question/choices (`build_prompt`, `streaming_omni.py:572-642`; `SYS` `:140-144`).
- **Scoring:** exact-match MCQ letter extraction and per-turn-type / per-group-size / per-session-length accuracy (`evaluate`, `streaming_omni.py:644-698`).

**Source-grounded conclusion about the only available code:** the harness realizes "streaming" by **concatenating all prior clips and recomputing** each turn with an external model. This is the *opposite* of persistent incremental memory - it is repeated independent re-processing of a growing context, bounded only by the external model's context window. This observation is about the **benchmark harness**, and must **not** be read as a claim about the unpublished StreamOV method (which the paper says uses evidence-guided bounded memory and a hidden-state trigger - unverifiable here).

---

## 3. Temporal and memory representations

**Cannot be established from source.** The StreamOV memory representation (long-short term memory, evidence construction, trigger hidden states) is described only in the paper/README (`README.md:49-57`) and is **not present as code** at this revision. No data structures, algorithms, or classes for memory/temporal encoding exist in the repository.

The only representations actually present are benchmark artifacts: JSONL session rows and ffmpeg-concatenated MP4/WAV plus decord-sampled frame images (§2). These are evaluation inputs, not a temporal/memory model.

---

## 4. Information retained / compressed / discarded

**StreamOV method:** not determinable (unpublished).
**Benchmark harness (verified):** retains *all* prior clips (concatenated) and *all* prior dialogue turns (as text) up to the context limit of the external VLM; nothing is compressed or evicted by the harness itself; whatever the external model cannot fit is simply truncated by that model. No memory compression/eviction logic exists in this repo.

---

## 5. Direct comparison against SIGNAL (01) and differentiation from 02 / 03

Because the StreamOV implementation is unavailable, a mechanism-level comparison is **not possible** without relying on paper claims (prohibited by the completion gate). What can be stated:

- **vs SIGNAL (01):** SIGNAL's documented weaknesses (W1 heuristic-first selection, W3 text-only director, W4 no persistent typed evidence, W5 sparse sampling) concern *SIGNAL's* code and are unaffected by this task. Whether StreamOV's *published* method would address them is **unverified**; no source exists to compare. The only available StreamOV-repo code (the harness) does **not** itself implement any of those mechanisms - it delegates to an external VLM over concatenated media.
- **Differentiation from VideoRAG (02) and WeMM-Video (03):** VideoRAG = persistent on-disk index/vector/KG retrieval across clips (verified in 02); WeMM-Video = single-pass bounded audiovisual token context per clip (verified in 03). StreamOV's *intended* distinction (online, bounded long-short-term memory + proactive response trigger) is described in the README but **cannot be source-verified**; no claim is made here. The harness in this repo is a third, different thing again: offline re-evaluation of an external VLM over concatenated clips.

---

## 6. Feasibility: licensing, dependencies, AMD blockers

- **Code license:** **No `LICENSE` file at revision `3decd08`** - license status **unverified** from source. (Papers often release code later under a specific license; not present here.)
- **Model license:** No model weights or model code are in this repo; nothing to license-check.
- **Runtime dependencies (harness only, from imports):** `numpy`, `pandas`, `moviepy` (audio extraction, `streaming_omni.py:374`), `decord` (frame sampling, `:495`), `portalocker` (via `from ..smp import *`), `ffmpeg` (external binary invoked via `subprocess`, `:432,442,460`), and VLMEvalKit (`..smp`, `.video_base`, `:1-14`). Note: `ffprobe` is **not** referenced anywhere in the file (0 matches); only `ffmpeg` is used. `decord` and the external VLM are the notable native/GPU dependencies.
- **AMD deployment (RX 6800 XT):** Not assessable for StreamOV (no model). The **harness** is hardware-agnostic except `decord` (CPU decode; has no official ROCm build but CPU path is fine) and the external VLM (depends entirely on which VLM VLMEvalKit is pointed at - out of scope). **Verified:** harness has no CUDA-specific code. **Theoretical/unverified:** nothing about StreamOV model AMD feasibility can be stated.
- **No model downloads / inference were performed**, per scope.

---

## 7. Verified findings vs hypotheses

**Verified (read in source at `3decd08`):**
- Official repo; only `README.md`, `streamov_bench/streaming_omni.py`, `streamov_bench/streamov_bench.jsonl`, and `assets/` figures exist.
- README marks StreamOV code as unreleased ("Code-Coming Soon"; Release Plan "Release StreamOV code" unchecked).
- No `memory|trigger|evidence|long_short|evict|compress|hidden_state` symbols in the only Python file.
- The harness concatenates accumulated clips (ffmpeg) and re-prompts an external VLM each turn; history is plain text; scoring is exact-match MCQ.
- No `LICENSE` file present.

**Hypotheses / NOT verifiable (require the unpublished code):**
- Any claim about StreamOV's evidence construction, long-short-term memory, memory compression/eviction/retrieval, context-window management, or hidden-state trigger.
- Any claim that StreamOV maintains *persistent* temporal understanding vs re-processing windows.
- Any AMD/GPU feasibility or model-license statement for the StreamOV model.

---

## 8. Component-level recommendations

1. **Blocker stands - do not evaluate StreamOV techniques yet (HOLD):** the implementation is unpublished; per the completion gate, paper descriptions cannot establish implementation claims. Re-run this investigation only after "Release StreamOV code" is checked and a source tree (model + memory + trigger) is present at a pinned revision.
2. **No reusable StreamOV technique can be recommended from source at this time.** The only available code is a benchmark harness whose "streaming" is ffmpeg concatenation + full recompute - which is itself a *negative* example (no persistent memory) and offers nothing beyond what SIGNAL already does differently.
3. **Optional, low-value:** the SOVBench harness (`streaming_omni.py`) and dataset (`streamov_bench.jsonl`, 172 sessions) could later serve as an *evaluation* asset for a streaming/online-omni capability, independent of the StreamOV model. This is a benchmark-reuse note only, not a perception/memory technique.
4. **License caution:** no LICENSE file at this revision; do not assume reuse terms until one is published.

**Completion-gate answer:** StreamOV's actual implementation is **unavailable** (code explicitly unreleased at the inspected revision). Therefore it is **not possible** to establish, from source, that StreamOV offers reusable techniques for continuous temporal understanding or memory management. The investigation is **blocked** on publication of the StreamOV code and stops here pending owner approval. No other repository was investigated.

---

### Appendix: exact inspected facts
- Revision: `3decd08ac36e4e9f1e5c918a4dd28d9a2cd63455` (branch `main`).
- Files: `README.md` (136 lines), `streamov_bench/streaming_omni.py` (698 lines), `streamov_bench/streamov_bench.jsonl` (172 lines), `assets/{framework,teaser,data_statis}.{png,pdf}`.
- Key README lines: `:8` Code-Coming Soon; `:45` release plan note; `:49` abstract; `:53-57` method overview (paper only); `:115-121` release checklist with `:121` StreamOV code unchecked.
- Key harness lines: class `:134`; context accumulation `:528-531`; ffmpeg concat `:404-476`; history text `:551-570`; build_prompt `:572-642`; evaluate `:644-698`.
- Search for memory/trigger/evidence/evict/compress/hidden_state in `streaming_omni.py`: 0 matches.