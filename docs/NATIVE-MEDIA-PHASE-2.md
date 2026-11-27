# Native Media Phase 2

## Development launch

Use the workspace's Python environment and the x64 Release worker built using [Phase 1](NATIVE-MEDIA-PHASE-1.md#build-and-run). Keep the matching OBS helpers beside the executable. In PowerShell, from the workspace:

```powershell
$lab = Join-Path $env:LOCALAPPDATA 'Temp/kilo'
$env:SIGNAL_NATIVE_MEDIA_EXE = Join-Path $lab 'signal-native-build/Release/signal-native-media.exe'
$env:SIGNAL_OBS_ROOT = Join-Path $env:ProgramFiles 'obs-studio'
$env:SIGNAL_CAPTURE_BACKEND = 'native'
$env:SIGNAL_DATA_DIR = Join-Path $lab 'signal-native-phase2-profile'
.\.venv\Scripts\python.exe -B -m signal_studio
```

Use Windows default desktop/mic devices in Settings. The existing Home controls and configured SIGNAL shortcuts operate the worker; do not also launch the standalone hotkey prototype. The isolated profile's `capture/signal-native-*` folders hold original MKVs unless a custom recording folder is configured. Launch with `SIGNAL_CAPTURE_BACKEND=legacy` to test rollback in the isolated profile. Native failure does not trigger legacy fallback. The v0.6 release and its profile are unchanged. This is a development launch, not a production distribution.

## Integrated scope

The app starts the native process on demand and communicates over a private versioned command/event pipe; Python never receives capture frames or PCM. OBS owns D3D11/WGC, texture AMF, WASAPI, mixing, timestamps, and the shared compressed replay/recording outputs. Existing height, FPS, bitrate, replay duration and audio enable settings are applied at worker startup; stop both outputs before applying changes. A 300 MiB replay cap may shorten the requested history at high bitrates. The native canvas is 16:9 and aspect-fits the primary display. Turning both audio sources off leaves a silent AAC track. Custom device indices are rejected rather than silently mapped to the wrong device.

Saved file events schedule library import without enqueueing production jobs. Repeated events and library duplicates are checked. Settings recovery can explicitly import usable files from interrupted native sessions; it does not guarantee repair of a corrupt MKV. App exit requests finalization through the worker; the existing Windows job owns subprocess lifetimes. Capture feedback uses the existing in-app and tray path. Stream-exclusion behavior was not changed or retested.

The capture source is primary-display WGC. OBS Game Capture requires validating its target selection and matched hook setup under supported conditions; no hook or automatic source fallback is enabled. Window Capture and OBS/TikTok Studio coexistence were not validated. The legacy auto-process preference is not used in native mode to avoid launching production unintentionally. Native bookmarks are supported during recording only.

## Evidence

- Owner Phase 1: high-quality smooth captures, physical shortcuts worked, no noticeable FPS drop or audible scratching, and a replay save of about 210 ms. This was qualitative and did not measure continued recording at that particular save.
- Phase 2 desktop adapter smoke with an isolated library: replay-only save; replay save during recording; another replay save after stopping recording; then replay disable with recording still active and orderly capture shutdown. Five MKVs imported, zero jobs created, and all five passed full FFmpeg audio/video decode. This exercised the adapter, not physical hotkey delivery in the integrated GUI.
- 18 focused tests passed, including legacy shutdown and UI workflow, native event handling and deduplication, and the existing real export/audio regression. No sustained playback, repeated interactive seeking, perceptual sync, or long-duration audio validation was performed.
- OBS 32.1.2 emits the inspected packet-timing DEBUG lines while looking up auxiliary encoder timing records (`libobs/obs-encoder.c`, `libobs/obs-output.c`). These messages do not themselves mean the output dropped those packets. The replay saved after stopping recording decoded successfully; the root cause of the missing timing entries and long-run effects are not established.

## Deferred Paths and Next Test

Qt Multimedia already performs native decoding and playback; `MediaViewer` also launches separate waveform processing and records stall telemetry. The original stutter/distortion has not been reproduced or isolated in this phase. Keep the existing player and external-player option until a replacement passes sustained playback, seeking, output-device and lifecycle tests. Editing continues to use native FFmpeg processes and the existing quality gates. Repeated per-frame seeks remain an extraction inefficiency; no AI or renderer changes were made.

Run the [matched gameplay benchmark](NATIVE-MEDIA-PHASE-1.md#matched-gameplay-benchmark) using the integrated launch above and a disposable stock OBS profile. Capture average FPS, 1% lows, frame times, CPU/RAM, GPU/VRAM and drops. In the combined run, save at least twice during recording and again after stopping recording with replay still enabled. Listen to the longer files and compare visible/audible sync markers near both ends. Exit via SIGNAL's explicit tray Exit and check the worker and mux helpers terminate. The next implementation step is to reproduce the integrated-player failure on a retained capture before selecting a replacement. No 2-3% performance result, resource peak, perceptual A/V result, or stable release is claimed.

Use installed OBS 32.1.2, matching source headers, installed helper binaries, and existing FFmpeg/PySide6. No dependency or model downloads are needed on the validated machine. No OBS binaries are redistributed; GPL and build-specific FFmpeg licensing review remains required before packaging. No project license is assigned.

## Phase 2B: Playback

Use the development launch above with `$env:SIGNAL_PLAYBACK_BACKEND = 'accelerated'` before invoking Python. Set it to `legacy` and restart for the old backend policy and scrubbing behavior. The accelerated mode uses the bundled Qt FFmpeg native player with D3D11VA then DXVA2 preference; existing advanced Qt environment overrides still take precedence. For a software-only comparison, set `QT_FFMPEG_DECODING_HW_DEVICE_TYPES` to `,` for that launch. Remove the override for hardware tests. No new dependency, download or extracted storage beyond local test logs. The installed Windows Media Foundation Qt backend played the retained H.264 MKV but did not establish a quality advantage or codec parity. libmpv would require a separately pinned runtime, rendering integration and build-specific licensing review; a custom FFmpeg player would duplicate clocks, audio output and seek/presentation logic. Neither was introduced. Qt and FFmpeg retain their existing licensing obligations; check the actual bundled build before redistribution.

Confirmed application issues: continuous slider drags issued a seek per change; replacing a clip or closing the viewer could synchronously wait up to one second for waveform generation. Audio analysis could concurrently decode a second copy of the stream. The opt-in path seeks once on release, cancels waveform work without joining on the UI thread, and defers ongoing waveform analysis while playing. The timeline still receives media duration and keeps bookmarks/selection. Library, Studio, review and reference players share the controls. Play/pause, stop, mute and volume use Qt's native transport. No video frames or audio samples are copied by Python for playback. Startup UI timer delays still occurred (up to ~266 ms in the matched WebM run). The original persistent freeze or audio distortion was not reproduced or attributed to a decoder, buffer, device or sync defect. Device negotiation, actual audible output and compositor frame drops were not independently measured.

Validation on RX 6800 XT: Qt explicitly logged H.264 `Selected format d3d11 for hw d3d11va` for a retained 1080p60 native replay and delivered NV12 RHI texture handles. Forced software produced YUV420P CPU frames, 354 callbacks in 6 s, no playback error. The previous Qt policy could already use hardware; this is not evidence it always decoded in software. The per-process Windows Video Decode counter did not confirm activity, so no decoder utilization percentage is claimed.

| Retained 1080p59.94 AV1/Opus gameplay, 35 s wall | Legacy | Accelerated |
| --- | ---: | ---: |
| Qt valid frame callbacks | 2,084 | 2,084 |
| Longest callback gap / gaps over 50 ms | 93 ms / 1 | 32 ms / 0 |
| Process CPU time | 5.92 s | 5.34 s |
| Sampled peak process RSS | 219.3 MB | 219.1 MB |
| Sampled peak dedicated GPU memory | 123.4 MB | 117.2 MB |

Frame callbacks measure delivery to the video sink, not display presentation. In a separate accelerated 16-second run, four seeks, pause/resume and two switches between the gameplay WebM and a retained MP4 produced 926 callbacks and no Qt player error; deliberate switches and pause are included in timing gaps. The native replay delivered 475 callbacks in about 8 s with a 32 ms maximum gap. Fifteen focused tests passed, including scrub coalescing and existing UI/shutdown tests. Real 1440p60, repeated dialog reopen/resource reclamation, audio clarity and perceptual A/V sync remain open. Local probe: `signal_playback_probe.py` under the Kilo scratch directory; nothing from retained media was committed.

Owner check: In the isolated profile, compare the same retained MKV and MP4 in accelerated mode, legacy mode and Windows Media Player. Let a longer clip play for several minutes, then scrub, pause, switch clips, and open and close the Library and Studio viewers repeatedly. Note exact file/time, output audio device, whether capture was active, and whether the symptom recurs in both SIGNAL modes. Include a real 1440p60 clip if available. The next step is to reproduce any remaining failure with device/decoder logs and frame-delivery telemetry before changing runtimes.
