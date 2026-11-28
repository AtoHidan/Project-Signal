import json, os, time, urllib.request, subprocess, sys, threading, psutil

base = r"${USER_HOME}\AppData\Local\Temp\kilo"
outdir = os.path.join(base, "humor_editorial_intelligence")
os.makedirs(outdir, exist_ok=True)
models = r"${USER_HOME}\Desktop\SIGNAL V0.3 BACKUP\appdata\SIGNAL\models"
server = os.path.join(models, "llama-vulkan", "llama-server.exe")
model = os.path.join(models, "qwen3vl8", "Qwen3VL-8B-Instruct-Q4_K_M.gguf")
mmproj = os.path.join(models, "qwen3vl8", "mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf")

# GPU monitoring via perf counter
def gpu_memory():
    try:
        import subprocess as sp
        result = sp.run(["powershell", "-Command",
            "Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage' | Select-Object -ExpandProperty CounterSamples | Select-Object -First 1 | ForEach-Object { $_.CookedValue }"],
            capture_output=True, text=True, timeout=5)
        val = result.stdout.strip()
        if val:
            return int(float(val))
    except Exception:
        pass
    return None

# Resource monitor
class ResourceMonitor:
    def __init__(self):
        self.samples = []
        self.running = False
        self.thread = None
    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
    def _run(self):
        while self.running:
            ram = psutil.virtual_memory()
            commit = psutil.swap_memory()
            gpu = gpu_memory()
            self.samples.append({
                "ts": time.time(),
                "ram_used_gb": round(ram.used / 1e9, 3),
                "ram_avail_gb": round(ram.available / 1e9, 3),
                "commit_used_gb": round((ram.used + (commit.used if hasattr(commit,'used') else 0)) / 1e9, 3),
                "gpu_dedicated_bytes": gpu,
            })
            time.sleep(0.5)
    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=5)
    def peak(self):
        if not self.samples:
            return None
        return max(self.samples, key=lambda s: s["ram_used_gb"])
    def peak_gpu(self):
        vals = [s["gpu_dedicated_bytes"] for s in self.samples if s["gpu_dedicated_bytes"] is not None]
        return max(vals) if vals else None

# Read prompts
prompt_a = open(os.path.join(outdir, "prompt_A.txt"), encoding="utf-8").read()
prompt_b = open(os.path.join(outdir, "prompt_B.txt"), encoding="utf-8").read()

# Load evaluation criteria
criteria = json.load(open(os.path.join(outdir, "evaluation_criteria.json"), encoding="utf-8"))

# Start server
print("Starting llama-server...")
proc = subprocess.Popen([
    server, "-m", model, "--mmproj", mmproj,
    "--host", "127.0.0.1", "--port", "8099",
    "-c", "12288", "-ngl", "99", "--flash-attn", "on",
    "--n-gpu-layers", "99"
], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(8)

# Wait for server ready
for i in range(30):
    try:
        urllib.request.urlopen("http://127.0.0.1:8099/health", timeout=2)
        print("Server ready")
        break
    except Exception:
        time.sleep(1)
else:
    print("Server failed to start")
    proc.kill()
    sys.exit(1)

# Baseline measurement
mon = ResourceMonitor()
mon.start()
time.sleep(2)  # let monitor collect baseline
baseline_ram = psutil.virtual_memory()
baseline_gpu = gpu_memory()
baseline = {
    "ram_used_gb": round(baseline_ram.used / 1e9, 3),
    "ram_avail_gb": round(baseline_ram.available / 1e9, 3),
    "gpu_dedicated_bytes": baseline_gpu,
    "ts": time.time()
}
print(f"Baseline: RAM={baseline['ram_used_gb']}GB VRAM={baseline['gpu_dedicated_bytes']}")

# Run inference
results = {}
for label, prompt in [("A", prompt_a), ("B", prompt_b)]:
    print(f"\nRunning Request {label}...")
    t0 = time.time()
    payload = {
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 3072,
        "temperature": 0.2
    }
    data = json.dumps(payload).encode()
    req = urllib.request.Request("http://127.0.0.1:8099/v1/chat/completions",
                                data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as f:
        resp = json.load(f)
    raw = resp["choices"][0]["message"]["content"]
    usage = resp.get("usage", {})
    finish = resp["choices"][0].get("finish_reason")
    elapsed = round(time.time() - t0, 2)
    r = {"label": label, "raw_response": raw, "usage": usage, "finish_reason": finish, "processing_s": elapsed}
    with open(os.path.join(outdir, f"response_{label}.json"), "w", encoding="utf-8") as f:
        json.dump(r, f, indent=2, ensure_ascii=False)
    results[label] = r
    print(f"Request {label}: finish={finish} tokens={usage.get('total_tokens')} time={elapsed}")

# Stop monitoring
mon.stop()
peak_ram_sample = mon.peak()
peak_gpu = mon.peak_gpu()
final_ram = psutil.virtual_memory()
final_gpu = gpu_memory()

# Cleanup
proc.terminate()
proc.wait(timeout=10)
time.sleep(3)
post_cleanup_ram = psutil.virtual_memory()
post_cleanup_gpu = gpu_memory()

# Save summary
summary = {
    "A": {"finish": results["A"]["finish_reason"], "tokens": results["A"]["usage"].get("total_tokens"), "time": results["A"]["processing_s"]},
    "B": {"finish": results["B"]["finish_reason"], "tokens": results["B"]["usage"].get("total_tokens"), "time": results["B"]["processing_s"]},
    "total_processing_s": round(results["A"]["processing_s"] + results["B"]["processing_s"], 2),
    "baseline": {"ram_used_gb": baseline["ram_used_gb"], "ram_avail_gb": baseline["ram_avail_gb"], "gpu_dedicated_bytes": baseline["gpu_dedicated_bytes"]},
    "peak": {"ram_used_gb": peak_ram_sample["ram_used_gb"] if peak_ram_sample else None, "gpu_dedicated_bytes": peak_gpu},
    "final": {"ram_used_gb": round(final_ram.used / 1e9, 3), "gpu_dedicated_bytes": final_gpu},
    "post_cleanup": {"ram_used_gb": round(post_cleanup_ram.used / 1e9, 3), "gpu_dedicated_bytes": post_cleanup_gpu},
}
with open(os.path.join(outdir, "task23_summary.json"), "w", encoding="utf-8") as f:
    json.dump(summary, f, indent=2, ensure_ascii=False)

print("\nDONE")
print("A:", results["A"]["finish_reason"], results["A"]["usage"].get("total_tokens"), results["A"]["processing_s"])
print("B:", results["B"]["finish_reason"], results["B"]["usage"].get("total_tokens"), results["B"]["processing_s"])
print("Baseline RAM=", baseline["ram_used_gb"], "VRAM=", baseline["gpu_dedicated_bytes"])
print("Peak RAM=", peak_ram_sample["ram_used_gb"] if peak_ram_sample else None, "VRAM=", peak_gpu)
print("Final RAM=", round(final_ram.used / 1e9, 3), "VRAM=", final_gpu)
print("Post-cleanup RAM=", round(post_cleanup_ram.used / 1e9, 3), "VRAM=", post_cleanup_gpu)

