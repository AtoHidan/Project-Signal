"""Creative Foundation analysis pipeline (read-only on sources; cached).

Stages (per video, cached by fingerprint):
  probe | combined (cuts+audio+wav) | transcript | keyframes | visual
Deterministic cut detection + audio analysis are model-free and run in a single
decode (stage_combined) that also emits the 16k mono WAV for transcription.
Hardware AV1 decode uses the AMF path (`-hwaccel amf` + `hwdownload`) with a
software fallback; RDNA2 exposes AV1 decode via AMF (not d3d11va/dxva2/qsv).
Transcription uses the local whisper.cpp large-v3 model. Visual uses targeted
Qwen3-VL on a bounded set of keyframes (never brute force). Resource safety
(4/4/2 GiB) is enforced. Use --limit N to validate a stage on a short sample.
"""
import argparse
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from signal_studio.media import ffmpeg, probe
from research.phase4_benchmark import safety
from research.phase4_benchmark.safety import SafetyController

ROOT = Path("research/creative_foundation")
CACHE = ROOT / "_cache"
MODELS = Path.home() / "AppData/Local/SIGNAL/models"
WHISPER_DIR = MODELS / "large-v3"
FFMPEG = ffmpeg()

VIDEOS = {
    "zombie": "C:\\Users\\mitso\\Desktop\\Can 150 Men Survive a Zombie Horde" + chr(0xFF1F) + ".webm",
    "rust": "C:\\Users\\mitso\\Desktop\\Don't play Rust during School Holiday's.webm",
}


def log(msg):
    print(msg, flush=True)


def fingerprint(path):
    import hashlib
    st = Path(path).stat()
    h = hashlib.sha1()
    h.update(f"{st.st_size}|{st.st_mtime_ns}".encode())
    return h.hexdigest()[:16]


def cdir(video, fp):
    d = CACHE / f"{video}_{fp}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def stage_path(d, name):
    return d / f"{name}.json"


def run(cmd, cwd=None, timeout=7200):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          errors="replace", timeout=timeout,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def stage_probe(video, d, force):
    p = stage_path(d, "probe")
    if p.exists() and not force:
        return json.loads(p.read_text(encoding="utf-8"))
    info = probe(VIDEOS[video])
    out = {"duration": round(info["duration"], 3), "width": info["width"], "height": info["height"],
           "fps": round(info["fps"], 3), "codec": info["codec"], "audio": info["audio"]}
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"[{video}] probe done: {out['duration']}s {out['width']}x{out['height']} {out['fps']}fps")
    return out


def stage_cuts(video, d, force, threshold=0.3):
    p = stage_path(d, "cuts")
    if p.exists() and not force:
        return json.loads(p.read_text(encoding="utf-8"))
    log(f"[{video}] cuts: deterministic scene detection (thr={threshold}) ...")
    cmd = [FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "info", "-i", VIDEOS[video],
           "-vf", f"scale=256:-2,select='gt(scene,{threshold})',showinfo", "-an", "-f", "null", "-"]
    r = run(cmd)
    times = sorted(set(round(float(x), 3) for x in re.findall(r"pts_time:([0-9.]+)", r.stderr)))
    out = {"threshold": threshold, "count": len(times), "scene_times": times}
    p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    log(f"[{video}] cuts: {len(times)} scene changes")
    return out


def stage_audio(video, d, force):
    p = stage_path(d, "audio")
    if p.exists() and not force:
        return json.loads(p.read_text(encoding="utf-8"))
    log(f"[{video}] audio: silence + RMS envelope (single decode) ...")
    r = run([FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "info", "-i", VIDEOS[video],
             "-af", "silencedetect=noise=-30dB:d=0.25,aresample=16000,asetnsamples=16000,"
                    "pan=mono|c0=0.5*c0+0.5*c1,"
                    "astats=metadata=1:reset=1,ametadata=print:file=rms.txt",
             "-f", "null", "-"], cwd=d)
    sil = r
    silences = []
    cur = None
    for line in sil.stderr.splitlines():
        m = re.search(r"silence_start: ([0-9.]+)", line)
        if m:
            cur = float(m.group(1))
        m = re.search(r"silence_end: ([0-9.]+) \| silence_duration: ([0-9.]+)", line)
        if m and cur is not None:
            silences.append({"start": round(cur, 3), "end": round(float(m.group(1)), 3),
                             "duration": round(float(m.group(2)), 3)})
            cur = None
    env = []
    t = None
    for line in (d / "rms.txt").read_text(encoding="utf-8", errors="replace").splitlines() if (d / "rms.txt").exists() else []:
        m = re.search(r"pts_time:([0-9.]+)", line)
        if m:
            t = float(m.group(1))
        m = re.search(r"RMS_level=(-?[0-9.]+|inf|-inf)", line)
        if m and t is not None:
            try:
                env.append({"t": round(t, 2), "rms_db": round(float(m.group(1)), 2)})
            except ValueError:
                pass
    out = {"silences": silences, "silence_count": len(silences),
           "rms_env": env, "rms_points": len(env)}
    p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    log(f"[{video}] audio: {len(silences)} silences, {len(env)} RMS points")
    return out


def _fmt_eta(sec):
    if sec is None or sec != sec or sec < 0:
        return "--:--"
    m, s = divmod(int(sec), 60)
    return f"{m:02d}:{s:02d}"


def run_progress(cmd, total_dur, label, cwd=None, timeout=7200, min_interval=2.0):
    """Run ffmpeg with machine-readable progress; print a concise throttled status.

    stderr is redirected to a temp file (avoids pipe deadlock); stdout carries
    `-progress pipe:1` key=value lines. Returns (stderr_text, elapsed_seconds).
    """
    errf = tempfile.NamedTemporaryFile(prefix="ffprof_", suffix=".txt", delete=False)
    err_path = errf.name
    errf.close()
    t0 = time.perf_counter()
    last_print = 0.0
    last_pct = -1
    last_res = 0.0
    res = {"ram": "--", "commit": "--", "vram": "--"}
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=open(err_path, "w"),
                            text=True, errors="replace",
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        for line in proc.stdout:
            m = re.search(r"out_time_us=(-?\d+)", line)
            if not m:
                continue
            done = max(0, int(m.group(1))) / 1e6
            elapsed = time.perf_counter() - t0
            pct = min(100.0, 100.0 * done / total_dur) if total_dur else 0.0
            now = time.perf_counter()
            cross = int(pct // 10) != last_pct
            if (now - last_print >= min_interval) or cross:
                speed = done / elapsed if elapsed > 0 else 0.0
                eta = (total_dur - done) / speed if speed > 0.05 else None
                if now - last_res >= 5.0 or last_res == 0.0:
                    try:
                        s = safety.snapshot(16 * 1024 ** 3)
                        gb = 1024 ** 3
                        res = {"ram": f"{s['ram_free_bytes']/gb:.1f}",
                               "commit": f"{(s['commit_free_bytes'] or 0)/gb:.1f}",
                               "vram": f"{(s['vram_free_bytes'] or 0)/gb:.1f}"}
                    except Exception:
                        pass
                    last_res = now
                log(f"[{label}] {pct:5.1f}%  {done:7.1f}/{total_dur:.0f}s  "
                    f"{speed:4.2f}x  elapsed {_fmt_eta(elapsed)}  eta {_fmt_eta(eta)}  "
                    f"free(G) ram={res['ram']} commit={res['commit']} vram={res['vram']}")
                last_print = now
                last_pct = int(pct // 10)
    finally:
        proc.wait(timeout=timeout)
        stderr_text = Path(err_path).read_text(encoding="utf-8", errors="replace")
        try:
            os.unlink(err_path)
        except OSError:
            pass
    return stderr_text, time.perf_counter() - t0


def stage_combined(video, d, force, threshold=0.3, limit=None, hwaccel="amf"):
    """Single decode producing cuts + silences + RMS + 16k mono WAV.

    Uses hardware AV1 decode via AMF (`-hwaccel amf`) with `hwdownload` to bridge
    to software filters; falls back to software decode if AMF is unavailable.
    RDNA2 (RX 6800 XT) exposes AV1 decode through the AMF path (not d3d11va).
    """
    cp, ap = stage_path(d, "cuts"), stage_path(d, "audio")
    wav = (d / "audio16k.wav").resolve()
    if cp.exists() and ap.exists() and not force:
        return json.loads(cp.read_text(encoding="utf-8")), json.loads(ap.read_text(encoding="utf-8"))
    probe_info = json.loads(stage_path(d, "probe").read_text(encoding="utf-8"))
    total = probe_info["duration"]
    if limit:
        total = min(total, float(limit))
    if hwaccel:
        vfilter = (f"hwdownload,format=nv12,scale=256:-2,"
                   f"select='gt(scene,{threshold})',showinfo")
    else:
        vfilter = f"scale=256:-2,select='gt(scene,{threshold})',showinfo"
    afilter = ("silencedetect=noise=-30dB:d=0.25,aresample=16000,asetnsamples=16000,"
               "pan=mono|c0=0.5*c0+0.5*c1,"
               "astats=metadata=1:reset=1,ametadata=print:file=rms.txt")
    pre = [FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "info"]
    if hwaccel:
        pre += ["-hwaccel", hwaccel, "-hwaccel_output_format", hwaccel]
    if limit:
        pre += ["-t", str(limit)]
    cmd = pre + ["-i", VIDEOS[video],
                 "-map", "0:v", "-vf", vfilter, "-an", "-f", "null", "-",
                 "-map", "0:a", "-af", afilter, "-c:a", "pcm_s16le", str(wav),
                 "-progress", "pipe:1", "-nostats"]
    log(f"[{video}] combined: cuts+audio+wav single decode (thr={threshold}, hw={hwaccel or 'sw'}"
        f"{', limit=' + str(limit) + 's' if limit else ''}) ...")
    stderr_text, elapsed = run_progress(cmd, total, video, cwd=d)
    hw_failed = ("Conversion failed" in stderr_text or "Error opening output" in stderr_text
                 or "Error while" in stderr_text or "Device creation" in stderr_text
                 or not (d / "rms.txt").exists())
    if hwaccel and hw_failed:
        log(f"[{video}] hwaccel {hwaccel} unavailable/failed; retrying software decode")
        return stage_combined(video, d, force, threshold, limit, hwaccel=None)
    times = sorted(set(round(float(x), 3) for x in re.findall(r"pts_time:([0-9.]+)", stderr_text)))
    cuts = {"threshold": threshold, "count": len(times), "scene_times": times}
    cp.write_text(json.dumps(cuts, indent=2), encoding="utf-8")
    silences, cur = [], None
    for line in stderr_text.splitlines():
        m = re.search(r"silence_start: ([0-9.]+)", line)
        if m:
            cur = float(m.group(1))
        m = re.search(r"silence_end: ([0-9.]+) \| silence_duration: ([0-9.]+)", line)
        if m and cur is not None:
            silences.append({"start": round(cur, 3), "end": round(float(m.group(1)), 3),
                             "duration": round(float(m.group(2)), 3)})
            cur = None
    env, t = [], None
    rms_file = d / "rms.txt"
    for line in rms_file.read_text(encoding="utf-8", errors="replace").splitlines() if rms_file.exists() else []:
        m = re.search(r"pts_time:([0-9.]+)", line)
        if m:
            t = float(m.group(1))
        m = re.search(r"RMS_level=(-?[0-9.]+|inf|-inf)", line)
        if m and t is not None:
            try:
                env.append({"t": round(t, 2), "rms_db": round(float(m.group(1)), 2)})
            except ValueError:
                pass
    audio = {"silences": silences, "silence_count": len(silences),
             "rms_env": env, "rms_points": len(env)}
    ap.write_text(json.dumps(audio, indent=2), encoding="utf-8")
    log(f"[{video}] combined done in {elapsed:.1f}s: {len(times)} cuts, "
        f"{len(silences)} silences, {len(env)} RMS points, wav={wav.exists()}")
    return cuts, audio


def stage_transcript(video, d, force, ctrl):
    p = stage_path(d, "transcript")
    if p.exists() and not force:
        return json.loads(p.read_text(encoding="utf-8"))
    log(f"[{video}] transcript: extracting 16k mono wav ...")
    wav = (d / "audio16k.wav").resolve()
    if not wav.exists():
        run([FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", VIDEOS[video],
             "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)])
    from signal_studio import speech_cpp
    log(f"[{video}] transcript: whisper large-v3 (Vulkan) ...")
    safety.set_phase("transcript")
    out_json = d / "transcript_raw.json"
    speech_cpp.transcribe(str(wav), str(WHISPER_DIR), str(out_json), "en", 8, "transcribe",
                          {"backend": "Vulkan"})
    data = json.loads(out_json.read_text(encoding="utf-8"))
    segs = data.get("segments", [])
    p.write_text(json.dumps({"language": data.get("language"), "segments": segs}, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"[{video}] transcript: {len(segs)} segments")
    return {"language": data.get("language"), "segments": segs}


def stage_keyframes(video, d, force, cuts, n=12):
    p = stage_path(d, "keyframes")
    if p.exists() and not force:
        return json.loads(p.read_text(encoding="utf-8"))
    times = cuts["scene_times"]
    if not times:
        picks = []
    else:
        step = max(1, len(times) // n)
        picks = times[::step][:n]
    log(f"[{video}] keyframes: extracting {len(picks)} frames at cuts ...")
    kdir = d / "keyframes"; kdir.mkdir(exist_ok=True)
    frames = []
    for i, t in enumerate(picks):
        fp = kdir / f"k{i:02d}_{t:.2f}.jpg"
        if not fp.exists():
            run([FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-ss", str(t),
                 "-i", VIDEOS[video], "-frames:v", "1", "-q:v", "3", str(fp)])
        frames.append({"t": t, "path": str(fp)})
    p.write_text(json.dumps({"frames": frames}, indent=2), encoding="utf-8")
    log(f"[{video}] keyframes: {len(frames)} saved")
    return {"frames": frames}


def stage_visual(video, d, force, keyframes, ctrl, max_frames=12):
    p = stage_path(d, "visual")
    if p.exists() and not force:
        return json.loads(p.read_text(encoding="utf-8"))
    from research.phase4_benchmark.run_benchmark import Qwen3VLClient
    frames = [(f["t"], f["path"]) for f in keyframes["frames"][:max_frames]]
    log(f"[{video}] visual: targeted Qwen3-VL on {len(frames)} keyframes ...")
    safety.set_phase("visual")
    out = []
    with Qwen3VLClient(d) as client:
        ctrl._abort_proc = lambda: client.proc
        res = client.perceive(frames, "")
        out.append({"response": res})
    p.write_text(json.dumps({"frames": len(frames), "results": out}, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"[{video}] visual: done ({len(frames)} keyframes)")
    return {"frames": len(frames), "results": out}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", choices=["zombie", "rust", "both"], default="both")
    ap.add_argument("--stage", default="all")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--limit", type=float, default=None,
                    help="Process only the first N seconds (validation); omit for full video.")
    args = ap.parse_args()
    videos = ["zombie", "rust"] if args.video == "both" else [args.video]
    CACHE.mkdir(parents=True, exist_ok=True)
    safety.set_phase("idle")
    ctrl = SafetyController(
        {"min_ram_free_bytes": 4 * 1024 ** 3, "min_commit_free_bytes": 4 * 1024 ** 3,
         "min_vram_free_bytes": 2 * 1024 ** 3, "gpu_total_bytes": 16 * 1024 ** 3,
         "abort_on": ["memory_pressure"]}, abort_proc=lambda: None, interval=2.0)
    ctrl.start()
    try:
        for v in videos:
            fp = fingerprint(VIDEOS[v]); d = cdir(v, fp)
            log(f"==== {v} (fp={fp}) ====")
            probe_info = stage_probe(v, d, args.force)
            cuts, audio = stage_combined(v, d, args.force, limit=args.limit)
            if args.stage in ("all", "transcript"):
                stage_transcript(v, d, args.force, ctrl)
            if args.stage in ("all", "keyframes", "visual"):
                kf = stage_keyframes(v, d, args.force, cuts)
                if args.stage in ("all", "visual"):
                    stage_visual(v, d, args.force, kf, ctrl)
            log(f"==== {v} done ====")
    finally:
        ctrl.stop()


if __name__ == "__main__":
    main()