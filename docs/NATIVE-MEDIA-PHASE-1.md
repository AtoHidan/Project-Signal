# Native Media Phase 1

Standalone Windows x64 C++17 prototype in `native-media/`. No production integration, release, settings change, or AI experiment. Keep the existing Hybrid Intelligence checkpoint and scratch evidence local and unchanged.

## Verified Pipeline Findings

- `capture.py:190-218`: FFmpeg owns video capture and encoding, not Python. The WGC path scales on the GPU, then explicitly downloads BGRA and converts to NV12 before AMF. At 1080p60 a full BGRA transfer alone represents about 498 MB/s of frame payload; actual transfer traffic and its FPS effect were not measured. The GDI fallback is software capture. AMF selection is based on a stored capability probe, not proof that a reported session used it.
- `capture.py:58-135,200-207`: PyAudioWPatch/WASAPI supplies PCM in blocking chunks, PyAV wraps PCM in NUT over loopback TCP, and FFmpeg uses timestamp alignment and asynchronous resampling. Separate desktop/mic streams can be mixed and limited. Buffer timing, oversaturation, or segment joins may contribute to noise, but no scratch/clank root cause was isolated.
- `capture.py:266-329,348-361`: replay stores encoded four-second MKV segments and prunes old parts. The replay save explicitly stops capture and audio, concatenates and re-encodes the selected interval, probes/imports it, generates a thumbnail, and only then restarts capture. Full recording can stream-copy when the start aligns. Entering manual recording discards an existing buffer, and saving replay while recording is disallowed. These are verified discontinuities; they do not prove the cause of the steady-state FPS loss.
- `playback.py:12-54` uses Qt Multimedia's native decoder/audio pipeline, with stall telemetry; `player.py:40` decodes audio separately for waveform display via PyAV. External playback working does not isolate Qt's backend, decoder, output device or thread contention as the cause. `render.py:249-293` uses FFmpeg filters/encoding and an optional additional pass. `temporal.py:113` and `intelligence.py:267` launch per-frame FFmpeg seeks and JPEG encoding. These are separate from live capture unless jobs overlap. Overlay work is out of scope.

## OBS Foundation

Matched installed OBS Studio 32.1.2 (`fb4d98bf88fae5fc85cb11fc57f7c5e309282194`). The prototype loads libobs and the installed `win-capture`, `win-wasapi`, and `obs-ffmpeg` modules. Primary-display WGC feeds a D3D11 scene composited to 1080p60 NV12; WASAPI loopback feeds OBS's 48 kHz stereo mixer. The `h264_texture_amf` and `ffmpeg_aac` instances are shared by the `ffmpeg_muxer` and `replay_buffer` outputs. The application registers Ctrl+Shift+F10 for the replay output's `save` procedure and Ctrl+Shift+F11 to stop. The [compressed replay implementation](https://github.com/obsproject/obs-studio/blob/32.1.2/plugins/obs-ffmpeg/obs-ffmpeg-mux.c) bounds its packet queue by time and size, retains the keyframe boundary, and muxes a snapshot without stopping capture. `max_time_sec` is configurable from 5 to 120 seconds in this prototype, with a 300 MiB buffer cap; it is not a cap on the total space consumed by saved recordings.

For normal games, evaluate OBS-supported `game_capture` and window capture separately under the game's security policy; this prototype uses WGC only. The worker should eventually expose versioned start/stop, save replay, status, seek and render commands with explicit session ownership, errors and monotonic timestamps. Keep textures and encoded packets native; send metadata and file/surface handles rather than raw frames through Python. Evaluate FFmpeg or Media Foundation for decode and presentation, a native audio clock for playback, and batched decode for AI extraction; keep analysis outside gameplay loops. Linux remains a shared-interface target only; later evaluate PipeWire/portal sources separately.

The [libobs header](https://github.com/obsproject/obs-studio/blob/32.1.2/libobs/obs.h) is GPL-2.0-or-later. Dynamic loading and process separation do not determine redistribution obligations by themselves. The prototype uses local matching headers and an installed OBS copy, without vendoring OBS, FFmpeg or helpers. No project license is assigned. Before distributing an integrated worker, review GPL compatibility, notices and corresponding source, plus the [actual FFmpeg build's LGPL/GPL/nonfree options](https://ffmpeg.org/legal.html). No prototype binaries or captured media are intended for Git.

## Build and Run

VS 2022 desktop C++ x64, Windows SDK, CMake 3.21+, and OBS Studio 32.1.2 are required. No SDK or compiler was installed. Only the official matching OBS source archive was fetched (16,150,365 bytes); only `libobs` was extracted. OBS's two already installed helper executables need to sit beside the prototype (62,496 bytes combined). Run from the workspace in an interactive Windows session. Use a new output directory and close unrelated OBS capture sessions before benchmarking. The prototype captures the primary display and default desktop audio, so keep private content off the screen during the test.

```powershell
$lab = Join-Path $env:LOCALAPPDATA 'Temp/kilo'
$source = Join-Path $lab 'obs-studio-32.1.2'
$build = Join-Path $lab 'signal-native-build'
$obs = Join-Path $env:ProgramFiles 'obs-studio'
cmake -S native-media -B $build -G 'Visual Studio 17 2022' -A x64 "-DOBS_SOURCE_DIR=$source"
cmake --build $build --config Release
$bin = Join-Path $build 'Release'
Copy-Item -LiteralPath "$obs/bin/64bit/obs-amf-test.exe","$obs/bin/64bit/obs-ffmpeg-mux.exe" -Destination $bin
$output = Join-Path $lab ('signal-native-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
& "$bin/signal-native-media.exe" $obs $output 10 12
```

If matching source is absent, obtain tag `32.1.2` from the official OBS repository in scratch first. The last argument schedules a save at 12 seconds, checks independent output toggles, and exits. The parent directory must already exist. Do not use Ctrl+C as a substitute for orderly stop.

## Owner Launch and Controls

The validated local build already exists. Run the following in PowerShell to start idle with a 30-second replay target and a fresh, printed output folder on the Desktop:

```powershell
$exe = Join-Path $env:LOCALAPPDATA 'Temp/kilo/signal-native-build/Release/signal-native-media.exe'
$output = Join-Path ([Environment]::GetFolderPath('Desktop')) ('SIGNAL Native Test-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
& $exe (Join-Path $env:ProgramFiles 'obs-studio') $output 30
```

| Hotkey | Action |
| --- | --- |
| Ctrl+Shift+F8 | Start or stop recording; each recording has a new `recording-N.mkv` name. |
| Ctrl+Shift+F9 | Enable or disable replay independently. Disabling discards unsaved replay history. |
| Ctrl+Shift+F10 | Save `Replay-*.mkv` without stopping recording. Wait for `Replay saved` before another save or toggle. |
| Ctrl+Shift+F11 | Exit and finalize active outputs, allowing a pending save to finish. |

Change `30` at launch to configure 5-120 seconds. Wait the configured duration for a full buffer; the first save is allowed after 3 seconds and keyframes can affect the exact length. Close any other app using these hotkeys before launching. Idle detaches the capture sources; libobs and its graphics context stay initialized until exit.

## Game Capture

OBS 32.1.2's installed `win-capture` also provides the upstream [`game_capture` source](https://github.com/obsproject/obs-studio/blob/32.1.2/plugins/win-capture/game-capture.c). The standalone prototype currently creates only `monitor_capture` in WGC mode; there is no Game Capture flag and the hook path was not tested. Enabling it later requires selecting an explicit supported game/window target, verifying the matching OBS hook components and their lookup paths in the standalone process, and testing with default supported OBS behavior. If the game blocks capture, use a supported window or display source instead. Do not elevate or bypass protections. WGC timings are not Game Capture timings.

## Results and Next Step

On the Ryzen 5700X/RX 6800 XT, the final desktop smoke used WGC, one texture AMF initialization, H.264 CBR 16 Mb/s with two-second keyframes, and AAC stereo 192 kb/s at 48 kHz. A ten-second replay save signaled completion in **166 ms** while the recording advanced by **10 frames**; no capture or encoder restart was observed. OBS reported **0 render-lag frames** in this run and completed orderly teardown. Full FFmpeg decode passed for both files: 961 video frames in the 16.02 s recording and 601 in the 10.03 s replay, both 1920x1080 at 60 fps with stereo AAC. Replay audio starts at container time 21 ms; this is not an A/V sync measurement. Earlier smoke runs exposed helper lookup beside the executable and a shutdown warning from the public-scene path; the final build uses a private scene with explicit item removal. Keep `signal-native-smoke-5` in scratch as local-only evidence.

The owner-control build repeated the desktop smoke: **155 ms** replay save, **9** recording frames advanced, and **0** OBS render-lag frames. After the save it disabled replay and verified recording remained active; it re-enabled replay, stopped recording, and verified replay remained active. The automation exercised the same output controls, not delivery of physical keypresses in a game.

## Matched Gameplay Benchmark

1. Use an offline benchmark or repeatable in-game route. Keep game settings, FPS cap, display, driver settings, background workload, and output drive unchanged. Close SIGNAL v0.6 capture and run only the capture program for that trial. Use a separate disposable OBS profile and scene collection; do not change the existing OBS or streaming settings.
2. Match stock OBS to the prototype: primary-display WGC (Windows 10 capture method), aspect-fit Bicubic 1920x1080 canvas and output, 60 FPS, NV12 Rec.709 limited, H.264 AMD AMF Quality CBR 16 Mb/s, High profile, 2-second keyframes, 2 B-frames, no pre-analysis, MKV, default desktop audio only, 48 kHz stereo AAC 192 kb/s. Use a 10-second replay target and a 300 MiB cap where configurable. Disable OBS preview during capture runs. Record any setting you cannot match.
3. Warm up each mode, then measure the same 60 seconds per run, preferably three runs per mode: **A** no capture (both closed); **B** stock OBS recording only; **C** stock OBS replay only; **D** prototype recording only (F8); **E** prototype replay only (F9); **F** prototype recording and replay (F8 and F9). In C/E/F save at 20 and 40 seconds; note save times so frame-time spikes can be checked. For F, confirm continuous action in `recording-1.mkv` through both saves and log the reported latency and recording frame advances.
4. Use an existing game benchmark or installed frame-time logger for average FPS, 1% low and a frame-time trace (or p99 frame time). If the available tool only shows FPS, record that and mark the other measures unavailable. Use Task Manager Details for process CPU, working set and dedicated GPU memory; use Performance or AMD Adrenalin metrics for GPU utilization and Video Encode, keeping the measurement method the same across runs. Use OBS Stats for render/encode misses; the prototype prints frame totals and render lag, not a separate validated encoder-drop count. Record observations from a second display if possible to avoid disrupting gameplay.
5. Run 15-20 minutes in stock OBS and prototype F separately. Include three replay saves and an in-game action with a visible and audible marker near the start and end. Listen in the same external player for scratching and dropouts, and compare the marker offsets for drift. Confirm F11 finalizes files and the prototype and its helper exit. Keep the clips and logs local.

Gameplay FPS, 1% lows, CPU/GPU utilization, RAM/VRAM under load, Game Capture parity, audio continuity and perceptual A/V sync remain unmeasured. Zero render lag on the desktop does not establish the 2-3% target. Wait for the owner results before Phase 2 or Python integration.
