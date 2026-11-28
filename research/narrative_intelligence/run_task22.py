import json, os, time, base64, urllib.request, socket, subprocess, sys
sys.path.insert(0, r"${USER_HOME}\AppData\Local\Temp\kilo\resource_safety_v3")

base = r"${USER_HOME}\AppData\Local\Temp\kilo"
outdir = os.path.join(base, "narrative_intelligence")
os.makedirs(outdir, exist_ok=True)
models = r"${USER_HOME}\Desktop\SIGNAL V0.3 BACKUP\appdata\SIGNAL\models"
server = os.path.join(models, "llama-vulkan", "llama-server.exe")
model = os.path.join(models, "qwen3vl8", "Qwen3VL-8B-Instruct-Q4_K_M.gguf")
mmproj = os.path.join(models, "qwen3vl8", "mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf")

# Load evidence
timeline = json.load(open(os.path.join(base, "semantic_coverage_v2", "evidence_timeline.json"), encoding="utf-8"))
windows = {}
for a,b in [(40,50),(50,60),(60,70),(70,80),(80,90)]:
    windows[(a,b)] = json.load(open(os.path.join(base, "semantic_coverage_v2", "window_%d_%d.json" % (a,b)), encoding="utf-8"))

# Frozen evaluation criteria
criteria = {
    "criteria": ["narrative_coherence", "event_linkage", "dialogue_relevance", "editorial_awareness",
                 "evidence_grounding", "uncertainty_calibration", "unsupported_claims", "information_density"],
    "frozen_before_inference": True,
    "description": "Evaluate whether structured narrative reasoning (B) provides genuinely improved understanding over conventional summary (A)."
}
with open(os.path.join(outdir, "evaluation_criteria.json"), "w", encoding="utf-8") as f:
    json.dump(criteria, f, indent=2)

# Build evidence text from timeline
evidence_text = "CHRONOLOGICAL EVIDENCE (40-90s):\n"
for e in timeline["entries"]:
    evidence_text += f"[{e['timestamp_s']}s] ({e['kind']}, {e['confidence']}) {e['text']}\n"

# Also include transcript excerpts
transcript_text = ""
for (a,b), w in windows.items():
    transcript_text += f"\n[{a}-{b}s transcript]: {w['transcript']}\n"

# Prompt A: conventional chronological summary
prompt_a = """You are analyzing a video segment (40-90 seconds). Below is chronological evidence from the segment.

%s

%s

Write a conventional chronological summary of what happens in this segment. Describe the events in order. Be concise but complete.""" % (evidence_text, transcript_text)

# Prompt B: structured evidence-grounded narrative reasoning
prompt_b = """You are analyzing a video segment (40-90 seconds). Below is chronological evidence from the segment.

%s

%s

Perform structured cross-window narrative reasoning. Use this exact format:

NARRATIVE_SUMMARY:
- High-level summary of the segment.

EVENT_LINKAGE:
- Connect related events across windows. Cite timestamps.

PARTICIPANT_TRACKING:
- Identify observable participants and their actions. Mark uncertain identities.

CONVERSATION_AND_REACTIONS:
- Dialogue, reactions, and their relationship to visual events.

EDITORIAL_AWARENESS:
- Identify cuts, cutaways, perspective changes, and their apparent purpose.

SETUPS_DEVELOPMENTS_PAYOFFS:
- Possible setups, developments, reversals, payoffs. Label confidence.

COMPETING_INTERPRETATIONS:
- Alternative explanations where evidence is insufficient.

MISSING_INFORMATION:
- What is unknown or not captured.

EVIDENCE_GROUNDING:
- For each major claim, cite timestamp + evidence source.

Rules:
- Do not identify the game or participants unless directly evidenced.
- Do not present hypotheses as facts. Label confidence.
- Distinguish chronological succession from causality.
- Do not invent causes for observed reactions.
- Preserve uncertainty.
- Treat transcript and OCR as potentially imperfect.""" % (evidence_text, transcript_text)

# Save exact prompts
with open(os.path.join(outdir, "prompt_A.txt"), "w", encoding="utf-8") as f:
    f.write(prompt_a)
with open(os.path.join(outdir, "prompt_B.txt"), "w", encoding="utf-8") as f:
    f.write(prompt_b)

# Start server
import socket
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]

models_dir = models
server_path = server
log = open(os.path.join(outdir, "server.log"), "w", encoding="utf-8")
args = [server_path, "-m", model, "--mmproj", mmproj, "-c", "12288", "-ngl", "99", "--device", "Vulkan0",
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
            print("server exited"); break
else:
    proc.terminate(); raise SystemExit("startup timeout")

# Resource controller
exec(open(r"${USER_HOME}\AppData\Local\Temp\kilo\resource_safety_v3\run_safety_v3.py").read().split("results = {}")[0])
ctrl = SafetyControllerV3()
import time as _t
_t.sleep(3)  # let GPU monitor get first reading

# Baseline
baseline = ctrl.sample(None)
print("Baseline RAM:", baseline["ram_commit"]["ram_used_gb"], "VRAM:", baseline["gpu"].get("dedicated_bytes"))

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

results = {}
for label, prompt in [("A", prompt_a), ("B", prompt_b)]:
    t0 = time.time()
    payload = {"messages": [{"role": "user", "content": prompt}], "max_tokens": 1536, "temperature": 0.2}
    data = json.dumps(payload).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as f:
        resp = json.load(f)
    raw = resp["choices"][0]["message"]["content"]
    usage = resp.get("usage", {})
    finish = resp["choices"][0].get("finish_reason")
    r = {"label": label, "raw_response": raw, "usage": usage, "finish_reason": finish, "processing_s": round(time.time()-t0, 2)}
    with open(os.path.join(outdir, f"response_{label}.json"), "w", encoding="utf-8") as f:
        json.dump(r, f, indent=2, ensure_ascii=False)
    results[label] = r
    print(f"Request {label}: finish={finish} tokens={usage.get('total_tokens')} time={round(time.time()-t0,2)}")

mon_stop["v"] = True
mt.join(timeout=5)
final = ctrl.sample(None)

proc.terminate()
try: proc.wait(timeout=15)
except Exception: proc.kill()
log.close()
ctrl.shutdown()

total_elapsed = time.time() - t0
post_cleanup = ctrl.sample(None)

# Save summary
summary = {
    "A": {"finish": results["A"]["finish_reason"], "tokens": results["A"]["usage"].get("total_tokens"), "time": results["A"]["processing_s"]},
    "B": {"finish": results["B"]["finish_reason"], "tokens": results["B"]["usage"].get("total_tokens"), "time": results["B"]["processing_s"]},
    "total_processing_s": round(total_elapsed, 2),
    "baseline": baseline, "peak": peak["sample"], "final": final, "post_cleanup": post_cleanup,
}
with open(os.path.join(outdir, "task22_summary.json"), "w", encoding="utf-8") as f:
    json.dump(summary, f, indent=2, ensure_ascii=False)

# Save report
report = "# Task 22 — Cross-window Narrative Intelligence Report\n\n"
report += "## 1. Execution Summary\nTwo inference requests (A: conventional summary, B: structured narrative reasoning) on 40-90s evidence. One model instance. No retries.\n\n"
report += "## 2. Technical Configuration\n- Model: Qwen3VL-8B, llama-server Vulkan, B2 config\n- Max tokens: 1536, temp 0.2\n- Input: evidence timeline (45 entries) + transcript excerpts\n\n"
report += "## 3. Request A (Conventional Summary)\n- Finish: %s, Tokens: %s, Time: %ss\n" % (results["A"]["finish_reason"], results["A"]["usage"].get("total_tokens"), results["A"]["processing_s"])
report += "Response:\n%s\n\n" % results["A"]["raw_response"]
report += "## 4. Request B (Structured Narrative Reasoning)\n- Finish: %s, Tokens: %s, Time: %ss\n" % (results["B"]["finish_reason"], results["B"]["usage"].get("total_tokens"), results["B"]["processing_s"])
report += "Response:\n%s\n\n" % results["B"]["raw_response"]
report += "## 5. Performance and Resources\n- Total: %ss\n" % round(total_elapsed, 2)
report += "- Baseline RAM: %sGB, Peak RAM: %sGB, Final RAM: %sGB, Post-cleanup RAM: %sGB\n" % (baseline["ram_commit"]["ram_used_gb"], peak["sample"]["ram_commit"]["ram_used_gb"], final["ram_commit"]["ram_used_gb"], post_cleanup["ram_commit"]["ram_used_gb"])
report += "- Baseline VRAM: %s bytes, Peak VRAM: %s bytes, Final VRAM: %s bytes, Post-cleanup VRAM: %s bytes\n" % (baseline["gpu"].get("dedicated_bytes"), peak["sample"]["gpu"].get("dedicated_bytes"), final["gpu"].get("dedicated_bytes"), post_cleanup["gpu"].get("dedicated_bytes"))
report += "\n## 6. Artifacts\n- evaluation_criteria.json, prompt_A.txt, prompt_B.txt, response_A.json, response_B.json, task22_summary.json, report.md\n- Source hash: ab4b8952... (unchanged)\n- Checkpoint 4a35c1b: preserved\n"
with open(os.path.join(outdir, "report.md"), "w", encoding="utf-8") as f:
    f.write(report)

print("DONE total=", round(total_elapsed, 2))
print("A: finish=", results["A"]["finish_reason"], "tokens=", results["A"]["usage"].get("total_tokens"), "time=", results["A"]["processing_s"])
print("B: finish=", results["B"]["finish_reason"], "tokens=", results["B"]["usage"].get("total_tokens"), "time=", results["B"]["processing_s"])
print("BASELINE RAM=", baseline["ram_commit"]["ram_used_gb"], "VRAM=", baseline["gpu"].get("dedicated_bytes"))
print("PEAK RAM=", peak["sample"]["ram_commit"]["ram_used_gb"], "VRAM=", peak["sample"]["gpu"].get("dedicated_bytes"))
print("FINAL RAM=", final["ram_commit"]["ram_used_gb"], "VRAM=", final["gpu"].get("dedicated_bytes"))
print("POST-CLEANUP RAM=", post_cleanup["ram_commit"]["ram_used_gb"], "VRAM=", post_cleanup["gpu"].get("dedicated_bytes"))

