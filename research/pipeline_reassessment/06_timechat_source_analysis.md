# Task 6.6 - TimeChat Temporal Video Understanding Source-Code Investigation

**Inspected repository:** `https://github.com/RenShuhuai-Andy/TimeChat`
**Official-identity verification:** Confirmed official. `git remote -v` reports `origin https://github.com/RenShuhuai-Andy/TimeChat.git`. README names Shuhuai Ren, Linli Yao, Shicheng Li, Xu Sun, Lu Hou (LANCO @ Peking University), arXiv 2312.02051, Hugging Face checkpoint `ShuhuaiRen/TimeChat-7b`, dataset `ShuhuaiRen/TimeIT`. This is the correct official implementation repository.
**Exact inspected revisions:**
- GitHub (full runtime/model/train/eval source): `c60b332b38a6327b976ebcee363c938ca95b610d` (shallow clone of default branch).
- Hugging Face checkpoint (`ShuhuaiRen/TimeChat-7b`): `e12f42c6c9bd114525e99b2d5b1903d86ea3ce43` (pinned; file list retrieved via HF API; repo contains only `README.md` + `timechat_7b.pth` weights — **no source/config files on HF, no weights downloaded**).
**Method:** Source retrieval + static inspection only. No model weights downloaded, no dependency installation, no third-party/remote-code execution, no model instantiation, no inference, no training, no production changes. The GitHub repo was cloned read-only into a temp directory and read with file tools. The HF revision was pinned via the public API and its file list inspected; **no `.pth` weights were downloaded**. Nothing was run. No branch switching was performed in the working tree.
**Comparison baseline:** `research/pipeline_reassessment/01_existing_pipeline_audit.md` (SIGNAL, `90df346`), `03_wemm_video_source_analysis.md` (WeMM-Video, `53628c0`), and `05_moss_vl_source_analysis.md` (MOSS-VL, `801be14`).

> Scope note: only TimeChat was investigated. TimeChat-Online (a separate streaming follow-up repo, `yaolinli/TimeChat-Online`, arXiv 2504.17343) was **not** inspected; this document covers the original TimeChat-7B only.

---

## 0. Availability verdict

TimeChat is a **fully released open-weight research model** (code BSD-3-Clause; model terms **non-commercial research preview only**) with a complete training + evaluation + inference source tree on GitHub and a single instruct-tuned checkpoint on Hugging Face. This is **not** paper-only or benchmark-only (contrast Task 6.4 StreamOV).

All model mathematics live in the GitHub tree (`timechat/models/timechat.py`, 601 lines, plus `Qformer.py`, `blip2.py`, `eva_vit.py`, `modeling_llama.py`). The HF repo holds **weights only** (`timechat_7b.pth`, which the README states stores *only* learnable parameters: positional-embedding layers, time-aware frame encoder, sliding video Q-Former, linear projection, LoRA). **All internals below are source-verified** from the GitHub revision `c60b332`. Permalinks use `https://github.com/RenShuhuai-Andy/TimeChat/blob/c60b332b38a6327b976ebcee363c938ca95b610d/<path>#L<n>`.

---

## 1. Repository layout (relevant parts)

```
TimeChat/                              (root; LICENSE = BSD-3-Clause; README = non-commercial)
  timechat/
    models/
      timechat.py                      CORE: TimeChat(Blip2Base) — timestamp-aware encoder + sliding video Q-Former
      Qformer.py                       BertLMHeadModel w/ cross-attention (query_length, add_cross_attention)
      blip2.py / eva_vit.py            frozen EVA ViT-g + image Q-Former (InstructBLIP)
      modeling_llama.py                LLaMA-2-7B causal LM (frozen + LoRA)
    processors/video_processor.py      load_video() — uniform/headtail/rand sampling + timestamp msg builder
    conversation/conversation_video.py Chat wrapper — upload_video_without_audio (timestamp text injection)
    datasets/datasets/video_instruct_dataset.py  training data path (same timestamp injection)
    configs/models/timechat.yaml       model defaults
  eval_configs/timechat.yaml           eval defaults (window_size=32, stride=32, max_frame_pos=96, qformer_text_input=True)
  prompts/                             tvg/dvc/vhd description + post_check prompts (output-format templates)
  utils/format_tvg.py / format_dvc.py / format_vhd.py  REGEX timestamp parsers (output → (start,end))
  evaluate.py                          batch eval harness (dvc/tvg/vhd); optional ASR text injection
  train.py / train_configs/            stage-2 finetune (TimeIT-104K + Valley-73K)
  environment.yml                      torch 1.12.1+cu113, cudatoolkit 11.3.1, decord, CUDA-only
  LICENSE / LICENSE_Lavis.md / LICENSE_Minigpt4.md   BSD-3 (LANCO / Salesforce / Deyao Zhu)
```

---

## 2. End-to-end data flow (source-verified)

1. **Frame sampling** — `load_video()` (`video_processor.py:36-79`) uses `decord.VideoReader`, samples `n_frms` (default 96 in eval) uniformly, resizes to 224×224, returns `(C,T,H,W)` tensor **and** a timestamp string:
   `msg = f"The video contains {len(indices)} frames sampled at {sec} seconds. "` where `sec = ", ".join(round(f/fps,1) for f in indices)` (`:75-79`). The per-frame wall-clock seconds are computed from `vr.get_avg_fps()`.
2. **Timestamp text expansion** — `upload_video_without_audio` (`conversation_video.py:237-274`) splits `msg` on `'at'`, builds per-frame strings `"This frame is sampled at {t} second."` (`:255-257`), tokenizes with `max_length=32, truncation=True` (`:258-264`). The same `msg` is also appended to the LLM prompt as text: `"<Video><ImageHere></Video> " + msg` (`:273`). Training path is identical (`video_instruct_dataset.py:130-140, 238`).
3. **Timestamp-aware frame encoder** — `encode_videoQformer_visual(image, timestamp)` (`timechat.py:261-350`):
   - EVA ViT-g (frozen) → `image_embeds` `(b·t, q, h)` (`:269`).
   - **Image Q-Former** (frozen InstructBLIP, 32 query tokens) cross-attends to frame embeds. When `qformer_text_input=True`, the **timestamp text tokens are concatenated with the query tokens** and fed as `input_ids` with `query_embeds` (`:276-287`); the Q-Former BertEncoder concatenates `query_embeds` + token embeddings (`Qformer.py:102-105`) and cross-attends every other layer (`cross_attention_freq=1`, `Qformer.py:388-392`).
   - **Learned frame-index embedding** — `video_frame_position_embedding = nn.Embedding(max_frame_pos=96, hidden)` (`:222`); `position_ids = arange(time_length)` → added to per-frame Q-Former hidden states (`:297-304`). This is a **frame-INDEX** embedding (0..T-1), **not** a timestamp embedding.
4. **Sliding video Q-Former** (`:306-349`):
   - If `window_size<=0`: all frames flattened `b (t q) h` → one video Q-Former pass → 32 tokens.
   - Else (`window_size=32, stride=32` in eval): loop `for i in range(0, time_length, stride)`, take `frame_hidden_state[:, i:i+window_size]`, run video Q-Former per clip → 32 tokens/clip, **concatenate** across clips (`:348-349`). Token count = `num_video_query_token * ceil(T/stride)` = `32 * ceil(T/32)` → **variable length by duration**.
5. **Projection + LLM** — `llama_proj` (frozen linear) maps Q-Former hidden → LLaMA-2 hidden (`:189-191, 323`); video tokens spliced into the prompt at `<ImageHere>` (`:410-438`); LLaMA-2-7B (frozen) + LoRA (r=32, q/k/v/o, `peft`) generates text (`:173-186`). `max_txt_len=2048` with linear RoPE scaling ×2.0 if exceeded (`:148-158`).
6. **Timestamp output** — the LLM emits timestamps **as plain text** (e.g. `"24.3 - 30.4 seconds"`, per `prompts/tvg_description.txt`). `evaluate.py` parses them with **regex** (`utils/format_tvg.py:extract_time`, patterns `(\d+\.*\d*)\s*-\s*(\d+\.*\d*)`, plus HH:MM:SS fallback). An optional `post_check` prompt (`prompts/*_post_check.txt`) re-prompts the model to fix format (`evaluate.py:322-326`).

---

## 3. Temporal encoding — what is grounded where

| Signal | Where it lives | Grounded in visual rep? |
|---|---|---|
| Frame **index** (0..T-1) | `video_frame_position_embedding` added to per-frame Q-Former hidden states (`timechat.py:297-304`) | **Yes (visual side)** — but it is an ordinal index, not wall-clock time |
| Frame **timestamp** (seconds) | Text tokens `"This frame is sampled at {t} second."` → image Q-Former text cross-attention (`conversation_video.py:255-264`, `timechat.py:276-287`) **and** appended to LLM prompt text (`conversation_video.py:273`) | **No — language tokens** |
| Event **start/end** (output) | Generated text, regex-parsed (`utils/format_tvg.py`) | **No — language tokens** |

**Conclusion:** TimeChat's temporal grounding is **predominantly in the language domain**. The only visually-grounded temporal signal is a learned **frame-index** embedding; the actual wall-clock timestamps enter and exit as **text**. The model learns (via TimeIT instruction tuning) to associate the frame-index-embedded visual tokens with the timestamp text so it can emit plausible start/end seconds. This is a **soft, learned text-to-index association**, not a hard geometric grounding of time in the visual representation. (Contrast MOSS-VL §3, which grounds time in **visual token positions** via 3D XRoPE/MRoPE.)

---

## 4. Token compression & long-video handling

- **Two-stage Q-Former compression:** per-frame image Q-Former (32 tokens/frame, frozen) → per-clip video Q-Former (32 tokens per 32-frame clip). For 96 frames: 96×32 = 3072 frame tokens → 3 clips × 32 = **96 video tokens** (≈32× reduction). Compression ratio is fixed per clip; total tokens scale **linearly** with `ceil(T/stride)`.
- **Sliding window = the long-video mechanism:** `window_size=32, stride=32` (`eval_configs/timechat.yaml:26-27`). Non-overlapping 32-frame clips; **no cross-window attention** (each clip is an independent video Q-Former pass; results concatenated). There is **no TimeChat-specific learned KV compression, no memory module, and no streaming/eviction mechanism**. Standard transformer `past_key_value` caching for autoregressive generation is present in `Qformer.py` and `modeling_llama.py` (inherited from Hugging Face), and a contrastive `_dequeue_and_enqueue` queue exists in `base_model.py` (MoCo-style, unrelated to streaming); none of these is TimeChat-specific compression or streaming. (Contrast MOSS-VL §4 realtime bounded drop-oldest queue + `<|silence|>`; TimeChat-Online is a separate repo, out of scope.)
- **Frame-index embedding** is added **before** windowing, so each frame retains its global index across clip boundaries.
- **Timestamps retained in full** as a text list in the prompt (all sampled seconds), independent of visual token compression.
- **Audio:** base TimeChat is **vision-only**. ASR is optional **text** injected at eval time (`evaluate.py:292-314`, max 15 ASR lines, `"{start} - {end} seconds, {caption}"`). No audio encoder in the base model. (Contrast WeMM-Video §2 early audio+video Q-Former fusion.)

**Retained / compressed / discarded:**
- *Retained (visual):* per-clip 32 Q-Former tokens (compressed summary of 32 frames), concatenated across clips; global frame-index embedding.
- *Retained (text):* full per-frame timestamp list; optional ASR text; user query.
- *Compressed:* 32 frames → 32 tokens per clip (heavy); no per-frame visual detail survives the Q-Former bottleneck.
- *Discarded:* cross-clip fine-grained visual correspondence (no cross-window attention); raw pixel/audio (no audio encoder); any explicit geometric time coordinate in visual space.

---

## 5. Comparison to SIGNAL (01), WeMM-Video (03), MOSS-VL (05)

| Dimension | SIGNAL (01) | WeMM-Video (03) | MOSS-VL (05) | **TimeChat (06)** |
|---|---|---|---|---|
| Time grounding | heuristic recall gate (W1) | time-aligned AV token interleave (early fusion) | **visual** 3D XRoPE/MRoPE (theta 5e6, 256K) | **language** text timestamps + frame-index embed |
| Compression | fixed low-res caps (W5) | fps=2 paired frames ≤128, Q-Former | deepstack + 4× spatial-merge (temporal_patch_size=1) | two-stage Q-Former, 32 tok/32-frame clip |
| Streaming/memory | none | none | realtime bounded queue + `<|silence|>` | **none** (offline/batch; Online is separate repo) |
| Audio | n/a | **yes (Whisper+Q-Former)** | no (vision) | no (ASR text optional) |
| Output time | n/a | text | text/visual | **text, regex-parsed** |
| License | (internal) | Apache-2.0 + BSD/MIT | Apache-2.0 | **BSD-3 code + non-commercial model** |

**Distinct TimeChat techniques vs the others:**
1. **Dual timestamp injection** — frame-**index** embedding (visual) **plus** timestamp **text** cross-attended in the Q-Former and repeated in the prompt. Neither WeMM nor MOSS-VL does the text-timestamp-in-Q-Former trick; MOSS-VL grounds time geometrically instead.
2. **Sliding-window Q-Former with stride** producing a **duration-proportional variable token budget** (`32·ceil(T/stride)`), with **no cross-window attention** — simpler than MOSS-VL's deepstack and different from WeMM's fixed fps cap.
3. **Regex output parsing + post_check re-prompt** as a cheap format-enforcement loop for start/end seconds.

**Relationship to SIGNAL weaknesses (01):** TimeChat's variable token budget + explicit timestamp text are **directly relevant to W5 (fixed low-res caps)** and **W1 (recall gate)** — a duration-scaled budget and in-prompt timestamps are cheap, architecture-light ideas. However, TimeChat's **soft language-domain grounding does not solve W4** (no persistent typed evidence); it is arguably a *weaker* grounding than MOSS-VL's visual 3D XRoPE for precise boundaries.

---

## 6. Feasibility on SIGNAL's target (RX 6800 XT / AMD)

- **Code license:** BSD-3-Clause (LANCO @ PKU); bundled LAVIS (BSD-3 Salesforce) and MiniGPT-4 (BSD-3 Deyao Zhu). **Model terms: non-commercial research preview only** (README "Term of Use"). The HF checkpoint stores only learnable params but **requires** LLaMA-2-7B (Meta custom license), EVA ViT-g, InstructBLIP Q-Former, and Video-LLaMA-2-7B-Finetuned as bases.
- **Dependencies:** `environment.yml` pins `cudatoolkit=11.3.1`, `torch 1.12.1+cu113`, `decord`, `ffmpeg 4.3` — **CUDA-only, no ROCm path**. `decord` + the cu113 build are hard AMD blockers on RX 6800 XT without a major port (ROCm torch + decord alternative + Q-Former/LoRA re-validation).
- **Weight:** heavy — EVA ViT-g (~1B) + LLaMA-2-7B + multiple frozen bases + TimeChat delta. Not runnable on the AMD box as-is.
- **Verdict:** **Not feasible to run TimeChat itself** on the target hardware under the no-install/no-weights constraints. The **techniques** (sliding-window variable token budget, dual index+text timestamp injection, regex+post_check output loop) are **reusable in SIGNAL's own pipeline without the model** — but as **theoretical, source-derived** ideas, **not measured** superiority. No benchmark was run; no claim of accuracy improvement is made.

---

## 7. Reusable techniques for SIGNAL (theoretical, source-derived — NOT measured)

1. **Duration-scaled variable token budget** (`32·ceil(T/stride)`) via sliding-window Q-Former — a concrete alternative to W5's fixed caps; budget grows with duration instead of clamping.
2. **Dual timestamp injection** — add a learned **frame-index** embedding to visual tokens **and** inject per-frame timestamp **text** into the prompt (and optionally cross-attended). Cheap, no new params beyond one `nn.Embedding`.
3. **Two-stage Q-Former compression** (per-frame → per-clip) for extreme, tunable compression with a fixed per-clip token count.
4. **Regex + post_check output loop** for enforcing `start - end seconds` formatting at inference (cheap format reliability, no retraining).
5. **Explicit in-prompt timestamp list** (`"...frames sampled at {sec} seconds"`) so the LLM reasons over wall-clock time directly — relevant to W1 recall gating and event-boundary prompts.

**Caveats:** all of the above are **static-source inferences**; none were executed or benchmarked. TimeChat's soft language-domain grounding is a **limitation** for precise boundaries vs MOSS-VL's visual grounding; adopting the token-budget/text-timestamp ideas does not by itself provide persistent typed evidence (W4 remains open).

---

## 8. Source anchors (permalinks at `c60b332`)

- Core model: `timechat/models/timechat.py` — `encode_videoQformer_visual` `:261-350`; frame-index embed `:222, 297-304`; sliding window `:306-349`; timestamp text cross-attn `:276-287`; RoPE scaling `:148-158`; LoRA `:173-186`.
- Timestamp text build: `timechat/processors/video_processor.py:75-79`; `timechat/conversation/conversation_video.py:255-273`; `timechat/datasets/datasets/video_instruct_dataset.py:130-140, 238`.
- Q-Former cross-attn: `timechat/models/Qformer.py:102-105, 388-392, 412-461`.
- Eval config: `eval_configs/timechat.yaml:18-27` (window_size=32, stride=32, max_frame_pos=96, qformer_text_input=True).
- Output parsing: `utils/format_tvg.py:extract_time` (regex `(\d+\.*\d*)\s*-\s*(\d+\.*\d*)` + HH:MM:SS fallback); `evaluate.py:128-172, 322-326`.
- Prompts: `prompts/tvg_description.txt`, `dvc_description.txt`, `vhd_description.txt`, `*_post_check.txt`.
- Env: `environment.yml` (cudatoolkit 11.3.1, torch 1.12.1+cu113, decord).
- Licenses: `LICENSE` (BSD-3 LANCO), `LICENSE_Lavis.md` (BSD-3 Salesforce), `LICENSE_Minigpt4.md` (BSD-3 Deyao Zhu); README "Term of Use" (non-commercial).
- HF: `ShuhuaiRen/TimeChat-7b` @ `e12f42c6c9bd114525e99b2d5b1903d86ea3ce43` (README + `timechat_7b.pth` weights only).