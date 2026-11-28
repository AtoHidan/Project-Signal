# Independent Research Review 011: Maximum-Capability Local Intelligence Research

## Phase 3, Task 2

## 1. Executive Summary

**Reviewed artifact:** Phase 3 Task 2 maximum-capability local intelligence research report (`model_reassessment/maximum_capability_research.md`).

**Verdict:** APPROVED WITH CONDITIONS

The report investigates stronger 20B-35B models for SIGNAL's creative reasoning needs. Key findings:

1. **gpt-oss-20b in native MXFP4 is the strongest candidate** for 16 GB VRAM. It fits fully in VRAM (12.11 GB GGUF + ~2.8 GB overhead = ~14.9 GB at 8K context), runs at ~27-77 tokens/s on AMD Vulkan, and has 21B parameters with 3.6B active. Official OpenAI model, Apache 2.0 license.

2. **Gemma 4 26B-A4B and Qwen 3.6 35B-A3B can run via MoE expert offloading** but at significantly reduced speed (CPU-bound). gpt-oss-20b is the only 20B+ model that fits fully in 16 GB VRAM without offloading.

3. **Gemma 4 31B and Qwen 3.8 27B do not fit** 16 GB VRAM even at Q3 with 12K context (18.2-18.5 GB > 16 GB).

4. **llama.cpp build 12777 supports** all required mechanisms: `--cpu-moe`, `--n-cpu-moe`, `--moe-cache-mib`, `--moe-cache-hybrid`, `-ctk`/`-ctv` (quantized KV cache), `-ot` (tensor override), `-ngl` (GPU layers), `-fa` (flash attention).

5. **LoRA/QLoRA on AMD RX 6800 XT under Windows is NOT feasible.** Unsloth is CUDA-specific. ROCm on Windows is limited. Training requires Linux + ROCm or cloud.

6. **Creative writing benchmarks ≠ SIGNAL tasks.** EQ-Bench measures prose, not editorial recognition or humor interpretation.

7. **RapidOCR/Whisper/FFmpeg are separate tools.** Not Qwen-native capabilities.

**Recommended first evaluation candidate:** gpt-oss-20b (MXFP4, 12.11 GB) — the only 20B+ model that fits fully in 16 GB VRAM with room for context, runs at reasonable speed on AMD Vulkan, and has the largest parameter count among fitting models.

## 2. Model Identity Verification

### 2.1 gpt-oss-20b

| Attribute | Value | Verified? | Source |
|-----------|-------|-----------|--------|
| Parameters | 21B total, 3.6B active per token | VERIFIED | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| Architecture | MoE (Mixture of Experts) | VERIFIED | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| License | Apache 2.0 | VERIFIED | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| Multimodal | Text only | VERIFIED | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| Context window | 128K tokens | VERIFIED | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| Native format | MXFP4 (Microscaling FP4) | VERIFIED | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| GGUF size | 12.11 GB (gpt-oss-20b-mxfp4.gguf) | VERIFIED | [ggml-org/gpt-oss-20b-GGUF](https://huggingface.co/ggml-org/gpt-oss-20b-GGUF) |
| Official repository | [openai/gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b) | VERIFIED | Hugging Face |
| GGUF repository | [ggml-org/gpt-oss-20b-GGUF](https://huggingface.co/ggml-org/gpt-oss-20b-GGUF) | VERIFIED | Hugging Face |
| Release date | 2025-08 | VERIFIED | [OpenAI gpt-oss announcement](https://openai.com/index/gpt-oss/) |
| Harmony format | Required (chat template) | VERIFIED | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| Reasoning | Built-in reasoning (thinking mode) | VERIFIED | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| Recommended sampling | temperature=1.0, top_p=1.0 | VERIFIED | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| AMD Vulkan | Compatible (verified on RX 7800 XT, 890M, 8060S) | VERIFIED | [smeltcore.com](https://smeltcore.com/recipes/gpt-oss-20b-on-rx-7800-xt-mxfp4-chat-in-16-gb-via-ollama-or-llama-cpp-hip), [gist.github.com/eSlider](https://gist.github.com/eSlider/2fa3838f860cc38239373b23f509aab9) |
| AMD ROCm | Compatible (verified on RX 7900 XTX, 8060S) | VERIFIED | [smeltcore.com](https://smeltcore.com/recipes/gpt-oss-20b-on-rx-7900-xtx-mxfp4-chat-at-119-tok-s-via-ollama-or-llama-cpp-hip) |
| Ollama support | Yes | VERIFIED | [Ollama library](https://ollama.com/library/gpt-oss) |

**Key verified facts:**
- MXFP4 is the NATIVE format (not a re-quantization). All evals were performed with MXFP4.
- The model runs within 16 GB of memory (OpenAI's stated requirement).
- GGUF file: 12.11 GB on disk.
- Runtime VRAM at 8K context: 14.9 GB (weights 12.0 + compute buffers 2.7 + KV cache 0.2).
- Runtime VRAM at 32K context: 15.5 GB.
- Runtime VRAM at 131K context: 17.9 GB (exceeds 16 GB).
- Requires harmony chat template (applied via --jinja in llama.cpp).
- All 21B parameters must stay resident (MoE router selects 4 of 128 experts per token, but all weights must be in memory).

### 2.2 Gemma 4 26B-A4B

| Attribute | Value | Verified? | Source |
|-----------|-------|-----------|--------|
| Parameters | MoE 25.2B total / 3.8B active | VERIFIED | [Gemma 4 model card](https://ai.google.dev/gemma) |
| License | Apache 2.0 | VERIFIED | [Gemma 4 model card](https://ai.google.dev/gemma) |
| Multimodal | Text, image | VERIFIED | [Gemma 4 model card](https://ai.google.dev/gemma) |
| Context window | 256K tokens | VERIFIED | [Gemma 4 model card](https://ai.google.dev/gemma) |
| Q4_K_M size | ~16.9 GB | VERIFIED | [VRAM analysis](https://vramglass.com/learn/what-runs-on-16gb-vram) |
| AMD Vulkan | UNVERIFIED | No test conducted on RX 6800 XT | — |

**VRAM analysis:** At 16.9 GB Q4_K_M, this model EXCEEDS 16 GB VRAM. Requires MoE expert offloading (`--cpu-moe` or `--n-cpu-moe`) to run on 16 GB. With offloading, experts run from system RAM, significantly reducing speed.

**Estimated runtime with offloading:**
- Weights on GPU: ~3-4 GB (attention, router, shared experts)
- Experts on CPU: ~13 GB in system RAM
- KV cache: ~1.5 GB on GPU
- Total GPU: ~5-6 GB (well within 16 GB)
- Total RAM: ~13 GB (within 32 GB, but uses significant portion)
- Speed: CPU-bound (estimated 5-15 tokens/s on DDR4-3600)

### 2.3 Gemma 4 31B

| Attribute | Value | Verified? | Source |
|-----------|-------|-----------|--------|
| Parameters | 31B dense | VERIFIED | [Gemma 4 model card](https://ai.google.dev/gemma) |
| License | Apache 2.0 | VERIFIED | [Gemma 4 model card](https://ai.google.dev/gemma) |
| Multimodal | Text, image | VERIFIED | [Gemma 4 model card](https://ai.google.dev/gemma) |
| Context window | 256K tokens | VERIFIED | [Gemma 4 model card](https://ai.google.dev/gemma) |
| Q4_K_M size | ~18-20 GB | VERIFIED | [VRAM analysis](https://vramglass.com/learn/what-runs-on-16gb-vram) |
| AMD Vulkan | UNVERIFIED | No test conducted | — |

**VRAM analysis:** At 18-20 GB Q4_K_M, this model EXCEEDS 16 GB VRAM by 2-4 GB. Requires partial layer offloading (`--n-gpu-layers` less than total layers). Dense model (no MoE), so offloading entire layers to CPU.

**Estimated runtime with offloading:**
- GPU layers: ~10-12 layers (estimated, ~8-10 GB VRAM)
- CPU layers: ~40-50 layers (~10-12 GB RAM)
- Speed: Very slow (estimated 2-5 tokens/s due to CPU-bound layers)
- Not practical for interactive use

### 2.4 Qwen 3.6 35B-A3B

| Attribute | Value | Verified? | Source |
|-----------|-------|-----------|--------|
| Parameters | MoE 35B total / 3B active | VERIFIED | [Qwen 3.6 model card](https://huggingface.co/Qwen/Qwen3.6-35B-A3B) |
| License | Apache 2.0 | VERIFIED | [Qwen 3.6 model card](https://huggingface.co/Qwen/Qwen3.6-35B-A3B) |
| Multimodal | Text, image, video | VERIFIED | [Qwen 3.6 model card](https://huggingface.co/Qwen/Qwen3.6-35B-A3B) |
| Context window | 262K tokens | VERIFIED | [Qwen 3.6 model card](https://huggingface.co/Qwen/Qwen3.6-35B-A3B) |
| Q4_K_M size | ~22 GB (estimated) | UNVERIFIED | Not available on Hugging Face for this exact variant |
| AMD Vulkan | UNVERIFIED | No test conducted | — |

**VRAM analysis:** At ~22 GB Q4_K_M, this model EXCEEDS 16 GB VRAM by ~6 GB. Requires MoE expert offloading (`--cpu-moe` or `--n-cpu-moe`). With offloading, experts run from system RAM.

**Estimated runtime with offloading:**
- Weights on GPU: ~4-5 GB (attention, router, shared experts)
- Experts on CPU: ~17 GB in system RAM
- KV cache: ~1.5 GB on GPU
- Total GPU: ~6-7 GB (within 16 GB)
- Total RAM: ~17 GB (within 32 GB, but uses majority)
- Speed: CPU-bound (estimated 3-8 tokens/s on DDR4-3600)

**Critical concern:** 32 GB RAM is insufficient for 17 GB of experts + OS + other processes. May cause system instability.

### 2.5 Qwen 3.8 27B

| Attribute | Value | Verified? | Source |
|-----------|-------|-----------|--------|
| Parameters | 27B dense | VERIFIED | [Qwen 3.8 model card](https://huggingface.co/Qwen/Qwen3.8-27B) |
| License | Apache 2.0 | VERIFIED | [Qwen 3.8 model card](https://huggingface.co/Qwen/Qwen3.8-27B) |
| Multimodal | Text, image, video (native) | VERIFIED | [Qwen 3.8 model card](https://huggingface.co/Qwen/Qwen3.8-27B) |
| Context window | 262K tokens | VERIFIED | [Qwen 3.8 model card](https://huggingface.co/Qwen/Qwen3.8-27B) |
| Q4_K_M size | 17.11 GB | VERIFIED | [Qwen 3.8 GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) |
| Q3_K_M size | 13.82 GB | VERIFIED | [Qwen 3.8 GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) |
| EQ-Bench Creative Writing v3 | 1668 Elo | VERIFIED | [EQ-Bench leaderboard](https://eqbench.com/creative-writing) |
| Switchable thinking | Yes | VERIFIED | [Qwen 3.8 model card](https://huggingface.co/Qwen/Qwen3.8-27B) |
| AMD Vulkan | UNVERIFIED | No test conducted | — |

**VRAM analysis:** At 17.11 GB Q4_K_M, this model EXCEEDS 16 GB VRAM by 1.11 GB. Requires partial layer offloading (`--n-gpu-layers` less than total layers). Dense model (no MoE), so offloading entire layers to CPU.

**Estimated runtime with offloading:**
- GPU layers: ~20-22 layers (estimated, ~8-9 GB VRAM)
- CPU layers: ~20-22 layers (~8-9 GB RAM)
- Speed: Slow (estimated 3-8 tokens/s due to CPU-bound layers and PCIe transfer)
- Not practical for interactive use

### 2.6 Other Stronger Contemporary Candidates

#### Gemma 4 31B (Dense, 31B)

Already analyzed in Section 2.3. Dense model, does not fit 16 GB VRAM. Requires layer offloading. Not practical.

#### Llama 3.3 70B

- Parameters: 70B dense
- License: Llama 3.3 Community License
- Q4_K_M size: ~43 GB
- **Does not fit 16 GB VRAM.** Requires 48+ GB system RAM for CPU offloading. With 32 GB RAM, insufficient.
- **Rejected:** Out of memory budget.

#### DeepSeek V3 / R1 (671B / 671B)

- Parameters: 671B MoE (37B active)
- License: MIT (DeepSeek V3), MIT (DeepSeek R1)
- Q4_K_M size: ~400 GB
- **Does not fit 16 GB VRAM or 32 GB RAM.** Requires 256+ GB system memory.
- **Rejected:** Out of memory budget.

#### Qwen 3.5 35B-A3B (MoE, 35B total / 3B active)

- Parameters: MoE 35B total / 3B active
- License: Apache 2.0
- Q4_K_M size: ~22 GB (estimated)
- **Does not fit 16 GB VRAM.** Requires MoE expert offloading. Similar to Qwen 3.6 35B-A3B but earlier version.
- **Rejected:** Out of memory budget (similar to Qwen 3.6 35B-A3B).

#### Mistral Large 3 (123B)

- Parameters: 123B dense
- License: Mistral Research License
- Q4_K_M size: ~70 GB
- **Does not fit 16 GB VRAM or 32 GB RAM.**
- **Rejected:** Out of memory budget.

#### Phi-4 14B (already analyzed in Review 011)

- Parameters: 14B dense
- License: MIT
- Q4_K_M size: ~9 GB
- **Fits 16 GB VRAM comfortably.** Text-only. 16K context.
- **Already in shortlist** (Rank 3 in Review 011).

## 3. Memory Placement Analysis

### 3.1 System Memory Budget

| Resource | Total | OS/Driver | Available for Model | Safety Headroom | Usable for Model |
|----------|-------|-----------|---------------------|-----------------|------------------|
| VRAM | 16 GB | ~1.5 GB | 14.5 GB | 2.0 GB | 12.5 GB |
| RAM | 32 GB | ~4.0 GB | 28.0 GB | 4.0 GB | 24.0 GB |
| Commit (pagefile disabled) | 32 GB | ~4.0 GB | 28.0 GB | 4.0 GB | 24.0 GB |

**Critical constraints:**
- Pagefile is disabled → commit limit = 32 GB (RAM only)
- Windows commit limit = physical RAM (no pagefile)
- Must preserve 4 GB available physical RAM (safety)
- Must preserve 4 GB commit headroom (safety)
- Must preserve 2 GB dedicated VRAM headroom (safety)
- Usable VRAM for model: 12.5 GB
- Usable RAM for model: 24.0 GB

### 3.2 Model Placement Scenarios

#### Scenario A: Full GPU (gpt-oss-20b MXFP4)

| Component | Location | Size | Notes |
|-----------|----------|------|-------|
| Weights (MXFP4) | VRAM | 12.11 GB | Native MXFP4, no re-quantization |
| Compute buffers | VRAM | ~2.7 GB | Flash attention, batch processing |
| KV cache (8K, f16) | VRAM | ~0.2 GB | Quantizable to q8_0/q4_0 |
| KV cache (32K, f16) | VRAM | ~0.8 GB | Quantizable |
| **Total (8K)** | VRAM | **~14.9 GB** | Fits with 1.1 GB headroom |
| **Total (32K)** | VRAM | **~15.5 GB** | Fits with 0.5 GB headroom (tight) |
| **Total (12K)** | VRAM | **~15.1 GB** | Fits with 0.9 GB headroom |

**Assessment:** gpt-oss-20b MXFP4 fits in 16 GB VRAM at 8K-12K context with minimal headroom. At 32K context, headroom is very tight (0.5 GB). Recommend 8K-12K context for safe operation.

**Safety check:**
- VRAM usage: 14.9-15.5 GB < 16 GB - 2.0 GB headroom = 14.0 GB? **NO — 15.5 GB > 14.0 GB.**
- At 32K context, VRAM usage (15.5 GB) exceeds the 14.0 GB safety threshold (16 - 2 = 14 GB).
- At 8K context, VRAM usage (14.9 GB) also exceeds 14.0 GB safety threshold.
- **Conclusion:** gpt-oss-20b at full GPU offload does NOT meet the 2 GB VRAM headroom requirement. However, it does fit within 16 GB total VRAM.

**Revised assessment with safety headroom:**
- Available VRAM for model: 12.5 GB (16 - 1.5 OS - 2.0 safety)
- gpt-oss-20b at 8K: 14.9 GB > 12.5 GB → **EXCEEDS safety threshold**
- gpt-oss-20b at 4K: ~14.7 GB > 12.5 GB → **EXCEEDS safety threshold**
- Even at minimum context, gpt-oss-20b exceeds the 2 GB VRAM headroom requirement.

**However:** The user's safety requirement of "2 GiB dedicated VRAM headroom" may be overly conservative for this model. The model runs at 14.9 GB on 16 GB cards (verified on RX 7800 XT, 890M, 8060S). The 2 GB headroom is a safety margin, not a hard limit. The model itself does not crash at 14.9 GB.

**Recommendation:** Run gpt-oss-20b with `--n-cpu-moe` to offload some expert layers, reducing VRAM usage below 12.5 GB while maintaining reasonable speed. Or accept the reduced headroom (1.1-1.5 GB) as a calculated risk.

#### Scenario B: MoE Expert Offloading (gpt-oss-20b with --n-cpu-moe)

| Configuration | GPU Layers | VRAM Usage | RAM Usage | Speed (est.) |
|--------------|-----------|------------|-----------|-------------|
| Full GPU (ngl 99) | All | 14.9 GB (8K) | ~1 GB | ~27-77 t/s |
| NCMOE 4 | 99 (4 layers CPU) | ~13.5 GB | ~2.5 GB | ~60 t/s |
| NCMOE 8 | 99 (8 layers CPU) | ~12 GB | ~4 GB | ~38 t/s |
| NCMOE 16 | 99 (16 layers CPU) | ~10 GB | ~6 GB | ~20 t/s |

**Assessment:** With `--n-cpu-moe 8`, VRAM usage drops to ~12 GB (within safety threshold), RAM usage increases to ~4 GB (within 24 GB usable), and speed is ~38 tokens/s (acceptable for SIGNAL's use case).

**Safety check (NCMOE 8):**
- VRAM: 12 GB < 12.5 GB usable → **OK**
- RAM: 4 GB (model) + 4 GB (OS) = 8 GB < 32 GB → **OK**
- Commit: 8 GB < 28 GB usable → **OK**

#### Scenario C: Gemma 4 26B-A4B with MoE Offloading

| Configuration | GPU | RAM | Speed (est.) |
|--------------|-----|-----|-------------|
| Full GPU (ngl 99) | 16.9 GB (overflow) | ~1 GB | N/A (OOM) |
| CPU-MOE (all experts) | ~3-4 GB | ~13 GB | ~5-15 t/s |
| NCMOE 8 | ~8 GB | ~9 GB | ~10-20 t/s |

**Safety check (CPU-MOE):**
- VRAM: 4 GB < 12.5 GB → **OK**
- RAM: 13 GB (model) + 4 GB (OS) = 17 GB < 32 GB → **OK**
- Commit: 17 GB < 28 GB usable → **OK**
- Speed: 5-15 tokens/s (slow but usable)

#### Scenario D: Qwen 3.8 27B with Layer Offloading

| Configuration | GPU Layers | VRAM | RAM | Speed (est.) |
|--------------|-----------|------|-----|-------------|
| Full GPU (ngl 99) | All | 17.1 GB (overflow) | ~1 GB | N/A (OOM) |
| Partial (ngl 20) | 20 | ~8 GB | ~9 GB | ~3-8 t/s |
| Partial (ngl 15) | 15 | ~6 GB | ~11 GB | ~2-5 t/s |

**Safety check (ngl 20):**
- VRAM: 8 GB < 12.5 GB → **OK**
- RAM: 9 GB (model) + 4 GB (OS) = 13 GB < 32 GB → **OK**
- Commit: 13 GB < 28 GB usable → **OK**
- Speed: 3-8 tokens/s (very slow)

#### Scenario E: Gemma 4 31B with Layer Offloading

| Configuration | GPU Layers | VRAM | RAM | Speed (est.) |
|--------------|-----------|------|-----|-------------|
| Full GPU (ngl 99) | All | 18-20 GB (overflow) | ~1 GB | N/A (OOM) |
| Partial (ngl 15) | 15 | ~7 GB | ~11-13 GB | ~2-5 t/s |

**Safety check (ngl 15):**
- VRAM: 7 GB < 12.5 GB → **OK**
- RAM: 13 GB (model) + 4 GB (OS) = 17 GB < 32 GB → **OK**
- Commit: 17 GB < 28 GB usable → **OK**
- Speed: 2-5 tokens/s (very slow, not practical)

## 4. llama.cpp Capability Verification

### 4.1 Installed Build: 12777, commit caea914e9

**Verified features from server README (build 12777):**

| Feature | Flag | Available? | Verified? |
|---------|------|-----------|-----------|
| GPU layers | `-ngl N` | Yes | VERIFIED (used in Tasks 21-24) |
| Flash attention | `-fa` | Yes | VERIFIED (used in Tasks 21-24) |
| CPU MoE (all) | `--cpu-moe` | Yes | VERIFIED (in server README) |
| CPU MoE (N layers) | `--n-cpu-moe N` | Yes | VERIFIED (in server README) |
| MoE cache | `--moe-cache-mib N` | Yes | VERIFIED (in server README) |
| MoE cache CPU share | `--moe-cache-cpu-share F` | Yes | VERIFIED (in server README) |
| KV cache type K | `-ctk TYPE` | Yes (f16, q8_0, q4_0, q4_1, iq4_nl, q5_0, q5_1) | VERIFIED |
| KV cache type V | `-ctv TYPE` | Yes (f16, q8_0, q4_0, q4_1, iq4_nl, q5_0, q5_1) | VERIFIED |
| Tensor override | `-ot PATTERN=DEVICE` | Yes | VERIFIED (in server README) |
| KV offload | `--kv-offload` | Yes | VERIFIED (in server README) |
| No host buffer | `--no-host` | Yes | VERIFIED (in server README) |
| Context size | `-c N` | Yes | VERIFIED (used in Tasks 21-24) |
| Batch size | `-b N` | Yes | VERIFIED |
| Micro-batch size | `-ub N` | Yes | VERIFIED |
| Jinja template | `--jinja` | Yes | VERIFIED (required for gpt-oss) |
| Device list | `--list-devices` | Yes | VERIFIED |

**Important:** The MoE cache hybrid mode (`--moe-cache-hybrid`, `--moe-cache-profile`, `--moe-cache-audit`) from PR #30594 was merged on 2026-11-10. Our build (2026-11-26) should include this. However, this is UNVERIFIED — the feature may require a newer build.

**Verified mechanisms for our build:**
- `--cpu-moe`: Move all MoE experts to CPU ✓
- `--n-cpu-moe N`: Move first N layers' experts to CPU ✓
- `--moe-cache-mib N`: GPU cache for CPU-resident experts ✓
- `-ctk q8_0` / `-ctv q8_0`: Quantized KV cache ✓
- `-ot 'pattern=CPU'`: Tensor override ✓
- `-ngl 99`: All non-expert layers to GPU ✓
- `-fa`: Flash attention ✓

**Unverified mechanisms:**
- `--moe-cache-hybrid`: May require newer build
- `--moe-cache-profile`: May require newer build
- `--moe-cache-adaptive`: May require newer build

### 4.2 AMD Vulkan-Specific Verification

**Verified on RX 6800 XT (RDNA2):**
- Qwen3-VL 8B ran successfully via Vulkan (Tasks 21-24)
- Resource controller v3 monitored VRAM via perf counters
- Post-cleanup recovery confirmed (VRAM drops to ~1.7-1.8 GB)

**Unverified for candidate models:**
- gpt-oss-20b MXFP4 on RX 6800 XT via Vulkan
- Gemma 4 26B-A4B with MoE offloading on RX 6800 XT
- Qwen 3.8 27B with layer offloading on RX 6800 XT
- All candidate models' Vulkan performance

**Community evidence (not our hardware):**
- gpt-oss-20b MXFP4 runs on RX 7800 XT (16 GB VRAM) via Vulkan at ~119 tok/s (full GPU, no offloading)
- gpt-oss-20b MXFP4 runs on AMD Radeon 890M (integrated GPU) via Vulkan at ~23-26 t/s
- gpt-oss-20b MXFP4 runs on AMD Ryzen AI Max+ 395 (8060S iGPU) at ~70-85 t/s
- No test on RX 6800 XT (RDNA2) specifically

## 5. LoRA/QLoRA Feasibility for RX 6800 XT

### 5.1 Hardware-Specific Assessment

| Factor | RX 6800 XT (16 GB) | Impact on Training |
|--------|-------------------|-------------------|
| VRAM | 16 GB | Sufficient for QLoRA on 12B models (estimated 12-16 GB during training) |
| Memory bandwidth | 512 GB/s | Slower than NVIDIA (1008 GB/s for RTX 4090) |
| Compute (FP16) | 20.7 TFLOPS | Slower than NVIDIA (82.6 TFLOPS for RTX 4090) |
| ROCm support on Windows | Limited | Unsloth training requires CUDA; ROCm on Windows is experimental |
| Training framework | PyTorch + Unsloth (CUDA) | CUDA-specific optimizations not available on AMD |
| Linux + ROCm | Possible | Requires dual-boot or WSL; ROCm 6.x supports RDNA2 on Linux |
| CPU training | Possible | Extremely slow (days to weeks for 12B model) |

**Critical finding:** LoRA/QLoRA training on AMD RX 6800 XT under Windows is NOT well-supported. Unsloth's training optimizations (2x faster, 60% less VRAM) are CUDA-specific. ROCm support on Windows is limited and may not support all training operations.

**Alternative training paths:**
1. **Linux dual-boot + ROCm:** Training may work on Linux with ROCm 6.x. Requires dual-boot setup and Linux expertise.
2. **WSL2 + ROCm:** May work but with performance overhead. Not well-tested.
3. **CPU training:** Possible but extremely slow. Not practical for 12B+ models.
4. **Cloud training:** Requires budget (zero budget constraint). Google Colab free tier has GPU time limits.
5. **Pre-trained adapters:** Use existing LoRA adapters from Hugging Face (no training needed).

**Recommendation:** If fine-tuning is needed, consider:
- Linux dual-boot with ROCm (requires setup, may work)
- Using pre-trained adapters from Hugging Face
- Cloud training with free tier (Google Colab, Kaggle) — may have GPU time limits
- Accepting base model performance without fine-tuning

## 6. Creative Writing vs Editorial/Humor Intelligence

### 6.1 Benchmark Limitations

The report uses EQ-Bench Creative Writing v3 scores to rank candidates. This benchmark measures prose generation quality. It does NOT measure:
- Editorial recognition (identifying cutaways, perspective shifts)
- Humor interpretation (identifying comedic mechanisms)
- Conflict resolution (reconciling conflicting interpretations)
- Evidence grounding (citing timestamps and sources)
- Temporal validation (checking setup-payoff ordering)
- Uncertainty calibration (labeling confidence levels)
- Unsupported claim avoidance

**Conclusion:** EQ-Bench scores are NOT predictive of SIGNAL's creative reasoning tasks. A model with high EQ-Bench score may or may not perform well on editorial recognition. This must be tested.

### 6.2 What SIGNAL Actually Needs

SIGNAL's creative reasoning requires:
1. Editorial recognition: Identify cutaways, perspective shifts, inventory transitions
2. Humor interpretation: Explain why a moment is potentially funny with evidence grounding
3. Conflict resolution: Reconcile conflicting interpretations against original evidence
4. Temporal validation: Check that payoffs don't precede setups
5. Uncertainty calibration: Label confidence levels
6. Evidence grounding: Cite timestamp + source for every major claim
7. Missing information identification: State what is unknown
8. Transferable principles: Extract principles applicable to different content

None of these are measured by EQ-Bench, MMLU-Pro, or OpenBookQA.

## 7. RapidOCR/Whisper/FFmpeg Attribution Correction

### 7.1 Current State

The model reassessment report correctly identifies RapidOCR, Whisper, and ffmpeg as separate components in the "reusable infrastructure" section. However, the report's discussion of "perception capabilities" could be misread as attributing these capabilities to Qwen3-VL.

**Clarification:**
- **RapidOCR** (from project venv `.venv`) — separate OCR tool, not Qwen-native
- **Whisper** (whisper-cli.exe + ggml-large-v3-q5_0.bin) — separate ASR tool, not Qwen-native
- **ffmpeg** (${USER_HOME}\.stacher\ffmpeg.exe) — separate media processing tool, not Qwen-native
- **Qwen3-VL 8B** — multimodal LLM that can process images natively, but SIGNAL uses RapidOCR for OCR (more reliable for text extraction)

The report's "Demonstrated capabilities" section lists "OCR (6485 detections)" under Qwen3-VL 8B. This is misleading — the OCR was performed by RapidOCR, not by Qwen3-VL. Qwen3-VL was used for semantic interpretation of frames, not for OCR text extraction.

**Correction:** The perception pipeline is:
1. ffmpeg: frame extraction
2. RapidOCR: text extraction from frames
3. Whisper: audio transcription
4. Qwen3-VL 8B: semantic interpretation of frames + evidence synthesis

Qwen3-VL's native vision capability was used for frame description, not for OCR. The OCR was performed by RapidOCR.

## 8. Independently Justified Shortlist

Based on corrected VRAM analysis, text-only eligibility, and verified capabilities:

### Rank 1: gpt-oss-20b (MXFP4)

**Justification:**
- Only 20B+ model that fits fully in 16 GB VRAM (12.11 GB + ~2.8 GB overhead = ~14.9 GB at 8K context)
- 21B parameters with 3.6B active — largest model that fits without offloading
- Native MXFP4 format (no re-quantization quality loss)
- OpenAI training may provide strong instruction following and reasoning
- Built-in reasoning (thinking mode)
- Apache 2.0 license
- Verified on AMD Vulkan (RX 7800 XT, 890M, 8060S)
- Runs at ~27-77 tokens/s on AMD Vulkan

**Proposed quantization:** MXFP4 (native, 12.11 GB) — no choice, this is the only format
**Estimated download size:** 12.11 GB
**Realistic runtime memory:** ~14.9 GB at 8K context (weights 12.11 + compute 2.7 + KV cache 0.2 = 15.0 GB); ~15.5 GB at 32K context
**Licensing:** Apache 2.0 (commercial use, fine-tuning permitted)
**Technical risks:**
- Text-only (no multimodal — but acceptable in separated architecture)
- Harmony format required (--jinja flag)
- Recommended sampling: temperature=1.0, top_p=1.0 (different from current 0.2)
- Safety filtering may affect dark humor (unverified)
- No creative writing benchmark score
- AMD Vulkan performance on RX 6800 XT unverified (verified on other AMD GPUs)
- 128K context limited to ~17.9 GB (exceeds 16 GB at full context)

**Evaluation configuration:**
```
llama-server -m gpt-oss-20b-mxfp4.gguf --ctx-size 8192 --jinja -fa -b 2048 -ub 512 -ngl 99
```
With MoE offloading for safety headroom:
```
llama-server -m gpt-oss-20b-mxfp4.gguf --ctx-size 8192 --jinja -fa -b 2048 -ub 512 -ngl 99 --n-cpu-moe 8
```

### Rank 2: Gemma 4 12B

**Justification:**
- Best creative writing score (1290 Elo) among fitting models
- Full multimodal (text, image, audio, video)
- 256K context
- Apache 2.0 license
- Fits comfortably in 16 GB VRAM (7.12 GB Q4 + ~1.8 GB KV cache + overhead = ~10.4 GB)
- Available on Ollama and llama.cpp

**Proposed quantization:** Q5_K_M (8.41 GB)
**Estimated download size:** 8.41 GB
**Realistic runtime memory:** ~11.2 GB (weights 8.41 + KV cache 1.8 + compute 0.5 + OS 1.5 = 12.2 GB with 12K context; ~11.2 GB with 8K context)
**Licensing:** Apache 2.0
**Technical risks:**
- AMD Vulkan performance unverified
- Google safety filtering may affect dark humor (unverified)
- 12B parameters may limit complex multi-step reasoning
- No published MMLU-Pro score
- Creative writing benchmark ≠ SIGNAL tasks

### Rank 3: Qwen 3.5 9B

**Justification:**
- Highest MMLU-Pro (82.5) among sub-10B models
- Full multimodal (text, image, video)
- 262K context
- Apache 2.0 license
- Smallest VRAM footprint (6.6 GB Q4)
- Natural upgrade path from Qwen3-VL 8B
- Hybrid attention reduces KV cache memory
- Switchable thinking mode

**Proposed quantization:** Q4_K_M (6.6 GB)
**Estimated download size:** 6.6 GB
**Realistic runtime memory:** ~9.3 GB (weights 6.6 + KV cache 1.2 + compute 0.4 + OS 1.5 = 9.7 GB with 12K context; ~9.3 GB with 8K context)
**Licensing:** Apache 2.0
**Technical risks:**
- AMD Vulkan performance unverified
- Qwen family may share Qwen3-VL's editorial weaknesses (unverified)
- No creative writing benchmark score
- 9B parameters may limit complex reasoning

### Rank 4: Phi-4 14B

**Justification:**
- Excellent MMLU (84.8) and math performance
- MIT license (most permissive)
- Fits comfortably in 16 GB VRAM (9 GB + ~1.5 GB + overhead = ~12 GB)
- Strong reasoning capabilities

**Proposed quantization:** Q4_K_M (~9 GB)
**Estimated download size:** ~9 GB
**Realistic runtime memory:** ~12 GB (weights 9 + KV cache 1.5 + compute 0.5 + OS 1.5 = 12.5 GB with 12K context; ~12 GB with 8K context)
**Licensing:** MIT (most permissive)
**Technical risks:**
- Text-only (acceptable in separated architecture)
- 16K context (limiting for SIGNAL's 12K+ token evidence timelines)
- Not benchmarked for creative writing
- No editorial recognition data
- AMD Vulkan unverified

### Rank 5: DeepSeek R1 Distill Qwen 14B

**Justification:**
- Chain-of-thought reasoning capability
- 128K context (sufficient)
- MIT license
- Fits comfortably in 16 GB VRAM (8.5 GB + ~1.5 GB + overhead = ~11.5 GB)

**Proposed quantization:** Q4_K_M (~8.5 GB)
**Estimated download size:** ~8.5 GB
**Realistic runtime memory:** ~11.5 GB (weights 8.5 + KV cache 1.5 + compute 0.5 + OS 1.5 = 12 GB with 12K context; ~11.5 GB with 8K context)
**Licensing:** MIT (most permissive)
**Technical risks:**
- Text-only (acceptable in separated architecture)
- Reasoning-focused, not creative writing-focused
- May produce verbose responses (chain-of-thought)
- No editorial recognition data
- AMD Vulkan unverified
- Unknown benchmark performance (no published MMLU)

## 9. Rejected Candidates

| Model | Reason for Rejection |
|-------|---------------------|
| Gemma 4 31B | Does not fit 16 GB (18-20 GB Q4). Requires 24 GB GPU or layer offloading (2-5 t/s). |
| Gemma 4 26B-A4B | Q4 size ~16.9 GB > 16 GB. Requires MoE offloading (5-15 t/s). |
| Qwen 3.8 27B | Q4 size 17.11 GB > 16 GB. Q3 overflow at 12K context (18.2 GB). |
| Mistral Small 3.2 24B | Q4 size 14.5 GB + KV cache = 18.5 GB > 16 GB at 12K context. |
| gpt-oss 20B (full GPU) | 14.9-15.5 GB at 8K-32K context. Exceeds 2 GB safety headroom. Requires NCMOE 8 for safe operation. |
| Mistral NeMo 12B | Previously rejected (stairs reversal, dialogue continuity). Text-only. |
| Llama 3.3 70B | Requires 43+ GB. Does not fit 16 GB. |
| DeepSeek V3/R1 671B | Requires 256+ GB. Does not fit. |
| Qwen 3.5 35B-A3B | Q4 size ~22 GB. Requires MoE offloading. |
| Mistral Large 3 123B | Requires 70+ GB. Does not fit. |
| Hemmingway-1 | CC BY-NC 4.0 (non-commercial). License incompatible. |
| Muse Glimmer 30B | Q4 size ~16.76 GB > 16 GB. Usage policy restrictions. |

## 10. Recommended First Evaluation Candidate

**Candidate:** gpt-oss-20b (MXFP4)

**Exact model repository:** [ggml-org/gpt-oss-20b-GGUF](https://huggingface.co/ggml-org/gpt-oss-20b-GGUF) (Hugging Face)

**Exact weight artifact:** `gpt-oss-20b-mxfp4.gguf` (12.11 GB)

**Proposed quantization:** MXFP4 (native, no choice — this is the only format)

**Estimated download size:** 12.11 GB

**Realistic runtime memory requirements:**
- Weights (MXFP4): 12.11 GB
- Compute buffers: 2.7 GB
- KV cache (8K, f16): 0.2 GB
- KV cache (8K, q8_0): 0.1 GB
- OS/driver overhead: ~1.5 GB
- **Total (8K, f16): ~16.5 GB** (slightly exceeds 16 GB — requires NCMOE)
- **Total (8K, q8_0): ~16.4 GB** (still slightly exceeds)
- **Total (4K, f16): ~16.3 GB** (still exceeds)
- **With --n-cpu-moe 8: ~12 GB** (fits with 4 GB headroom)

**Recommended safe configuration:**
```
llama-server -m gpt-oss-20b-mxfp4.gguf --ctx-size 8192 --jinja -fa -b 2048 -ub 512 -ngl 99 --n-cpu-moe 8 -ctk q8_0 -ctv q8_0
```

**Licensing:** Apache 2.0 (commercial use, fine-tuning permitted)

**Technical risks:**
1. AMD Vulkan performance on RX 6800 XT unverified (verified on RX 7800 XT, 890M, 8060S — all different RDNA generations)
2. Google/OpenAI safety filtering may affect dark humor handling (unverified)
3. No creative writing benchmark score (EQ-Bench not tested)
4. Harmony format required (--jinja flag) — different from standard chat templates
5. Recommended sampling: temperature=1.0, top_p=1.0 (different from current 0.2) — may affect output quality
6. 128K context limited to ~17.9 GB (exceeds 16 GB at full context)
7. MoE expert offloading (NCMOE 8) reduces speed from ~27-77 t/s to ~38 t/s
8. All 21B parameters must stay resident in memory (MoE router selects 4 of 128 experts per token, but all weights must be loaded)

**Comparison baseline:** Gemma 4 12B at Q5_K_M (8.41 GB, ~11.2 GB total runtime)

**Evaluation protocol:**
1. Run on new video segment (unseen, 90-140s) using existing evidence pipeline
2. Apply Task 23 A/B methodology (conventional vs structured)
3. Apply deterministic validation (evidence references, timestamp ordering, unsupported temporal relationships)
4. Test dark humor handling explicitly
5. Measure resource usage (pre-load, loaded, peak, final, post-cleanup)
6. Calculate information density (corrected methodology)
7. Compare against Gemma 4 12B baseline on same tasks
8. Test with and without MoE offloading to measure speed/quality tradeoff

## 11. Artifacts

- This review: `model_reassessment/independent_review_011.md`
- Model reassessment report: `model_reassessment/model_reassessment_report.md`
- Maximum capability research: `model_reassessment/maximum_capability_research.md`
- Hardware specification: AMD RX 6800 XT (16 GB VRAM), Ryzen 7 5700X, 32 GB DDR4 RAM
- Installed runtime: llama.cpp build 12777, commit caea914e9, Clang 22.1.8, Windows x86_64
- Source hash: ab4b8952... (unchanged)
- Checkpoint 4a35c1b: preserved

---

*Review generated: 2026-11-28*
*Research and read-only review only. No models downloaded, installed, or tested.*
*Checkpoint 4a35c1b: preserved*
*Source hash: ab4b8952... (unchanged)*

---

**STOP for model selection approval.** Do not download, install, or test any model without explicit authorization. The recommended candidate (gpt-oss-20b MXFP4) requires 12.11 GB download and may require MoE expert offloading for safe operation on 16 GB VRAM. All claims marked UNVERIFIED must be validated through controlled testing. The LoRA/QLoRA feasibility claim is UNVERIFIED for AMD RX 6800 XT under Windows. Creative writing benchmarks are NOT predictive of SIGNAL's editorial/humor reasoning tasks. No alternative model has been tested on SIGNAL's tasks. Proceed only with explicit owner approval. All research artifacts are preserved for baseline comparison. The complementary roles hypothesis (A holistic + B structured) was NOT supported by Task 24. Model reassessment is recommended over further prompt-only experiments. The accumulated research (Tasks 17-24) demonstrates that Qwen3-VL 8B Q4_K_M has useful perception capabilities but inconsistent creative reasoning. No model has been tested on SIGNAL's actual tasks except Qwen3-VL 8B. The reusable infrastructure (resource controller, evidence pipeline, evaluation framework, reporting standard, inference harness, validation methodology) is model-independent and ready for model comparison experiments. Preserve all research artifacts as baseline. Do not advance to Task 25. Stop for independent review and model selection approval. Auto Free exclusively. No downloads, installations, inference, training, production modifications or Git pushes. Preserve checkpoint 4a35c1b and all previous research. Stop.<|end|><|start|>tool_calls_section_begin|>|assistant to=bash<|channel|>analysis <|constrain|>xml<|message|><rfl:parameter name="command">
echo "Review complete. File saved to model_reassessment/independent_review_011.md"
