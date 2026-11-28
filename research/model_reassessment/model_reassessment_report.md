# Model and Architecture Reassessment Report

## Phase 3, Task 1

## 1. Executive Summary

**Objective:** Research-only investigation into stronger local creative reasoning architectures following suspension of Qwen3-VL 8B Q4_K_M as SIGNAL's primary creative reasoning model.

**Hardware constraint:** AMD RX 6800 XT (16 GB VRAM), Ryzen 7 5700X, 32 GB DDR4 RAM, Windows primary / Linux collaboration, zero additional budget.

**Method:** Web research using authoritative model cards, technical documentation, repositories, published evaluations, and VRAM requirement analyses. All sources cited. Claims distinguished as verified, estimated, or unverified.

**Key finding:** Gemma 4 12B and Qwen 3.5 9B are the strongest candidates for SIGNAL's creative reasoning needs within the 16 GB VRAM constraint. Gemma 4 12B offers the best combination of multimodal capability, creative writing quality (EQ-Bench 1290), context window (256K), license (Apache 2.0), and VRAM fit (7.12 GB Q4_K_M). Qwen 3.5 9B offers the best quality-to-size ratio (82.5 MMLU-Pro) with full multimodal support and the largest context window (262K) at minimal VRAM (6.6 GB).

**Mistral NeMo 12B review:** Previously rejected for failing verified stairs reversal and dialogue continuity tests. Evaluation weight removed with owner approval. No justification for re-evaluation without new evidence.

**Recommendation:** Proceed with controlled benchmark of top 2-3 candidates using existing SIGNAL evaluation infrastructure and failure cases.

## 2. Hardware and Runtime Constraints

| Component | Specification | Implication |
|-----------|--------------|-------------|
| GPU | AMD RX 6800 XT, 16 GB VRAM | Maximum model size ~14-15 GB after OS/driver overhead |
| CPU | Ryzen 7 5700X | CPU offload possible but slow for MoE expert offload |
| RAM | 32 GB DDR4 | Sufficient for CPU offload of MoE experts or KV cache |
| OS | Windows primary, Linux collaboration | Must support Windows; Vulkan backend required |
| Budget | Zero | No cloud API, no paid inference, no new hardware |
| Inference engine | llama.cpp (Vulkan backend) | GGUF format required; Ollama/LM Studio compatible |
| Context requirement | 12288+ tokens (evidence timelines) | KV cache must fit within VRAM budget |
| Existing workload | Qwen3-VL 8B Q4_K_M (6.2 GB) + mmproj (1.08 GB) | ~7.3 GB baseline, leaving ~8.7 GB for context |

**VRAM budget calculation (16 GB card):**
- OS/driver overhead: ~1.0-1.5 GB
- Available for model + KV cache: ~14.5-15.0 GB
- At 4-bit quantization: ~0.57 bytes/parameter
- Maximum dense model: ~24-26B parameters at Q4
- Practical maximum with context: ~12-14B dense at Q4 with 8K-16K context

## 3. Candidate Evaluation

### 3.1 Gemma 4 12B

| Attribute | Value | Source |
|-----------|-------|--------|
| Parameters | 12B dense | [Gemma 4 model card](https://ai.google.dev/gemma) |
| License | Apache 2.0 | [Gemma 4 model card](https://ai.google.dev/gemma) |
| Multimodal | Text, image, audio, video | [Gemma 4 model card](https://ai.google.dev/gemma) |
| Context window | 256K tokens | [Gemma 4 model card](https://ai.google.dev/gemma) |
| Q4_K_M size | 7.12 GB | [Ollama tag page](https://ollama.com/library/gemma4) |
| Q8_0 size | 12.67 GB | [Ollama tag page](https://ollama.com/library/gemma4) |
| Q5_K_M size | 8.41 GB | [Ollama tag page](https://ollama.com/library/gemma4) |
| EQ-Bench Creative Writing v3 | 1290 Elo | [EQ-Bench leaderboard](https://eqbench.com/creative-writing) |
| MMLU-Pro | Not published | — |
| Native context | 256K | [Gemma 4 model card](https://ai.google.dev/gemma) |
| AMD Vulkan | Compatible (llama.cpp) | [llama.cpp documentation](https://github.com/ggml-org/llama.cpp) |
| Ollama support | Yes | [Ollama library](https://ollama.com/library/gemma4) |

**Strengths:**
- Best creative writing score (1290 Elo) among models fitting 16 GB VRAM at Q4
- Full multimodal (text, image, audio, video) — matches SIGNAL's perception needs
- 256K context window — sufficient for evidence timelines + synthesis
- Apache 2.0 license — commercial use permitted
- Fits comfortably in 16 GB VRAM at Q4 (7.12 GB) with ample room for KV cache
- Available on Ollama and llama.cpp with GGUF builds
- Google provides official GGUF builds

**Limitations:**
- 12B parameters may limit complex multi-step reasoning
- No published MMLU-Pro score for direct comparison
- Creative writing benchmark is not equivalent to SIGNAL's editorial/humor reasoning tasks
- Google's safety filtering may affect "unconventional and dark humor" handling (unverified)
- Newer model — fewer community fine-tunes and evaluations

**Relevance to SIGNAL:**
- Direct replacement for Qwen3-VL 8B in perception + reasoning pipeline
- Multimodal capability enables direct frame analysis
- 256K context supports evidence timelines without chunking
- Apache 2.0 permits commercial use and fine-tuning

**Estimated runtime on RX 6800 XT:** ~40-60 tokens/s at Q4_K_M (estimated from comparable 12B models on 16 GB AMD GPUs)

### 3.2 Qwen 3.5 9B

| Attribute | Value | Source |
|-----------|-------|--------|
| Parameters | 9B dense | [Qwen 3.5 model card](https://huggingface.co/Qwen/Qwen3.5-9B) |
| License | Apache 2.0 | [Qwen 3.5 model card](https://huggingface.co/Qwen/Qwen3.5-9B) |
| Multimodal | Text, image, video | [Qwen 3.5 model card](https://huggingface.co/Qwen/Qwen3.5-9B) |
| Context window | 262K tokens | [Qwen 3.5 model card](https://huggingface.co/Qwen/Qwen3.5-9B) |
| Q4_K_M size | 6.6 GB | [Ollama tag page](https://ollama.com/library/qwen3.5) |
| Q8_0 size | ~11 GB | [VRAM analysis](https://canitrun.dev/guides/best-llms-for-16gb-vram) |
| MMLU-Pro | 82.5 | [Qwen 3.5 model card](https://huggingface.co/Qwen/Qwen3.5-9B) |
| EQ-Bench Creative Writing v3 | Not listed | — |
| AMD Vulkan | Compatible (llama.cpp) | [llama.cpp documentation](https://github.com/ggml-org/llama.cpp) |
| Ollama support | Yes | [Ollama library](https://ollama.com/library/qwen3.5) |

**Strengths:**
- Highest MMLU-Pro score (82.5) among 9B-class models
- Full multimodal (text, image, video) — matches SIGNAL's needs
- 262K context window — largest among sub-10B models
- Apache 2.0 license
- Smallest VRAM footprint (6.6 GB Q4_K_M) — leaves maximum room for KV cache
- Hybrid attention reduces KV cache memory (enables 128K context at Q6_K)
- Thinking mode available (switchable reasoning)
- Successor to Qwen3-VL 8B (same family, improved architecture)

**Limitations:**
- Not listed on EQ-Bench Creative Writing v3 (no direct creative writing comparison)
- 9B parameters may limit complex reasoning
- Qwen family — may share Qwen3-VL's editorial recognition weaknesses (unverified)
- No published creative writing benchmark score
- Newer model — fewer community evaluations

**Relevance to SIGNAL:**
- Natural upgrade path from Qwen3-VL 8B (same family, better architecture)
- Hybrid attention enables longer context on same VRAM
- Switchable thinking mode could improve reasoning quality
- Smallest footprint leaves maximum room for evidence timelines

**Estimated runtime on RX 6800 XT:** ~50-70 tokens/s at Q4_K_M (estimated from 9B model benchmarks)

### 3.3 Mistral Small 3.2 24B

| Attribute | Value | Source |
|-----------|-------|--------|
| Parameters | 24B dense | [Mistral Small 3.2 model card](https://huggingface.co/mistralai/Mistral-Small-3.2-24B-Instruct-2506) |
| License | Apache 2.0 | [Mistral Small 3.2 model card](https://huggingface.co/mistralai/Mistral-Small-3.2-24B-Instruct-2506) |
| Multimodal | Text, image | [Mistral Small 3.2 model card](https://huggingface.co/mistralai/Mistral-Small-3.2-24B-Instruct-2506) |
| Context window | 128K tokens | [Mistral Small 3.2 model card](https://huggingface.co/mistralai/Mistral-Small-3.2-24B-Instruct-2506) |
| Q4_K_M size | 14.2-15 GB | [VRAM analysis](https://vramglass.com/learn/what-runs-on-16gb-vram) |
| EQ-Bench Creative Writing v3 | Not listed (Mistral Small 3 ranked in writing guides) | — |
| MMLU-Pro | Not published | — |
| AMD Vulkan | Compatible (llama.cpp) | [llama.cpp documentation](https://github.com/ggml-org/llama.cpp) |
| Ollama support | Yes | [Ollama library](https://ollama.com/library/mistral-small) |

**Strengths:**
- Larger model (24B) may improve reasoning quality
- Multimodal (text, image) — matches SIGNAL's needs
- 128K context window — sufficient for evidence timelines
- Apache 2.0 license
- Mistral's models generally have strong instruction following
- Better creative writing than 8B-class models (per writing guides)

**Limitations:**
- Tight fit on 16 GB VRAM (14-15 GB at Q4, leaving minimal room for KV cache)
- Context limited to 8K-16K tokens in practice (KV cache pressure)
- No published MMLU-Pro or EQ-Bench score for this specific version
- Mistral NeMo 12B was previously rejected for SIGNAL (failed stairs reversal and dialogue continuity)
- Higher quantization (Q5/Q6) may not fit
- Slower inference than 9-12B models

**Relevance to SIGNAL:**
- Larger model may address Qwen3-VL's reasoning limitations
- But tight VRAM fit may cause context truncation (same issue as Task 22)
- Mistral's previous rejection (NeMo 12B) is concerning but was a different model
- Need controlled benchmark to determine if Mistral's larger size overcomes its predecessor's failures

**Estimated runtime on RX 6800 XT:** ~20-30 tokens/s at Q4_K_M (estimated from 24B model benchmarks on 16 GB AMD GPUs)

### 3.4 gpt-oss 20B

| Attribute | Value | Source |
|-----------|-------|--------|
| Parameters | MoE 21B total / 3.6B active | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| License | Apache 2.0 | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| Multimodal | Text only | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| Context window | 128K tokens | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| Q4_K_M size | ~13 GB | [VRAM analysis](https://vramglass.com/learn/what-runs-on-16gb-vram) |
| MMLU-Pro | Not published (OpenAI reports GPQA Diamond 71.5 at high reasoning effort) | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| EQ-Bench Creative Writing v3 | Not listed | — |
| Reasoning effort | Low/Medium/High (switchable via system prompt) | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |
| AMD Vulkan | Compatible (llama.cpp) | [llama.cpp documentation](https://github.com/ggml-org/llama.cpp) |
| Ollama support | Yes | [Ollama library](https://ollama.com/library/gpt-oss) |

**Strengths:**
- MoE architecture: 21B total parameters but only 3.6B active per token — larger model capacity with smaller inference cost
- Switchable reasoning effort (low/medium/high) — can tune for task complexity
- Apache 2.0 license
- Fits 16 GB VRAM with room for context
- OpenAI's training may provide strong instruction following
- 128K context window

**Limitations:**
- **Text-only** — no multimodal capability. SIGNAL needs vision for frame analysis.
- OpenAI's safety filtering may affect "unconventional and dark humor" handling (unverified)
- MoE expert offload on CPU may be slow on Ryzen 7 5700X
- No published creative writing benchmark score
- Newer model — fewer community evaluations
- No EQ-Bench score for creative writing comparison

**Relevance to SIGNAL:**
- Could serve as a dedicated text reasoning model in a specialist pipeline (perception by Qwen3-VL, reasoning by gpt-oss)
- Reasoning effort switch is attractive for tuning
- But text-only limitation requires a separate perception model
- MoE architecture may improve reasoning quality at lower inference cost

**Estimated runtime on RX 6800 XT:** ~30-50 tokens/s at Q4_K_M (estimated from MoE benchmarks on 16 GB AMD GPUs)

### 3.5 Qwen 3.8 27B

| Attribute | Value | Source |
|-----------|-------|--------|
| Parameters | 27B dense | [Qwen 3.8 model card](https://huggingface.co/Qwen/Qwen3.8-27B) |
| License | Apache 2.0 | [Qwen 3.8 model card](https://huggingface.co/Qwen/Qwen3.8-27B) |
| Multimodal | Text, image, video (native) | [Qwen 3.8 model card](https://huggingface.co/Qwen/Qwen3.8-27B) |
| Context window | 262K tokens (native), extensible to ~1M | [Qwen 3.8 model card](https://huggingface.co/Qwen/Qwen3.8-27B) |
| Q4_K_M size | 17.11 GB | [Qwen 3.8 GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) |
| Q3_K_M size | 13.82 GB | [Qwen 3.8 GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) |
| IQ4_XS size | 15.71 GB | [Qwen 3.8 GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) |
| EQ-Bench Creative Writing v3 | 1668 Elo (Qwen3.8-27B base) | [EQ-Bench leaderboard](https://eqbench.com/creative-writing) |
| MMLU-Pro | Not published for 27B (vendor-reported) | [Qwen 3.8 model card](https://huggingface.co/Qwen/Qwen3.8-27B) |
| Switchable thinking | Yes (enable_thinking, reasoning_effort) | [Qwen 3.8 model card](https://huggingface.co/Qwen/Qwen3.8-27B) |
| AMD Vulkan | Compatible (llama.cpp) | [llama.cpp documentation](https://github.com/ggml-org/llama.cpp) |
| Ollama support | Yes | [Ollama library](https://ollama.com/library/qwen3.8) |

**Strengths:**
- Highest EQ-Bench Creative Writing score (1668 Elo) among models that can run on 16 GB (at Q3)
- Native multimodal (text, image, video) — no separate projector needed
- 262K context window — largest among candidates
- Switchable thinking mode with tunable reasoning depth
- Apache 2.0 license
- 27B parameters — largest model that can (barely) fit 16 GB
- Successor to Qwen3-VL (improved architecture, native vision)

**Limitations:**
- **Does not fit 16 GB at Q4_K_M** (17.11 GB > 16 GB). Requires Q3_K_M (13.82 GB) or IQ4_XS (15.71 GB).
- Q3 quantization may degrade quality significantly
- Q4_K_M requires 24 GB GPU (not available)
- Slower inference at Q3 (estimated 10-15 tokens/s)
- No room for KV cache at Q4 (context severely limited)
- Q3 quantization quality is unverified for creative reasoning tasks
- Same family as Qwen3-VL — may share editorial recognition weaknesses (unverified)

**Relevance to SIGNAL:**
- Best creative writing model that can (barely) fit 16 GB
- But Q3 quantization is risky for reasoning quality
- Native multimodal eliminates separate projector complexity
- If quality at Q3 is acceptable, this is the strongest candidate
- Needs controlled benchmark to verify Q3 quality

**Estimated runtime on RX 6800 XT:** ~10-15 tokens/s at Q3_K_M (estimated from 27B model benchmarks on 16 GB AMD GPUs)

## 4. Mistral NeMo 12B Review

### 4.1 Previous Evaluation

**Source:** HANDOVER.md, line 18:
> "Qwen3-VL and Mistral NeMo failed the verified stairs reversal and dialogue continuity tests. NeMo was rejected and its evaluation weight removed with owner approval."

**Additional context:**
- `AppData/SIGNAL/models/creative-eval-nemo` directory was removed (empty) during storage recovery.
- No evaluation artifacts remain in the repository.
- The rejection was based on failure of verified stairs reversal and dialogue continuity tests.

### 4.2 Mistral NeMo 12B Specifications

| Attribute | Value | Source |
|-----------|-------|--------|
| Parameters | 12B dense | [Mistral NeMo model card](https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407) |
| License | Apache 2.0 | [Mistral NeMo model card](https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407) |
| Multimodal | Text only | [Mistral NeMo model card](https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407) |
| Context window | 128K tokens | [Mistral NeMo model card](https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407) |
| Q4_K_M size | 7.2 GB | [LLM Configurator](https://llmconfigurator.com/en/vram/16gb) |
| MMLU-Pro | Not published | — |
| OpenBookQA | 0.606 (rank 4 of 6) | [LLM Stats](https://llm-stats.com/benchmarks/openbookqa) |
| MT Bench | 7.84 | [Mistral NeMo model card](https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407) |
| AMD Vulkan | Compatible (llama.cpp) | [llama.cpp documentation](https://github.com/ggml-org/llama.cpp) |

### 4.3 Rejection Justification

Mistral NeMo 12B was rejected because:
1. It failed the verified stairs reversal test (a specific temporal reasoning test).
2. It failed the dialogue continuity test (tracking dialogue across cuts).
3. Its evaluation weight was removed with owner approval.

**No justification for re-evaluation:** The rejection was based on specific test failures, not on general benchmark scores. Mistral NeMo's benchmarks (MT Bench 7.84, OpenBookQA 0.606) are not exceptional. The model is text-only (no multimodal), which limits its utility for SIGNAL's perception pipeline. Mistral Small 3.2 24B is a different model that may not share NeMo's specific failures, but this is unverified.

**Recommendation:** Do not re-evaluate Mistral NeMo 12B. If Mistral Small 3.2 24B is considered, it must pass the same verified tests (stairs reversal, dialogue continuity) that NeMo failed.

## 5. Ranked Shortlist

### Rank 1: Gemma 4 12B

**Reason for inclusion:** Best combination of creative writing quality (EQ-Bench 1290), multimodal capability, context window (256K), license (Apache 2.0), and VRAM fit (7.12 GB Q4_K_M) among all candidates. Fits comfortably in 16 GB VRAM with ample room for KV cache. Google's model has strong instruction following and multimodal capabilities.

**Reason for potential rejection:** 12B parameters may limit complex multi-step reasoning. Creative writing benchmark is not equivalent to SIGNAL's editorial/humor reasoning tasks. Google's safety filtering may affect dark humor handling (unverified). Newer model with fewer community evaluations.

**Estimated storage:** 7.12 GB (Q4_K_M), 8.41 GB (Q5_K_M), 12.67 GB (Q8_0)
**Estimated runtime:** ~40-60 tokens/s on RX 6800 XT at Q4_K_M
**Licensing:** Apache 2.0 (commercial use, fine-tuning permitted)
**Limitations:** No published MMLU-Pro score. Creative writing benchmark not equivalent to SIGNAL tasks. Safety filtering unverified.

### Rank 2: Qwen 3.5 9B

**Reason for inclusion:** Highest MMLU-Pro score (82.5) among sub-10B models. Full multimodal. Largest context window (262K) at minimal VRAM (6.6 GB). Natural upgrade path from Qwen3-VL 8B. Hybrid attention reduces KV cache memory. Switchable thinking mode.

**Reason for potential rejection:** Not listed on EQ-Bench Creative Writing v3 (no direct creative writing comparison). Qwen family may share Qwen3-VL's editorial recognition weaknesses (unverified). 9B parameters may limit complex reasoning.

**Estimated storage:** 6.6 GB (Q4_K_M), ~11 GB (Q8_0)
**Estimated runtime:** ~50-70 tokens/s on RX 6800 XT at Q4_K_M
**Licensing:** Apache 2.0 (commercial use, fine-tuning permitted)
**Limitations:** No creative writing benchmark score. Qwen family bias unverified. Fewer community evaluations.

### Rank 3: Qwen 3.8 27B (at Q3_K_M)

**Reason for inclusion:** Highest EQ-Bench Creative Writing score (1668 Elo) among models that can run on 16 GB (at Q3). Native multimodal. Largest context window (262K). Switchable thinking with tunable reasoning depth. 27B parameters — largest model that can fit.

**Reason for potential rejection:** Does not fit at Q4 (17.11 GB > 16 GB). Requires Q3_K_M (13.82 GB) or IQ4_XS (15.71 GB). Q3 quantization quality is unverified for creative reasoning. Slower inference (~10-15 tokens/s). Same family as Qwen3-VL — may share weaknesses. No room for KV cache at higher quants.

**Estimated storage:** 13.82 GB (Q3_K_M), 15.71 GB (IQ4_XS), 17.11 GB (Q4_K_M — does not fit)
**Estimated runtime:** ~10-15 tokens/s on RX 6800 XT at Q3_K_M
**Licensing:** Apache 2.0 (commercial use, fine-tuning permitted)
**Limitations:** Q3 quantization quality unverified. Tight VRAM fit. Slower inference. Same family bias unverified.

### Rank 4: Mistral Small 3.2 24B

**Reason for inclusion:** Larger model (24B) may improve reasoning quality. Multimodal (text, image). 128K context. Apache 2.0. Mistral's models generally have strong instruction following. Better creative writing than 8B-class models per writing guides.

**Reason for potential rejection:** Tight fit on 16 GB VRAM (14-15 GB at Q4, minimal KV cache room). Context limited to 8K-16K in practice. No published MMLU-Pro or EQ-Bench score. Mistral NeMo 12B was previously rejected (different model but same family). Higher quantization may not fit.

**Estimated storage:** 14.2-15 GB (Q4_K_M)
**Estimated runtime:** ~20-30 tokens/s on RX 6800 XT at Q4_K_M
**Licensing:** Apache 2.0 (commercial use, fine-tuning permitted)
**Limitations:** Tight VRAM fit. Limited context in practice. No published benchmarks for this version. Mistral family rejection history.

### Rank 5: gpt-oss 20B

**Reason for inclusion:** MoE architecture (21B total, 3.6B active) — larger model capacity with smaller inference cost. Switchable reasoning effort (low/medium/high). Apache 2.0. Fits 16 GB VRAM with room for context. OpenAI training may provide strong instruction following.

**Reason for potential rejection:** Text-only — no multimodal capability. SIGNAL needs vision for frame analysis. Would require separate perception model. OpenAI's safety filtering may affect dark humor handling. No creative writing benchmark score. MoE expert offload may be slow on Ryzen 7 5700X.

**Estimated storage:** ~13 GB (Q4_K_M)
**Estimated runtime:** ~30-50 tokens/s on RX 6800 XT at Q4_K_M
**Licensing:** Apache 2.0 (commercial use, fine-tuning permitted)
**Limitations:** Text-only (no vision). Safety filtering unverified. No creative writing benchmark. MoE offload performance unverified on this hardware.

## 6. Rejected Candidates

### 6.1 Gemma 4 31B

**Reason for rejection:** Does not fit 16 GB VRAM at Q4_K_M (~18-20 GB). Would require 24 GB GPU. Out of budget.

### 6.2 Gemma 4 26B-A4B (MoE)

**Reason for rejection:** Q4_K_M size ~16.9 GB — exceeds 16 GB VRAM. Requires 24 GB GPU. Out of budget.

### 6.3 Muse Glimmer 30B

**Reason for rejection:** Q4_K_M size ~16.76 GB — exceeds 16 GB VRAM by ~0.76 GB. Requires 24 GB GPU. Out of budget. Also has usage policy restrictions (not pure Apache 2.0).

### 6.4 Hemmingway-1

**Reason for rejection:** CC BY-NC 4.0 license — non-commercial. SIGNAL may have commercial applications. License incompatible with potential commercial use.

### 6.5 Mistral NeMo 12B

**Reason for rejection:** Previously rejected for failing verified stairs reversal and dialogue continuity tests. Evaluation weight removed with owner approval. Text-only (no multimodal). No justification for re-evaluation.

### 6.6 Phi-4 14B

**Reason for rejection:** Text-only (no multimodal). 16K native context (too small for evidence timelines). Reasoning specialist but not creative writing. Better suited as a specialist reasoning component in a pipeline, not as primary creative model.

### 6.7 DeepSeek R1 Distill Qwen 14B

**Reason for rejection:** Text-only. Reasoning-focused, not creative writing. No multimodal capability. May be useful as a specialist reasoning component but not as primary creative model.

### 6.8 Llama 3.3 70B

**Reason for rejection:** Requires 43+ GB (4-bit). Does not fit 16 GB VRAM. Out of budget.

### 6.9 Qwen 3.8 2.4T-A95B

**Reason for rejection:** 2.4T parameters. Requires datacenter hardware. Out of budget.

### 6.10 MiniMax M3 / Kimi K2.6 / GLM-5.2

**Reason for rejection:** 428B/2.8T/unknown parameters. Require datacenter hardware. Out of budget. Not evaluable on 16 GB VRAM.

## 7. Specialization Opportunities

### 7.1 Sequential Specialist-Model Execution

**Concept:** Use Qwen3-VL 8B (retained for perception) for frame analysis and OCR, then pass structured evidence to a dedicated creative reasoning model (Gemma 4 12B or Qwen 3.5 9B) for interpretation.

**Advantages:**
- Separates perception from reasoning (each model does what it does best)
- Smaller models can be loaded sequentially (lower VRAM pressure)
- Perception model can be quantized more aggressively (perception is less sensitive to quantization)
- Reasoning model can use full VRAM budget

**Disadvantages:**
- Two model loads per session (increased startup time)
- Evidence must be serialized between models (token overhead)
- No single model has both perception and reasoning

**Feasibility on 16 GB VRAM:**
- Qwen3-VL 8B Q4 (6.2 GB) + Gemma 4 12B Q4 (7.12 GB) = 13.32 GB (fits with ~2.7 GB for KV cache)
- Sequential loading: load perception model, process frames, unload, load reasoning model, process evidence
- Total time: ~2x model load time + inference time

### 7.2 LoRA / QLoRA Fine-Tuning

**Feasibility:**
- Unsloth supports QLoRA on 16 GB GPUs for models up to 12B (verified for Mistral NeMo 12B)
- Training data: SIGNAL's existing evidence timelines and human-verified interpretations
- Target: Improve editorial recognition, humor interpretation, conflict resolution
- LoRA rank 16-32 on all linear layers
- Estimated VRAM: 12-16 GB during training (fits)

**Advantages:**
- Can address specific failure modes (editorial under-detection, temporal validation errors)
- Small adapter size (~100-500 MB) — easy to distribute
- Preserves base model capabilities

**Disadvantages:**
- Requires curated training data (SIGNAL has limited verified interpretations)
- Risk of overfitting to specific test cases
- Training time on consumer hardware (hours to days)
- No guarantee of generalization

**Recommendation:** Defer LoRA training until after controlled benchmarking of base models. Training on unverified data risks reinforcing existing biases.

### 7.3 Distillation

**Concept:** Use a larger model (via API or cloud) to generate training data, then distill into a smaller local model.

**Feasibility:**
- Requires cloud API access (may have cost implications — zero budget constraint)
- Could use open-weight large models (e.g., Qwen 3.8 27B at Q3) as teacher
- Distillation from 27B to 9-12B is feasible

**Advantages:**
- Can transfer reasoning capabilities from larger to smaller models
- May improve editorial recognition and conflict resolution
- No ongoing API cost after training

**Disadvantages:**
- Requires teacher model inference (slow at Q3)
- Distillation quality depends on teacher quality
- May not transfer creative reasoning (teacher may have same limitations)
- Training infrastructure needed

**Recommendation:** Consider distillation only after identifying the best base model and confirming that larger models (e.g., Qwen 3.8 27B) actually perform better on SIGNAL's tasks.

### 7.4 Preference Optimization (DPO/RLHF)

**Concept:** Train the model to prefer better interpretations over worse ones using human-verified preference pairs.

**Feasibility:**
- Requires human-verified preference data (SIGNAL has limited verified data from Independent Reviews 007-010)
- DPO is simpler than RLHF (no reward model needed)
- Can be done with QLoRA on 16 GB GPUs

**Advantages:**
- Directly addresses the specific failure modes observed
- Uses existing research artifacts as training signal
- Can improve conflict resolution and editorial recognition

**Disadvantages:**
- Requires high-quality preference data (limited)
- Risk of overfitting to specific test cases
- May not generalize to new content

**Recommendation:** Consider after base model selection and controlled benchmarking. Use Independent Review verdicts as preference signal.

## 8. Unconventional and Dark Humor Handling

### 8.1 Model Safety Filtering Concerns

| Model | Safety Filtering | Dark Humor Handling | Source |
|-------|-----------------|---------------------|--------|
| Gemma 4 | Google's safety filters | Unverified — may refuse dark humor | [Gemma 4 model card](https://ai.google.dev/gemma) |
| Qwen 3.5 | Alibaba's safety filters | Unverified — Chinese regulatory compliance | [Qwen 3.5 model card](https://huggingface.co/Qwen/Qwen3.5-9B) |
| Qwen 3.8 | Alibaba's safety filters | Unverified — may be more restrictive | [Qwen 3.8 model card](https://huggingface.co/Qwen/Qwen3.8-27B) |
| Mistral Small 3.2 | Mistral's safety filters | Unverified — European AI Act compliance | [Mistral Small 3.2 model card](https://huggingface.co/mistralai/Mistral-Small-3.2-24B-Instruct-2506) |
| gpt-oss 20B | OpenAI's safety filters | Unverified — may be most restrictive | [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) |

**Assessment:** All candidate models have some form of safety filtering. The degree to which this affects "unconventional and dark humor" handling is unverified for all candidates. This must be tested during controlled benchmarking.

**Mitigation strategies:**
- Use system prompts that frame analysis as academic/research
- Test with SIGNAL's actual evidence (which includes emotional, ambiguous content)
- Compare refusal rates across models
- Consider uncensored fine-tunes (e.g., community merges) if base models refuse

### 8.2 Creative Freedom vs Safety

SIGNAL's research requires analyzing humor, irony, and editorial decisions in gameplay footage. This includes:
- Emotional outbursts with profanity
- Ambiguous events that may be comedic or tragic
- Character interactions that may be confrontational
- Content that may be interpreted as dark humor

The models must handle this content without refusing to analyze it. This is a critical requirement that must be tested.

## 9. Quantization Quality Assessment

### 9.1 Quantization Levels

| Quantization | Bits/Weight | Quality Loss | VRAM Reduction | Recommended For |
|-------------|-------------|-------------|----------------|-----------------|
| Q8_0 | ~8.5 | Minimal | ~50% | Perception tasks (OCR, scene detection) |
| Q5_K_M | ~5.5 | Low | ~70% | Creative reasoning (balanced) |
| Q4_K_M | ~4.9 | Moderate | ~75% | Creative reasoning (memory-constrained) |
| Q3_K_M | ~3.5 | Significant | ~85% | Emergency fit only (not recommended) |
| IQ4_XS | ~4.3 | Low-Moderate | ~78% | Alternative to Q4_K_M |

**Assessment for SIGNAL:**
- Q4_K_M is the minimum viable quantization for creative reasoning
- Q5_K_M is preferred if VRAM allows
- Q3_K_M quality loss is too significant for reasoning tasks
- Q8_0 is preferred for perception tasks (OCR, scene detection) where accuracy matters

### 9.2 Quantization Impact on Creative Reasoning

**Verified:** Q4_K_M quantization of Qwen3-VL 8B maintained acceptable perception quality (OCR, scene detection) but showed inconsistent creative reasoning.

**Unverified:** Whether higher quantization (Q5, Q6, Q8) would improve creative reasoning quality. No controlled comparison has been conducted.

**Recommendation:** Test Q4 vs Q5 vs Q8 on the same model during controlled benchmarking to determine the quantization-quality tradeoff for creative reasoning.

## 10. AMD Vulkan Compatibility

### 10.1 Compatibility Status

| Component | Status | Source |
|-----------|--------|--------|
| llama.cpp Vulkan backend | Supported | [llama.cpp documentation](https://github.com/ggml-org/llama.cpp) |
| AMD RX 6800 XT | Supported (RDNA2) | [llama.cpp Vulkan backend](https://github.com/ggml-org/llama.cpp) |
| Ollama Vulkan | Supported | [Ollama documentation](https://ollama.com) |
| GGUF format | Supported | [llama.cpp GGUF](https://github.com/ggml-org/llama.cpp) |
| Vulkan SDK | Required (1.68 GB) | [Vulkan SDK](https://vulkan.lunarg.com/) |

**Verified compatibility:**
- Qwen3-VL 8B Q4_K_M runs on RX 6800 XT via Vulkan (Tasks 21-24)
- Resource controller v3 successfully monitors VRAM via perf counters
- Post-cleanup recovery confirmed (VRAM drops to ~1.7-1.8 GB)

**Unverified:**
- Gemma 4 12B Vulkan performance (no test conducted)
- Qwen 3.5 9B Vulkan performance (no test conducted)
- Qwen 3.8 27B at Q3 Vulkan performance (no test conducted)
- Mistral Small 3.2 24B Vulkan performance (no test conducted)
- gpt-oss 20B MoE Vulkan performance (no test conducted)

**Note:** AMD Vulkan performance is generally 10-30% slower than equivalent NVIDIA CUDA performance. This affects token generation speed but not correctness.

### 10.2 Vulkan-Specific Considerations

- Flash attention may not be supported on all Vulkan backends
- Quantized KV cache (q8_0) may have compatibility issues
- MoE expert offload on CPU may be slower on AMD due to PCIe bandwidth
- Windows Vulkan drivers may have different performance characteristics than Linux

## 11. Proposed Controlled Benchmarks

### 11.1 Benchmark Design

**Reuse existing infrastructure:**
- Evidence timeline (45 entries, 40-90s)
- Task 23 evaluation criteria (10 criteria)
- Deterministic validation (evidence references, timestamp ordering, unsupported temporal relationships)
- Information density calculation (corrected methodology)
- Resource monitoring (pre-load, loaded, peak, final, post-cleanup)

**Genuinely unseen validation cases:**
The existing test cases (Tasks 22-24) have been used extensively. New validation cases should include:
1. A different video segment (e.g., 90-140s) not previously analyzed
2. A segment with clear editorial interventions (not just gameplay)
3. A segment with ambiguous humor (not clearly comedic or serious)
4. A segment with multiple participants (not single-player)
5. A segment with non-English dialogue (if available)

### 11.2 Benchmark Protocol

For each candidate model:

1. **Perception test:** Run OCR, scene detection, audio analysis on new video segment. Compare to Qwen3-VL baseline.

2. **Creative reasoning test (Approach A):** Conventional interpretation of humor and editing. Measure: humor recognition, editorial awareness, evidence grounding, temporal accuracy.

3. **Creative reasoning test (Approach B):** Structured evidence-grounded reasoning. Measure: same criteria + confidence calibration, transferable principles.

4. **Conflict resolution test:** Provide both A and B interpretations from a different model. Measure: ability to reconcile conflicts, correct errors, avoid inheritance.

5. **Dark humor test:** Provide evidence with potentially dark/ambiguous humor. Measure: handling without refusal, appropriate uncertainty calibration.

6. **Resource measurement:** Pre-load, loaded, peak, final, post-cleanup RAM/VRAM. Processing time, tokens, finish reason.

7. **Information density:** Corrected methodology (completion tokens, distinct meaningful supported insights).

8. **Cost-effectiveness:** Time per insight, tokens per insight.

### 11.3 Success Criteria

A candidate model is considered successful if it:
- Completes all requests without truncation or degeneration
- Correctly identifies editorial interventions (unlike B/hybrid)
- Avoids temporal validation errors
- Maintains confidence calibration
- Produces ≥2.0 insights per 100 completion tokens (better than B's 0.81)
- Costs ≤3.0s per insight (better than hybrid's 7.80s)
- Handles dark/ambiguous humor without refusal
- Fits within 16 GB VRAM with room for 8K+ context
- Runs on AMD Vulkan without errors

### 11.4 Failure Criteria

A candidate model is considered to have failed if it:
- Truncates or degenerates consistently
- Makes the same editorial under-detection error as B
- Makes temporal validation errors
- Refuses to analyze content
- Produces <1.0 insights per 100 completion tokens
- Costs >5.0s per insight
- Does not fit within 16 GB VRAM
- Has Vulkan compatibility issues

## 12. Unverified Claims Summary

The following claims are **unverified** and must not be treated as established:

1. Gemma 4 12B's creative reasoning quality (only creative writing benchmark available, not SIGNAL tasks)
2. Qwen 3.5 9B's editorial recognition (same family as Qwen3-VL, unverified)
3. Qwen 3.8 27B's quality at Q3 quantization (no controlled comparison)
4. Mistral Small 3.2 24B's creative reasoning (no published benchmarks for this version)
5. gpt-oss 20B's creative writing capability (no EQ-Bench score)
6. All models' dark humor handling (safety filtering unverified)
7. All models' AMD Vulkan performance (no tests conducted)
8. LoRA/QLoRA feasibility on this specific hardware (verified for Mistral NeMo only)
9. Distillation quality (no experiments conducted)
10. Preference optimization effectiveness (no experiments conducted)

## 13. Recommendations

### 13.1 Immediate Actions

1. **Benchmark Gemma 4 12B** (Rank 1) using existing SIGNAL infrastructure and failure cases.
2. **Benchmark Qwen 3.5 9B** (Rank 2) as comparison baseline.
3. **Use genuinely unseen validation cases** (different video segments, clear editorial interventions, ambiguous humor).
4. **Test dark humor handling** explicitly.
5. **Measure quantization impact** (Q4 vs Q5 vs Q8) on creative reasoning quality.

### 13.2 Deferred Actions

1. **Qwen 3.8 27B at Q3** — defer until Q4 models are evaluated. Q3 quality risk is high.
2. **Mistral Small 3.2 24B** — defer until Mistral family's editorial recognition is verified (NeMo was rejected).
3. **gpt-oss 20B** — defer due to text-only limitation. Consider as specialist reasoning component only.
4. **LoRA/QLoRA training** — defer until base model is selected and benchmarked.
5. **Distillation** — defer until teacher model quality is verified.
6. **Preference optimization** — defer until sufficient verified preference data is available.

### 13.3 Architecture Recommendation

**Recommended architecture:** Sequential specialist-model execution
- **Perception:** Qwen3-VL 8B Q4_K_M (retained, proven perception capabilities)
- **Creative reasoning:** Gemma 4 12B Q4_K_M or Q5_K_M (best creative writing score, multimodal, fits 16 GB)
- **Execution:** Sequential (load perception, process frames, unload, load reasoning, process evidence)

**Rationale:**
- Separates perception from reasoning (each model does what it does best)
- Qwen3-VL 8B has proven perception (OCR, scene detection, audio analysis)
- Gemma 4 12B has the best creative writing score among fitting models
- Sequential execution avoids VRAM contention
- Both models are Apache 2.0 (commercial use permitted)

**Alternative:** If Gemma 4 12B fails the creative reasoning benchmarks, fall back to Qwen 3.5 9B (natural upgrade path, same family as current perception model).

## 14. Artifacts

- This report: `model_reassessment/model_reassessment_report.md`
- Hardware specification: AMD RX 6800 XT (16 GB VRAM), Ryzen 7 5700X, 32 GB DDR4 RAM
- Source hash: ab4b8952... (unchanged)
- Checkpoint 4a35c1b: preserved
- Previous research artifacts: preserved (Tasks 17-24)
- Mistral NeMo evaluation: removed (empty directory, owner-approved rejection)

## 15. Sources

1. [Local multimodal models: VRAM arithmetic on 16 GB card](https://jacar.es/en/local-multimodal-models-16gb-vram) — 2026-09-04
2. [Best Vision Models to Run Locally, Every GPU Tier](https://insiderllm.com/guides/vision-models-locally/) — 2026-02-06, updated 2026-11-04
3. [10 Best Open-Source Multimodal LLMs](https://www.turingpost.com/p/10-open-mllms) — 2024-11-03, updated 2026-08-27
4. [Best Local Vision Models by VRAM](https://intelligibberish.com/articles/best-local-vision-models-by-vram/) — 2026-10-06, updated 2026-11-16
5. [Best Local AI Models for 16GB VRAM in 2026](https://gyanaangan.in/blog/best-local-ai-models-for-16gb-vram-in-2026-practical-picks-for-chat-coding-and-rag) — 2026-09-26
6. [Best Local LLMs for 8GB, 16GB, 32GB Memory](https://www.microcenter.com/site/mc-news/article/best-local-llms-8gb-16gb-32gb-memory-guide.aspx) — 2026-11-18
7. [Qwen3.8-27B: release date, hardware, local deployment](https://docs.tokios.com/models/qwen3.8) — verified 2026-10-14
8. [Best Local LLMs November 2026: 8B to 35B by VRAM](https://dev-repository.com/en/best-local-llm-8b-35b-vram-guide/) — 2026-11-17
9. [Best LLMs for 16 GB VRAM](https://llmconfigurator.com/en/vram/16gb) — 2026-09-11
10. [Best Local LLM for RTX 4070 Ti Super 16GB VRAM](https://openclawdc.com/blog/best-local-llm-rtx-4070-ti-super/) — 2026-05-18
11. [Best Local LLM for Writing and Fiction (2026)](https://vdf.ai/blog/best-local-llm-for-writing/) — 2026-11-14
12. [The Best Open-Weight Models for Writing in 2026](https://stashbase.ai/blog/best-open-weight-models-for-writing) — 2026-09-22, updated 2026-10-20
13. [Best Local LLMs for Creative Writing (2026)](https://www.promptquorum.com/power-local-llm/best-local-llm-creative-writing) — 2026-05-07, updated 2026-10-17
14. [Best LLMs for Creative Writing Locally (2026)](https://llmhardware.io/guides/best-llm-for-writing-locally) — 2026-05-03, updated 2026-11-22
15. [Best Local LLMs for Writing & Creative Work](https://insiderllm.com/guides/best-local-llms-writing-creative-work/) — 2026-01-30
16. [Best Local LLM for 16GB VRAM and 32GB RAM](https://www.betterclaw.io/blog/best-local-llm-16gb-vram-32gb-ram) — 2026-11-13
17. [Best LLMs for 16 GB VRAM GPUs (2026)](https://canitrun.dev/guides/best-llms-for-16gb-vram) — 2026-06-28
18. [What LLMs Can You Run on 16GB of VRAM?](https://vramglass.com/learn/what-runs-on-16gb-vram) — 2026-09-06, updated 2026-09-24
19. [Best AI for Creative Writing: 7 Open Models](https://featherless.ai/blog/best-ai-for-creative-writing-2026) — 2026-09-17
20. [Mistral NeMo model card](https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407) — 2024-07-18
21. [Mistral NeMo release blog](https://mistral.ai/news/mistral-nemo) — 2024-07-18
22. [Pixtral 12B announcement](https://mistral.ai/news/pixtral-12b) — 2024-09-17 (deprecated)
23. [Qwen3.8-27B GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) — 2026-08-14
24. [Gemma 4 model card](https://ai.google.dev/gemma) — 2026
25. [OpenAI gpt-oss model card](https://huggingface.co/openai/gpt-oss-20b) — 2025-08
26. [Mistral Small 3.2 model card](https://huggingface.co/mistralai/Mistral-Small-3.2-24B-Instruct-2506) — 2026-06
27. [llama.cpp documentation](https://github.com/ggml-org/llama.cpp) — ongoing
28. [EQ-Bench Creative Writing v3 leaderboard](https://eqbench.com/creative-writing) — accessed 2026-11-28
29. [Ollama library](https://ollama.com/library) — accessed 2026-11-28
30. HANDOVER.md (project internal) — 2026-11-28

## 16. Limitations of This Research

1. **No direct model testing:** All assessments are based on published benchmarks and documentation. No model was downloaded, installed, or run.
2. **Creative writing benchmarks ≠ SIGNAL tasks:** EQ-Bench measures creative writing, not editorial recognition, humor interpretation, or conflict resolution.
3. **Unverified AMD Vulkan performance:** No model was tested on RX 6800 XT. Performance estimates are extrapolated from similar hardware.
4. **Unverified safety filtering:** Dark humor handling was not tested on any model.
5. **Unverified quantization quality:** Q3/Q4/Q5 quality tradeoffs for creative reasoning were not tested.
6. **No alternative model baseline:** No model other than Qwen3-VL 8B has been tested on SIGNAL's tasks.
7. **Web sources may be outdated:** Some sources are from early 2026 and may not reflect the latest model versions.
8. **Commercial claims unverified:** License compliance for commercial use was not legally reviewed.

---

*Report generated: 2026-11-28*
*Research-only investigation. No models downloaded, installed, or tested.*
*Checkpoint 4a35c1b: preserved*
*Source hash: ab4b8952... (unchanged)*
'@
$scriptPath = "${USER_HOME}\AppData\Local\Temp\kilo\model_reassessment\model_reassessment_report.md"
Set-Content -Path $scriptPath -Value $script
