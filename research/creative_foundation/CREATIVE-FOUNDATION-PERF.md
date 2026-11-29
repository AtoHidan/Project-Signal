# Creative Foundation — Performance, Hardware Decode & Progressive Analysis

Status: research/design (no production rewrite). Scope: `research/creative_foundation/`.
Constraints honored: no full-video reruns, no model downloads, no expensive inference,
memory safety thresholds unchanged (4 GiB RAM / 4 GiB commit / 2 GiB VRAM).

## 1. Corrected hardware AV1 decode capability (verified)

The RX 6800 XT (RDNA2) **does** hardware-decode AV1. The earlier "no HW AV1"
conclusion was a **configuration error** (missing frame-download bridge), not a
capability limit. Verified with actual GPU engine counters (not just the requested
backend):

- ffmpeg selects `av1_amf` ("Selecting decoder 'av1_amf' because of requested hwaccel
  method amf"; "AMF initialisation succeeded via D3D11").
- **Actual GPU Video Decode utilization on this AMD platform appears under
  `engtype_Video Codec 0` (VCN), NOT `engtype_Video Decode` (which reads 0%).**
  Measured peak (all PIDs): software ~31% (background), `d3d11va` ~92%, `amf` ~101%
  (VCN saturated). So `d3d11va` and `amf` both engage the hardware decode engine;
  software does not.
- Wall time (15–30 s zombie 4K): software ~10 s, `d3d11va` ~10 s (HW but no wall
  gain), `amf` **~7.6 s** (fastest). `dxva2`/`qsv` fail (unsupported).
- Working config: `-hwaccel amf -hwaccel_output_format amf` + `-vf
  "hwdownload,format=nv12,..."`. `d3d11va` + `hwdownload` fails; `amf` + `hwdownload`
  works. Do **not** permanently exclude hardware decode based on the earlier config.

**Measurement pitfall:** on this AMD/Windows system the `GPU Decode` engine counter is
0 even when VCN is saturated; verification must watch `Video Codec 0` (VCN). Relying on
the `Video Decode` counter alone would falsely report "no HW decode."

## 2. Measured improvements (45 s samples, both references)

| Source | Separate (cuts+audio) | Combined (software) | Combined (AMF) | Saving vs separate |
|--------|----------------------|---------------------|----------------|--------------------|
| zombie (4K AV1) | 58.6 s | 31.5 s | 22.2 s | 46% (sw) / 62% (amf) |
| rust (1080p AV1) | 16.1 s | 9.6 s | 8.7 s | 41% (sw) / 46% (amf) |

AMF adds ~29% over software on the 4K source (decode-bound) and ~9% on 1080p.
Combined single-decode eliminates the redundant second pass and also emits the WAV.

## 3. Equivalence (combined vs separate) — PASS

On both 45 s samples: **cuts and silences are exactly equal** across separate,
combined-software, and combined-AMF, and the **RMS envelope matches exactly
(maxdiff 0.000 dB)** after aligning the audio filtergraphs (16 kHz, explicit mono
`pan` before `astats`, no post-`astats` `-ac`). Equivalence tolerance 0.5 dB; result
PASS. Artifact: `research/creative_foundation/_results/equiv_perf_45s.json`.

## 4. Infrastructure audit — why research defaulted to CPU

- **Encode (AMF):** `h264_amf` in `capture.py`/`render.py`, `media.test_amf()`,
  `capabilities().amf_compiled` (commit `912ac47`, init).
- **Decode (hwaccel):** `d3d11va` in `analysis.visual_features` (`engine.py:340`),
  `temporal.extract_frames_batched` (`temporal.py:151`), `intelligence.py:266`, and Qt
  playback (`playback_controls.py`) (commits `e99584b`, `2026720`).
- **GPU measurement:** `hardware.GpuCounters` (PDH), `Measurement`, `validate_backend`,
  `choose_backend` (Vulkan inference).
- **What research bypassed (original):** the original `analyze.py` called ffmpeg directly
  with **software decode** and reimplemented `extract_audio`/`visual_features` instead of
  reusing `signal_studio.analysis`/`temporal` and `hardware.GpuCounters`, with no
  decode-capability check — hence the initial CPU default. **After correction**
  `stage_combined` defaults to **AMF GPU decode** with an explicit software fallback
  (not CPU by default). Evidence: `research/creative_foundation/_results/gpu_decode_verify.md`.
- **Encode vs decode:** AMF = **encode** (`h264_amf`); `d3d11va`/`dxva2`/`amf` =
  **decode** hwaccel. The research pipeline needs decode; the existing decode path uses
  `d3d11va` (engages VCN but no wall gain for AV1) — `amf` is the faster decode path.
- **Silent fallback:** `stage_combined` logs an explicit fallback; production
  `visual_features` applies `d3d11va` with no capability check and can silently fall back
  for AV1 (reported, not rewritten — no production changes authorized).
- **Reuse:** `analyze.py` already reuses `signal_studio.media.ffmpeg()`; verification
  reuses `hardware.GpuCounters` (watching `Video Codec 0`).

## 5. Same-pass keyframes + WAV

- **WAV:** implemented in `stage_combined` (second output `-map 0:a ... -c:a pcm_s16le
  audio16k.wav`; mono via explicit `pan` before `astats`); `stage_transcript` reuses it
  (no second decode).
- **Keyframes:** kept seek-based (`-ss` per cut). Measured 0.7 s for 3 frames — not a
  decode bottleneck; same-pass keyframes would require a second pass anyway because
  scene times are only known after the combined decode. Justified, not a gap.

## 6. Preserved

Granular per-stage cache reuse (probe/combined/transcript/keyframes/visual), live
throttled progress (stage, processed/total, %, speed, elapsed, ETA, free
RAM/commit/VRAM), and the 4/4/2 GiB SafetyController thresholds.

## 7. Progressive lightweight analysis (design, future)

SIGNAL is a **general-purpose gameplay intelligence system** (frag montages, skilled
plays, cinematic editing, storytelling, configurable comedy profiles). Stimpee-inspired
comedy is **one specialization**, not the whole product. Existing editing modes and
controls are preserved.

Proposed two-phase design (no gaming-performance compromise):

- **Phase A — recording-time, lightweight, deterministic (no AI):** a low-budget
  background pass (target ≤2–3% CPU, no GPU contention) computes a coarse interest
  timeline incrementally: downscaled scene-cut deltas, audio RMS/silence, and motion
  energy, written to a ring buffer. No model inference, no frame retention beyond a
  small window. Must be pausable and hard-capped so it never competes with the game.
- **Phase B — post-recording, targeted AI investigation:** use the Phase A timeline to
  select a **bounded** set of intervals for Qwen3-VL perception + GPT-OSS reasoning
  (never brute force). This is the existing `analyze.py` model, fed by cheap priors.

## 8. Future product requirement (recorded)

- **Optional automatic single-beep censorship of spoken slurs.** Configurable,
  default OFF, per-profile. Uses the existing transcript + audio timeline to place a
  single short beep over detected slur spans. Recorded as a future requirement; not
  implemented here.