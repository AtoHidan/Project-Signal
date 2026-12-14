# PROJECT SIGNAL

<p align="center">
  <img src="assets/banners/hero.svg" alt="PROJECT SIGNAL — local AI-powered gaming content studio. Play more. Edit less." width="100%"/>
</p>

<p align="center">
  <strong>Play whatever you want. Stream whenever you want. SIGNAL handles the content creation.</strong>
</p>

<p align="center">
  A local, AI-powered gaming content studio with MIT-licensed source code. From gameplay capture to intelligent<br/>
  content creation — all on your machine.
</p>

---

## Navigation

| [Roadmap](ROADMAP.md) | [Architecture](docs/NATIVE-MEDIA-PHASE-2.md) | [Research](docs/RESEARCH-PRESENTATION.md) | [Windows Install](docs/INSTALL-WINDOWS.md) | [Linux Install](docs/INSTALL-LINUX.md) | [Handover](HANDOVER.md) |
|:---:|:---:|:---:|:---:|:---:|:---:|

---

## Current Development Status

**v0.6.0.dev0** — Windows-first desktop prototype. Creative quality, capture performance, and Linux desktop operation are not release-validated.

| Area | Maturity |
|------|----------|
| Game capture (OBS game hook) | Owner-verified |
| Replay buffer + pause/resume | Owner-verified |
| Game recognition (no injection) | Owner-verified |
| Alt+Tab lifecycle | Owner-verified |
| Multimodal perception | Implemented research (experimental) |
| Evidence timeline | Implemented research (experimental) |
| Narrative intelligence | Implemented research (experimental) |
| Humor / editorial intelligence | Implemented research (experimental) |
| GPT-OSS 20B creative reasoning | Research promising · validated with conditions |
| Maximum-Capability Pipeline Reassessment | Current research priority |
| Linux desktop (Ubuntu x86_64) | Validated (CI) |
| Linux desktop (Fedora / Arch) | Unverified |
| Autonomous publishing | Planned / proposed |

> Experimental and research capabilities are **not** production-ready. See [ROADMAP.md](ROADMAP.md) for full maturity states.

---

## Roadmap Overview

<p align="center">
  <img src="assets/roadmap/signal-roadmap.svg" alt="SIGNAL development roadmap: sixteen milestones grouped into seven phases, from foundation through production maturity, with maturity states." width="100%"/>
</p>

The full roadmap groups sixteen milestones into seven phases — from the application foundation through native media, collaboration, development infrastructure, creative-intelligence research, the next-generation pipeline, and long-term product maturity. [**Read the detailed roadmap →**](ROADMAP.md)

---

## Native Media & Capture Achievements

- **Game capture** via the OBS game hook — owner-verified.
- **Replay buffer** with pause/resume — owner-verified.
- **Game recognition** without injection, plus Alt+Tab lifecycle handling — owner-verified.
- **Proposed native boundary**: a C++ worker around libobs for capture, GPU composition, audio clocking, and encoder scheduling, with a bounded timestamped replay buffer. This is a *proposed* direction, not a shipped capability, and remains subject to a licensing gate.

See [Native Media Phase 2](docs/NATIVE-MEDIA-PHASE-2.md) for the architecture direction.

---

## Creative Intelligence Research

SIGNAL's research track builds from grounded multimodal evidence toward creative reasoning:

<p align="center">
  <img src="assets/roadmap/signal-intelligence-roadmap.svg" alt="Creative intelligence progression: demonstrated evidence and narrative components, current GPT-OSS 20B reasoning and pipeline reassessment, and planned memory, reference learning, and creative director stages." width="100%"/>
</p>

### Latest milestone — GPT-OSS 20B evaluation (Phase 3, Task 5)

GPT-OSS 20B (native MXFP4) was evaluated as a dedicated creative-reasoning model over grounded evidence. **Decision: PROMISING, with conditions.**

<p align="center">
  <img src="assets/roadmap/signal-research-progress.svg" alt="Reported GPT-OSS 20B Task 5 measurements: low 3.62 and medium 3.60 overall rubric scores, humor 2.50/2.60, creative 3.21/3.42, completion 14/14 low and 11/14 medium, high 0/4 at 2048 and 1/4 at 4096 tokens, 36 requests, 0 errors, ~8.04 GB peak VRAM, ~22–27 tokens/sec." width="100%"/>
</p>

**Reported research measurements** (narrow diagnostic evaluation — not general intelligence):

| Measurement | Low | Medium | High |
|-----------|-----|--------|------|
| Overall rubric score (0–4) | 3.62 | 3.60 | not evaluable @2048; 1/4 usable @4096 |
| Humor comprehension | 2.50 | 2.60 | — |
| Creative decision quality | 3.21 | 3.42 | — |
| Output completion | 14/14 | 11/14 | 0/4 @2048 · 1/4 @4096 |

- **36** total inference requests · **0** runtime errors / aborts
- Peak dedicated VRAM **~8.04 GB** (of 16 GB) · generation **~22–27 tok/s**

**Disclosures:** a single 50-second Rust evidence base; no held-out source footage; no independently verified richer audiovisual observations; historical (not controlled) Qwen comparisons; single-rater scoring; no demonstrated autonomous editing quality; production integration not authorized. Rubric scores are **not** general-intelligence percentages.

Full report: [GPT-OSS 20B Creative Intelligence Evaluation](research/model_reassessment/gpt_oss_20b_creative_evaluation/research_report.md).

---

## Architecture

<p align="center">
  <img src="assets/roadmap/signal-architecture.svg" alt="SIGNAL architecture distinguishing existing owner-verified components, implemented research components, the experimental GPT-OSS reasoning model, and proposed future stages from perception through publishing." width="100%"/>
</p>

The target pipeline — raw gameplay and audio → advanced audiovisual perception → specialist evidence extraction → temporal intelligence → contextual memory → active investigation → creative reasoning → learned creative intelligence → Creative Director → native editing → quality control → publishing — is a **proposed direction**. The complete architecture does not yet work; proposed stages require separate design, licensing review, and validation.

---

## MCP & Supervisor Infrastructure

- **SIGNAL MCP** — a read-only project knowledge server exposing project state, research artifacts, and resource status to tooling. Native MCP connectivity confirmed.
- **SIGNAL Supervisor** — a configured review agent providing independent, read-only review. Automatic Supervisor delegation with MCP reported successful during Task 5.
- Outstanding: Linux MCP CI and Windows regression evidence remain pending and are documented as unverified.

---

## Next Research Priority — Maximum-Capability Pipeline Reassessment

The next investigation will examine actual source code, algorithms, functions, classes, data structures, execution paths, licensing, AMD compatibility, and architectural comparisons. Initial candidates (subject to actual source availability):

> VideoRAG · Video-RAG · WeMM-Video · MOSS-VL · TimeChat · StreamOV

This documentation task does **not** perform that investigation.

---

## Windows & Linux Compatibility

| Platform | Status |
|----------|--------|
| Windows 11 (primary) | Development target; creative quality not release-validated |
| Ubuntu x86_64 | Validated via GitHub Actions (Xvfb graphical startup, smoke test, screenshot) |
| Fedora / Arch / other architectures | Unverified |

### Cross-Platform Setup

- **Automatic platform detection**: OS, distribution, Python version, GPU vendor, available backends
- **Idempotent setup**: `setup.sh` (Linux) / `setup.ps1` (Windows) — installs only what is missing
- **Auto-reconciliation**: `launch.sh` reconciles changed Python dependencies on startup

### Linux Quick Start

```bash
git clone -b work/native-media https://github.com/AtoHidan/Project-Signal.git
cd Project-Signal
./setup.sh
./launch.sh
```

Subsequent launches automatically reconcile changed Python dependencies.

---

## Installation

<p align="center">
  <a href="docs/INSTALL-WINDOWS.md"><img src="assets/banners/install-windows.svg" alt="Windows Installation Guide" width="300"/></a>
  <a href="docs/INSTALL-LINUX.md"><img src="assets/banners/install-linux.svg" alt="Linux Installation Guide" width="300"/></a>
</p>

---

## Authorized Developer Documentation

- [Project vision](PROJECT_VISION.md) — [Roadmap](ROADMAP.md) — [Handover](HANDOVER.md)
- [Development guide](DEVELOPMENT.md) — [Model setup](MODEL_SETUP.md)
- [Research presentation](docs/RESEARCH-PRESENTATION.md) — [Research manifest](research/RESEARCH_MANIFEST.md)
- [Brand identity](BRAND.md) — [Third-party attribution](THIRD_PARTY.md) — [Contributor rules](AGENTS.md)

---

## License

SIGNAL’s original source code is available under the [MIT License](LICENSE). The [license scope](LICENSE-SCOPE.md) excludes branding and certain research materials; [third-party components](THIRD_PARTY.md) retain their own licenses.