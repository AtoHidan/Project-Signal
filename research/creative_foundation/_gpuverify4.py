import subprocess, time, re
from signal_studio.hardware import GpuCounters
from research.creative_foundation import analyze as A
ff = A.FFMPEG; video = A.VIDEOS["zombie"]; DUR = 15
gc = GpuCounters()

def sample_cats():
    gc.pdh.PdhCollectQueryData(gc.query)
    arr = gc.array(gc.counters.get("engine"))
    cats = {}
    for n, v in arr:
        m = re.search(r"engtype_(.+)$", n)
        if not m:
            continue
        cat = m.group(1)
        cats[cat] = cats.get(cat, 0.0) + v
    return cats

def run(label, args):
    cmd = [ff, "-nostdin", "-hide_banner", "-loglevel", "error", "-t", str(DUR)] + args + ["-i", video, "-f", "null", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    peak = {}; t0 = time.perf_counter()
    while p.poll() is None:
        for k, v in sample_cats().items():
            peak[k] = max(peak.get(k, 0.0), v)
        time.sleep(0.4)
    dt = time.perf_counter() - t0
    top = sorted(peak.items(), key=lambda x: -x[1])[:8]
    print(f"{label:10} wall={dt:6.2f}s peak_by_engtype: " + ", ".join(f"{k}={v:.1f}%" for k, v in top), flush=True)

print("== peak GPU engine utilization by engtype (all pids) ==", flush=True)
run("software", [])
run("d3d11va", ["-hwaccel", "d3d11va"])
run("amf", ["-hwaccel", "amf"])
gc.close()