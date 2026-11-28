# Task 6.5 - MOSS-VL Temporal Video Understanding Source-Code Investigation

**Inspected repository:** `https://github.com/OpenMOSS/MOSS-VL`
**Official-identity verification:** Confirmed official. `git remote -v` reports `origin https://github.com/OpenMOSS/MOSS-VL.git`. README names MOSS AI / OpenMOSS / Shanghai Innovation Institute (SII), arXiv 2608.15045, Hugging Face collection `OpenMOSS-Team/moss-vl`. This is the correct official implementation repository.
**Exact inspected revisions:**
- GitHub (runtime/inference/quantization/finetune source): `f17f052e60dac32e6b3ecd21f53d3683df9cc4b0` (shallow clone of default branch).
- Hugging Face checkpoint source (modeling/config/processor, `OpenMOSS-Team/MOSS-VL-Realtime`): `44c06696c7436d8b9f7dd0f21d5042c49218552c` (pinned; individual `.py`/`.json` source files retrieved; **no weights downloaded**).
**Method:** Source retrieval + static inspection only. No model weights downloaded, no dependency installation, no third-party code execution / remote-code execution, no model instantiation, no inference, no training, no production changes. The GitHub repo was cloned read-only into a temp directory; the Hugging Face **source files only** (`modeling_moss_vl.py`, `configuration_moss_vl.py`, `processing_moss_vl.py`, `video_processing_moss_vl.py`, `config.json`, `preprocessor_config.json`, `video_preprocessor_config.json`) were retrieved individually at the pinned revision into a temp directory and read with file tools. Nothing was run. No branch switching was performed in the working tree.
**Comparison baseline:** `research/pipeline_reassessment/01_existing_pipeline_audit.md` (SIGNAL, `90df346`) and `03_wemm_video_source_analysis.md` (WeMM-Video, `53628c0`).

> Scope note: only MOSS-VL was investigated.

---

## 0. Availability verdict

MOSS-VL is a **fully released open-weight model** (Apache-2.0, 11B, three variants) with a substantial **inference / realtime / quantization / finetune source tree on GitHub** plus the **full model source on Hugging Face** (custom-code `trust_remote_code` repo). This is **not** a paper-only or benchmark-only release (contrast Task 6.4 StreamOV).

The GitHub repo contains the runtime/data-path/quantization code; the **core model mathematics live in the HF checkpoint's remote code**, which was retrieved as individual source files at pinned revision `44c0669` (no weights). **All previously-hypothesized internals (XRoPE, cross-attention, timestamp grounding, token compression, realtime memory/eviction) are now source-verified** from `modeling_moss_vl.py` (4724 lines) and the config/processor files. Permalinks below use `https://huggingface.co/OpenMOSS-Team/MOSS-VL-Realtime/blob/44c06696c7436d8b9f7dd0f21d5042c49218552c/<file>#L<n>` (HF) and `https://github.com/OpenMOSS/MOSS-VL/blob/f17f052.../<path>` (GitHub).

---

## 1. Repository layout (relevant parts)

```
MOSS-VL/                              (root; LICENSE = Apache-2.0)
  device_utils.py                     CUDA / Ascend-NPU / CPU abstraction (NO ROCm)
  requirements.txt                    torch 2.8+cu128, flash-attn 2.8.1, transformers 4.57.1, torchcodec 0.7
  requirements-npu.txt                Ascend NPU stack (+ triton-ascend for mrope rotary kernels)
  inference/
    offline/run_inference.py          offline_generate harness (image/video/interleaved)
    realtime/run_online_inference.py  realtime session / online_generate / WebSocket service
    realtime/video_sources.py         timestamped frame sources (file/camera/screen/synthetic)
  finetune/                           SFT (full + LoRA) on HF Trainer
  quantization/                       FP8-Dynamic, NF4, HQQ KV8 PTQ recipes
  third_party/                        sglang, sglang-omni, flash-attention-src, realtime-demo
  README.md                           architecture summary + model zoo
```

Source permalinks (at `f17f052`):
- `inference/realtime/run_online_inference.py` - realtime session, frame queue, silence protocol
- `inference/realtime/video_sources.py` - timestamped incremental frame decoding
- `inference/offline/run_inference.py` - offline video/image path, `cross_attention_implementation` override
- `device_utils.py` - device / attention backend selection
- `quantization/README.md` - FP8 / NF4 / KV8 recipes
- `README.md` - architecture claims (XRoPE, absolute timestamps, cross-attention)

Model source (HF `OpenMOSS-Team/MOSS-VL-Realtime` @ `44c0669`, retrieved as individual files, no weights):
- `modeling_moss_vl.py` (4724 lines) - XRoPE/mrope, cross-attention, vision merger, realtime session
- `configuration_moss_vl.py`, `config.json` - layer map, mrope_section, deepstack, merge sizes
- `processing_moss_vl.py`, `video_processing_moss_vl.py` - frame/timestamp preprocessing
- `preprocessor_config.json`, `video_preprocessor_config.json` - sampling defaults

---

## 2. Actual execution flow

```mermaid
flowchart TD
  SRC[Video file / camera / screen / JSONL timestamps] --> DEC[video_sources: torchcodec VideoDecoder]
  DEC --> TS[per-frame VideoFrame image,timestamp=PTS seconds,index]
  TS --> PACE[pace_frames: replay vs monotonic clock at playback_speed]
  PACE --> Q[input_queue / session frame_queue_size=256 drop-oldest]

  Q --> RT[model.create_realtime_session / online_generate]
  RT --> ENC[vision encoder -> visual tokens -- IN CHECKPOINT, not in repo]
  TS -. absolute timestamp special tokens .-> RT
  ENC --> XATT[cross-attention into LLM -- IN CHECKPOINT]
  XATT --> LM[Qwen-based LM -> text + control tokens]
  LM --> SIL{contains < silence token ?}
  SIL -->|yes| WAIT[stay silent, keep perceiving]
  SIL -->|no| OUT[stream response text]

  OFF[offline: run_inference.py] --> OQ[offline_generate queue]
  OQ --> RT
```

### 2.1 Frame sampling and representation (verified in repo)
- Sources: `iter_video_file` (torchcodec `VideoDecoder.get_frames_played_at`), `iter_video_timestamps` (explicit non-decreasing timestamps), `iter_camera_frames` (OpenCV V4L2), `iter_screen_frames` (mss), `iter_synthetic_frames` (`video_sources.py:41-327`).
- Sampling: `sample_fps` (default 1.0) with `frame_count = ceil(duration*sample_fps)` capped by `max_frames` (default 256) (`video_sources.py:82-89`, `run_online_inference.py:164`).
- Representation: each frame is a `VideoFrame(image: PIL.Image, timestamp: float, index: int)` (`video_sources.py:14-18`). Timestamp = decoder PTS seconds (`video_sources.py:97-112`).
- Offline video uses a `<|video|>` placeholder (`VIDEO_PLACEHOLDER`, `run_inference.py:61`) expanded per segment; default `"max_frames": 256` (`run_inference.py:43`).

### 2.2 Temporal encoding / timestamps (VERIFIED in HF source `44c0669`)
- **Interleaved 3D XRoPE / MRoPE (verified):** `MossVLTextRotaryEmbedding` builds 3D rotary frequencies over `position_ids` of shape `(3, B, L)` and `apply_interleaved_mrope` (`modeling_moss_vl.py:460-475`) reorganizes the chunked `[TTT…HHH…WWW]` frequency layout into an interleaved `[THTHWHTHW…]` layout using `mrope_section` (config `[24,20,20]`, `config.json:44-52`), `rope_theta=5000000`, `max_position_embeddings=262144` (256K). `mrope_interleaved: true`. This is the "XRoPE" from the README, confirmed in code.
- **Vision token 3D positions (verified):** `compute_vision_position_ids` (`:1703-1809+`) assigns each frame's merged grid a top-left `(t,t,t)` increasing to bottom-right `(t, t+eh-1, t+ew-1)`, then a **separator token** at `max(t+eh, t+ew)` that advances the temporal coordinate; the next text token resumes at `sep+1`. So the **temporal axis `t` is a monotonic counter advanced per frame/segment**, and the frame's absolute time enters via the stream ordering + per-frame timestamp carried by the harness (the model code consumes ordered frames; the wall-clock `timestamp` is enforced non-decreasing by the session, `:2394-2399`).
- **Incremental realtime positions (verified):** `_compute_realtime_mrope_for_segment` (`:2914-3012`) reproduces the offline position logic incrementally so mid-decode frame insertion does not use the offline `rope_deltas` fast path; it emits per-frame `(3, eh*ew+1)` vision positions (grid + separator) and advances `cur_pos`.
- **Text positions (verified):** `compute_position_ids` (`:1610-1701`) uses a 1D counter with `rope_deltas` for decode; image tokens reuse the current counter.
- **Motion + consecutive events jointly:** not a separate module; motion is represented implicitly through the ordered 3D-positioned frame grids + cross-attention (no explicit optical-flow/temporal-conv). The "pacing/duration/motion dynamics" claim (`README.md:52`) is an emergent property of the architecture, not a dedicated algorithm - **verified absence of a separate motion module**.

### 2.3 Continuous / incremental ingestion (VERIFIED in repo + checkpoint)
- Repo: `run_online_inference.py` producer thread (`feed_frames`) pushes `{"frame": image, "timestamp": ts}` into an `input_queue`; model thread runs `model.online_generate`; `frame_queue_size` default 256, **drop-oldest** (`:461-547`, `:477-482`).
- Checkpoint: `MossVLRealtimeSession` (`modeling_moss_vl.py:2193-2480`) owns a `queue.Queue(maxsize=frame_queue_size)` (`:2225`); `push_frame` (`:2375-2420`) enforces **non-decreasing timestamps** (`:2394-2399`) and on `queue.Full` **drops oldest** until the new frame fits (`:2409-2420`), returning whether a frame was dropped. `_real_time_generate` consumes the frame queue and inserts new frames **mid-decode** (`prepare_inputs_for_real_time_generation` keeps vision inputs during decode, `:3074-3081`).
- Genuine **streaming**: perception and generation run in parallel; the model emits `<|silence|>` to abstain per step (`:2266-2271`, repo `:39-44`).

### 2.4 Memory / context-window management (VERIFIED in checkpoint)
- **Bounded frame queue + drop-oldest** is the explicit memory bound (`:2225`, `:2409-2420`).
- **Unbounded cross-attention KV cache growth within 256K context:** cross-attention layers read from `past_key_values` and append new vision K/V (`MossVLTextCrossAttention.forward` `:668-679`); there is **no eviction/compression of the KV cache in the model code** - the only bound is `max_position_embeddings=262144` and the drop-oldest frame queue. "Wake-up after silence / text-history restoration across context limits" (`inference/realtime/README.md:25`) is a session-level behavior; no explicit memory-compression algorithm exists in the retrieved source. **Verified: memory = growing cross-attn KV cache + bounded incoming frame queue, no semantic compression.**

### 2.5 Supplying accumulated temporal info to the LM (VERIFIED)
- **Cross-attention fusion (verified):** `MossVLTextCrossAttention` (`:604-706`) takes **Q from text hidden states**, **K/V from vision `cross_attention_states`** (`:643-665`), `is_causal=False`. Cross-attention is injected at **12 of 48 text layers** (`cross_attention_layers=[2,6,10,…,46]`, `config.json:17-30`) via `MossVLCrossAttentionDecoderLayer` (`:778-843`), which applies **tanh-scalar gates** (`cross_attn_attn_gate`, `cross_attn_mlp_gate`, init 0, `:794-795,832,841`) so the vision contribution starts at zero and is learned. New vision K/V are appended to the per-layer cache; cached keys already carry vision RoPE (`:661-665`). This is the "decoupled cross-attention" from the README, confirmed.
- Text and vision tokens are **not** concatenated into one sequence; vision is a separate K/V stream consumed by cross-attention. The LM is Qwen3-style (`MossVLTextSelfAttention`, RoPE + RMSNorm + SwiGLU MLP).

---

## 3. Information retained vs discarded

**Verified (source):**
- Retained: every sampled frame's pixels + exact PTS timestamp, streamed in order; all frames within `frame_queue_size` and `max_frames`; cross-attention KV cache accumulates vision K/V across the session up to the 256K context.
- Token compression (verified): `MossVLVisionPatchMerger` (`modeling_moss_vl.py:221-261`) merges `spatial_merge_size=2` (4 patches -> 1, `config.json:77`) and concatenates **deepstack** multi-layer visual features (`deepstack_visual_indexes=[8,16,24]`, `config.json:61-65`; `num_deepstack_features` `:920-921`), then projects to `out_hidden_size=4096` (`config.json:75`). `temporal_patch_size=1` (`config.json:78`) -> **no temporal frame merging**; each frame is an independent grid, temporal structure carried by 3D positions.
- Discarded: frames beyond `max_frames` (256); oldest frames on queue overflow (drop-oldest, `:2409-2420`); frames not selected by `sample_fps` (default 1.0). No semantic compression/eviction of the KV cache in source - the only long-context bound is `max_position_embeddings=262144` plus the frame queue.

**No longer hypothesis:** token compression = spatial-merge-4x + deepstack; memory = growing cross-attn KV + bounded frame queue; no learned memory-compression module exists in the retrieved source.

---

## 4. Direct comparison against SIGNAL (01) and WeMM-Video (03)

| Dimension | SIGNAL (01) | WeMM-Video (03) | MOSS-VL (verified) |
|---|---|---|---|
| Selection philosophy | Heuristic-first hard gate, `target_count<=20` before model (W1) | Fixed sampling budget, single omni pass | **No heuristic gate; continuous per-frame streaming** with model-decided response/silence |
| Temporal model | Windowed 3-6 frames (W5); text-only director (W3) | Time-aligned AV token interleaving, bounded context | **Interleaved 3D XRoPE (t,h,w) + per-frame separator advancing temporal axis** (verified `:460-475,1703-1809,2914-3012`) |
| Motion/events | Heuristic motion score (W1) | Implicit in AV tokens | **Implicit** in ordered 3D-positioned frame grids + cross-attn; no explicit motion module (verified) |
| Proactivity | Offline (watch-then-answer) | Offline single pass | **Online, interruptible, proactive `<|silence|>`** (verified session `:2193-2480`) |
| Long input | Chaptered sampling | Token-budget cap, hard drop | 256K context + bounded drop-oldest frame queue; **no KV eviction in source** |
| Persistent memory | None typed (W4) | None | Persistent realtime session; memory = growing cross-attn KV + bounded frame queue (verified, no compression) |
| Fusion | Text-only director | Early token interleave into LLM | **Tanh-gated cross-attention at 12/48 layers** (verified `:604-706,778-843`; `config.json:17-30`) |

**Determination (no measured-superiority claim):** MOSS-VL's verified contribution is a **genuinely distinct architecture**, not a sparse-frame variation: (1) **interleaved 3D XRoPE** giving patch/moment-level (t,h,w) grounding; (2) **tanh-gated cross-attention** at 12/48 layers decoupling vision encoding from the LM (vision K/V cached separately, not concatenated); (3) **realtime streaming** with a bounded drop-oldest frame queue and model-driven `<|silence|>` proactivity; (4) **deepstack + 4x spatial-merge** token compression with `temporal_patch_size=1` (no frame merging). These are source-verified. The memory model is bounded (frame queue + 256K context) with **no learned compression/eviction** - so it does not by itself solve SIGNAL's W4 (persistent typed evidence); its value is the streaming/perception architecture, not long-term memory. No static-source basis for measured superiority.

---

## 5. Potentially reusable architectural techniques (component-level)

| Technique (source) | Targets SIGNAL | Reuse verdict |
|---|---|---|
| Timestamped incremental frame source (`VideoFrame`, `iter_video_file/timestamps`, PTS) (`video_sources.py`) | W5 sparse sampling; W3 text-only | **ADOPT (pattern)** - stream frames with exact PTS timestamps; cheap, model-agnostic |
| Bounded drop-oldest frame queue + producer/consumer streaming (`run_online_inference.py:461-547`) | W1 premature gate; offline-only | **ADOPT (pattern)** - replaces one-shot heuristic selection with continuous bounded buffering |
| Proactive-silence protocol (`<|silence|>` control token, decide-per-frame) (`run_online_inference.py:39-50,403-420`) | W1; director text-only | **ADAPT** - let the model abstain per step instead of a fixed heuristic threshold |
| Realtime session API shape (`create_realtime_session`/`push_frame`/`push_prompt`/`online_generate`; `modeling_moss_vl.py:2193-2480`) | W4 no persistent state | **ADAPT (interface)** - session object as persistent temporal state holder |
| Interleaved 3D XRoPE (t,h,w) position scheme (`modeling_moss_vl.py:460-475,1703-1809,2914-3012`) | W3/W5 | **ADAPT (pattern)** - reimplementable; gives patch/moment grounding; no MOSS weights needed |
| Tanh-gated cross-attention at sparse layers (`:604-706,778-843`; `config.json:17-30`) | W3 text-only director | **INVESTIGATE** - architectural pattern reusable, but coupled to the 11B model + CUDA/flash-attn; not a drop-in |
| Deepstack + 4x spatial-merge token compression (`:221-261`; `config.json:61-78`) | W5 token budget | **ADAPT (pattern)** - multi-layer visual feature merge; `temporal_patch_size=1` keeps frames distinct |
| FP8/NF4/KV8 PTQ recipes (`quantization/`) | deployment | **ADAPT with substitution** - recipes are CUDA-oriented; need AMD equivalents |

---

## 6. Hardware and licensing limitations

**Licensing:**
- Code + models: **Apache-2.0** (`LICENSE`, README badge). Commercially usable.
- Bundled `third_party/` (sglang, sglang-omni, flash-attention-src, realtime-demo) carry their own upstream licenses (flash-attention derived, retained attribution per `README.md:164-173`). Base LLM is Qwen (Apache-2.0 family); infra Megatron-LM (NVIDIA license) for training only.

**Model variants / quantization (README + quantization/):**
- 11B params, 256K context; Realtime / Instruct-0708 / Base-0708 (+ 0408 previous gen).
- Quantized: **FP8-Dynamic W8A8** (llmcompressor), **NF4 W4 Keep-4** (bitsandbytes, first/last layers BF16), **HQQ INT8 KV cache**; 24 GB single-NVIDIA-GPU checkpoints (`quantization/README.md:1-20`, `README.md:65`).

**Runtime dependencies:** torch 2.8+cu128, torchvision 0.23+cu128, transformers 4.57.1, flash-attn 2.8.1, torchcodec 0.7, accelerate, einops (`requirements.txt`). NPU variant uses torch 2.8+cpu + torch-npu + triton-ascend (`requirements-npu.txt`). Realtime serving uses SGLang-Omni; offline uses HF Transformers.

**AMD deployment (RX 6800 XT, 16 GB, Ryzen 7 5700X, 32 GB RAM, Win+Linux):**
- **Verified blockers:** `device_utils.py` supports only **CUDA / Ascend-NPU / CPU** - **no ROCm/HIP branch** (`device_utils.py:20-37,63-98`); default CUDA attention is `flash_attention_2`, NPU falls back to `eager` (`:63-80`). A repo-wide search for `rocm|hip|amd|radeon` in non-`third_party` source returns **0 matches**. FP8 needs Hopper/Ada-class NVIDIA; bitsandbytes NF4 and flash-attn are CUDA-first. `requirements.txt` pins `+cu128` wheels.
- **Theoretical / unverified:** CPU path exists (`get_device_type` -> "cpu", eager attention) but an 11B model on CPU is impractical; no ROCm build is provided. AMD GPU acceleration would require substituting flash-attn/FP8/bitsandbytes with ROCm-capable equivalents and a ROCm torch build - **not provided, not tested**.
- **Verified feasible:** none for GPU on AMD. Only CPU (impractical for 11B) is source-supported.

---

## 7. Verified findings vs hypotheses

**Verified (read in source):**
- GitHub `f17f052`: official OpenMOSS repo; Apache-2.0; 11B / 256K; Realtime/Instruct/Base variants; inference/realtime/quantization/finetune source; device CUDA/NPU/CPU only (no ROCm); FP8/NF4/KV8 CUDA-oriented.
- HF `44c0669` (`modeling_moss_vl.py`, `config.json`, `video_preprocessor_config.json`):
  - **XRoPE = interleaved 3D MRoPE** over `(3,B,L)` position_ids, `mrope_section=[24,20,20]`, `rope_theta=5e6`, 256K ctx (`:434-495`, `config.json:44-53`).
  - **Vision 3D positions**: per-frame grid `(t, t+eh-1, t+ew-1)` + separator advancing temporal axis (`:1703-1809`); incremental realtime variant (`:2914-3012`).
  - **Cross-attention**: text Q × vision K/V, `is_causal=False`, 12/48 layers, **tanh scalar gates** init 0 (`:604-706,778-843`; `config.json:17-30`).
  - **Token compression**: spatial_merge 2 (4x) + deepstack `[8,16,24]` features → 4096 (`:221-261`; `config.json:61-78`); `temporal_patch_size=1` (no frame merge).
  - **Memory**: bounded drop-oldest frame queue (`:2225,2375-2420`) + growing cross-attn KV cache; **no KV eviction/compression in source**; 256K cap.
  - **Realtime**: `MossVLRealtimeSession` + `_real_time_generate` with mid-decode frame insertion (`:2193-2480,3014-3086`); `<|silence|>` proactive token.
  - Video sampling: `video_fps=1.0`, `min_frames=1`, `max_frames=256`, patch 16, longest_edge 16777216 (`video_preprocessor_config.json`).

**Hypotheses (NOT source-verifiable here):**
- Any **measured** temporal-understanding / benchmark superiority (no execution).
- Behavior of `third_party/` SGLang-Omni / flash-attention-src kernels (not inspected; upstream-derived).
- Real AMD GPU feasibility (no ROCm path; substitution untested).

---

## 8. Component-level recommendations

1. **Adopt the streaming runtime pattern (high value, low risk):** MOSS-VL's verified `VideoFrame(image,timestamp,index)` + bounded drop-oldest queue (`modeling_moss_vl.py:2375-2420`) + producer/consumer streaming is a clean, model-agnostic template for SIGNAL to replace its offline heuristic gate (W1) and sparse windowing (W5) with continuous timestamped ingestion. Reimplement on SIGNAL's own AMD-capable stack; no MOSS weights needed.
2. **Adapt the proactive-silence / decide-per-step interface (W1/W3):** a `<|silence|>`-style abstain token lets the reasoning model decide when evidence is sufficient instead of a fixed weighted threshold. Interface pattern only.
3. **Adapt interleaved 3D XRoPE (t,h,w) + per-frame separator (W3/W5):** source-verified and reimplementable without MOSS weights; gives patch/moment-level temporal grounding. Higher effort than (1)/(2) but self-contained math.
4. **Investigate tanh-gated cross-attention (deferred):** the 12/48-layer decoupled vision-K/V design (`:604-706,778-843`) is architecturally reusable but coupled to the 11B model + CUDA/flash-attn; treat as a later spike contingent on an AMD-viable port. Do not assume AMD feasibility.
5. **Note the memory limitation (W4 not solved):** MOSS-VL has **no learned memory compression/eviction** - only a bounded frame queue + 256K context. It does not provide a persistent typed evidence store; pair with a VideoRAG-style index (02) if long-term memory is needed.
6. **Quantization recipes are CUDA-first (REJECT as-is on AMD):** FP8/NF4/KV8 assume NVIDIA; substitute ROCm equivalents if ever needed.
7. **License is clean (Apache-2.0)** - the most permissive of the surveyed video models; no NonCommercial.

**Completion-gate answer:** MOSS-VL's actual implementation (verified from HF source at `44c0669` + GitHub runtime at `f17f052`) provides **meaningful temporal-understanding techniques beyond sparse-frame processing**: interleaved 3D XRoPE grounding, tanh-gated cross-attention fusion at sparse layers, deepstack token compression with `temporal_patch_size=1`, and a realtime streaming + proactive-silence architecture with a bounded drop-oldest queue. These are **genuinely distinct** from SIGNAL's offline heuristic gate and WeMM-Video's single-pass bounded context. Its memory is bounded (no learned compression/eviction), so it does not solve W4 alone. No measured superiority is claimed from static inspection. Stopping here pending owner approval.

### Appendix: exact inspected facts
- GitHub revision: `f17f052e60dac32e6b3ecd21f53d3683df9cc4b0`. HF revision: `44c06696c7436d8b9f7dd0f21d5042c49218552c` (`OpenMOSS-Team/MOSS-VL-Realtime`; source files only, no weights).
- GitHub non-`third_party` Python: `device_utils.py`, `inference/offline/run_inference.py`, `inference/realtime/{run_online_inference,video_sources}.py`, `finetune/{train,arguments,data}.py`, `quantization/*.py`, tests.
- HF source files retrieved: `modeling_moss_vl.py` (4724 lines), `configuration_moss_vl.py`, `processing_moss_vl.py`, `video_processing_moss_vl.py`, `config.json`, `preprocessor_config.json`, `video_preprocessor_config.json`.
- Key HF lines: `:221-261` PatchMerger(deepstack+4x merge), `:434-495` TextRotaryEmbedding+interleaved mrope, `:460-475` apply_interleaved_mrope, `:604-706` TextCrossAttention, `:778-843` CrossAttentionDecoderLayer(tanh gates), `:1610-1701` compute_position_ids, `:1703-1809` compute_vision_position_ids, `:2193-2480` RealtimeSession(drop-oldest `:2409-2420`), `:2914-3012` realtime mrope, `:3014-3086` realtime prepare_inputs (mid-decode frames).
- Key config: `cross_attention_layers=[2,6,10,14,18,22,26,30,34,38,42,46]`, `mrope_section=[24,20,20]`, `rope_theta=5000000`, `max_position_embeddings=262144`, `deepstack_visual_indexes=[8,16,24]`, `spatial_merge_size=2`, `temporal_patch_size=1`, `video_fps=1.0`, `max_frames=256`.
- GitHub key lines: `video_sources.py:14-18,41-116`; `run_online_inference.py:39-50,164,461-547,477-482`; `run_inference.py:61,110-123`; `device_utils.py:20-37,63-98` (CUDA/NPU/CPU only).
- AMD/ROCm search (non-`third_party`): 0 matches.