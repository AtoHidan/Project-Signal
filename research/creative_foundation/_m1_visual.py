import json, statistics, time
from pathlib import Path
from research.creative_foundation import analyze as A
from research.phase4_benchmark.safety import SafetyController
from research.phase4_benchmark import safety
from research.phase4_benchmark.run_benchmark import Qwen3VLClient

GB = 1024 ** 3
N_BUCKETS = 8
V720 = {
    "zombie": "C:\\Users\\mitso\\Desktop\\Can 150 Men Survive a Zombie Horde\uff1f_720p.webm",
    "rust": "C:\\Users\\mitso\\Desktop\\Don't play Rust during School Holiday's_720p.webm",
}

def load(d, name):
    p = d / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

def select_times(cuts, audio, transcript, duration, n=N_BUCKETS):
    rms = {round(p["t"], 1): p["rms_db"] for p in audio.get("rms_env", [])}
    base = statistics.median(rms.values()) if rms else -20.0
    segs = transcript.get("segments", [])
    def near_dialogue(t):
        return any(s["start"] - 1.5 <= t <= s["end"] + 1.5 for s in segs)
    def surge(t):
        v = min(rms.items(), key=lambda kv: abs(kv[0] - t))[1] if rms else base
        return v > base + 6
    times = []
    for i in range(n):
        lo, hi = i * duration / n, (i + 1) * duration / n
        cand = [t for t in cuts if lo <= t < hi]
        if cand:
            best = max(cand, key=lambda t: (near_dialogue(t)) * 2 + (surge(t)))
            times.append(round(best, 2))
        else:
            times.append(round((lo + hi) / 2, 2))
    return times

safety.set_phase("idle")
ctrl = SafetyController({"min_ram_free_bytes": 4 * GB, "min_commit_free_bytes": 4 * GB,
                         "min_vram_free_bytes": 2 * GB, "gpu_total_bytes": 16 * GB,
                         "abort_on": ["memory_pressure"]}, abort_proc=lambda: None, interval=2.0)
ctrl.start()
try:
    for v in ("zombie", "rust"):
        fp = A.fingerprint(A.VIDEOS[v]); d = A.CACHE / f"{v}_{fp}"
        cuts = load(d, "cuts.json"); audio = load(d, "audio.json"); tr = load(d, "transcript.json")
        dur = json.loads((d / "probe.json").read_text(encoding="utf-8"))["duration"]
        times = select_times(cuts.get("scene_times", []), audio, tr, dur)
        frames = []
        for i, t in enumerate(times):
            fp_img = d / f"m1_{i:02d}.jpg"
            A.run([A.FFMPEG, "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", V720[v],
                   "-frames:v", "1", "-vf", "scale=768:-2", str(fp_img)])
            if fp_img.exists():
                frames.append((t, str(fp_img)))
        transcript_text = " ".join(s["text"] for s in tr.get("segments", []))[:4000]
        safety.set_phase("visual")
        t0 = time.perf_counter()
        with Qwen3VLClient(d) as client:
            resp = client.perceive(frames, transcript_text=transcript_text, frame_times=[t for t, _ in frames])
        dt = time.perf_counter() - t0
        (d / "visual.json").write_text(json.dumps({"video": v, "frames": [t for t, _ in frames],
                                                   "response": resp}, indent=2), encoding="utf-8")
        s = safety.snapshot(16 * GB)
        print(f"{v}: visual wall={dt:.1f}s frames={len(frames)} times={times} "
              f"free(G) ram={s['ram_free_bytes']/GB:.1f} vram={(s['vram_free_bytes'] or 0)/GB:.1f}", flush=True)
finally:
    ctrl.stop()
print("==== visual done ====", flush=True)