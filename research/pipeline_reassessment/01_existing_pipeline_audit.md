# Task 6.1 — Existing Intelligence Pipeline Source-Code Audit

**Inspected Git revision:** `90df346` (branch `work/native-media`; `90df3462eb612a9ca6bc787c262a4a1fccb08ba5`) — the commit that adds this audit. The `signal_studio/` source was read at the parent `ea4e2bb` and is byte-identical at `90df346` (the audit commit changes no source files).
**Scope:** Read-only source audit of the *existing* audiovisual intelligence pipeline. No external research, no alternative design, no inference, no downloads, no production changes.
**Method:** Direct source reading of `signal_studio/*.py` plus the research scripts under `research/`. Project context cross-checked via native SIGNAL MCP (`signal_get_project_state`, `signal_get_current_task`). This audit does not rely on prior research reports for its claims; every stage below cites actual source.

> Terminology note discovered during the audit: **`EventRep` and `EvidenceTimeline` do not exist as production classes.** A repository-wide search finds no such symbols in `signal_studio/`. The only "evidence timeline" is a *research artifact* (`research/semantic_coverage_v2/evidence_timeline.json`, hand-curated entries produced by `research/semantic_coverage_v2/assemble_timeline.py`). The production pipeline uses plain dictionaries and a SQLite row, not typed EventRep/EvidenceTimeline objects. This distinction is material and is treated as a finding, not an assumption.

---

## 1. Production vs experimental vs planned

| Category | Components | Evidence |
|----------|-----------|----------|
| **Production (executed by the app)** | `engine.py` (orchestrator), `media.py` (ingest/probe/ffmpeg), `analysis.py` (audio + visual features + candidate scoring), `transcribe.py` + `speech_cpp.py` (Whisper), `ocr.py` (RapidOCR/WinRT), `temporal.py` (dense sampling + windowed vision observation), `intelligence.py` (local llama.cpp model host + evaluator), `director.py` (narrative selection), `plans.py` (safe edit plan), `render.py`, `creative_quality.py` (rendered-frame review), `store.py` (SQLite) | `engine.Service.produce()` is the single entry that wires all of the above (`engine.py:290-557`). |
| **Experimental research scripts (not wired into the app)** | `research/semantic_coverage_v2/*`, `research/narrative_intelligence/run_task22.py`, `research/humor_editorial_intelligence/run_task23.py`, `research/hybrid_synthesis/run_task24.py`, `research/model_reassessment/gpt_oss_20b_creative_evaluation/*` | Standalone scripts that read committed JSON (e.g. `run_task22.py` loads `evidence_timeline.json`); none are imported by `signal_studio/`. |
| **Planned / disconnected / conditional** | `publishing.py` (packaging only; autonomous publishing planned), `learning.py` (reference learning, opt-in, runs only when idle), `director.propose_sequence` intelligent cuts (feature-gated), non-Qwen vision path (`intelligence.observe_frames`) | `engine.py:394-410` gates the writer/narrative behind feature flags and model availability; `engine.py:224-240` runs learning only when no active workload. |

---

## 2. End-to-end execution path (production)

```mermaid
graph TD
    A[Recording file<br/>mp4/mkv/mov/webm/avi] -->|media.ingest + media.probe (PyAV)| B[(recordings row<br/>path, fingerprint, info json)]
    B --> C[engine.Service.produce]
    C --> D[analysis.extract_audio<br/>ffmpeg -> 16kHz mono PCM16 wav]
    D --> E[analysis.audio_features<br/>RMS per 1s]
    D --> F[transcribe.main / speech_cpp<br/>Whisper -> segments+words]
    C --> G[analysis.visual_features<br/>ffmpeg fps 0.5-2, 160x96 gray]
    G --> H[analysis.select_candidates<br/>heuristic score + evidence tags]
    H --> I[director.independent_candidates<br/>long-form chapter selection]
    I --> J[temporal.densify<br/>3-10 fps around shortlist]
    J --> K[temporal.observe / _observe_window<br/>VLM over 3-6 frames -> OBSERVATION_SCHEMA]
    K --> L[ocr.observe<br/>RapidOCR on 3 HUD regions x first/last frame]
    K --> M[intelligence.evaluate<br/>text model -> EVAL_SCHEMA]
    L --> M
    M --> N[director.propose_sequence<br/>evidence windows -> _selection_schema -> edits]
    N --> O[plans.make_plan + validate<br/>safe spans/zoom/speed]
    O --> P[render.render -> clip]
    P --> Q[creative_quality.audit<br/>VLM inspects rendered frames]
    Q --> R[grounded_copy + metadata + manifest.json]
    R --> S[(clips row + export files)]
```

### Stage-by-stage: input → processing → output → information lost

**S1. Ingest & probe** — `media.ingest` (`media.py:136-172`), `media.probe` (`media.py:101-124`).
- In: a media file path. Processing: stability/lock checks, SHA fingerprint, PyAV probe.
- Out: `recordings` row with `info` JSON `{duration,width,height,fps,codec,audio[],bytes,mtime_ns}`.
- Lost: container-level metadata beyond the first video stream and audio stream list; no keyframe/GOP structure, no per-stream timebase detail retained.

**S2. Audio extraction** — `analysis.extract_audio` (`analysis.py:10-13`).
- In: source + audio track index. Out: 16 kHz mono PCM16 WAV.
- Lost: all other audio tracks, stereo/spatial image, original sample rate and bit depth. Downmix to mono discards channel/positional cues.

**S3. Audio features** — `analysis.audio_features` (`analysis.py:16-24`).
- In: WAV. Out: one RMS value per 1-second window (`result` list indexed by second).
- Lost: everything except loudness envelope — no pitch, no spectral content, no speaker identity, no music/effects classification. This is the *only* audio signal that reaches candidate scoring.

**S4. Transcription** — `engine.transcribe` (`engine.py:124-167`) → `transcribe.main` (`transcribe.py:10-75`) or `speech_cpp.transcribe`.
- In: 16 kHz WAV + model. Out: `segments[{start,end,text,language,confidence,uncertain,words[]}]`.
- Lost: speaker identity/diarization (none produced), non-speech audio, and any word below the VAD/logprob gates (`transcribe.py:53-54` drops `no_speech_prob>0.65` or `avg_logprob<-1.25`). Bounded to 3-minute chunks (`transcribe.py:41`).

**S5. Visual features (coarse)** — `analysis.visual_features` (`analysis.py:27-71`).
- In: source + duration + mode. Out: per-sampled-frame `{time,motion,scene,detail,hash,focus_x,sampling_fps}`.
- Processing: ffmpeg `fps={0.5|1|2},scale=160:96,format=gray`, then 16-bin histogram, frame-diff motion, 8×12 signature hash.
- Lost: color, full resolution, and all but 0.5–2 frames/sec. A 60 fps source is reduced to ≤120 tiny grayscale thumbnails per minute. Fine detail (HUD text, small enemies) is gone before any model sees it.

**S6. Candidate selection** — `analysis.select_candidates` (`analysis.py:78-155`).
- In: features + audio + segments + options. Out: `candidates[{start,end,score,evidence[],hash}]`.
- Processing: weighted heuristic `score` (e.g. `0.50*motion+0.15*scene+0.25*surge+0.10*speech_support+bias`, `analysis.py:114`), activity gate, overlap/dedup by IoU>0.3 and Hamming hash distance<6.
- Lost: everything the heuristic does not score. This is a hard filter — a genuinely interesting but low-motion/low-audio moment is discarded before any model runs. `target_count` capped at 20 (`analysis.py:86`).

**S7. Long-form chapter selection** — `director.independent_candidates` (`director.py:34-63`).
- In: candidates + features + segments. Out: either the shortlist unchanged, or a single full-source window / chapter ranges for Long-form.
- Lost: for Long-form non-basic, the shortlist is *replaced* by one `[0, min(duration,1800)]` window (`engine.py:360-361`), so coarse candidate ranking is bypassed entirely.

**S8. Dense sampling** — `temporal.densify` (`temporal.py:12-30`).
- In: features + candidates. Out: denser features at 3/6/10 fps within ≤`semantic_budget` candidate windows (or 3 motion+scene peaks for windows >30 s).
- Lost: sub-peak detail; only top-3 peaks per long window are densified (`temporal.py:21`).

**S9. Windowed visual observation** — `temporal.observe` / `_observe_window` (`temporal.py:99-185`).
- In: source + candidate + dense features. Out: `OBSERVATION_SCHEMA` dict `{scene,kind,summary,events[frame_ids,description],subject_points,hud_regions,payoff_observed,payoff_frame,uncertainty,frame_times,...}`.
- Processing: `frame_times` picks 3–6 timestamps (`temporal.py:51-62`); `extract_frames_batched` pulls frames at `scale=1536` (`temporal.py:65-96`); a Qwen3-VL model returns strict JSON validated field-by-field (`temporal.py:162-185`). Windows >75 s are split into chapters (`temporal.py:104-121`).
- Lost: all frames except 3–6 per window; the model is instructed *not* to transcribe HUD text and not to infer outcomes (`temporal.py:140-150`). For **non-Qwen packs**, `intelligence.observe_frames` (`intelligence.py:260-277`) returns a *list* of 3 text descriptions at `scale=384` with **no** `frame_times`, `events`, `hud_regions`, or `payoff` structure.

**S10. OCR** — `ocr.observe` (`ocr.py:60-76`) → `ocr.recognize` (`ocr.py:28-57`).
- In: source + the observation's `frame_times`. Out: `{method,frames[{time,region,lines,details}],repeated_text,status}`.
- Processing: crops **3 fixed regions** (top bar, mid-left, mid-right) at only the **first and last** frame times (`ocr.py:63-64`), RapidOCR text_score 0.80, cross-frame repetition detection.
- Lost: all intermediate frames; any text outside the 3 fixed regions; non-repeated single-frame text is kept but explicitly marked non-authoritative. OCR is attached only when the observation is a `dict` with `frame_times` (`engine.py:386-393`) — the non-Qwen list path gets **no OCR at all**.

**S11. Multimodal association** — distributed across `engine.produce` (`engine.py:386-410`) and `intelligence.evaluate` (`intelligence.py:289-333`).
- In: observations (per candidate) + segments + game + creative context. Out: `semantic[index]` = `EVAL_SCHEMA` `{kind,confidence,interesting,reason,title,description,selected_mode,mode_reason}`.
- Processing: `evaluate` builds an `evidence` dict, dropping `ocr` into a separate `ocr_unverified` block with a warning (`intelligence.py:292-300`); speech filtered to `confidence>=0.8` and non-`uncertain` (`intelligence.py:290`). On `ContextBudgetError` it falls back to chapter summaries + sampled speech (`intelligence.py:314-322`).
- Lost: OCR is demoted to "unverified"; low-confidence speech is excluded; on budget overflow, most events and speech are dropped to a sparse sample. Association is *per-candidate* — there is no global cross-candidate evidence graph.

**S12. Evidence compression & candidate selection (final)** — `director.propose_sequence` (`director.py:242-295`) + `_evidence_view` (`director.py:105-117`).
- In: per-candidate `semantic.temporal` + segments. Out: validated `edits[]` (source-time cut list) or a `StructuredOutputError`.
- Processing: `_source_windows` builds window/event/speech structures (`director.py:74-96`); `_evidence_view` spreads/truncates to fit one of 7 `_EVIDENCE_PROFILES` (`director.py:69`) under an 18 KB / token budget (`director.py:279`); the model returns IDs only, and `_resolve_sequence` (`director.py:189-239`) reconstructs source times, forbids overlap, protects speech, and rejects mechanical chapter-copying (`director.py:298-302`).
- Lost: aggressive. `_spread` (`director.py:99-102`) samples a subset of windows/events; text truncated to 55–140 chars; only `speech[:3]` per window (`director.py:95`). If even the minimal profile does not fit, it raises (`director.py:281-282`). The model never sees raw frames here — only the compressed text view.

**S13. Reasoning-model input construction (summary)** — two distinct prompts:
- Evaluator: `intelligence.evaluate` builds a single user prompt embedding `json.dumps(evidence)` + creative direction + a long conservative system message (`intelligence.py:301-313`), `max_tokens=650`, strict `EVAL_SCHEMA`.
- Director: `director.propose_sequence` builds `prompt + '\nEvidence in source order: ' + json.dumps(overview)` (`director.py:275-276`), `max_tokens=2400`, strict `_selection_schema`.
- Both run on a short-lived loopback llama.cpp server (`intelligence.LocalModel`, `intelligence.py:102-257`) with `temperature=0.15, seed=17` (`intelligence.py:243`). Prompt-token budget is measured via `/apply-template` + `/tokenize` with a flat image cost (1100 or 2048 tokens/image) (`intelligence.py:229-240`).

**S14. Plan, render, QC** — `plans.make_plan`/`validate` (`plans.py:16-164`), `render.render`, `creative_quality.audit` (`creative_quality.py:7-33`), `grounded_copy` (`intelligence.py:336-345`).
- The renderer accepts **values, never model-written filters** (`plans.py:1`). `grounded_copy` rejects titles/descriptions containing outcome/superlative/count claims unless confidence≥0.65. Rendered-frame QC re-inspects the *exported* frames for unrequested menus and may replan once.

---

## 3. Information bottlenecks (where evidence is irreversibly lost)

1. **Coarse visual reduction (S5):** 160×96 grayscale at ≤2 fps is the *only* visual signal feeding candidate selection. Any event not producing motion/scene/detail above threshold at a sampled instant is invisible to the entire downstream pipeline.
2. **Audio reduction to RMS/second (S3):** loudness only. No semantic audio (gunshots vs footsteps vs music) reaches scoring; `surge` is explicitly "not a classified reaction" (`analysis.py:124`).
3. **Heuristic candidate gate (S6):** a fixed weighted score with a hard `threshold` and `target_count≤20` decides what is ever examined by a model. This is the single largest recall bottleneck.
4. **Sparse frame observation (S9):** 3–6 frames per window; the VLM is explicitly forbidden from reading HUD text or inferring outcomes, so the richest model is given the least data and the most restrictions.
5. **OCR only at first/last frame, 3 regions (S10):** transient or off-region text is lost; non-Qwen path gets none.
6. **Director text-only compression (S12):** the creative decision is made from a truncated, spread-sampled *text* view (often <18 KB), never the pixels. Events beyond the profile budget are silently dropped.
7. **Per-candidate isolation (S11):** no cross-candidate or cross-recording evidence structure; each candidate is reasoned about in isolation, so setup/payoff across candidates cannot be grounded except via the director's limited `context_refs`.

---

## 4. Five most significant architectural weaknesses (source-supported, prioritized)

**W1 — Recall is governed by a non-semantic heuristic, not perception.**
`analysis.select_candidates` (`analysis.py:78-155`) filters on a weighted motion/scene/audio score with a hard threshold before any model runs. Semantically important but visually/aurally quiet moments are discarded permanently (S6). *Impact:* the pipeline cannot surface what it never samples. *Evidence:* `analysis.py:114-117` (`if not activity or score < threshold: continue`), cap `target_count≤20` at `analysis.py:86`.

**W2 — Two incompatible observation representations create a broken non-Qwen path.**
Qwen packs yield a rich `OBSERVATION_SCHEMA` dict (`temporal.py:33-48,162-185`); non-Qwen packs yield a bare list of 3 descriptions via `intelligence.observe_frames` (`intelligence.py:260-277`) with no `frame_times`/`events`/`payoff`. Downstream, OCR is attached only for dicts (`engine.py:386-393`) and `propose_sequence`/`make_plan` require `temporal`/`narrative` structure (`engine.py:402-405,462`). *Impact:* selecting a non-Qwen vision model silently degrades or fails creative analysis. *Evidence:* `engine.py:377-378` branches on `model.pack`; `engine.py:462` raises if `observations` is not a dict.

**W3 — The creative decision is made from compressed text, never pixels.**
`director.propose_sequence` builds an `overview` text view via `_evidence_view`/`_spread` and truncates to fit `_EVIDENCE_PROFILES` under an 18 KB budget (`director.py:69,105-117,273-282`); the model returns IDs and `_resolve_sequence` maps them back to source times. *Impact:* the most consequential creative choices are bounded by lossy text compression and a hard context budget; if the minimal profile does not fit, it raises outright. *Evidence:* `director.py:279-282`.

**W4 — No persistent, typed evidence model; "EventRep/EvidenceTimeline" are research-only.**
Production evidence is ephemeral dicts inside `work/<job>/analysis.json` plus a `clips.evidence` JSON blob (`store.py:34-40`, `engine.py:455-459`). The only `evidence_timeline.json` is a hand-curated research artifact (`research/semantic_coverage_v2/assemble_timeline.py`), not produced or consumed by the app. *Impact:* no reusable, queryable, cross-job evidence layer; each run re-derives evidence from scratch and cannot build on prior runs except via the separate `learning` subsystem. *Evidence:* repository-wide symbol search finds no `EventRep`/`EvidenceTimeline` in `signal_studio/`.

**W5 — Fixed, low-resolution perception with hard region/frame sampling caps.**
Coarse 160×96 gray ≤2 fps (`analysis.py:33`), dense 3–10 fps only around shortlist (`temporal.py:13`), 3–6 observation frames (`temporal.py:53`), OCR on first/last frame × 3 fixed regions (`ocr.py:63-64`). *Impact:* resolution and temporal ceilings are static and low; fast action, small HUD text, and events between samples are systematically missed, and there is no adaptive sampling driven by model uncertainty. *Evidence:* the cited constants in each function.

---

## 5. Unverified findings and limitations

- **No runtime execution performed.** This audit is static source reading at revision `ea4e2bb`; no pipeline job was run, so timing/throughput and actual model outputs are unverified here.
- **Dynamic behavior inferred from code, not observed.** Control flow (caching, fallback, budget errors) is read from source; real-world frequency of fallbacks (e.g. Vulkan→CPU, ContextBudgetError) is not measured.
- **`speech_cpp.py` not fully read.** Whisper.cpp binding internals were treated as a black box; only its call site (`transcribe.py:13-24`) was inspected.
- **Non-Qwen path failure is inferred, not reproduced.** W2 is deduced from the type mismatch between `observe_frames` (list) and dict-consuming downstream code; it was not executed.
- **Research artifacts vs production separation** is based on import/call-site inspection; a dynamic import or plugin path could exist outside the files read.
- **Performance/resource claims** are out of scope for this task and not asserted.
- **No production code was changed;** all findings are descriptive. Checkpoints `4a35c1b` and `878318d` are preserved (no merge to main).

---

*Static source audit at `ea4e2bb`. Every stage and weakness cites actual file:line evidence. Items that could not be established by source alone are marked unverified above.*