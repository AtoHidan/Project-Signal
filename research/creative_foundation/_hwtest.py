import re, subprocess, time
from research.creative_foundation import analyze as A

ff = A.FFMPEG
video = A.VIDEOS["zombie"]
DUR = "30"

def run(label, args):
    cmd = [ff, "-nostdin", "-hide_banner", "-loglevel", "info", "-t", DUR] + args + ["-i", video, "-f", "null", "-"]
    t0 = time.perf_counter()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=600,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        dt = time.perf_counter() - t0
        frames = re.findall(r"frame=\s*(\d+)", r.stderr)
        n = int(frames[-1]) if frames else 0
        err = ""
        for l in r.stderr.splitlines():
            if any(k in l.lower() for k in ("error", "fail", "invalid", "not found", "unsupported")):
                err = l.strip()[-160:]
        print(f"{label:26} time={dt:7.2f}s rc={r.returncode:12} frames={n:5} {err}")
    except Exception as e:
        print(f"{label:26} EXC {e}")

print("== decode-only (no filters) ==")
run("sw_baseline", [])
run("d3d11va", ["-hwaccel", "d3d11va"])
run("d3d11va_outfmt", ["-hwaccel", "d3d11va", "-hwaccel_output_format", "d3d11va"])
run("dxva2", ["-hwaccel", "dxva2"])
run("amf", ["-hwaccel", "amf"])
run("av1_amf_explicit", ["-c:v", "av1_amf"])
run("qsv", ["-hwaccel", "qsv"])

print("== with software scale filter (download path) ==")
def runf(label, args):
    cmd = [ff, "-nostdin", "-hide_banner", "-loglevel", "info", "-t", DUR] + args + ["-i", video,
           "-vf", "scale=256:-2", "-an", "-f", "null", "-"]
    t0 = time.perf_counter()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=600,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        dt = time.perf_counter() - t0
        frames = re.findall(r"frame=\s*(\d+)", r.stderr)
        n = int(frames[-1]) if frames else 0
        print(f"{label:26} time={dt:7.2f}s rc={r.returncode:12} frames={n:5}")
    except Exception as e:
        print(f"{label:26} EXC {e}")
runf("sw_scale", [])
runf("d3d11va_scale", ["-hwaccel", "d3d11va"])
runf("d3d11va_nv12_scale", ["-hwaccel", "d3d11va", "-hwaccel_output_format", "nv12"])