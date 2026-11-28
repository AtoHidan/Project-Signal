# Task 6.3 - WeMM-Video Audiovisual Perception Source-Code Investigation

**Inspected repository:** `https://github.com/Tencent/WeMM-Video`
**Official-identity verification:** Confirmed official. `git remote -v` on the clone reports `origin https://github.com/Tencent/WeMM-Video.git`. README, LICENSE (`Copyright (C) 2026 Tencent`), and THIRD_PARTY_NOTICES all name Tencent. arXiv 2611.26409; Hugging Face collection `tencent/wemm-video`. This is the correct official implementation.
**Exact inspected revision:** `53628c07d30fd29e0339a9b10225c48e2507c484` (shallow clone of default branch; commit retrieved 2026-11-28).
**Method:** Source retrieval + static inspection only. No model downloads, no dependency installation, no third-party code execution, no inference, no training, no production changes. The repository was cloned read-only into a temp directory and read with file tools; nothing was run.
**Comparison baseline:** `research/pipeline_reassessment/01_existing_pipeline_audit.md` (SIGNAL, revision `90df346`) and `research/pipeline_reassessment/02_videorag_source_analysis.md` (VideoRAG, revision `c412a09`).

> Scope note: only WeMM-Video was investigated. No other repository was consulted. Where the implementation lives in a vendored/patched runtime (vLLM / SGLang / llama.cpp overlays), the patched overlay source in this repo is treated as the accessible implementation; upstream runtime internals outside this repo were not fetched.

---

## 1. Repository layout (relevant parts)

```
WeMM-Video/                          (root; LICENSE = Apache-2.0 code + model)
  README.md                          model zoo, sampling defaults, quick start
  docs/serving.md                    runtime profiles, context limits, memory
  patch/                             <- THE ACCESSIBLE MODEL IMPLEMENTATION
    vllm/0.18.0/, vllm/0.31.0/       patched vLLM overlays (BF16/FP8/AWQ/NVFP4)
      overlay/vllm/
        model_executor/models/
          wemm_omni.py               main model: processors + LLM + fusion (3474 lines)
          wemm_whisper.py            audio encoder: Whisper + Q-Former + audio_proj
          wemm_bert.py               Q-Former BERT (LAVIS-derived)
          wemm_processor.py          token-layout / timestamp / mrope logic
        multimodal/
          wemm_video.py            video decode + sampling + resize
          wemm_video_policy.py     frame-count / pixel-budget policy
          wemm_audio.py            audio decode + Whisper feature extraction
          wemm_timestamps.py       audio timestamp grouping
          wemm_zip.py / wemm_zip_policy.py   pre-extracted-frame ZIP path
    sglang/0.5.16/, 0.5.19/          patched SGLang overlays (BF16)
  native/                            GGUF / llama.cpp runtime (Q4_K_M)
    build.py                         --backend {cpu,cuda} ONLY
    src/, include/                   C++ audio pipeline + runner
  examples/                          transformers_video.py, chat.py
```

Source permalinks (at `53628c0`):
- `patch/vllm/0.31.0/overlay/vllm/model_executor/models/wemm_omni.py` - model, processors, fusion
- `patch/vllm/0.31.0/overlay/vllm/model_executor/models/wemm_whisper.py` - audio encoder
- `patch/vllm/0.31.0/overlay/vllm/model_executor/models/wemm_processor.py` - token layout / timestamps
- `patch/vllm/0.31.0/overlay/vllm/multimodal/wemm_video.py` - video sampling
- `patch/vllm/0.31.0/overlay/vllm/multimodal/wemm_video_policy.py` - sampling policy
- `patch/vllm/0.31.0/overlay/vllm/multimodal/wemm_audio.py` - audio feature extraction
- `patch/vllm/0.31.0/overlay/vllm/multimodal/wemm_timestamps.py` - audio timestamp grouping
- `native/build.py`, `native/README.md` - GGUF runtime backends

Note on accessibility: the model math (encoders, fusion, token layout) is fully present as readable Python in the vLLM/SGLang overlays. The HF `trust_remote_code` modeling files live in the Hub checkpoint (not in this repo) and were **not** inspected; the overlays state they match `modeling_whisper.WhisperEncoder` and the training processor 1:1 for weight loading. Numeric layer counts / hidden sizes come from per-checkpoint `config.json` / `processor_config.json` on the Hub, which were **not** downloaded; values cited below are those hard-coded as defaults in the overlay source.

---

## 2. Actual audiovisual execution flow

```mermaid
flowchart TD
  VID[Input MP4 / frame-ZIP] --> VD{decode backend}
  VD -->|torchcodec| V1[frames uint8 THWC]
  VD -->|decord| V1
  VD -->|opencv| V1
  V1 --> VS[smart_nframes: fps=2, min4/max128, temporal PAIRS]
  VS --> VR[smart_resize: pixel budget total_pixels/min_pixels]
  VR --> VIDEM[Qwen3-VL vision encoder -> video tokens per grid_t step]

  AUD[Input WAV / MP4 soundtrack] --> AD[decode 16k mono float32]
  AD --> AS[pad >=1s, split 30s segments]
  AS --> WH[WhisperFeatureExtractor 80/128 mel x3000]
  WH --> AENC[WeMMAudioEncoder: conv1/2 -> Whisper layers -> LN]
  AENC --> UNF[unfold sliding window 0.2s/0.5s]
  UNF --> QF[Q-Former BERT: query_length tokens]
  QF --> APROJ[audio_proj -> LLM hidden dim]
  APROJ --> ATOK[audio tokens]

  VIDEM --> LAY[build_video_audio_input_ids]
  ATOK --> LAY
  LAY --> SEQ[token sequence: per grid_t step
       <ts><|vision_start|>video_pad*N audio_pad*M<|vision_end>]
  SEQ --> LLM[Qwen3.x language model / 35B-A3B MoE]
  LLM --> OUT[text, thinking optional]
```

### 2.1 Video sampling and encoding
- Decode backends, priority `torchcodec > decord > opencv`, override `WEMM_VIDEO_BACKEND` (`wemm_video.py:306-331`). torchcodec path `wemm_video.py:334-365`; all three use an HF-compatible **truncated linspace** over `[start_frame,end_frame]` (`wemm_video.py:361,394,438`).
- Frame count: `video_frame_count` (`wemm_video_policy.py:101-110`). Defaults `fps=2.0, min_frames=4, max_frames=128, total_pixels=25165824, min_pixels=4096` (`wemm_video_policy.py:80-84`). **Frames are forced into temporal PAIRS** (`//2*2`, `temporal_patch_size=2`) - `wemm_video_policy.py:107-110`, `wemm_video.py:46`.
- Resize: `smart_resize` keeps aspect ratio, enforces pixel budget and factor-32 alignment (`wemm_video.py:122-160`); per-frame max pixel budget = `total_pixels/nframes*2` (`wemm_video.py:113-125`, `wemm_video.py:772-786`). Default path **skips pre-resize** and lets the HF processor resize (`WEMM_SKIP_PRE_RESIZE=1`, `wemm_video.py:661-683`) to stay bit-identical to training.
- Encoding: frames go to the **Qwen3-VL vision encoder** (the model subclasses Qwen3-VL; vision path is inherited). Visual tokens per temporal step = `(grid_h*grid_w)/(merge_size^2)`, `merge_size=2` (`wemm_processor.py:256`).

### 2.2 Audio sampling and encoding
- Decode to **16 kHz mono float32** via torchcodec -> soundfile -> librosa -> ffmpeg fallback chain (`wemm_audio.py:104-217`, `SAMPLE_RATE=16000` at `:41`).
- Pad to >=1 s, split into **30 s segments**, run `WhisperFeatureExtractor` per segment (`wemm_audio.py:250-282`). `feature_size=128` (7B/9B/35B) or `80` (2B) (`wemm_audio.py:43-68`). Output per segment: `(n_segments, feature_size, 3000)`.
- Encoder `WeMMAudioEncoder.forward` (`wemm_whisper.py:222-272`): `conv1`(k3) -> `conv2`(k3,stride2) -> +sinusoidal positions -> N x `WeMMWhisperEncoderLayer` -> `layer_norm` -> **unfold** with kernel/stride from `second_per_window`/`second_stride` (default 0.5/0.5 in code, 0.2 in token math) -> **Q-Former** (BERT, `query_length` learned queries cross-attend to speech windows) -> `audio_proj` Linear to LLM hidden size.
- Tokens per 30 s segment: `compute_audio_tokens_per_segment` (`wemm_processor.py:46-80`): `L=(1500-kernel)//stride+1`, `tokens=L*query_length`. For 0.2 s window: L=150 -> 150 tokens/segment.

### 2.3 Temporal information preservation
- **Video:** timestamps are emitted as **text tokens** before each temporal step, computed from real frame indices and origin FPS when available (`wemm_processor.py:270-312`, exact path `:285-291`); fallback is uniform `start + (t*patch + (patch-1)/2)/fps`. Format default `"{:.1f} seconds"` (`wemm_processor.py:146,210`).
- **Audio:** timestamps per group via `audio_timestamp_groups` (`wemm_timestamps.py:37-60`), default 1 s interval (`:9`), independent of encoder windows.
- **Pairing:** video frames are consumed in pairs (patch=2) so each grid_t step spans `2/fps` seconds; audio tokens are distributed across the same grid_t steps by time (`_split_audio_length_for_video`, `wemm_processor.py:163-198`).

### 2.4 Audio/video alignment
- Alignment is **time-based interleaving at the token level**, not a learned temporal-fusion module. `build_video_audio_input_ids` (`wemm_processor.py:201-337`) emits, per grid_t step: `<timestamp>` `<|vision_start|>` `video_pad * block_repeat` `audio_pad * audio_count` `<|vision_end|>`. `audio_count` per step comes from boundary-based splitting keyed on `second_per_grid_t = temporal_patch_size/video_fps` and `second_per_window` (`wemm_processor.py:186-198`).
- The audio embed sequence is sliced to match: `embed_multimodal` interleaves `video_flat` slice + `audio_flat` slice per step and asserts exact consumption (`wemm_omni.py:3227-3266`).

### 2.5 Is audiovisual fusion genuinely implemented?
- **Yes, but it is early/interleaved fusion at the LLM input-embedding level, not a dedicated cross-modal fusion network.** Encoders are independent (Qwen3-VL vision; Whisper+Q-Former audio). Fusion = (a) time-aligned token interleaving in one sequence, (b) a shared **mrope** position scheme where only consecutive `video_pad` tokens get 2-D visual grid positions and audio tokens are 1-D (`wemm_processor.py:377-446`, `wemm_omni.py:3433-3437`), (c) the LLM self-attends over the merged sequence. `embed_input_ids` merges vision and audio embeddings into placeholder positions, separating the two by embedding dimensionality when they differ (`wemm_omni.py:3304-3428`). There is **no** co-attention / gated fusion block; the language model is the fusion mechanism.

### 2.6 How multimodal representations reach the LLM
- Vision/audio encoders output embeddings already projected to the LLM hidden width (vision via Qwen3-VL merger; audio via `audio_proj`, `wemm_whisper.py:220,269`). They replace `video_pad`/`image_pad`/`audio_pad` placeholder embeddings (`wemm_omni.py:3358-3420`). Language backbone is Qwen3.5/3.6 dense (2B/4B/9B) or Qwen3.6-35B-A3B MoE (`wemm_omni.py:3456-3474`; LICENSE lists Qwen2.5-Omni-7B, Whisper-large-v3, Qwen3.5/3.6 as bases).

### 2.7 Long recordings / context limits
- No hierarchical/streaming memory. Long input is handled by **token-budget capping**: `max_frames<=128`, `total_pixels` budget, `max-model-len`/`context-length` 65536 (vLLM/SGLang) or 73728 (native GGUF) (`docs/serving.md:60-63,143-151`; `native/README.md:45-49`). Audio is chunked into 30 s segments and batch-encoded (`bz=32`) to bound memory (`wemm_omni.py:3119-3126`). Beyond the context window, content is simply dropped; the docs instruct lowering media budget to fit (`docs/serving.md:146-151`). No retrieval, no persistent store, no re-analysis.

### 2.8 Information retained vs discarded
- Retained: up to 128 frames (paired) at adaptive resolution; full soundtrack as log-mel (all 30 s segments, no speech-confidence filtering); explicit per-step timestamps; native audio (music/SFX included, not just speech).
- Discarded: frames beyond 128 / beyond pixel budget; spatial detail under budget; stereo/positional audio (downmixed to mono, `wemm_audio.py:147-150`); any content past the context window; no persistent cross-query memory.

---

## 3. Direct comparison against SIGNAL (01)

| Dimension | SIGNAL (01) | WeMM-Video (this repo) |
|---|---|---|
| Selection philosophy | Heuristic-first hard gate, `target_count<=20` before any model (W1) | No heuristic gate; fixed sampling budget (frames/audio) then a single omni model pass |
| Visual signal | 160x96 grayscale <=2 fps for selection (S5); 3-6 frames/window for Qwen (W5) | Up to 128 paired frames at adaptive (much higher) resolution; timestamps explicit |
| Audio use | Whisper transcript only; downmixed; speech filtered conf>=0.8 | **Native audio understanding** (Whisper encoder + Q-Former) incl. music/SFX, not transcript-only |
| Audio-visual relation | Independent; text-only director (W3) | **Time-aligned interleaved AV tokens** into one LLM sequence (genuine early fusion) |
| Reasoning input | Compressed text view <18 KB, never pixels (W3) | Raw (encoded) pixels+audio tokens reach the LLM directly |
| Representation uniformity | Qwen dict vs non-Qwen list mismatch (W2) | Single model family; uniform token layout |
| Persistent evidence | None typed/reusable (W4) | None (no store, no retrieval) |
| Long input | Windowed/chaptered sampling | Token-budget cap + context window; hard drop beyond limit |

**Determination (no superiority claim):** WeMM-Video implements **meaningful native audiovisual understanding** - verified in source: real audio encoder (Whisper+Q-Former), real time-aligned AV token interleaving, and raw AV tokens (not text) reaching the LLM. This **directly removes SIGNAL's W1 (premature heuristic recall), W3 (text-only director), and W5 (sparse-frame) bottlenecks for a single clip**, and its native-audio path is a capability SIGNAL lacks (SIGNAL discards everything but transcript). It does **not** address W2/W4 and introduces its own ceiling: a fixed sampling/context budget with hard drop for long recordings (analogous to W5 at the whole-video scale) and no persistent evidence.

---

## 4. Complementarity with VideoRAG techniques (02)

WeMM-Video and VideoRAG are **complementary, not competing**:
- VideoRAG (02) supplies the **index-first, query-conditioned, persistent, multi-clip** layer (W1/W4) that WeMM-Video lacks - WeMM-Video is a single-pass per-clip omni model with no store/retrieval.
- WeMM-Video supplies the **rich per-clip perception** (native AV, high-res frames, timestamps) that VideoRAG's perception is too weak to provide (VideoRAG = 5 frames/segment + transcript-only audio, its own W5-analog).
- A combined design (NOT specified here, per scope) would plausibly use WeMM-Video-style perception as the *segment understanding* stage feeding a VideoRAG-style index, so selection is deferred and evidence is persistent, while each indexed segment is genuinely audio-visually understood. This is a hypothesis for a later task, not a validated architecture.

---

## 5. Potentially reusable architectural techniques (component-level)

| Technique (source) | Targets SIGNAL | Reuse verdict |
|---|---|---|
| Time-aligned AV token interleaving with explicit timestamp tokens (`wemm_processor.py:201-337`) | W3, W5 | **ADOPT (pattern)** - interleave sampled-frame + audio tokens by timestamp; raises director input from text to AV |
| Native audio encoder path (Whisper log-mel -> Q-Former compression) (`wemm_whisper.py:144-272`) | (new capability) | **ADAPT** - add music/SFX awareness beyond transcript; reuse a local Whisper encoder, keep AMD-open runtime |
| Q-Former query compression of long audio to few tokens (`wemm_whisper.py:261-269`) | W3 context budget | **ADAPT** - compress long audio to bounded tokens instead of dropping |
| Adaptive pixel/frame budget with temporal pairing (`wemm_video_policy.py`) | W5 | **ADAPT** - replace fixed 3-6 frames with budgeted denser sampling |
| mrope-style positions separating visual grid vs 1-D audio (`wemm_processor.py:377-446`) | W2 | **REIMPLEMENT** only if SIGNAL adopts an omni LLM; otherwise N/A |
| Single omni model as whole pipeline | W1 | **REJECT (as drop-in)** - CUDA-hard, large weights, no AMD path; adopt techniques, not the runtime |

---

## 6. Hardware and licensing

**Model variants (README Model Zoo):** 2B, 4B, 9B dense + 35B-A3B MoE. Formats: BF16, FP8 Block128, AWQ W4A16, GGUF Q4_K_M, NVFP4 W4A16. Exact per-variant weight sizes are on the Hub (not downloaded); not verified here.

**Quantization options:** FP8 Block128 (vLLM 0.18, FP8 GPU), AWQ W4A16 (vLLM 0.18), NVFP4 W4A16 (vLLM 0.31 + Marlin, SM120 reference), GGUF Q4_K_M (native CPU/CUDA). (`docs/serving.md:11-17`).

**Licenses:**
- Code: **Apache-2.0** (`LICENSE#L12`, README badge).
- Models: **Apache-2.0** for the WeMM-Video collection as of 2026-11-20 (`LICENSE:7-9`); check each HF card.
- Third-party: vLLM/SGLang overlays Apache-2.0; Q-Former BERT adapted from **Salesforce LAVIS (BSD-3-Clause)** (`THIRD_PARTY_NOTICES.md:7-8`); native uses llama.cpp/ggml/mtmd (`native/THIRD_PARTY_NOTICES.md`). **No NonCommercial clause** (contrast VideoRAG's ImageBind). Commercially usable subject to base-model terms (Qwen, Whisper).

**Runtime dependencies:** Python 3.12, PyTorch 2.10, torchvision 0.25, torchcodec 0.10, transformers 5.2, accelerate, pillow, librosa, soundfile, scipy, FFmpeg; CUDA 12.9 driver for GPU (`README.md:76-88`). Serving builds compile FlashAttention 2 + causal-conv1d wheels (`docs/serving.md:38-42`).

**Target hardware (RX 6800 XT 16 GB, Ryzen 7 5700X, 32 GB RAM, Win+Linux):**
- **Verified:** Only the **native GGUF CPU** path is source-confirmed to build/run without NVIDIA (`native/README.md:6-12`, `--backend cpu`; validation note `docs/serving.md:204` = CPU text-gen smoke test passed). This is the only credible local path on AMD as shipped.
- **CUDA-specific operations / hard blockers:**
  - `native/build.py:14` exposes `--backend {cpu,cuda}` **only** - no ROCm/HIP/Vulkan build option in the provided script.
  - vLLM/SGLang profiles require **CUDA 12.9 + NVIDIA Container Toolkit** and compile **FlashAttention 2 + causal-conv1d** CUDA wheels (`docs/serving.md:19-42`). No AMD/ROCm profile is provided.
  - FP8/NVFP4/AWQ quant paths are NVIDIA-specific (FP8-capable GPU / SM120 Marlin).
- **Theoretical (not verified):** llama.cpp/ggml (pinned in `native/llama.cpp.lock.json`) can be built with ROCm/HIP or Vulkan upstream, so a GGUF Q4_K_M run on the 6800 XT is *plausible* via a hand-built backend - but this repo's build script does not expose it and it was **not** tested. 16 GB VRAM could hold a Q4_K_M 2B/4B comfortably; 9B is tighter; 35B-A3B is not a single-16GB target. vLLM/SGLang GPU serving on AMD is **not** supported by the provided profiles.
- **Conclusion:** On the stated AMD hardware, only **GGUF Q4_K_M via a self-built ROCm/Vulkan llama.cpp** is even theoretically viable; the maintained GPU serving stacks are CUDA-only. Treat AMD GPU acceleration as **unverified / requires work**.

---

## 7. Verified findings vs hypotheses

**Verified (read in source at `53628c0`):**
- Official Tencent repo; Apache-2.0 code+model; LAVIS-BSD Q-Former; llama.cpp native.
- Video: torchcodec/decord/opencv decode, fps=2, paired frames, 128-frame cap, pixel budget, HF-equivalent resize.
- Audio: 16 kHz mono, 30 s segments, Whisper log-mel (80/128), Whisper encoder + unfold + Q-Former + audio_proj.
- Fusion: time-aligned token interleaving + mrope + LLM self-attention; no separate fusion net.
- Long input: token-budget cap + context window (65536 / 73728), hard drop beyond; no memory/retrieval.
- Native build: cpu/cuda only; serving stacks CUDA+FlashAttention.

**Hypotheses (NOT verified - no downloads/execution):**
- Exact per-variant weight sizes and that 2B/4B Q4_K_M fit 16 GB VRAM.
- That a ROCm/Vulkan llama.cpp build actually runs WeMM GGUF on RX 6800 XT.
- Numerical equivalence of overlay encoders to the Hub `trust_remote_code` modeling files (asserted by comments, not diffed).
- Any combined WeMM+VideoRAG architecture (explicitly out of scope).

---

## 8. Component-level recommendations

1. **Perception upgrade candidate (ADAPT):** Adopt WeMM-Video's *time-aligned AV token interleaving + explicit timestamps* and *native-audio (Whisper+Q-Former) path* as the model for SIGNAL's per-window understanding, replacing the 3-6-frame + transcript-only step. Directly attacks W3/W5 and adds music/SFX awareness.
2. **Do not adopt the runtime as-is (REJECT drop-in):** CUDA-only serving, large weights, no AMD profile. If a local omni model is pursued, target **GGUF Q4_K_M via a self-built ROCm/Vulkan llama.cpp**, starting with 2B, and treat GPU-on-AMD as an explicit spike.
3. **Keep index-first layer from 02:** WeMM-Video has no persistent store/retrieval; pair its perception with VideoRAG-style indexing so selection is deferred (W1) and evidence persists (W4).
4. **License posture:** Apache-2.0 code + Apache-2.0 model + BSD-3-Clause Q-Former (LAVIS) + **MIT** llama.cpp/ggml/mtmd (`native/include/third_party/LICENSE.llama.cpp` is MIT; `native/THIRD_PARTY_NOTICES.md` keeps upstream notices) - all commercially usable; cleanest of the surveyed repos (no NonCommercial).
5. **Hardware gate before any build:** confirm a ROCm/Vulkan llama.cpp build on RX 6800 XT; if it fails, WeMM-Video is CPU-only (too slow) for SIGNAL and only its *techniques* (not weights) are reusable.

**Completion-gate answer:** WeMM-Video **does** implement meaningful native audiovisual understanding (verified in source) and its architectural techniques (time-aligned AV interleaving, native-audio Q-Former encoding, dense budgeted sampling) **could reduce SIGNAL's W1/W3/W5 perception bottlenecks**. This is an evidence-backed capability finding, **not** a superiority claim: it has no persistent memory, a fixed context ceiling, and no verified AMD GPU path. Stopping here pending owner approval.