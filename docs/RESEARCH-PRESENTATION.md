# SIGNAL Research & Development Presentation

## Research Progression (Tasks 17—24, Phase 3)

```mermaid
graph LR
    A[Task 17: OCR] --> B[Task 18: Scene/Motion]
    B --> C[Task 19: Audio]
    C --> D[Task 20: Candidate Discovery]
    D --> E[Task 21: Semantic Coverage]
    E --> F[Task 22: Narrative Intelligence]
    F --> G[Task 23: Humor/Editorial]
    G --> H[Task 24: Hybrid Synthesis]
    H --> I[Phase 3: Model Reassessment]
    I --> J[Task 5: GPT-OSS 20B Evaluation]
```

## Conventional vs Structured vs Hybrid

| Approach | Finish | Tokens | Time | Insights/100tok | Cost/Insight |
|----------|--------|--------|------|-----------------|--------------|
| A (Conventional) | stop | 2435 | 11.1s | 2.79 | 1.47s |
| B (Structured) | length | 3698 | 28.3s | 0.81 | 1.81s |
| C (Hybrid) | length | 3072 | 65.0s | 0.39 | 7.80s |

**Finding:** Hybrid did not improve over A or B individually. Qwen3-VL 8B suspended as primary creative reasoning model.

## GPT-OSS 20B Evaluation (Phase 3, Task 5)

**Decision: PROMISING, with conditions.** GPT-OSS 20B (native MXFP4) reasons over grounded evidence (text-only; no direct video input). On the dimensions that previously defeated Qwen3-VL 8B and the hybrid synthesis, it performed markedly better at low and medium effort.

| Reported measurement (0–4 rubric) | Low | Medium |
|-----------------------------------|-----|--------|
| Overall | 3.62 | 3.60 |
| Humor comprehension | 2.50 | 2.60 |
| Creative decision quality | 3.21 | 3.42 |
| Output completion | 14/14 | 11/14 |

High effort: 0/4 usable at 2048 tokens; 1/4 at 4096 tokens. 36 requests, 0 errors/aborts, ~8.04 GB peak VRAM, ~22–27 tok/s.

**Disclosures:** single 50-second Rust evidence base; no held-out footage; historical (not controlled) Qwen comparisons; single-rater scoring; no demonstrated autonomous editing quality; production integration not authorized. Scores are not general-intelligence percentages. Full report: [Task 5 research report](../research/model_reassessment/gpt_oss_20b_creative_evaluation/research_report.md).

## Model Reassessment Shortlist

| Rank | Model | Params | VRAM (est.) | License | Multimodal |
|------|-------|--------|-------------|---------|------------|
| 1 | gpt-oss-20b MXFP4 | 21B/3.6B | 14.9 GB (8K) | Apache 2.0 | Text |
| 2 | Gemma 4 12B Q5_K_M | 12B | 11.2 GB (8K) | Apache 2.0 | Yes |
| 3 | Qwen 3.5 9B Q4_K_M | 9B | 9.3 GB (8K) | Apache 2.0 | Yes |
| 4 | Phi-4 14B Q4_K_M | 14B | 12.0 GB (8K) | MIT | Text |
| 5 | DeepSeek R1 Distill 14B | 14B | 11.5 GB (8K) | MIT | Text |

## Feature Maturity Matrix

| Feature | Status |
|---------|--------|
| Game capture (OBS game hook) | Owner-verified |
| Replay buffer + pause/resume | Owner-verified |
| Game recognition | Owner-verified |
| Alt+Tab lifecycle | Owner-verified |
| Multimodal perception | Experimentally demonstrated |
| Evidence timeline | Experimentally demonstrated |
| Narrative intelligence | Experimentally demonstrated |
| Humor/editorial intelligence | Experimentally demonstrated |
| Hybrid synthesis | Partially implemented |
| Model reassessment | Task 5 complete (approved with conditions) |
| Linux desktop (Ubuntu x86_64) | Validated (CI) |
| Linux desktop (Fedora / Arch) | Unverified |
| Autonomous publishing | Planned |

## Reusable Infrastructure

- Resource safety controller v3 (DXGI capacity enforcement, perf counter monitoring)
- Evidence pipeline (OCR, scene, audio, candidate discovery)
- Evaluation framework (frozen criteria, deterministic validation)
- Reporting standard (structured reports with metrics)
- Inference harness (llama-server Vulkan)
- Validation methodology (independent review process)

## Next Steps

1. Maximum-Capability Pipeline Reassessment — source-code investigation of candidate systems (VideoRAG, Video-RAG, WeMM-Video, MOSS-VL, TimeChat, StreamOV), subject to source availability. **Not yet performed.**
2. Independent review of any follow-on evaluation (Review 013+).
3. No production integration, training, or model downloads without separate owner approval.
