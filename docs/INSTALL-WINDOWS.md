# Windows Authorized Developer Onboarding

## Prerequisites

- Windows 10/11 (64-bit)
- Git for Windows
- Python 3.11+
- 16 GB RAM (minimum), 32 GB recommended
- AMD or NVIDIA GPU with 8+ GB VRAM (16 GB recommended)

## 1. Install Git

Download from [git-scm.com](https://git-scm.com/download/win) and install with default settings.

## 2. Authenticate with GitHub

```powershell
gh auth login
```

Or configure SSH keys per [GitHub docs](https://docs.github.com/en/authentication).

## 3. Clone Repository

```powershell
git clone https://github.com/AtoHidan/Project-Signal.git
cd Project-Signal
```

## 4. Select Development Branch

```powershell
git checkout work/native-media
git pull origin work/native-media
```

## 5. Create Python Virtual Environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

## 6. Install Dependencies

```powershell
pip install -r requirements.txt
```

## 7. Configure Native Media Runtime

Set environment variables for native capture (optional):

```powershell
$env:SIGNAL_NATIVE_MEDIA_EXE = "C:\path\to\signal-native-media.exe"
$env:SIGNAL_OBS_ROOT = "C:\Program Files\obs-studio"
$env:SIGNAL_CAPTURE_BACKEND = "native"
```

## 8. Configure AI Models

Models are stored locally and excluded from Git. Place GGUF models in the configured model directory. See [MODEL_SETUP.md](../MODEL_SETUP.md).

## 9. Launch SIGNAL

```powershell
.\.venv\Scripts\pythonw.exe .\launch.py
```

Or use Start SIGNAL.cmd.

## 10. Verify Operation

- Application window opens
- No critical errors in console
- Game recognition responds to foreground changes

## 11. Collaboration Sync

```powershell
python -B scripts/collab_sync.py status
```

## 12. Safe Update

```powershell
git fetch origin
git pull origin work/native-media
```

Do not force-push or overwrite collaborator changes.

## Licensing Notice

SIGNAL’s own source is available under the [MIT License](../LICENSE). For branding and other exclusions, see [LICENSE-SCOPE.md](../LICENSE-SCOPE.md). Third-party dependencies retain their respective licenses. See [THIRD_PARTY.md](../THIRD_PARTY.md) and [ROADMAP.md](../ROADMAP.md#licensing-gate) for licensing gate details.
