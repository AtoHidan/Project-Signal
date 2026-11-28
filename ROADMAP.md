# SIGNAL Roadmap

<p align="center">
  <img src="assets/roadmap/signal-roadmap.svg" alt="SIGNAL development roadmap: sixteen milestones grouped into seven phases with maturity states." width="100%"/>
</p>

This roadmap groups sixteen milestones into seven phases. Maturity states reflect **current evidence only** — no completion percentages, release dates, deadlines, or performance guarantees are implied. Experimental capabilities are not production-ready.

## Maturity States

| State | Meaning |
|-------|---------|
| **Owner verified** | Reproduced and confirmed by the owner on the primary platform. |
| **Validated** | Reproducibly validated by automated CI or test evidence. |
| **Validated with conditions** | Works with documented caveats or unmet conditions. |
| **Research promising** | Genuine capability shown; continued research justified, not production-ready. |
| **Current research priority** | The active next investigation. |
| **Planned** | Designed direction, not yet implemented. |
| **Deferred** | Recognized future work, intentionally postponed. |

---

## Phase I · Foundation

**1. Foundation & application development** — *Owner verified.*
Desktop shell, capture core, and the end-to-end application skeleton.

## Phase II · Native Media

**2. Native capture & accelerated media playback** — *Validated with conditions.*
OBS game-hook capture, replay buffer, and pause/resume are owner-verified. The native C++ boundary (libobs worker, GPU composition, audio clocking, encoder scheduling, bounded timestamped replay buffer) is a *proposed* direction, not shipped, and remains subject to the licensing gate below.

**3. Automatic gameplay recognition & session management** — *Owner verified.*
Game recognition without injection, plus Alt+Tab lifecycle handling.

## Phase III · Collaboration & Platform

**4. Collaboration & cross-platform foundations** — *Validated.*
Private two-developer collaboration; Ubuntu x86_64 validated via GitHub Actions (Xvfb graphical startup, smoke test, screenshot). Fedora, Arch, and other architectures remain unverified.

## Phase IV · Development Infrastructure

**5. MCP & Supervisor development infrastructure** — *Validated with conditions.*
Read-only SIGNAL MCP knowledge server (native connectivity confirmed) and a configured Supervisor review agent. Automatic Supervisor delegation with MCP reported successful during Task 5. Outstanding: Linux MCP CI and Windows regression evidence.

## Phase V · Creative Intelligence Research

**6. Multimodal evidence & creative reasoning research** — *Research promising.*
OCR, scene/motion, audio, candidate discovery, semantic coverage, narrative intelligence, humor/editorial intelligence, and hybrid synthesis — experimentally demonstrated, not production-ready.

**7. GPT-OSS 20B evaluation milestone** — *Validated with conditions.*
Phase 3, Task 5. Decision: **promising, with conditions.** Strong on factual grounding, temporal accuracy, uncertainty, editorial recognition, and restraint; modest on humor. Not end-to-end production ready. See the [evaluation report](research/model_reassessment/gpt_oss_20b_creative_evaluation/research_report.md).

**8. Maximum-Capability Pipeline Reassessment** — *Current research priority.* ▶ **NEXT**
A source-code investigation of actual algorithms, functions, classes, data structures, execution paths, licensing, AMD compatibility, and architectural comparisons. Initial candidates, subject to actual source availability: **VideoRAG · Video-RAG · WeMM-Video · MOSS-VL · TimeChat · StreamOV**. This investigation has **not** been performed yet.

## Phase VI · Next-Generation Pipeline

**9. Next-generation audiovisual understanding** — *Planned.* Proposed advanced perception layer.
**10. Persistent contextual memory & active evidence retrieval** — *Planned.* Persistent evidence store with active investigation.
**11. Reference learning & learned creative intelligence** — *Planned.* Style learning from reference material.
**12. Autonomous Creative Director** — *Planned.* Goal-driven edit decisions.

## Phase VII · Production & Maturity

**13. Native editing & quality assurance** — *Planned.* Deterministic render with QC gates.
**14. Autonomous content production** — *Deferred.* End-to-end automation.
**15. Publishing, analytics & feedback** — *Deferred.* Closed-loop improvement.
**16. Standalone distribution & long-term product maturity** — *Deferred.*

---

## Proposed Native Boundary

Use a C++ worker around libobs for capture sources, GPU composition, audio clocking and encoder/output scheduling. Keep encoded packets in a bounded timestamped replay buffer. Prefer compatible hardware encoders (AMF, QSV, NVENC or VA-API as available), with measured and visible fallback. Select a licensed native decoding, playback and rendering stack separately; libobs alone is not proof that all these tasks are solved. Avoid raw CPU copies where supported and profile memory transfers, contention, and frame pacing.

Expose a versioned local interface for capabilities, capture/session configuration, replay save, seek/preview, and render jobs. Exchange source IDs, timestamps, media handles/files, progress and errors rather than passing raw frames through Python by default. Preserve original media and distinguish lossless remux from re-encoding. The Python layer retains orchestration, analysis, evidence, and edit decisions; deterministic validation precedes native rendering.

Windows adapters should evaluate OBS-supported game/window capture, Windows Graphics Capture or Desktop Duplication, D3D11 surfaces, and WASAPI desktop/mic audio. Verify coexistence with TikTok Studio and handle capture/encoder conflicts without security changes or bypassing game protections. Linux candidates are XDG ScreenCast portal/PipeWire on Wayland, X11 capture where permitted, and PipeWire/PulseAudio audio. Portal consent, compositors, permissions, and encoder support vary; neither platform promises every game.

## Licensing Gate

The [libobs public header](https://github.com/obsproject/obs-studio/blob/master/libobs/obs.h) grants GPL-2.0-or-later terms. Review actual modules and GPL compatibility before combining or distributing native code, even privately to collaborators. Dynamic linking, subprocess boundaries, or private visibility do not automatically settle licensing. Do not vendor OBS code or binaries until the owner approves the integration and source/notice obligations.

[FFmpeg upstream guidance](https://ffmpeg.org/legal.html) identifies LGPL-2.1-or-later by default, GPL when GPL components such as libx264 are enabled, and nonredistributable builds with incompatible nonfree components. Review the exact library, executable, and PyAV wheel builds and their configure options. Keep provenance, corresponding source, patches, notices and applicable relinking information for redistribution. No project license is selected here; the existing local MIT file is unchanged and held out pending owner confirmation.

---

*Maturity states reflect current evidence. The complete architecture does not yet work; proposed stages require separate design, licensing review, and validation.*