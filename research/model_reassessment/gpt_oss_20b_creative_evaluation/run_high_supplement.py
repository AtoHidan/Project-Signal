#!/usr/bin/env python3
"""Supplementary high-effort pass with adequate token budget (4096).

The frozen 2048-token budget was exhausted entirely on the reasoning channel for
all high-effort runs (finish_reason=length, empty final answer). This supplement
re-runs the high subset (C1, C3 x conditions A/B) with max_tokens=4096 so high
reasoning quality can be evaluated on complete final answers. Clearly labeled as
supplementary; the original 2048 runs are preserved unchanged.
"""
import json, os, subprocess, time, urllib.request
from pathlib import Path

ART = Path(__file__).resolve().parent
RESP = ART / "responses"
EXE = Path(os.environ["LOCALAPPDATA"]) / "SIGNAL" / "models" / "llama-vulkan" / "llama-server.exe"
MODEL = Path(os.environ["LOCALAPPDATA"]) / "SIGNAL" / "models" / "gpt-oss" / "gpt-oss-20b-MXFP4.gguf"
HOST, PORT = "127.0.0.1", 8099
BASE = f"http://{HOST}:{PORT}"
CTX, N_CPU_MOE, MAX_TOKENS, TEMP, SEED = 8192, 16, 4096, 0.2, 42

import importlib.util
spec = importlib.util.spec_from_file_location("ev", str(ART / "run_evaluation.py"))
ev = importlib.util.module_from_spec(spec); spec.loader.exec_module(ev)

SUBSET = [("C1_editorial_cutaway", "A"), ("C1_editorial_cutaway", "B"),
          ("C3_temporal_reconstruction", "A"), ("C3_temporal_reconstruction", "B")]

def start():
    cmd = [str(EXE), "-m", str(MODEL), "--ctx-size", str(CTX), "--jinja", "-fa", "off",
           "-b", "2048", "-ub", "512", "-ngl", "99", "--n-cpu-moe", str(N_CPU_MOE),
           "-ctk", "f16", "-ctv", "f16", "-np", "1", "--reasoning-effort", "high",
           "--host", HOST, "--port", str(PORT)]
    log = open(ART / "server_log_high_4096.txt", "w", encoding="utf-8")
    proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(180):
        try:
            with urllib.request.urlopen(f"{BASE}/health", timeout=3) as r:
                if json.loads(r.read().decode()).get("status") == "ok":
                    return proc, log
        except Exception:
            pass
        if proc.poll() is not None:
            raise RuntimeError("server exited early")
        time.sleep(1)
    raise RuntimeError("not ready")

def post(msgs):
    body = json.dumps({"messages": msgs, "max_tokens": MAX_TOKENS, "temperature": TEMP,
                       "seed": SEED, "stream": False}).encode()
    req = urllib.request.Request(f"{BASE}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=1200) as r:
        data = json.loads(r.read().decode())
    lat = time.time() - t0
    ch = data["choices"][0]; u = data.get("usage", {})
    return {"content": ch["message"].get("content", "") or "",
            "reasoning": ch["message"].get("reasoning_content", "") or "",
            "finish": ch.get("finish_reason"), "pt": u.get("prompt_tokens"),
            "ct": u.get("completion_tokens"), "lat": round(lat, 3)}

def main():
    proc, log = start()
    out = []
    try:
        for case, cond in SUBSET:
            msgs = ev.build_messages(case, cond)
            r = post(msgs)
            rec = {"effort": "high", "budget": 4096, "case": case, "condition": cond,
                   "prompt_tokens": r["pt"], "completion_tokens": r["ct"],
                   "finish_reason": r["finish"], "latency_s": r["lat"],
                   "final_answer_empty": len(r["content"].strip()) == 0,
                   "content_len": len(r["content"]), "reasoning_len": len(r["reasoning"])}
            if r["lat"] and r["ct"]:
                rec["gen_tok_s"] = round(r["ct"] / r["lat"], 2)
            out.append(rec)
            (RESP / f"high4096_{case}_{cond}.json").write_text(json.dumps({
                "effort": "high", "budget": 4096, "case": case, "condition": cond,
                "config": {"ctx": CTX, "n_cpu_moe": N_CPU_MOE, "kv_cache": "f16",
                           "flash_attention": "off", "slots": 1, "max_tokens": MAX_TOKENS,
                           "temperature": TEMP, "seed": SEED},
                "prompt_tokens": r["pt"], "completion_tokens": r["ct"],
                "finish_reason": r["finish"], "latency_s": r["lat"],
                "final_answer": r["content"],
                "reasoning_content_present": bool(r["reasoning"]),
                "reasoning_content": r["reasoning"][:4000],
            }, indent=2), encoding="utf-8")
    finally:
        try:
            proc.terminate(); proc.wait(timeout=20)
        except Exception:
            try: proc.kill()
            except Exception: pass
        log.close(); time.sleep(2)
    (ART / "high_supplement_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))

if __name__ == "__main__":
    main()