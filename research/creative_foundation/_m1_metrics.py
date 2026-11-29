import json, statistics
from pathlib import Path
from research.creative_foundation import analyze as A

out = {}
for v in ("zombie", "rust"):
    fp = A.fingerprint(A.VIDEOS[v]); d = A.CACHE / f"{v}_{fp}"
    cuts = json.loads((d / "cuts.json").read_text(encoding="utf-8"))
    audio = json.loads((d / "audio.json").read_text(encoding="utf-8"))
    tr = json.loads((d / "transcript.json").read_text(encoding="utf-8"))
    dur = json.loads((d / "probe.json").read_text(encoding="utf-8"))["duration"]
    segs = tr["segments"]
    gaps = [segs[i + 1]["start"] - segs[i]["end"] for i in range(len(segs) - 1)]
    pos_gaps = [g for g in gaps if g > 0]
    rms = [p["rms_db"] for p in audio["rms_env"]]
    rms_sorted = sorted(rms)
    p5 = rms_sorted[int(0.05 * len(rms_sorted))] if rms else 0
    p95 = rms_sorted[int(0.95 * len(rms_sorted))] if rms else 0
    text = " ".join(s["text"] for s in segs).lower()
    out[v] = {
        "duration_s": round(dur, 1),
        "cuts": cuts["count"], "cut_rate_per_min": round(cuts["count"] / dur * 60, 1),
        "silences": audio["silence_count"],
        "segments": len(segs), "speech_rate_per_min": round(len(segs) / dur * 60, 1),
        "median_seg_s": round(statistics.median([s["end"] - s["start"] for s in segs]), 2),
        "median_gap_s": round(statistics.median(pos_gaps), 2) if pos_gaps else None,
        "questions": text.count("?"), "exclamations": text.count("!"),
        "laughter_markers": sum(text.count(w) for w in ("laugh", "haha", "lol", "lmao")),
        "rms_median_db": round(statistics.median(rms), 1) if rms else None,
        "rms_dynamic_range_db": round(p95 - p5, 1) if rms else None,
    }
Path("research/creative_foundation/_results/m1_metrics.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
print(json.dumps(out, indent=2))