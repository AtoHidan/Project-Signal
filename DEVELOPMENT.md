# Development Setup

Use Python 3.12 x64 and a per-clone environment. Run from the repository root. Do not use the real library profile for development or copy another developer's virtual environment.

## Windows

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:SIGNAL_DATA_DIR = Join-Path ([IO.Path]::GetTempPath()) 'signal-dev'
$env:QT_QPA_PLATFORM = 'offscreen'
.\.venv\Scripts\python.exe -m pytest -q tests/test_v06_context.py
```

The existing Windows lock includes WinRT, WASAPI and packaging dependencies. To run the Windows GUI from source with the isolated profile, remove `QT_QPA_PLATFORM` first, then use `.\.venv\Scripts\python.exe -m signal_studio`. The existing packaging script needs separately provisioned runtime inputs and local release docs; this proposal is not a release build kit.

## Linux Shared Development

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-linux-dev.txt
export SIGNAL_DATA_DIR="$(mktemp -d)"
export QT_QPA_PLATFORM=offscreen
.venv/bin/python -m pytest -q tests/test_v06_context.py
```

This is an unverified Linux bootstrap for shared modules, not a full Linux lock or supported application install. Use a glibc-based x86-64 distro with matching Python wheels and the distro's Qt runtime system libraries if needed. Do not install the Windows lock on Linux. On the first Linux run record distro, Python, wheel versions, and exact failing imports/tests before admitting them to CI. For media fixtures the existing helper uses the `imageio-ffmpeg` binary; the synthetic fixture requires `libx264`, AAC and `lavfi`. No private samples or models are required for the focused test.

Shared candidates: edit plans and validation, SQLite/library logic, evidence schemas, text inference interfaces, and offline media utilities with compatible binaries. Windows-specific today: capture, WASAPI/WinRT OCR, hotkeys, WGC/GDI, process guards, Discord IPC implementation, packaged llama/speech executables, and the portable Windows release. Current Qt/desktop end-to-end Linux behavior is not verified.

## Collaboration

Confirm the remote is private in GitHub Settings with an authenticated owner. Enable 2FA, grant only the second developer access, protect the default branch where available, and leave Pages disabled. Use Git Credential Manager or a personal SSH key, never credentials in the URL or a shared file. Keep GitHub artifacts and automated jobs synthetic-only.

Once approved, import the audited files into a separate authenticated clone, on a branch based on remote history if present. Do not initialize or replace the current workspace as part of review. If genuinely empty, seed the approved default branch, then use `work/<topic>` branches and PRs. The other developer reviews, checks the diff and scope, and merges after focused checks. No force-push. Before each commit inspect the explicit allowlist and staged diff; ignores are a guardrail, not a secret scanner.

Shared files use LF, except `.cmd`/`.bat` check out CRLF. Use relative paths and environment overrides (`SIGNAL_DATA_DIR`); do not paste resolved local paths into shared configuration. If a credential is accidentally committed, stop, revoke it, and review history cleanup before any push.

### First Snapshot Allowlist

Approve only these groups, then re-audit the exact staged files in the separate clone. Do not copy the whole workspace or use `git add .` in this workspace.

- Root: `.gitignore`, `.gitattributes`, `README.md`, `AGENTS.md`, `PROJECT_VISION.md`, `ROADMAP.md`, `HANDOVER.md`, `DEVELOPMENT.md`, `MODEL_SETUP.md`, `THIRD_PARTY.md`, the four `requirements*.txt` files, `launch.py`, `setup.ps1`, `Setup SIGNAL.cmd`, `Start SIGNAL.cmd`, and `SIGNAL.spec`.
- Application: top-level `signal_studio/*.py` and the six existing assets (`signal.ico`, `signal-tray.svg`, `signal-mark.svg`, `signal-mark.png`, `Inter.ttf`, `Inter-LICENSE.txt`). Tests: top-level `tests/*.py` only.
- Tools: top-level `.py`, `.ps1`, and `.cmd` in `scripts/`, except `validate_*.py`, `creative_rd_probe.py`, `prepare_vulkan_build.py`, and `build_whisper_vulkan.cmd`. Some included tools are historical, may expect local inputs or download dependencies, and are not steps in the development bootstrap.
- Keep `LICENSE`, original reports, research logs and `.github/instructions/` local for this snapshot. Including a historical filename in handover explains how the owner can resume; it does not authorize sharing the file.
