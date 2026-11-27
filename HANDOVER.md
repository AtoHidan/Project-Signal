# Handover

Current baseline: v0.6.0.dev0. Public claims of production readiness are not warranted. Existing release artifacts and owner databases stay local.

- The v0.5 synthesis failure was 12,404 prompt tokens against a 12,288-token context, with no room for output. v0.6 uses token preflight, output reserves, and chapter synthesis. The full reference completed but produced no usable consolidated principles.
- Failed creative job 13 used an edited CrossFire trailer and did not yield a supported edit. Cutpoint rendered playable comparisons but interrupted dialogue; the owner preferred the original. CutSense required a script. Neither is approved for integration.
- Qwen3-VL and Mistral NeMo failed the verified stairs reversal and dialogue continuity tests. NeMo was rejected and its evaluation weight removed with owner approval. BO7 raw gameplay remained a holdout: staged planning dropped one quiet window but still misattributed events, and both workflows missed the victory candidate. No montage passed review.
- Phase 2 was stopped on request. The installed build exposes a timestamp-aware native video path in source, but the Windows buffered probe failed experimentally. Ordered images linked the stairs viewpoint transition; an isolated frame also recognized spectator mode. BO7 victory was readable at higher-resolution sampling. This is not a final comparative score. Capture overhead, audio/playback issues, overlay behavior and reliable creative acceptance remain open.

## Exact Local Resume

Do not resume AI or capture experiments as part of repository preparation. With separate approval, read the corresponding retained owner checkpoints: `docs/CREATIVE-RD-CHECKPOINT.md`, `docs/EDITING-ENGINE-EVALUATION.md`, `docs/CREATIVE-MODEL-EVALUATION.md`, `docs/CREATIVE-LAB-PHASE-1.md` and `docs/HYBRID-INTELLIGENCE-PHASE-2.md`. They are intentionally excluded from Git. Run shared smoke checks as described in [DEVELOPMENT.md](DEVELOPMENT.md).

Phase 2 raw responses and frozen questions are in the owner-only scratch directory `SIGNAL-Hybrid-Phase2` under the Kilo temp root. The runner beside it is `signal_hybrid_phase2.py`. On the Windows evidence machine, inspect existing result JSONs and check whether `decoder` links remain after stopping before any rerun. In PowerShell at workspace root set `$env:PYTHONPATH="$PWD"` and invoke `.\.venv\Scripts\python.exe -B "$env:LOCALAPPDATA\Temp\kilo\signal_hybrid_phase2.py" --resume` only after checking the runner's resume constraints and backing up existing logs; it skips existing result filenames, including failed native requests. The installed mtmd CLI local-file route remains untested. Never upload raw evidence, and do not conflate a working decoder with adequate temporal reasoning.
