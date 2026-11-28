# PROJECT SIGNAL

> **Windows-first desktop prototype for gameplay capture, replay, local AI analysis, editing and review.**

[![Status](https://img.shields.io/badge/status-v0.6.0.dev0-blueviolet)]()
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20dev-silver)]()
[![License](https://img.shields.io/badge/license-MIT%20(pending)-grey)]()

---

## Vision

SIGNAL aims to become an **autonomous content creation engine** that transforms raw gameplay into polished, reviewable video content through:

- **Native capture** — game-hook based recording with pause/resume and Alt+Tab lifecycle
- **Multimodal perception** — frame, audio, and OCR analysis with temporal evidence
- **AI reasoning** — structured narrative, humor, and editorial intelligence
- **Deterministic validation** — evidence-grounded claims with confidence calibration
- **Assisted publishing** — review-gated export and distribution

## Current Status

| Capability | Status |
|------------|--------|
| Game capture (OBS game hook) | Owner-verified |
| Replay buffer + pause/resume | Owner-verified |
| Game recognition (foreground, no injection) | Owner-verified |
| Alt+Tab lifecycle | Owner-verified |
| Multimodal perception pipeline | Experimentally demonstrated |
| Evidence timeline (45 entries) | Experimentally demonstrated |
| Narrative intelligence (Task 22) | Experimentally demonstrated |
| Humor/editorial intelligence (Task 23) | Experimentally demonstrated |
| Hybrid synthesis (Task 24) | Partially implemented |
| Model reassessment (Phase 3) | In progress |
| Linux desktop operation | Planned |
| Autonomous publishing | Planned |


## Getting Started

### Windows

See [Windows Installation Guide](docs/INSTALL-WINDOWS.md) for complete setup instructions.

### Linux

See [Linux Installation Guide](docs/INSTALL-LINUX.md) for distribution-specific setup.

### Quick Start

\\\ash
git clone https://github.com/AtoHidan/Project-Signal.git
cd Project-Signal
git checkout work/native-media
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1
# Linux:   source .venv/bin/activate
pip install -r requirements.txt
python launch.py
\\\

## Documentation

- [Project vision](PROJECT_VISION.md) · [Roadmap](ROADMAP.md) · [Handover](HANDOVER.md)
- [Development guide](DEVELOPMENT.md) · [Model setup](MODEL_SETUP.md)
- [Research presentation](docs/RESEARCH-PRESENTATION.md) · [Research manifest](research/RESEARCH_MANIFEST.md)
- [Contributor rules](AGENTS.md) · [Third-party notices](THIRD_PARTY.md)

## Quick Start

The existing Windows build launches at dist/v0.6/SIGNAL/SIGNAL.exe. Use a separate test profile when launching from source. See [DEVELOPMENT.md](DEVELOPMENT.md).

---

*Creative quality, capture performance, and Linux desktop operation are not release-validated.*

