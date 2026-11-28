# PROJECT SIGNAL

<p align="center">
  <img src="assets/banners/hero.svg" alt="SIGNAL Hero" width="100%"/>
</p>

## Play more. Edit less.

**Play whatever you want. Stream whenever you want. SIGNAL handles the content creation.**

SIGNAL is a proprietary local AI-powered gaming content studio. From gameplay capture to intelligent content creation — all on your machine.

---

## Application Showcase

<p align="center">
  <img src="signal_studio/assets/signal-mark.png" alt="SIGNAL Mark" width="128"/>
</p>

*Current application interface (development build)*

---

## Navigation

| [Windows Install](docs/INSTALL-WINDOWS.md) | [Linux Install](docs/INSTALL-LINUX.md) | [Architecture](docs/NATIVE-MEDIA-PHASE-2.md) | [Research](docs/RESEARCH-PRESENTATION.md) | [Roadmap](ROADMAP.md) | [Handover](HANDOVER.md) |

---

## Gameplay-to-Content Workflow

`mermaid
graph LR
    A[Gameplay] --> B[Capture]
    B --> C[Replay Buffer]
    C --> D[AI Perception]
    D --> E[Content Draft]
    E --> F[Review]
    F --> G[Publish]
`

---

## Feature Showcase

| Feature | Status |
|---------|--------|
| Game capture (OBS game hook) | Owner-verified |
| Replay buffer + pause/resume | Owner-verified |
| Game recognition (no injection) | Owner-verified |
| Alt+Tab lifecycle | Owner-verified |
| Multimodal perception | Experimentally demonstrated |
| Evidence timeline | Experimentally demonstrated |
| Narrative intelligence | Experimentally demonstrated |
| Humor/editorial intelligence | Experimentally demonstrated |
| Model reassessment | In progress |
| Linux desktop (Ubuntu x86_64) | Verified (CI) |
| Linux desktop (Fedora/Arch) | Unverified |
| Autonomous publishing | Planned |

---

## Installation

<p align="center">
  <a href="docs/INSTALL-WINDOWS.md"><img src="assets/banners/install-windows.svg" alt="Windows Installation" width="300"/></a>
  <a href="docs/INSTALL-LINUX.md"><img src="assets/banners/install-linux.svg" alt="Linux Installation" width="300"/></a>
</p>

---

## Current Development Status

v0.6.0.dev0 — Windows-first desktop prototype. Creative quality, capture performance, and Linux desktop operation are not release-validated.

### Cross-Platform Setup

- **Automatic platform detection**: OS, distribution, Python version, GPU vendor, available backends
- **Idempotent setup**: setup.sh (Linux) / setup.ps1 (Windows) — only installs what's missing
- **Auto-reconciliation**: launch.sh automatically reconciles changed Python dependencies on startup
- **Linux CI**: Ubuntu x86_64 validated via GitHub Actions (Xvfb graphical startup, smoke test, screenshot capture)

### Latest Linux CI Status

| Run | Branch | Result | URL |
|-----|--------|--------|-----|
| 46131884294 | main | ✅ Pass | [Link](https://github.com/AtoHidan/Project-Signal/actions/runs/46131884294) |
| 46131887014 | work/native-media | ✅ Pass | [Link](https://github.com/AtoHidan/Project-Signal/actions/runs/46131887014) |

### Linux Quick Start

``bash
git clone -b work/native-media https://github.com/AtoHidan/Project-Signal.git
cd Project-Signal
./setup.sh
./launch.sh
``n
Subsequent launches automatically reconcile changed Python dependencies. No manual intervention required.

**Verified**: Ubuntu x86_64 (GitHub Actions). **Unverified**: Fedora, Arch, other architectures.

---

## Authorized Developer Documentation

- [Project vision](PROJECT_VISION.md) — [Roadmap](ROADMAP.md) — [Handover](HANDOVER.md)
- [Development guide](DEVELOPMENT.md) — [Model setup](MODEL_SETUP.md)
- [Research presentation](docs/RESEARCH-PRESENTATION.md) — [Research manifest](research/RESEARCH_MANIFEST.md)
- [Brand identity](BRAND.md) — [Contributor rules](AGENTS.md)




---

*PROJECT SIGNAL is proprietary, closed-source software. All rights reserved.*
