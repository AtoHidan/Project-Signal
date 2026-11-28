# gpt-oss-20b Technical Preflight Report

## Phase 3, Task 3

## 1. Executive Summary

**Decision Gate: READY WITH CONDITIONS**

gpt-oss-20b MXFP4 is technically feasible on the owner's hardware (AMD RX 6800 XT, 16 GB VRAM, 32 GB RAM) using the installed llama.cpp Vulkan runtime (build 12777). The model is officially supported by the runtime, runs natively in MXFP4 format, and fits within 16 GB VRAM with appropriate configuration.

**Recommended artifact**: gpt-oss-20b-MXFP4.gguf from ggml-org/gpt-oss-20b-GGUF
**Required download**: 12.1 GB
**Preferred configuration**: Configuration B (selective CPU expert offloading)
**Conservative fallback**: Configuration C (reduced context, more offloading)

## 2. Model Identity

| Attribute | Value | Source |
|-----------|-------|--------|
| Parameters | 20.9B total, 3.6B active per token | OpenAI model card |
| Architecture | MoE transformer, 24 layers, 32 experts (4 active) | OpenAI model card |
| License | Apache 2.0 | OpenAI model card |
| Multimodal | Text only | OpenAI model card |
| Context window | 128K tokens | OpenAI model card |
| Native format | MXFP4 (4.25 bits/param) | OpenAI model card |
| Harmony format | Required for correct operation | OpenAI model card |
| Reasoning levels | Low, Medium, High (system prompt control) | OpenAI model card |

## 3. Runtime Verification

- **Executable**: SIGNAL V0.3 BACKUP/appdata/SIGNAL/models/llama-vulkan/llama-server.exe
- **Version**: 1.1.0-dev, build 12777, commit caea914e9
- **Compiler**: Clang 22.1.8, Windows x86_64
- **Backend**: Vulkan0: AMD Radeon RX 6800 XT (16368 MiB, 15569 MiB free)
- **gpt-oss architecture**: Listed in --help output (VERIFIED)
- **MXFP4**: Native format for gpt-oss, supported implicitly via architecture (documented, not runtime-tested)
- **Flash attention**: Supported (-fa flag)
- **KV cache quantization**: Supported (-ctk/-ctv: f16, q8_0, q4_0, etc.)
- **CPU MoE offloading**: Supported (--cpu-moe, --n-cpu-moe)
- **MoE cache**: Supported (--moe-cache-mib, --moe-cache-cpu-share)
- **Jinja template**: Supported (--jinja, required for harmony format)

## 4. System Resources (Measured)

| Resource | Total | Available | Usable (after safety) |
|----------|-------|-----------|----------------------|
| Physical RAM | 31.92 GB | 22.51 GB | 18.51 GB |
| System commit | 38.8 GB | 20.82 GB | 16.82 GB |
| Dedicated VRAM | 15.98 GB | 15.20 GB | 13.20 GB |
| Disk (C:) | 303.29 GB used | 160.21 GB free | 160.21 GB |
| Pagefile | Enabled (~6.9 GB) | | |

## 5. Configuration Comparison

See configuration_comparison.json for full details.

**Preferred: Configuration B** (selective CPU expert offloading)
- Command: `llama-server -m gpt-oss-20b-MXFP4.gguf --ctx-size 8192 --jinja -fa -b 2048 -ub 512 -ngl 99 --n-cpu-moe 8 -ctk q8_0 -ctv q8_0`
- VRAM: ~12.0 GB (within 13.2 GB usable)
- RAM: ~4.0 GB (within 18.5 GB usable)
- Context: 8192 tokens
- Safety margin: 1.2 GB VRAM, 18.5 GB RAM

**Fallback: Configuration C** (conservative hybrid)
- Command: `llama-server -m gpt-oss-20b-MXFP4.gguf --ctx-size 4096 --jinja -fa -b 1024 -ub 256 -ngl 99 --n-cpu-moe 16 -ctk q4_0 -ctv q4_0`
- VRAM: ~10.0 GB
- RAM: ~6.0 GB
- Context: 4096 tokens

## 6. Windows Regression Validation

See windows_regression_report.md for full details.

- 56 tests passed, 0 failed
- Application imports successfully
- Native media executable and backup verified
- No regressions detected

## 7. Sequential Specialist Architecture

gpt-oss-20b is suitable as a dedicated reasoning specialist:
- Text-only (acceptable in separated architecture)
- Qwen3-VL handles perception (OCR, scene, audio)
- gpt-oss handles creative reasoning over evidence
- Resource controller can enforce exclusive heavy-model ownership
- Models loaded sequentially, not simultaneously

## 8. Independent Review

No automatic Supervisor agent was invoked. The installed agent tooling does not support automatic Supervisor invocation. This report is provided for manual independent review.

## 9. Mandatory Post-Download Validation

After download approval:
1. Load model with Configuration B
2. Measure actual VRAM/RAM at 4K, 8K, 12K, 16K context
3. Verify no OOM or device lost
4. Test harmony format prompt/response
5. Test reasoning level control (low/medium/high)
6. Run benchmark plan on diagnostic cases
7. Compare evidence-sufficiency (Condition A vs B)

## 10. Decision Gate

**READY WITH CONDITIONS**

Conditions:
1. No model download without explicit owner approval
2. MXFP4 Vulkan performance on RX 6800 XT unverified (verified on other AMD GPUs)
3. Creative writing benchmarks not predictive of SIGNAL tasks
4. LoRA/QLoRA training on AMD under Windows not feasible
5. Safety filtering may affect dark humor (unverified)