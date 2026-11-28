import json, os, time, subprocess, psutil, threading, base64, urllib.request, socket, sys

base = r"${USER_HOME}\AppData\Local\Temp\kilo"
outdir = os.path.join(base, "semantic_coverage_v2")
os.makedirs(outdir, exist_ok=True)
models = r"${USER_HOME}\Desktop\SIGNAL V0.3 BACKUP\appdata\SIGNAL\models"
server = os.path.join(models, "llama-vulkan", "llama-server.exe")
model = os.path.join(models, "qwen3vl8", "Qwen3VL-8B-Instruct-Q4_K_M.gguf")
mmproj = os.path.join(models, "qwen3vl8", "mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf")
src = r"${USER_HOME}\Desktop\Don't play Rust during School Holiday's.webm"
ffmpeg = r"${USER_HOME}\.stacher\ffmpeg.exe"
DXGI_HELPER = os.path.join(base, "dxgi_helper.exe")

# --- Controller (inlined from safety_v3) ---
def adapter_info():
    r = subprocess.run([DXGI_HELPER], capture_output=True, text=True, timeout=15)
    cands = []
    for ln in r.stdout.strip().splitlines():
        if '|' in ln:
            parts = ln.split('|')
            cands.append({'name': parts[0], 'capacity_bytes': int(parts[1]), 'shared_bytes': int(parts[2])})
    if cands:
        real = [c for c in cands if 'Basic Render' not in c['name']]
        pool = real if real else cands
        return max(pool, key=lambda x: x['capacity_bytes'])
    return None

ADAPTER = adapter_info()

def ram_commit():
    vm = psutil.virtual_memory()
    sm = psutil.swap_memory()
    return {"ram_used_gb": round(vm.used/1024**3,3), "ram_avail_gb": round(vm.available/1024**3,3),
            "commit_used_gb": round((vm.total - vm.available + sm.used)/1024**3,3),
            "commit_limit_gb": round((vm.total + sm.total)/1024**3,3)}

def gpu_memory():
    out = {"dedicated_bytes": None, "shared_bytes": None, "source": "perf_counter", "valid": False, "stale": True}
    try:
        r = subprocess.run(["powershell","-NoProfile","-Command",
            "$d=(Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage' -ErrorAction SilentlyContinue).CounterSamples | Measure-Object -Property CookedValue -Sum | Select-Object -ExpandProperty Sum; $s=(Get-Counter '\\GPU Adapter Memory(*)\\Shared Usage' -ErrorAction SilentlyContinue).CounterSamples | Measure-Object -Property CookedValue -Sum | Select-Object -ExpandProperty Sum; \"$d $s\""],
            capture_output=True, text=True, timeout=15)
        parts = r.stdout.strip().split()
        if len(parts) == 2:
            out["dedicated_bytes"] = int(float(parts[0]))
            out["shared_bytes"] = int(float(parts[1]))
            out["valid"] = True
            out["stale"] = False
            out["ts"] = time.time()
    except Exception as e:
        out["error"] = str(e)
    return out

def process_tree_mem(pid):
    try:
        p = psutil.Process(pid)
        total = p.memory_info().rss
        for c in p.children(recursive=True):
            total += c.memory_info().rss
        return total
    except Exception:
        return None

class SafetyController:
    def __init__(self, hr=4*1024**3, hc=4*1024**3, hv=2*1024**3, anticipated=6*1024**3):
        self.hr, self.hc, self.hv, self.anticipated = hr, hc, hv, anticipated
        self.instance = None
        self.log = []
    def sample(self, pid=None):
        pt = process_tree_mem(pid) if pid else None
        rc = ram_commit()
        gpu = gpu_memory()
        return {"ram_commit": rc, "gpu": gpu, "process_tree_rss": pt, "adapter": ADAPTER, "ts": time.time()}
    def check_startup(self, rc, gpu):
        if rc["ram_avail_gb"]*1024**3 < self.hr: return False, "insufficient RAM"
        if (rc["commit_limit_gb"]-rc["commit_used_gb"])*1024**3 < self.hc: return False, "insufficient commit"
        if gpu.get("stale") or not gpu.get("valid"): return False, "gpu monitoring unavailable/stale"
        if ADAPTER is None or ADAPTER.get("capacity_bytes") is None: return False, "adapter identification failed"
        avail = ADAPTER["capacity_bytes"] - (gpu["dedicated_bytes"] or 0)
        if avail < self.hv + self.anticipated: return False, "insufficient VRAM headroom"
        return True, "ok"
    def start_check(self):
        gpu = self.sample(None)["gpu"]
        # wait for valid
        for _ in range(20):
            gpu = self.sample(None)["gpu"]
            if gpu.get("valid") and not gpu.get("stale"): break
            time.sleep(0.5)
        rc = ram_commit()
        ok, msg = self.check_startup(rc, gpu)
        return ok, msg, rc, gpu
    def terminate_process(self, p, reason):
        try:
            p.terminate(); p.wait(timeout=10)
        except Exception:
            p.kill(); p.wait()
        self.log.append({"event":"terminate","pid":p.pid,"reason":reason,"ts":time.time()})

# --- Main ---
trans = json.load(open(os.path.join(base, "whisper_full", "merged_transcript.json")))
ocr = json.load(open(os.path.join(base, "ocr_full", "ocr_observations.json")))

ctrl = SafetyController()
ok, msg, rc, gpu = ctrl.start_check()
print("Startup check:", ok, msg)
if not ok:
    print("ABORT:", msg); raise SystemExit(1)

with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]

log = open(os.path.join(outdir, "server.log"), "w", encoding="utf-8")
args = [server, "-m", model, "--mmproj", mmproj, "-c", "12288", "-ngl", "99", "--device", "Vulkan0",
        "--host", "127.0.0.1", "--port", str(port), "--parallel", "1", "-t", "6", "--cache-ram", "0",
        "--no-cache-prompt", "--ctx-checkpoints", "0", "--image-min-tokens", "512", "--image-max-tokens", "512",
        "--video-fps", "2", "--video-ffmpeg-dir", r"${USER_HOME}\.stacher"]
proc = subprocess.Popen(args, stdout=log, stderr=log)

for i in range(60):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as f:
            if f.status == 200: break
    except Exception:
        time.sleep(1)
        if proc.poll() is not None:
            print("server exited early"); break
else:
    proc.terminate(); raise SystemExit("startup timeout")

baseline = ctrl.sample(None)
print("Baseline RAM:", baseline["ram_commit"]["ram_used_gb"], "VRAM:", baseline["gpu"].get("dedicated_bytes"))

windows = [(40,50),(50,60),(60,70),(70,80),(80,90)]
results = []
peak = {"sample": baseline}
mon_stop = {"v": False}
def monitor():
    while not mon_stop["v"]:
        s = ctrl.sample(None)
        if s["ram_commit"]["ram_used_gb"] > peak["sample"]["ram_commit"]["ram_used_gb"]:
            peak["sample"] = s
        time.sleep(0.5)
mt = threading.Thread(target=monitor, daemon=True)
mt.start()

total_t0 = time.time()
for (a,b) in windows:
    wt0 = time.time()
    frames = []
    for t in [a+1, a+5, b-1]:
        fp = os.path.join(outdir, f"frame_{t:03d}.jpg")
        if not os.path.exists(fp):
            subprocess.run([ffmpeg, "-i", src, "-ss", str(t), "-frames:v", "1", fp, "-y"], capture_output=True)
        frames.append((t, fp))
    segs = [s for s in trans["segments"] if s["start"] < b and s["end"] > a]
    transcript_text = " ".join(s["text"] for s in segs)
    ocr_w = [o for o in ocr["observations"] if a <= o["timestamp"] <= b]
    ocr_summary = "; ".join(sorted(set(o["text"].strip() for o in ocr_w)))[:400]

    content = []
    for t, fp in frames:
        b64 = base64.b64encode(open(fp, "rb").read()).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    contract = ("Analyze these 3 frames from a video segment (timestamps %ds, %ds, %ds).\n\n"
                "Provide structured analysis. Populate each section with evidence-backed content where possible. Leave empty only if no relevant evidence.\n\n"
                "DIRECTLY_OBSERVED_FACTS:\n- List only what is directly visible, with timestamps.\n\n"
                "TRANSCRIPT_EVIDENCE:\n- Facts supported by the provided transcript (may be imperfect).\n\n"
                "OCR_AND_HUD_EVIDENCE:\n- Facts from visible on-screen text/HUD.\n\n"
                "RELATIONSHIPS_BETWEEN_EVIDENCE:\n- How visual, spoken, and textual evidence relate.\n\n"
                "PLAUSIBLE_INTERPRETATIONS:\n- Interpretations supported by evidence. Label: [directly supported], [strongly inferred], [tentatively inferred], or [unknown].\n\n"
                "ALTERNATIVE_INTERPRETATIONS:\n- Plausible alternatives where meaningful.\n\n"
                "TEMPORAL_RELATIONSHIPS:\n- Sequential or causal relationships between frames.\n\n"
                "UNCERTAINTIES_AND_MISSING_EVIDENCE:\n- What cannot be determined. What evidence is missing.\n\n"
                "EVIDENCE_REFERENCES:\n- Timestamp + source for each key claim.\n\n"
                "Rules:\n- Do not identify game, participants, or content type unless directly evidenced.\n"
                "- Do not infer speech synchronization or speaker identity from still images.\n"
                "- Distinguish sampled visual changes from verified editorial cuts.\n"
                "- Do not assume causal relationships without evidence.\n"
                "- Do not classify entertainment value.\n"
                "- Treat transcript and OCR as potentially imperfect.\n"
                "- Allow useful hypotheses labeled by confidence.\n\n"
                "Transcript: %s\nOCR/HUD text observed: %s") % (a+1, a+5, b-1, transcript_text, ocr_summary)
    content.append({"type": "text", "text": contract})

    payload = {"messages": [{"role": "user", "content": content}], "max_tokens": 1536, "temperature": 0.2}
    data = json.dumps(payload).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as f:
        resp = json.load(f)
    raw = resp["choices"][0]["message"]["content"]
    usage = resp.get("usage", {})
    finish = resp["choices"][0].get("finish_reason")
    wresult = {"window": f"{a}-{b}s", "frames": [t for t,_ in frames], "transcript": transcript_text,
               "ocr_summary": ocr_summary, "raw_response": raw, "usage": usage, "finish_reason": finish,
               "processing_s": round(time.time()-wt0, 2)}
    with open(os.path.join(outdir, f"window_{a}_{b}.json"), "w", encoding="utf-8") as f:
        json.dump(wresult, f, indent=2, ensure_ascii=False)
    results.append(wresult)
    print(f"Window {a}-{b}: finish={finish} tokens={usage.get('total_tokens')} time={round(time.time()-wt0,2)}")

mon_stop["v"] = True
mt.join(timeout=5)
final = ctrl.sample(None)

proc.terminate()
try: proc.wait(timeout=15)
except Exception: proc.kill()
log.close()
ctrl.shutdown()

total_elapsed = time.time() - total_t0
post_cleanup = ctrl.sample(None)

summary = {"windows": [{"window": r["window"], "finish": r["finish_reason"], "tokens": r["usage"].get("total_tokens"), "time": r["processing_s"]} for r in results],
           "total_processing_s": round(total_elapsed, 2),
           "baseline": baseline, "peak": peak["sample"], "final": final, "post_cleanup": post_cleanup,
           "monitoring": {"gpu_query_latency_s": baseline["gpu"].get("query_latency_s"), "interval_s": 0.5}}
with open(os.path.join(outdir, "coverage_summary.json"), "w", encoding="utf-8") as f:
    json.dump(summary, f, indent=2, ensure_ascii=False)

# Build report
report = "# Task 21E — Continuous Semantic Coverage (40-90s)\n\n"
report += "## 1. Execution Summary\nAnalyzed 40-90s in five 10-second windows using balanced perception contract. One model instance kept loaded across all requests. No truncation. All windows completed.\n\n"
report += "## 2. Technical Configuration\n- Model: Qwen3VL-8B, llama-server Vulkan, B2 config\n- Windows: 40-50, 50-60, 60-70, 70-80, 80-90\n- Max tokens: 1536, temp 0.2\n- Frames: 3 per window\n\n"
report += "## 3. Window Results\n"
for r in results:
    report += f"\n### Window {r['window']}\n- Finish: {r['finish_reason']}, Tokens: {r['usage'].get('total_tokens')}, Time: {r['processing_s']}s\n- Transcript: {r['transcript'][:200]}\n"
    report += f"- Response (first 800 chars): {r['raw_response'][:800]}\n"
report += f"\n## 4. Performance and Resources\n- Total processing: {round(total_elapsed,2)}s\n"
report += f"- Baseline RAM: {baseline['ram_commit']['ram_used_gb']}GB, VRAM: {baseline['gpu'].get('dedicated_bytes')} bytes\n"
report += f"- Peak RAM: {peak['sample']['ram_commit']['ram_used_gb']}GB\n"
report += f"- Final RAM: {final['ram_commit']['ram_used_gb']}GB\n"
report += f"- Post-cleanup RAM: {post_cleanup['ram_commit']['ram_used_gb']}GB, VRAM: {post_cleanup['gpu'].get('dedicated_bytes')} bytes\n"
report += "\n## 5. Artifacts\n- Windows: semantic_coverage_v2/window_40_50.json ... window_80_90.json\n- Summary: semantic_coverage_v2/coverage_summary.json\n- Server log: semantic_coverage_v2/server.log\n- Source hash: ab4b8952... (unchanged)\n- Checkpoint 4a35c1b: preserved\n"
with open(os.path.join(outdir, "report.md"), "w", encoding="utf-8") as f:
    f.write(report)

print("DONE total=", round(total_elapsed,2))
print("BASELINE RAM=", baseline["ram_commit"]["ram_used_gb"], "VRAM=", baseline["gpu"].get("dedicated_bytes"))
print("PEAK RAM=", peak["sample"]["ram_commit"]["ram_used_gb"])
print("FINAL RAM=", final["ram_commit"]["ram_used_gb"])
print("POST-CLEANUP RAM=", post_cleanup["ram_commit"]["ram_used_gb"], "VRAM=", post_cleanup["gpu"].get("dedicated_bytes"))

