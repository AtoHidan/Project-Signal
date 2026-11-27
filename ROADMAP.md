# Roadmap

1. Establish private two-developer collaboration and test shared components on both operating systems using synthetic inputs.
2. Validate current Windows capture, replay, shutdown and audio/playback with reproducible baselines. Document unsupported games and concurrent TikTok Studio behavior.
3. After license approval, prototype native media boundaries, one capture backend at a time. Migrate features only after parity, recovery and performance gates pass.
4. Continue controlled hybrid perception and candidate generation experiments after explicit approval. Keep reference cases and raw holdouts separate. Trust neither unsupported outcomes nor mechanically valid edits.

## Proposed Native Boundary

Use a C++ worker around libobs for capture sources, GPU composition, audio clocking and encoder/output scheduling. Keep encoded packets in a bounded timestamped replay buffer. Prefer compatible hardware encoders (AMF, QSV, NVENC or VA-API as available), with measured and visible fallback. Select a licensed native decoding, playback and rendering stack separately; libobs alone is not proof that all these tasks are solved. Avoid raw CPU copies where supported and profile memory transfers, contention, and frame pacing.

Expose a versioned local interface for capabilities, capture/session configuration, replay save, seek/preview, and render jobs. Exchange source IDs, timestamps, media handles/files, progress and errors rather than passing raw frames through Python by default. Preserve original media and distinguish lossless remux from re-encoding. The Python layer retains orchestration, analysis, evidence, and edit decisions; deterministic validation precedes native rendering.

Windows adapters should evaluate OBS-supported game/window capture, Windows Graphics Capture or Desktop Duplication, D3D11 surfaces, and WASAPI desktop/mic audio. Verify coexistence with TikTok Studio and handle capture/encoder conflicts without security changes or bypassing game protections. Linux candidates are XDG ScreenCast portal/PipeWire on Wayland, X11 capture where permitted, and PipeWire/PulseAudio audio. Portal consent, compositors, permissions, and encoder support vary; neither platform promises every game.

## Licensing Gate

The [libobs public header](https://github.com/obsproject/obs-studio/blob/master/libobs/obs.h) grants GPL-2.0-or-later terms. Review actual modules and GPL compatibility before combining or distributing native code, even privately to collaborators. Dynamic linking, subprocess boundaries, or private visibility do not automatically settle licensing. Do not vendor OBS code or binaries until the owner approves the integration and source/notice obligations.

[FFmpeg upstream guidance](https://ffmpeg.org/legal.html) identifies LGPL-2.1-or-later by default, GPL when GPL components such as libx264 are enabled, and nonredistributable builds with incompatible nonfree components. Review the exact library, executable, and PyAV wheel builds and their configure options. Keep provenance, corresponding source, patches, notices and applicable relinking information for redistribution. No project license is selected here; the existing local MIT file is unchanged and held out pending owner confirmation.
