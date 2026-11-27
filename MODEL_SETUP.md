# Local Model Setup

The shared repository contains no AI weights, proprietary media, or installed runtimes. Core tests use synthetic inputs and mocked inference. Do not install a model just to run those tests.

For authorized Windows runtime tests, provision an isolated profile via `SIGNAL_DATA_DIR` and set its `model_dir` to the approved existing local model store in local settings, not in Git. The default Windows store is `%LOCALAPPDATA%/SIGNAL/models`; see `signal_studio/models.py` for supported pack IDs, file names, runtime verification and revisions. Benchmark identity: Qwen3-VL-8B-Instruct Q4_K_M with matching Q8_0 projector, official GGUF revision `f982a07559d4a2f6c8744d840bf6fccab30eea96`, llama.cpp Windows Vulkan build 12777 (`caea914e9`). Retain and verify the pack manifests, SHA-256, licenses and runtime provenance. Download only a named approved pack; keep it outside Git, including Git LFS.

Existing local speech paths use faster-whisper and optional Windows speech runtimes. Verify license terms per model and runtime before sharing. Linux model-backed execution is not validated; do not assume the Windows `.exe` layout, CUDA, or generic Vulkan support proves compatibility. No hosted AI keys or paid inference are required for the project's intended architecture.
