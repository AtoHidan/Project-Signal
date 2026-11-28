# SIGNAL Research & Development Presentation

## Research Progression (Tasks 17–24)

`mermaid
graph LR
    A[Task 17: OCR] --> B[Task 18: Scene/Motion]
    B --> C[Task 19: Audio]
    C --> D[Task 20: Candidate Discovery]
    D --> E[Task 21: Semantic Coverage]
    E --> F[Task 22: Narrative Intelligence]
    F --> G[Task 23: Humor/Editorial]
    G --> H[Task 24: Hybrid Synthesis]
    H --> I[Phase 3: Model Reassessment]
`

## Conventional vs Structured vs Hybrid

| Approach | Finish | Tokens | Time | Insights/100tok | Cost/Insight |
|----------|--------|--------|------|-----------------|--------------|
| A (Conventional) | stop | 2435 | 11.1s | 2.79 | 1.47s |
| B (Structured) | length | 3698 | 28.3s | 0.81 | 1.81s |
| C (Hybrid) | length | 3072 | 65.0s | 0.39 | 7.80s |

**Finding:** Hybrid did not improve over A or B individually. Qwen3-VL 8B suspended as primary creative reasoning model.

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
| Model reassessment | In progress |
| Linux desktop | Planned |
| Autonomous publishing | Planned |

## Reusable Infrastructure

- Resource safety controller v3 (DXGI capacity enforcement, perf counter monitoring)
- Evidence pipeline (OCR, scene, audio, candidate discovery)
- Evaluation framework (frozen criteria, deterministic validation)
- Reporting standard (structured reports with metrics)
- Inference harness (llama-server Vulkan)
- Validation methodology (independent review process)

## Next Steps

1. Controlled evaluation of gpt-oss-20b MXFP4 on unseen video segment
2. Comparison against Gemma 4 12B baseline
3. Dark humor handling test
4. Resource usage measurement
5. Independent review (Review 012)
