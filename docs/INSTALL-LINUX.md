# Linux Authorized Developer Onboarding

## Prerequisites

- Ubuntu/Debian, Fedora, or Arch-based distribution
- Python 3.11+
- Git
- 16 GB RAM (minimum), 32 GB recommended

## Distribution-Specific Prerequisites

### Ubuntu/Debian

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
```

### Fedora

```bash
sudo dnf install -y git python3 python3-pip
```

### Arch

```bash
sudo pacman -S --needed git python python-pip
```

## 1. Authenticate with GitHub

```bash
gh auth login
```

## 2. Clone Repository

```bash
git clone https://github.com/AtoHidan/Project-Signal.git
cd Project-Signal
```

## 3. Select Development Branch

```bash
git checkout work/native-media
git pull origin work/native-media
```

## 4. Create Python Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

## 5. Install Dependencies

```bash
pip install -r requirements.txt
pip install -r requirements-linux-dev.txt
```

## 6. Configure AI Models

Models are stored locally and excluded from Git. Place GGUF models in the configured model directory.

## 7. Launch SIGNAL (Development)

```bash
python launch.py
```

## 8. Run Tests

```bash
python -m pytest tests/ -q
```

## 9. Collaboration Sync

```bash
python -B scripts/collab_sync.py status
```

## 10. Safe Update

```bash
git fetch origin
git pull origin work/native-media
```

## Linux Limitations

- Native media capture (OBS game hook) is Windows-only
- Linux capture uses XDG ScreenCast portal/PipeWire (planned, not verified)
- Full Linux production functionality has not been validated
- Creative analysis pipeline runs on both platforms

## Licensing Notice

SIGNAL’s own source is available under the [MIT License](../LICENSE). For branding and other exclusions, see [LICENSE-SCOPE.md](../LICENSE-SCOPE.md). Third-party dependencies retain their respective licenses. See [THIRD_PARTY.md](../THIRD_PARTY.md) and [ROADMAP.md](../ROADMAP.md#licensing-gate) for licensing gate details.
