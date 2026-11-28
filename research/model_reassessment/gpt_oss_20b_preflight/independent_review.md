# Independent Review — gpt-oss-20b Preflight

## Status: NOT PERFORMED

No automatic Supervisor agent was invoked. The installed agent tooling does not support automatic Supervisor invocation for this task.

This report is provided for manual independent review.

## Review Scope (for manual reviewer)

The reviewer should independently inspect:
1. Windows regression validation (56 tests passed, 0 failed)
2. Model and artifact identity (gpt-oss-20b, 20.9B params, 3.6B active, Apache 2.0)
3. Runtime compatibility (llama.cpp build 12777, gpt-oss in --help, Vulkan0 detected)
4. Vulkan and MXFP4 support (documented, not runtime-tested)
5. Memory calculations (12.1 GB weights + overhead, 13.2 GB usable VRAM)
6. Proposed command-line validity (flags verified in --help output)
7. Resource safety (4 GiB RAM, 4 GiB commit, 2 GiB VRAM headroom)
8. Benchmark methodology (diagnostic cases, evidence-sufficiency comparison)
9. Unsupported assumptions (MXFP4 Vulkan perf, safety filtering, creative quality)
10. Readiness for controlled download (READY WITH CONDITIONS)

## Reviewer Notes

- MXFP4 Vulkan performance on RX 6800 XT is UNVERIFIED (verified on RX 7800 XT, 890M, 8060S)
- Creative writing benchmarks (EQ-Bench) are NOT predictive of SIGNAL tasks
- LoRA/QLoRA training on AMD under Windows is NOT feasible
- No model has been downloaded or loaded
- All measurements are from system telemetry, not model inference