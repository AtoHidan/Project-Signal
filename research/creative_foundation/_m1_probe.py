import json
from pathlib import Path
from signal_studio.media import probe
from research.creative_foundation import analyze as A

files = {
    "zombie_orig": A.VIDEOS["zombie"],
    "zombie_720": "C:\\Users\\mitso\\Desktop\\Can 150 Men Survive a Zombie Horde\uff1f_720p.webm",
    "rust_orig": A.VIDEOS["rust"],
    "rust_720": "C:\\Users\\mitso\\Desktop\\Don't play Rust during School Holiday's_720p.webm",
}
keys = ("duration", "start_time", "width", "height", "r_frame_rate", "avg_frame_rate", "codec_name", "size")
out = {}
for k, p in files.items():
    info = probe(p)
    out[k] = {kk: info.get(kk) for kk in keys}
Path("research/creative_foundation/_results/m1_probe.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
print("written")