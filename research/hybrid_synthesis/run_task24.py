import json, os, time, urllib.request, subprocess, sys, threading, psutil

base = r"${USER_HOME}\AppData\Local\Temp\kilo"
outdir = os.path.join(base, "hybrid_synthesis")
os.makedirs(outdir, exist_ok=True)
models = r"${USER_HOME}\Desktop\SIGNAL V0.3 BACKUP\appdata\SIGNAL\models"
server = os.path.join(models, "llama-vulkan", "llama-server.exe")
model = os.path.join(models, "qwen3vl8", "Qwen3VL-8B-Instruct-Q4_K_M.gguf")
mmproj = os.path.join(models, "qwen3vl8", "mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf")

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
    def peak_ram(self):
        if not self.samples:
            return None
        return max(s["ram_used_gb"] for s in self.samples)
    def peak_gpu(self):
        vals = [s["gpu_dedicated_bytes"] for s in self.samples if s["gpu_dedicated_bytes"] is not None]
        return max(vals) if vals else None
    def max_observed_gpu_including_final(self, final_gpu):
        vals = [s["gpu_dedicated_bytes"] for s in self.samples if s["gpu_dedicated_bytes"] is not None]
        if final_gpu is not None:
            vals.append(final_gpu)
        return max(vals) if vals else None

prompt = open(os.path.join(outdir, "prompt.txt"), encoding="utf-8").read()

# Pre-load baseline (before server start)
pre_load_ram = psutil.virtual_memory()
pre_load_gpu = gpu_memory()
pre_load_baseline = {
    "ram_used_gb": round(pre_load_ram.used / 1e9, 3),
    "ram_avail_gb": round(pre_load_ram.available / 1e9, 3),
    "gpu_dedicated_bytes": pre_load_gpu,
    "ts": time.time(),
    "label": "pre_load"
}
print(f"Pre-load baseline: RAM={pre_load_baseline['ram_used_gb']}GB VRAM={pre_load_baseline['gpu_dedicated_bytes']}")

# Start server
print("Starting llama-server...")
proc = subprocess.Popen([
    server, "-m", model, "--mmproj", mmproj,
    "--host", "127.0.0.1", "--port", "8099",
    "-c", "12288", "-ngl", "99", "--flash-attn", "on",
    "--n-gpu-layers", "99"
], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(8)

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

# Loaded baseline (server ready, before inference)
time.sleep(2)
loaded_ram = psutil.virtual_memory()
loaded_gpu = gpu_memory()
loaded_baseline = {
    "ram_used_gb": round(loaded_ram.used / 1e9, 3),
    "ram_avail_gb": round(loaded_ram.available / 1e9, 3),
    "gpu_dedicated_bytes": loaded_gpu,
    "ts": time.time(),
    "label": "loaded"
}
print(f"Loaded baseline: RAM={loaded_baseline['ram_used_gb']}GB VRAM={loaded_baseline['gpu_dedicated_bytes']}")

# Start monitoring
mon = ResourceMonitor()
mon.start()
time.sleep(1)

# Run inference
print("\nRunning hybrid synthesis inference...")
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
r = {"label": "C", "raw_response": raw, "usage": usage, "finish_reason": finish, "processing_s": elapsed}
with open(os.path.join(outdir, "response_C.json"), "w", encoding="utf-8") as f:
    json.dump(r, f, indent=2, ensure_ascii=False)
print(f"Request C: finish={finish} tokens={usage.get('total_tokens')} time={elapsed}")

# Stop monitoring
mon.stop()
peak_ram_sample = mon.peak_ram()
peak_gpu_sample = mon.peak_gpu()
final_ram = psutil.virtual_memory()
final_gpu = gpu_memory()

# Max observed including final (fix for peak accounting)
max_gpu_including_final = mon.max_observed_gpu_including_final(final_gpu)

# Cleanup
proc.terminate()
proc.wait(timeout=10)
time.sleep(3)
post_cleanup_ram = psutil.virtual_memory()
post_cleanup_gpu = gpu_memory()

# Save raw response text
with open(os.path.join(outdir, "raw_response.txt"), "w", encoding="utf-8") as f:
    f.write(raw)

# Save summary with corrected peak accounting
summary = {
    "C": {"finish": finish, "tokens": usage.get("total_tokens"), "time": elapsed,
          "completion_tokens": usage.get("completion_tokens"), "prompt_tokens": usage.get("prompt_tokens")},
    "processing_s": elapsed,
    "pre_load_baseline": pre_load_baseline,
    "loaded_baseline": loaded_baseline,
    "peak": {
        "ram_used_gb": peak_ram_sample,
        "gpu_dedicated_bytes": peak_gpu_sample,
        "gpu_dedicated_bytes_max_including_final": max_gpu_including_final,
        "note": "peak_gpu is max of 0.5s samples; max_including_final also considers final measurement to address peak<final anomaly"
    },
    "final": {
        "ram_used_gb": round(final_ram.used / 1e9, 3),
        "ram_avail_gb": round(final_ram.available / 1e9, 3),
        "gpu_dedicated_bytes": final_gpu,
    },
    "post_cleanup": {
        "ram_used_gb": round(post_cleanup_ram.used / 1e9, 3),
        "ram_avail_gb": round(post_cleanup_ram.available / 1e9, 3),
        "gpu_dedicated_bytes": post_cleanup_gpu,
    },
    "cost_analysis": {
        "synthesis_cost_s": elapsed,
        "synthesis_tokens": usage.get("total_tokens"),
        "synthesis_completion_tokens": usage.get("completion_tokens"),
        "a_cost_s": 8.8,
        "b_cost_s": 19.86,
        "total_end_to_end_s": round(8.8 + 19.86 + elapsed, 2),
        "total_end_to_end_tokens": 2408 + 3647 + usage.get("total_tokens", 0),
    }
}
with open(os.path.join(outdir, "task24_summary.json"), "w", encoding="utf-8") as f:
    json.dump(summary, f, indent=2, ensure_ascii=False)

print("\nDONE")
print("C:", finish, usage.get("total_tokens"), elapsed)
print("Pre-load RAM=", pre_load_baseline["ram_used_gb"], "VRAM=", pre_load_baseline["gpu_dedicated_bytes"])
print("Loaded RAM=", loaded_baseline["ram_used_gb"], "VRAM=", loaded_baseline["gpu_dedicated_bytes"])
print("Peak RAM=", peak_ram_sample, "VRAM(sample)=", peak_gpu_sample, "VRAM(max incl final)=", max_gpu_including_final)
print("Final RAM=", round(final_ram.used / 1e9, 3), "VRAM=", final_gpu)
print("Post-cleanup RAM=", round(post_cleanup_ram.used / 1e9, 3), "VRAM=", post_cleanup_gpu)
print("Total end-to-end time=", round(8.8 + 19.86 + elapsed, 2))

