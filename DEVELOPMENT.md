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

### Automatic Collaboration

Use one feature branch per developer/task, such as `work/windows-capture` or `work/linux-tests`. Keep `main` for reviewed PRs. `scripts/collab_sync.py` uses only Python 3.12 and Git. The shell examples below use `python`; on Windows replace it with `.\.venv\Scripts\python.exe`, and on Linux with `python3.12` or `.venv/bin/python`. Run all commands from the repository root.

1. Start from a reviewed `origin/main`: `git switch -c work/my-topic origin/main`. Use your own credentials. If Git needs a login, authenticate with a manual `git fetch origin`; the watcher never prompts.
2. Run one watcher per checkout: use the installed Windows task or the Linux user timer below. As a fallback, use `pythonw -B scripts/collab_sync.py watch --interval 30` (Windows, no console window) or `python -B scripts/collab_sync.py watch --interval 30` (terminal). Do not run both. Notifications and `.git/signal-sync.log` list branch, author and subject. A fetch reports up to 20 new commits per branch.
3. After a validated task, the coding agent must review and stage just its files, then run `python -B scripts/collab_sync.py complete -m "Describe the completed change"` and report the result. The same command works for human-authored changes. It audits the staged tree, commits it, and attempts a non-force push of that exact commit to the current `work/*` branch. Do not use `git add .`. A timer cannot infer task completion.
4. When nobody is using the checkout, `python -B scripts/collab_sync.py idle --interval 30` automatically fast-forwards the current feature branch if clean and retries any approved offline push. Exit with Ctrl+C before starting work. `idle-once` makes one pass. If an existing watcher has the lock, retry the one-shot when the current fetch ends. Never leave `idle` enabled while VS Code, coding agents or build/test processes might write. The regular scheduled/terminal `watch` never updates working files, commits, or pushes.
5. Use `python -B scripts/collab_sync.py pause` and `resume` to control the shared local watcher for that checkout. Pause takes effect between operations, not in the middle of a Git command. If a crash leaves `.git/signal-sync.lock`, stop the watcher and verify no sync/Git operation is running before removing only that empty directory and resuming. Do not remove Git's own lock files.

If a push fails offline, the local commit is retained and the exact approved tip remains queued. After reconnecting, run `idle-once` on the same branch with a clean workspace. If the branch diverged or has new unaudited local commits, inspect `git status` and `git log --left-right HEAD...origin/<branch>`; resolve on purpose and use the normal reviewed Git workflow. No force-push, auto-merge, stash, retargeting or history rewrite. The automatic allowlist excludes media, assets, model weights, local validation files and broad directory additions; renames/deletions and unusual changes need manual review.

On Windows the installed per-user scheduled task is `PROJECT SIGNAL - Fetch and Notify`. It runs independently of VS Code with a 30-second fetch interval, fully silent in the background via `pythonw.exe` and `-WindowStyle Hidden`. The deployed watcher is pinned under `.git` so incoming source changes cannot replace the scheduled script. Refresh it deliberately after review. Windows notification settings and Do Not Disturb can suppress notifications; check `.git/signal-sync.log` for shell confirmation and the incoming commit text.

#### Linux Background Setup

Unverified until tested on the second developer's machine. After the reviewed PR lands, use a desktop session with systemd user services, Python 3.12, and Git. The following commands assume the clone is `~/Project-Signal`; adjust both unit paths if it is elsewhere. Authenticate `git fetch origin` interactively once before starting the timer. The service itself never prompts. `notify-send` is optional (typically provided by `libnotify`); it needs the desktop notification service on the user D-Bus session. If unavailable, the user journal and `.git/signal-sync.log` still receive messages.

```bash
cd ~/Project-Signal
git fetch origin
install -m 600 scripts/collab_sync.py .git/signal-collab-sync.py
mkdir -p ~/.config/systemd/user
```

Use `~/.config/systemd/user/signal-sync.service`:

```ini
[Unit]
Description=Fetch SIGNAL branches and notify about incoming commits

[Service]
Type=oneshot
WorkingDirectory=%h/Project-Signal
ExecStart=/usr/bin/env python3.12 -B %h/Project-Signal/.git/signal-collab-sync.py once
```

Use `~/.config/systemd/user/signal-sync.timer`:

```ini
[Unit]
Description=Check SIGNAL for incoming commits every 30 seconds

[Timer]
OnStartupSec=5s
OnUnitInactiveSec=30s
AccuracySec=1s

[Install]
WantedBy=timers.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now signal-sync.timer
systemctl --user start signal-sync.service
journalctl --user -u signal-sync.service -n 20
```

The timer needs no open terminal and runs during the user's session. Change `OnUnitInactiveSec` to adjust the interval, then reload and restart the timer. To disable it, use `systemctl --user disable --now signal-sync.timer`. For desktops without systemd, use the single terminal watcher above. On both platforms the interval is approximate: fetch/auth failures, network latency, and notification suppression affect delivery. The timer remains fetch-only; use the explicit idle mode for any fast-forward.

### First Snapshot Allowlist

For subsequent reviewed native work, the completion audit also permits `native-media/CMakeLists.txt`, `.cmake`/`.cmake.in` definitions at the root or in `cmake/`, and C++ source/header files at the root or in `src/` or `include/`. The reviewed `docs/` exceptions are `docs/NATIVE-MEDIA-PHASE-1.md` and `docs/NATIVE-MEDIA-PHASE-2.md`. Other notes and raw diagnostics remain local. Ignore rules, regular-file and size checks, and credential scanning still apply; do not stage SDKs, generated files, or third-party binaries.

Approve only these groups, then re-audit the exact staged files in the separate clone. Do not copy the whole workspace or use `git add .` in this workspace.

- Root: `.gitignore`, `.gitattributes`, `README.md`, `AGENTS.md`, `PROJECT_VISION.md`, `ROADMAP.md`, `HANDOVER.md`, `DEVELOPMENT.md`, `MODEL_SETUP.md`, `THIRD_PARTY.md`, the four `requirements*.txt` files, `launch.py`, `setup.ps1`, `Setup SIGNAL.cmd`, `Start SIGNAL.cmd`, and `SIGNAL.spec`.
- Application: top-level `signal_studio/*.py` and the six existing assets (`signal.ico`, `signal-tray.svg`, `signal-mark.svg`, `signal-mark.png`, `Inter.ttf`, `Inter-LICENSE.txt`). Tests: top-level `tests/*.py` only.
- Tools: top-level `.py`, `.ps1`, and `.cmd` in `scripts/`, except `validate_*.py`, `creative_rd_probe.py`, `prepare_vulkan_build.py`, and `build_whisper_vulkan.cmd`. Some included tools are historical, may expect local inputs or download dependencies, and are not steps in the development bootstrap.
- Keep `LICENSE`, original reports, research logs and `.github/instructions/` local for this snapshot. Including a historical filename in handover explains how the owner can resume; it does not authorize sharing the file.
