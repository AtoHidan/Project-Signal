# Task 6.8 - Next-Generation Intelligence Architecture Synthesis

**Type:** Architecture design only. **No implementation, no model downloads, no inference, no training, no production changes.**
**Inputs (all read in full):**
- `01_existing_pipeline_audit.md` (SIGNAL @ `90df346`) — W1–W5 weaknesses, S1–S14 bottlenecks.
- `02_videorag_source_analysis.md` (VideoRAG @ `c412a09`) — index-first, persistent KV/vector/KG, cross-modal retrieval, query-focused re-caption.
- `03_wemm_video_source_analysis.md` (WeMM-Video @ `53628c0`) — native AV, time-aligned AV token interleave, Whisper+Q-Former audio, budgeted sampling.
- `04_streamov_source_analysis.md` (StreamOV @ `3decd08`) — **BLOCKED: code unpublished**; no reusable technique verifiable.
- `05_moss_vl_source_analysis.md` (MOSS-VL @ `f17f052`/HF `44c0669`) — visual 3D XRoPE/MRoPE time grounding, deepstack+4× spatial-merge, realtime bounded queue + `<|silence|>`, no learned KV compression.
- `06_timechat_source_analysis.md` (TimeChat @ `c60b332`) — language-domain timestamps, frame-index embedding, sliding Q-Former.
- `07_videoagent_source_analysis.md` (VideoAgent @ `42e1b70`) — ReAct LLM controller, 4 tools, bounded loop, per-question memory.
- GPT-OSS 20B evaluation (`research/model_reassessment/gpt_oss_20b_creative_evaluation/research_report.md`) — PROMISING reasoning model, text-only, runs on RX 6800 XT via llama.cpp Vulkan.
- `PROJECT_VISION.md` — autonomous local gaming content creator; semantic-before-entertainment; one-game-per-video; local-only.

> Evidence discipline: every component claim below is tagged **[S] source-verified** (read in the cited doc), **[H] hypothesis** (not executed), or **[D] design decision** (this synthesis). No claim of experimental superiority is made. Mechanisms from different foundation models are **not** assumed combinable; where a combination is proposed it is flagged as requiring compatible weights/training or as a reimplementation.

---

## 0. Source-grounded component inventory

### 0.1 What is independently implementable (no pretrained weights, no training) — **[S] patterns**
These are architectural *patterns* that can be built on SIGNAL's existing local runtime (llama.cpp Vulkan, Qwen3-VL, Whisper.cpp, SQLite) without adopting any surveyed model's weights:

| Pattern | Origin | Addresses |
|---|---|---|
| Index-first, defer-selection-to-query-time | VideoRAG 02 | W1 |
| Persistent typed evidence store (KV + vector + graph on disk) | VideoRAG 02 | W4 |
| Three-way retrieval union + keep-all fallback | VideoRAG 02 | W1 |
| Query-focused fine re-captioning (denser frames, query-conditioned) | VideoRAG 02 | W3/W5 |
| Bounded ReAct controller (LLM picks tool+args+stop) | VideoAgent 07 | W1/W3 |
| Explicit budget object + best-guess fallback (improve on VideoAgent's silent fail) | VideoAgent 07 (gap) | W3 |
| Evidence write-back into persistent store | (gap in 07) | W4 |
| Time-aligned AV token interleaving *as a data-layout pattern* | WeMM 03 | W3 |
| Native-audio awareness beyond transcript (music/SFX) via local Whisper encoder | WeMM 03 | (new) |
| Sliding-window variable token budget `k·ceil(T/stride)` | TimeChat 06 | W5 |
| Frame-index embedding + timestamp text injection | TimeChat 06 | W3/W5 |

### 0.2 What requires pretrained compatible weights / a specific architecture (**not** independently combinable) — **[S]**
| Mechanism | Origin | Why not freely combinable |
|---|---|---|
| 3D XRoPE / MRoPE visual time grounding (theta 5e6, 256K) | MOSS-VL 05 | Bound to MOSS-VL's trained position scheme + weights; cannot be bolted onto Qwen3-VL |
| tanh-gated cross-attention at fixed layers (12/48) + deepstack | MOSS-VL 05 | Requires MOSS-VL's trained layer structure/weights |
| Realtime bounded drop-oldest queue + `<|silence|>` token | MOSS-VL 05 | Requires the model trained to emit/consume `<|silence|>` |
| Whisper+Q-Former audio encoder + `audio_proj` | WeMM 03 | Requires WeMM's trained Q-Former + LLM hidden width; not portable to Qwen3-VL |
| ImageBind VISION↔TEXT cross-modal retrieval | VideoRAG 02 | ImageBind weights are **NonCommercial + CUDA-only** (02 §8) — must substitute |
| Emu-style "frame sampled at N s" Q-Former text cross-attn | TimeChat 06 | Bound to TimeChat's Q-Former + LLaMA-2; pattern reusable, weights not |

### 0.3 Reuse verdicts (adopt / adapt / reimplement / retain / reject) — **[D]**
| Component | Verdict | Rationale |
|---|---|---|
| Index-first defer-selection | **ADOPT (pattern)** | Directly kills W1; MIT-architecture, runtime-agnostic |
| Persistent typed evidence store | **ADAPT** | Build on SIGNAL SQLite/JSON + local embedder; not NanoVectorDB/ImageBind |
| Cross-modal retrieval | **REIMPLEMENT** | Substitute a commercial/local AMD embedder for ImageBind |
| Query-focused fine re-caption | **ADAPT** | Reuse SIGNAL Qwen3-VL; no new runtime |
| ReAct bounded controller | **ADOPT (pattern)** | LLM-driven active investigation; model-agnostic |
| GPT-OSS 20B as controller/reasoner | **RETAIN** | PROMISING, runs on RX 6800 XT (eval §2) |
| Native-audio (music/SFX) awareness | **ADAPT (local Whisper)** | New capability; pattern from WeMM, runtime local |
| Time-aligned AV token layout | **ADAPT (data layout only)** | Interleave by timestamp; no WeMM weights |
| Sliding-window variable budget | **ADOPT (pattern)** | Replaces fixed caps (W5) |
| MOSS-VL visual time grounding (XRoPE) | **REJECT (for now)** | Requires MOSS-VL weights/architecture; not portable |
| WeMM omni model as drop-in | **REJECT (drop-in)** | CUDA-only serving; adopt techniques not runtime |
| VideoRAG runtime as-is | **REJECT (runtime)** | NonCommercial ImageBind + CUDA; adopt pattern |
| StreamOV | **HOLD** | Code unpublished (04); nothing to adopt |
| TimeChat runtime as-is | **REJECT (runtime)** | Non-commercial model + CUDA; adopt pattern |

---

## 1. Alternative A — Improved Specialist Pipeline (currently available local models)

**Premise:** keep SIGNAL's modular specialist design; replace the *heuristic recall gate* with *index-first defer-selection*, add a *bounded active-investigation controller*, and make evidence *persistent + typed*. No new foundation weights; everything runs on the existing llama.cpp Vulkan + Qwen3-VL + Whisper.cpp + SQLite stack.

### 1.1 Data flow — **[D]**
```mermaid
graph TD
  REC[Recording] --> ING[ingest+probe PyAV]
  ING --> IDX[Index-first: caption+transcribe+embed EVERY 2s segment]
  IDX --> MEM[(Persistent Evidence Store: SQLite + local vector + provenance)]
  Q[Autonomous discovery trigger] --> CTRL[Bounded ReAct Controller - GPT-OSS 20B]
  CTRL -->|localize query| RET[segment_localization: local embedder ensemble]
  CTRL -->|captions range| CAP[caption_retrieval]
  CTRL -->|VQA segment| VQA[Qwen3-VL on seg±1 full-res]
  CTRL -->|object query| OBJ[object/typed evidence query]
  RET --> MEM; CAP --> MEM; VQA --> MEM; OBJ --> MEM
  MEM --> CTRL
  CTRL -->|Final Answer + budget stop| DIR[Director: propose edits from evidence]
  DIR --> PLAN[plans+render+QC]
  MEM -.write-back.-> MEM
```

### 1.2 Per-requirement
- **Perception/temporal:** existing Qwen3-VL windowed observation (S9) + Whisper transcript; add **frame-index embedding + timestamp text** (TimeChat pattern) and **sliding-window variable budget** `k·ceil(T/stride)` (TimeChat 06) to replace fixed 3–6 frames (W5). **[D]**
- **Persistent evidence/memory:** SQLite + local vector store, **typed, timestamped, provenance-backed**, written at index time and **enriched by write-back** after each investigation (fixes W4 + VideoAgent's no-write-back gap). **[D]**
- **Actor/viewpoint continuity:** typed evidence records carry `subject_points`/`hud_regions`/shot transitions (already in OBSERVATION_SCHEMA, 01 S9); controller can query across segments. **[D]**
- **Multimodal fusion:** **late/interleaved data-layout fusion** — timestamp-aligned text+frame+audio evidence in the store; the LLM reasons over the assembled evidence (not raw AV tokens). **[D]**
- **Active investigation:** ReAct controller (VideoAgent pattern) with 4 tools; **explicit budget object** (max steps + wall-clock + token) + **best-guess fallback** (improves on VideoAgent's silent `except: continue`). **[D]**
- **Creative reasoning / autonomous highlight discovery:** GPT-OSS 20B as reasoner (eval: strong editorial/temporal/restraint, modest humor); **autonomous discovery trigger** scans the index for candidate events without user queries. **[D]**
- **Reference learning:** existing `learning.py` (opt-in, idle) retained; successful investigations write back to the persistent store. **[D]**
- **Dependencies:** llama.cpp Vulkan (GPT-OSS 20B, Qwen3-VL), Whisper.cpp, SQLite, local embedder. **All local, no API.** **[S for runtime existence; D for wiring]**
- **Hardware:** GPT-OSS 20B peak ~8 GB VRAM (eval §2); Qwen3-VL + embedder must be **sequenced** (not co-resident) on 16 GB — feasible with the existing single-slot loop. **[S eval; H for concurrent]**
- **Licensing:** all retained components already in-tree; no NonCommercial dependency (ImageBind rejected). **[D]**
- **Bottlenecks/failure modes:** local embedder quality caps cross-modal retrieval; single-GPU sequencing adds latency; controller ReAct reliability of a 20B model unverified (eval used it as reasoner, not tool-agent). **[H]**

---

## 2. Alternative B — Native Audiovisual Foundation + Persistent Memory + Specialist Reasoning

**Premise:** adopt a **native-AV omni foundation model** (WeMM-Video-style: Whisper+Q-Former audio + Qwen3-VL vision, time-aligned AV token interleave) as the *perception core*, feeding a VideoRAG-style persistent index, with GPT-OSS 20B as specialist reasoner/controller.

### 2.1 Data flow — **[D]**
```mermaid
graph TD
  REC[Recording] --> SEG[2s segments]
  SEG --> OMNI[Native-AV Omni Model: vision+Qwen3VL + audio+WhisperQFormer, time-aligned tokens]
  OMNI --> PERCEPT[Rich AV segment understanding: events, music/SFX, timestamps]
  PERCEPT --> IDX[Index-first persistent store]
  IDX --> CTRL[GPT-OSS 20B controller + specialists]
  CTRL --> MEM[(Persistent typed evidence)]
  CTRL --> DIR[Director] --> PLAN[render]
```

### 2.2 Per-requirement
- **Perception/temporal:** **native AV tokens** (WeMM 03) — genuine early fusion, music/SFX, explicit timestamps; strongest perception of the three. **[S technique; D adoption]**
- **Persistent memory:** VideoRAG-style index (02). **[D]**
- **Actor/viewpoint/fusion:** omni model self-attends over merged AV sequence (WeMM 03 §2.5). **[S]**
- **Active investigation:** GPT-OSS 20B controller over the index (as A). **[D]**
- **Creative reasoning/autonomous discovery/reference learning:** as A. **[D]**
- **Dependencies:** a WeMM-class omni model **or** an independently trained equivalent; WeMM native build is **cpu/cuda only** (03 §6), GPU serving CUDA-only. **[S]**
- **Hardware:** only **GGUF Q4_K_M via self-built ROCm/Vulkan llama.cpp** is theoretically viable on RX 6800 XT; **unverified** (03 §6). 2B/4B Q4 fit 16 GB plausibly; 9B tight; 35B-A3B not single-16GB. **[H]**
- **Licensing:** WeMM code+model Apache-2.0, Q-Former BSD-3, llama.cpp MIT — **cleanest** (03 §5). **[S]**
- **Bottlenecks/failure modes:** **AMD GPU path unverified** (decisive blocker); fixed context ceiling + hard drop for long recordings (03 §2.7); no persistent memory in WeMM itself (must add); combining WeMM audio Q-Former with a different LLM is **not** free (requires compatible hidden width/training). **[S/H]**

---

## 3. Alternative C — Maximum-Capability Hybrid (strongest compatible techniques)

**Premise:** combine the strongest *compatible* techniques: native-AV perception (WeMM) + visual time grounding (MOSS-VL) + index-first persistent memory (VideoRAG) + bounded ReAct investigation (VideoAgent) + GPT-OSS 20B reasoner + reference learning. **Explicitly the highest-risk** because it assumes cross-foundation mechanisms compose.

### 3.1 Data flow — **[D]**
```mermaid
graph TD
  REC[Recording] --> SEG[segments]
  SEG --> OMNI[Native-AV omni perception WeMM-style]
  SEG --> MOSS[MOSS-VL visual time grounding XRoPE - separate model]
  OMNI --> IDX[index-first persistent store]
  MOSS --> IDX
  IDX --> CTRL[GPT-OSS 20B ReAct controller + specialists]
  CTRL --> MEM[(typed evidence + write-back)]
  CTRL --> DIR[Director] --> PLAN[render]
  MEM --> LEARN[reference learning]
```

### 3.2 Per-requirement
- **Perception/temporal:** native AV (WeMM) **+** visual 3D XRoPE grounding (MOSS-VL) — richest time representation. **[S each; H composition]**
- **Memory/fusion/investigation/reasoning/learning:** as A/B. **[D]**
- **Dependencies:** **two** large foundation models (WeMM-class omni + MOSS-VL 11B) + GPT-OSS 20B + Qwen3-VL — **co-residency impossible on 16 GB**; requires sequential loading or a multi-GPU/multi-node setup SIGNAL does not have. **[H]**
- **Hardware:** not feasible on a single RX 6800 XT 16 GB without sequential swaps and unverified AMD ports for both. **[H]**
- **Licensing:** WeMM Apache-2.0 + MOSS-VL Apache-2.0 (clean), but **integration glue is novel** (no upstream license). **[S/D]**
- **Bottlenecks/failure modes:** **cross-foundation incompatibility** (XRoPE positions vs Qwen3-VL positions vs WeMM mrope are mutually exclusive trained schemes — cannot be merged without retraining); context/VRAM exhaustion; integration complexity; no evidence any two compose. **[H]**

---

## 4. Source-grounded comparison

| Dimension | A (Specialist) | B (Native-AV) | C (Hybrid) |
|---|---|---|---|
| Perception richness | Medium (Qwen3-VL + transcript) | **High (native AV, music/SFX)** | Highest (AV + visual grounding) |
| Time grounding | index+text (TimeChat pattern) | explicit AV timestamps | AV + XRoPE |
| Persistent typed evidence | **Yes (new)** | Yes (add VideoRAG) | Yes |
| Active investigation | **Yes (ReAct+GPT-OSS)** | Yes | Yes |
| AMD feasibility (RX6800XT) | **Demonstrated runtime (eval)** | Unverified (GGUF ROCm/Vulkan) | Unverified + multi-model |
| New weights/training needed | **None** | WeMM-class omni (or train) | 2+ foundation models |
| License cleanliness | Clean (in-tree) | Clean (Apache/BSD/MIT) | Clean but novel glue |
| Cross-foundation risk | **None** | Low (single omni) | **High (incompatible schemes)** |
| Time-to-first-result | **Shortest** | Medium | Longest |

---

## 5. Recommended architecture and rationale — **[D]**

**Recommend Alternative A (Improved Specialist Pipeline), with a staged option to adopt B's native-AV perception later once an AMD GGUF path is proven.**

Rationale:
1. **Only A is demonstrated-runtime-feasible today.** GPT-OSS 20B already runs on the RX 6800 XT via llama.cpp Vulkan (eval §2); Qwen3-VL/Whisper.cpp are in-tree. B/C depend on **unverified AMD ports** (03 §6) and, for C, on **cross-foundation composition that is architecturally unsound** (XRoPE/mrope/Qwen3-VL positions are mutually exclusive trained schemes).
2. **A directly removes W1/W3/W4/W5** using independently-implementable patterns (index-first, persistent store, ReAct controller, variable budget) — no pretrained weights, no training.
3. **A satisfies the mandatory principles**: semantic-before-entertainment (index everything, then reason), original media accessible (store keeps provenance + source times), persistent timestamped provenance evidence, one-game-per-video isolation (per-recording store partition), bounded investigation with explicit stop, write-back enrichment, visible contradictions/uncertainty (GPT-OSS eval: uncertainty 4.0/4), no fabricated events (eval: 0 fabrications), autonomous discovery (index scan trigger), reference learning retained, entirely local.
4. **B is the credible upgrade path** (native AV perception is the single biggest capability gap SIGNAL has — it discards all but transcript), but gated on proving a ROCm/Vulkan GGUF omni build. **C is rejected as a target** (cross-foundation incompatibility + VRAM), though individual C techniques are already absorbed into A/B.

**Adopt/adapt/reimplement/retain/reject (summary):** ADOPT index-first + ReAct + variable budget; ADAPT persistent store + native-audio + AV-layout + fine re-caption; REIMPLEMENT cross-modal retrieval (local embedder); RETAIN GPT-OSS 20B + learning.py; REJECT MOSS-VL/WeMM/VideoRAG/TimeChat runtimes as drop-ins; HOLD StreamOV.

---

## 6. Hardware and licensing feasibility

- **Hardware (RX 6800 XT 16 GB, Ryzen 7 5700X, 32 GB, Win+Linux):** A is feasible (GPT-OSS 20B ~8 GB VRAM demonstrated; sequence Qwen3-VL/embedder). B/C require unverified ROCm/Vulkan GGUF ports and, for C, multi-model co-residency that 16 GB cannot hold. **[S eval; H B/C]**
- **Licensing:** A clean (in-tree + MIT patterns; ImageBind/NonCommercial rejected). B clean (Apache-2.0/BSD-3/MIT). C clean licenses but novel integration. **[S]**
- **Demonstrated vs theoretical:** A's runtime is **demonstrated** (eval). B's AMD GPU path is **theoretical**. C's composition is **theoretical and likely unsound**. **[S/H]**

---

## 7. Remaining critical unknowns
1. **AMD omni GGUF path (B):** does a ROCm/Vulkan llama.cpp build actually run a WeMM-class omni model on RX 6800 XT? Unverified. **[H]**
2. **GPT-OSS 20B as tool-agent (not just reasoner):** ReAct/SQL reliability of the 20B model is unverified (eval used it as reasoner). **[H]**
3. **Local embedder quality** for cross-modal retrieval (ImageBind substitute) — unchosen, unmeasured. **[H]**
4. **Concurrent VRAM** when Qwen3-VL + GPT-OSS + embedder are needed in one investigation step — sequencing cost unmeasured. **[H]**
5. **Cross-foundation composition (C):** no evidence any two of XRoPE/mrope/Qwen3-VL positions compose without retraining. **[H]**
6. **StreamOV** remains blocked (code unpublished). **[S]**

---

## 8. Exact smallest decisive next experiment — **[D]**

**Build a minimal index-first + bounded-ReAct controller prototype (A's core) on the existing Rust 40–90 s evidence base, and measure whether active investigation changes the creative decision vs one-pass — using the committed GPT-OSS 20B eval harness as the measurement bed.**

- **What:** wrap SIGNAL's existing index + Qwen3-VL + GPT-OSS 20B in a ReAct loop with just **two tools** (`localize(query)`, `VQA(segment)`), an **explicit budget** (≤N steps, wall-clock, tokens) and **best-guess fallback**; run the existing frozen cases (C1–C4, N1–N3) under (i) one-pass and (ii) active-investigation.
- **Why decisive:** it is the **only** experiment that can falsify the central hypothesis ("bounded active evidence-driven investigation improves editorial/temporal grounding beyond passive one-pass") **using demonstrated-runtime components only** — no AMD port, no new weights, no training. It simultaneously tests unknowns #2 (20B as tool-agent) and #4 (sequencing cost).
- **Measurements:** factual grounding, temporal accuracy, editorial intent, restraint, fabrication count (reuse `deterministic_validation.py` + `score_responses.py`); plus step count vs budget and wall-clock.
- **Out of scope:** B/C, MOSS-VL/WeMM weights, any AMD omni build (those are later spikes gated on this result).

---

## 9. Completion-gate statement
One technically coherent architecture is recommended — **Alternative A (Improved Specialist Pipeline)** — supported by completed source investigations (01–07) and the GPT-OSS 20B evaluation, with clearly identified feasibility blockers (B/C AMD ports unverified; C cross-foundation composition unsound) and unverified assumptions (§7). **No experimentally proven superiority is claimed.** The smallest decisive next experiment (§8) is specified. No implementation roadmap is produced. Stopping pending owner approval.

---
*Static synthesis at research checkpoint `084369d`. Production `4a35c1b` and MCP `878318d` preserved; no main merge. Auto Free exclusively.*