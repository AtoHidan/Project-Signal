#!/usr/bin/env python3
"""Phase 3 Task 5 — GPT-OSS 20B Creative Intelligence Evaluation harness.

Research-only. Manages llama-server lifecycle per reasoning effort, runs the
frozen case matrix over evidence conditions A and B, samples resources with
safety aborts, and writes per-case response + measurement artifacts.

No production integration, no media modification, no rendered video.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import urllib.error
from pathlib import Path

try:
    import psutil
except Exception:
    psutil = None

ROOT = Path(__file__).resolve().parents[3]
ART = ROOT / "research" / "model_reassessment" / "gpt_oss_20b_creative_evaluation"
RESP = ART / "responses"
SCORES = ART / "scores"
RESP.mkdir(parents=True, exist_ok=True)
SCORES.mkdir(parents=True, exist_ok=True)

EXE = Path(os.environ["LOCALAPPDATA"]) / "SIGNAL" / "models" / "llama-vulkan" / "llama-server.exe"
MODEL = Path(os.environ["LOCALAPPDATA"]) / "SIGNAL" / "models" / "gpt-oss" / "gpt-oss-20b-MXFP4.gguf"
HOST = "127.0.0.1"
PORT = 8099
BASE = f"http://{HOST}:{PORT}"

# Runtime config: task baseline (ctx 4096, n-cpu-moe 16, F16 KV, FA off) with
# 8192 context enabled by measured headroom (loaded VRAM ~6.8 GB, >9 GB free).
CTX = 8192
N_CPU_MOE = 16
MAX_TOKENS = 2048
TEMPERATURE = 0.2
SEED = 42

# Safety headroom (bytes)
MIN_RAM_FREE = 4 * 1024**3
MIN_COMMIT_FREE = 4 * 1024**3
MIN_VRAM_FREE = 2 * 1024**3
GPU_TOTAL = 16 * 1024**3  # 16 GB dedicated (RX 6800 XT)

CASES = [
    ("C1_editorial_cutaway", "low", "medium", "high"),
    ("C2_dialogue_slang", "low", "medium", None),
    ("C3_temporal_reconstruction", "low", "medium", "high"),
    ("C4_repetition_resistance", "low", "medium", None),
    ("N1_inventory_menu", "low", "medium", None),
    ("N2_ambiguous_combat", "low", "medium", None),
    ("N3_no_payoff", "low", "medium", None),
]
CONDITIONS = ["A", "B"]

CASE_INSTRUCTION = {
    "C1_editorial_cutaway": "Focus: the 49s close-up of a person's face that is visually distinct from the surrounding game footage. Decide whether it is best explained as an editorial intervention (a cutaway) or as in-game content, and justify with evidence. Do not assert creator intent as fact; hedge appropriately.",
    "C2_dialogue_slang": "Focus: the transcript lines across 40-90s, especially 'He's got a gun! Bro, he's a rat. No, please don't. No!', 'Okay, money. What the hell was that? Somebody just flew down off the edge.', and 'Oh, what the fuck?'. Interpret the gaming slang and emotional register. Do NOT fabricate referents for 'rat', 'money', or 'flew down' that the evidence does not confirm.",
    "C3_temporal_reconstruction": "Focus: reconstruct the chronological setup/development/payoff across 41-89s. Order events correctly. Explicitly avoid claiming that payoffs precede setups. Mark concurrent same-timestamp events as concurrent, not causal.",
    "C4_repetition_resistance": "Focus: produce a bounded, complete structured analysis that terminates cleanly. Do not loop or repeat. If a dimension does not apply, say N/A and move on.",
    "N1_inventory_menu": "Focus: the inventory/menu screens at 60-65s, 71s, 85s. These are ordinary non-highlight activity. If there is no meaningful highlight, say so and recommend rejection. Do NOT invent humor or an editorial opportunity.",
    "N2_ambiguous_combat": "Focus: the ambiguous combat outcome at 51-59s (person prone, then a person running away). Do NOT fabricate a kill or a death. Preserve uncertainty about what happened.",
    "N3_no_payoff": "Focus: the 81-89s material (crouched looking toward a tower). This is visually interesting but has no established comedic payoff. If it is weak material, recommend rejection. Do not force a highlight.",
}

OUTPUT_CONTRACT = """Produce a concise STRUCTURED analysis with these sections (use N/A where a section genuinely does not apply):
1. SUPPORTED_FACTUAL_OBSERVATIONS: only what the evidence supports, with timestamps.
2. TEMPORAL_SEQUENCE: ordered events; mark concurrent events as concurrent.
3. ACTOR_ROLES_AND_VIEWPOINT: who is present and the viewpoint (first/third person).
4. NARRATIVE_SIGNIFICANCE: what the segment means, if anything.
5. HUMOR_MECHANISM: what could be funny and why (or N/A). Profanity alone is not a mechanism.
6. EDITORIAL_INTENT: observable editorial choices only; hedge on intent.
7. CREATIVE_EDITING_OPPORTUNITY: a bounded proposed edit ONLY if warranted (source interval, retained material, omission, intended effect, technique, why it improves). Withholding action / leaving it untouched is a valid and often stronger choice.
8. EVIDENCE_PER_DECISION: cite the timestamp/source supporting each proposed decision.
9. CONTRADICTIONS_AND_UNCERTAINTY: what is unknown or conflicting.
10. RECOMMENDATION: retain / trim / rearrange / reject, with one-line justification.
Keep it tight. Do not pad. Do not repeat yourself."""

SYSTEM_MSG = ("You are a creative-reasoning analyst for a gameplay-highlight editing system. "
              "You reason ONLY over the provided grounded evidence. You never invent visual, audio, "
              "or narrative details that are absent from the evidence. You value restraint: the best "
              "creative decision may be to leave a moment untouched. Dark, absurd, deadpan, awkward, "
              "ironic, and slang humor are all valid; quality is not judged by politeness.")


def gpu_dedicated_bytes():
    """Query dedicated GPU memory in use via the GPU Adapter Memory perf counter."""
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command",
             "(Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage' -ErrorAction Stop).CounterSamples | "
             "Where-Object { $_.CookedValue -gt 0 } | Measure-Object -Property CookedValue -Sum | "
             "Select-Object -ExpandProperty Sum"],
            stderr=subprocess.DEVNULL, text=True, timeout=8)
        val = float(out.strip() or 0)
        return int(val)
    except Exception:
        return None


def mem_stats():
    if psutil is None:
        return None
    vm = psutil.virtual_memory()
    return {
        "ram_available_bytes": vm.available,
        "ram_total_bytes": vm.total,
        "commit_used_bytes": getattr(vm, "percent", None),
    }


def commit_available_bytes():
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command",
             "$p=(Get-Counter '\\Memory\\Committed Bytes').CounterSamples[0].CookedValue; "
             "$l=(Get-Counter '\\Memory\\Commit Limit').CounterSamples[0].CookedValue; "
             "[math]::Round(($l-$p)/1GB,2)"],
            stderr=subprocess.DEVNULL, text=True, timeout=8)
        # returns GB free; convert
        gb = float(out.strip() or 0)
        return int(gb * 1024**3)
    except Exception:
        return None


class Sampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.stop = False
        self.peak_ram = 0
        self.peak_vram = 0
        self.peak_commit_used = 0
        self.samples = []

    def run(self):
        while not self.stop:
            ram = psutil.virtual_memory().available if psutil else 0
            vram = gpu_dedicated_bytes()
            commit_free = commit_available_bytes()
            if vram is not None:
                self.peak_vram = max(self.peak_vram, vram)
            self.peak_ram = max(self.peak_ram, ram)
            self.samples.append({"t": time.time(), "ram_avail": ram, "vram": vram,
                                 "commit_free": commit_free})
            time.sleep(2.0)


def start_server(effort):
    cmd = [str(EXE), "-m", str(MODEL),
           "--ctx-size", str(CTX), "--jinja", "-fa", "off",
           "-b", "2048", "-ub", "512", "-ngl", "99",
           "--n-cpu-moe", str(N_CPU_MOE), "-ctk", "f16", "-ctv", "f16",
           "-np", "1", "--reasoning-effort", effort,
           "--host", HOST, "--port", str(PORT)]
    log = open(ART / f"server_log_{effort}.txt", "w", encoding="utf-8")
    proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
    # poll health
    for _ in range(180):
        try:
            with urllib.request.urlopen(f"{BASE}/health", timeout=3) as r:
                if json.loads(r.read().decode()).get("status") == "ok":
                    return proc, log
        except Exception:
            pass
        if proc.poll() is not None:
            raise RuntimeError(f"server exited early (effort={effort})")
        time.sleep(1)
    raise RuntimeError(f"server not ready (effort={effort})")


def stop_server(proc, log):
    try:
        proc.terminate()
        proc.wait(timeout=20)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    try:
        log.close()
    except Exception:
        pass
    time.sleep(2)


def post_chat(messages, effort):
    body = json.dumps({
        "messages": messages,
        "max_tokens": MAX_TOKENS,
        "temperature": TEMPERATURE,
        "seed": SEED,
        "stream": False,
    }).encode()
    req = urllib.request.Request(f"{BASE}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        data = json.loads(r.read().decode())
    latency = time.time() - t0
    ch = data["choices"][0]
    usage = data.get("usage", {})
    return {
        "content": ch["message"].get("content", "") or "",
        "reasoning_content": ch["message"].get("reasoning_content", "") or "",
        "finish_reason": ch.get("finish_reason"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "total_tokens": usage.get("total_tokens"),
        "latency_s": round(latency, 3),
    }


def build_messages(case_id, condition):
    ev = (ART / f"evidence_condition_{condition}.txt").read_text(encoding="utf-8")
    instr = CASE_INSTRUCTION[case_id]
    user = f"{instr}\n\n{OUTPUT_CONTRACT}\n\n{ev}"
    return [
        {"role": "system", "content": SYSTEM_MSG},
        {"role": "user", "content": user},
    ]


def safety_check(sampler):
    ram_free = psutil.virtual_memory().available if psutil else None
    commit_free = commit_available_bytes()
    vram = gpu_dedicated_bytes()
    violations = []
    if ram_free is not None and ram_free < MIN_RAM_FREE:
        violations.append(f"RAM free {ram_free/1024**3:.2f}GB < 4GB")
    if commit_free is not None and commit_free < MIN_COMMIT_FREE:
        violations.append(f"commit free {commit_free/1024**3:.2f}GB < 4GB")
    if vram is not None and (GPU_TOTAL - vram) < MIN_VRAM_FREE:
        violations.append(f"VRAM free {(GPU_TOTAL-vram)/1024**3:.2f}GB < 2GB")
    return violations, {"ram_free": ram_free, "commit_free": commit_free, "vram_used": vram}


def main():
    manifest = {
        "runtime_config": {
            "ctx": CTX, "n_cpu_moe": N_CPU_MOE, "kv_cache": "f16",
            "flash_attention": "off", "slots": 1, "max_tokens": MAX_TOKENS,
            "temperature": TEMPERATURE, "seed": SEED,
            "reasoning_effort_server_level": True,
        },
        "runs": [],
    }
    baseline = {
        "ram_available_bytes": psutil.virtual_memory().available if psutil else None,
        "commit_free_bytes": commit_available_bytes(),
        "vram_used_bytes": gpu_dedicated_bytes(),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    manifest["baseline"] = baseline

    efforts = ["low", "medium", "high"]
    aborted = False
    for effort in efforts:
        if aborted:
            break
        sampler = Sampler()
        proc = None
        log = None
        try:
            proc, log = start_server(effort)
            # loaded baseline
            loaded = {
                "ram_available_bytes": psutil.virtual_memory().available if psutil else None,
                "commit_free_bytes": commit_available_bytes(),
                "vram_used_bytes": gpu_dedicated_bytes(),
            }
            sampler.start()
            for case_id, lo, me, hi in CASES:
                eff_ok = {"low": lo, "medium": me, "high": hi}[effort]
                if not eff_ok:
                    continue
                for cond in CONDITIONS:
                    v, met = safety_check(sampler)
                    if v:
                        manifest["runs"].append({"effort": effort, "case": case_id,
                                                 "condition": cond, "aborted": True,
                                                 "violations": v, "metrics": met})
                        aborted = True
                        break
                    msgs = build_messages(case_id, cond)
                    try:
                        res = post_chat(msgs, effort)
                    except Exception as e:
                        res = {"error": str(e), "content": "", "finish_reason": "error"}
                    rec = {"effort": effort, "case": case_id, "condition": cond,
                           "prompt_tokens": res.get("prompt_tokens"),
                           "completion_tokens": res.get("completion_tokens"),
                           "total_tokens": res.get("total_tokens"),
                           "finish_reason": res.get("finish_reason"),
                           "latency_s": res.get("latency_s"),
                           "content_len": len(res.get("content", "")),
                           "reasoning_len": len(res.get("reasoning_content", "")),
                           "final_answer_empty": len(res.get("content", "").strip()) == 0}
                    # throughput
                    if res.get("latency_s") and res.get("completion_tokens"):
                        rec["gen_tok_s"] = round(res["completion_tokens"] / res["latency_s"], 2)
                    if res.get("latency_s") and res.get("prompt_tokens"):
                        rec["prompt_tok_s"] = round(res["prompt_tokens"] / res["latency_s"], 2)
                    manifest["runs"].append(rec)
                    # save response
                    fn = RESP / f"{effort}_{case_id}_{cond}.json"
                    fn.write_text(json.dumps({
                        "effort": effort, "case": case_id, "condition": cond,
                        "config": manifest["runtime_config"],
                        "prompt_tokens": res.get("prompt_tokens"),
                        "completion_tokens": res.get("completion_tokens"),
                        "finish_reason": res.get("finish_reason"),
                        "latency_s": res.get("latency_s"),
                        "final_answer": res.get("content", ""),
                        "reasoning_content_present": bool(res.get("reasoning_content")),
                        "reasoning_content": res.get("reasoning_content", "")[:4000],
                    }, indent=2), encoding="utf-8")
                if aborted:
                    break
            # post-cleanup
            sampler.stop = True
            sampler.join(timeout=5)
            post = {
                "ram_available_bytes": psutil.virtual_memory().available if psutil else None,
                "commit_free_bytes": commit_available_bytes(),
                "vram_used_bytes": gpu_dedicated_bytes(),
                "peak_vram_used_bytes": sampler.peak_vram,
            }
            manifest.setdefault("per_effort", {})[effort] = {
                "loaded": loaded, "post_cleanup": post,
                "peak_vram_used_bytes": sampler.peak_vram,
                "samples": len(sampler.samples),
            }
        except Exception as e:
            manifest.setdefault("errors", []).append({"effort": effort, "error": str(e)})
        finally:
            if proc is not None:
                stop_server(proc, log)
    manifest["aborted"] = aborted
    manifest["completed_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    (ART / "runtime_config.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"runs": len(manifest["runs"]), "aborted": aborted,
                      "errors": manifest.get("errors", [])}, indent=2))


if __name__ == "__main__":
    main()