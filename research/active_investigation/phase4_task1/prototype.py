#!/usr/bin/env python3
"""Phase 4 Task 1 - Active Evidence Investigation Proof of Concept.

Condition A (passive): GPT-OSS 20B reasons once over identical initial evidence.
Condition B (active):  GPT-OSS 20B may call query_evidence / inspect_media under
declared limits; inspect_media performs GENUINE new perception via Qwen3-VL on
model-chosen intervals (sequential load/unload; no simultaneous load).

Research-only. No production integration. No model downloads. No training.
"""
import base64
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

try:
    import psutil
except Exception:
    psutil = None

from evidence_store import EvidenceStore, load_initial_evidence

ART = Path(__file__).resolve().parent
ROOT = ART.parents[2]
CFG = json.loads((ART / "config.json").read_text(encoding="utf-8"))


def expand(p):
    return os.path.expandvars(p.replace("%LOCALAPPDATA%", os.environ["LOCALAPPDATA"])
                               .replace("%USERPROFILE%", os.environ["USERPROFILE"]))


EXE = expand(CFG["models"]["llama_server"])
CTRL_MODEL = expand(CFG["models"]["controller"])
PERC_MODEL = expand(CFG["models"]["perception"])
PERC_MMPROJ = expand(CFG["models"]["perception_mmproj"])
FFMPEG = expand(CFG["ffmpeg"])
SRC = expand(CFG["source_media"])
TRANSCRIPT = expand(CFG["transcript_cache"])
OCR = expand(CFG["ocr_cache"])
TIMELINE = str(ROOT / CFG["initial_evidence"])
FRAMES_DIR = ART / "frames"
TRACES_DIR = ART / "traces"
DB_PATH = ART / "evidence_store.sqlite"

CTRL_PORT = 8099
PERC_PORT = 8100
HOST = "127.0.0.1"

LIM = CFG["LIMITS_DECLARED_BEFORE_RUN"]
RS = CFG["resource_safety"]
GPU_TOTAL = RS["gpu_total_bytes"]

OUTPUT_CONTRACT = """Produce a concise STRUCTURED analysis with these sections (use N/A where a section genuinely does not apply):
1. SUPPORTED_FACTUAL_OBSERVATIONS: only what the evidence supports, with timestamps.
2. TEMPORAL_SEQUENCE: ordered events; mark concurrent events as concurrent.
3. ACTOR_ROLES_AND_VIEWPOINT: who is present and the viewpoint (first/third person).
4. NARRATIVE_SIGNIFICANCE: what the segment means, if anything.
5. HUMOR_MECHANISM: what could be funny and why (or N/A). Profanity alone is not a mechanism.
6. EDITORIAL_INTENT: observable editorial choices only; hedge on intent.
7. CREATIVE_EDITING_OPPORTUNITY: a bounded proposed edit ONLY if warranted. Withholding action / leaving it untouched is a valid and often stronger choice.
8. EVIDENCE_PER_DECISION: cite the timestamp/source supporting each proposed decision.
9. CONTRADICTIONS_AND_UNCERTAINTY: what is unknown or conflicting.
10. RECOMMENDATION: retain / trim / rearrange / reject, with one-line justification.
Keep it tight. Do not pad. Do not repeat yourself."""

SYSTEM_MSG = ("You are a creative-reasoning analyst for a gameplay-highlight editing system. "
              "You reason ONLY over the provided grounded evidence. You never invent visual, audio, "
              "or narrative details that are absent from the evidence. You value restraint: the best "
              "creative decision may be to leave a moment untouched. Dark, absurd, deadpan, awkward, "
              "ironic, and slang humor are all valid; quality is not judged by politeness.")

OBJECTIVE = CFG["reasoning_objective"]

# Mechanism-exercise diagnostic objective (B2 only). Directs investigation as the
# task WITHOUT naming any event or interval; the controller still chooses what to
# investigate. Not used for the matched A/B semantic comparison.
DIAGNOSTIC_OBJECTIVE = (
    "Your task is to resolve the single most significant uncertainty in the provided evidence "
    "by investigating the ORIGINAL video media. First decide, in your reasoning, what is most "
    "uncertain and which interval is most likely to resolve it; then call inspect_media on that "
    "interval (you choose it). You may also use query_evidence. Do not finalize until you have "
    "either performed at least one genuine media investigation or determined that investigation "
    "cannot help. Then produce the 10-section structured analysis, marking which conclusions were "
    "changed by new perception versus already supported by the initial evidence.")


# ---------------- resource safety ----------------
def gpu_dedicated_bytes():
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command",
             "(Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage' -ErrorAction Stop).CounterSamples | "
             "Where-Object { $_.CookedValue -gt 0 } | Measure-Object -Property CookedValue -Sum | "
             "Select-Object -ExpandProperty Sum"],
            stderr=subprocess.DEVNULL, text=True, timeout=8)
        return int(float(out.strip() or 0))
    except Exception:
        return None


def commit_free_bytes():
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command",
             "$p=(Get-Counter '\\Memory\\Committed Bytes').CounterSamples[0].CookedValue; "
             "$l=(Get-Counter '\\Memory\\Commit Limit').CounterSamples[0].CookedValue; "
             "[math]::Round(($l-$p)/1GB,3)"],
            stderr=subprocess.DEVNULL, text=True, timeout=8)
        return int(float(out.strip() or 0) * 1024**3)
    except Exception:
        return None


def ram_avail_bytes():
    return psutil.virtual_memory().available if psutil else None


def safety_ok():
    ram = ram_avail_bytes()
    commit = commit_free_bytes()
    vram = gpu_dedicated_bytes()
    v = []
    if ram is not None and ram < RS["min_ram_free_bytes"]:
        v.append(f"RAM free {ram/1024**3:.2f}GB < 4GB")
    if commit is not None and commit < RS["min_commit_free_bytes"]:
        v.append(f"commit free {commit/1024**3:.2f}GB < 4GB")
    if vram is not None and (GPU_TOTAL - vram) < RS["min_vram_free_bytes"]:
        v.append(f"VRAM free {(GPU_TOTAL-vram)/1024**3:.2f}GB < 2GB")
    return v, {"ram_free": ram, "commit_free": commit, "vram_used": vram}


class Sampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.stop = False
        self.peak_vram = 0
        self.peak_ram_used = 0
        self.samples = []

    def run(self):
        while not self.stop:
            ram = psutil.virtual_memory().used if psutil else 0
            vram = gpu_dedicated_bytes()
            if vram is not None:
                self.peak_vram = max(self.peak_vram, vram)
            self.peak_ram_used = max(self.peak_ram_used, ram)
            self.samples.append({"t": time.time(), "ram_used": ram, "vram": vram})
            time.sleep(2.0)


# ---------------- server lifecycle ----------------
def start_controller():
    cmd = [EXE, "-m", CTRL_MODEL, "--ctx-size", str(CFG["controller_runtime"]["ctx"]),
           "--jinja", "-fa", "off", "-b", "2048", "-ub", "512", "-ngl", "99",
           "--n-cpu-moe", str(CFG["controller_runtime"]["n_cpu_moe"]),
           "-ctk", "f16", "-ctv", "f16", "-np", "1",
           "--reasoning-effort", CFG["controller_runtime"]["reasoning_effort"],
           "--host", HOST, "--port", str(CTRL_PORT)]
    return _spawn(cmd, ART / "controller_server.log")


def start_perception():
    cmd = [EXE, "-m", PERC_MODEL, "--mmproj", PERC_MMPROJ,
           "-c", str(CFG["perception_runtime"]["ctx"]), "-ngl", "99",
           "--device", "Vulkan0", "--host", HOST, "--port", str(PERC_PORT),
           "--parallel", "1", "-t", str(CFG["perception_runtime"]["threads"]),
           "--cache-ram", "0", "--no-cache-prompt", "--ctx-checkpoints", "0",
           "--image-min-tokens", str(CFG["perception_runtime"]["image_min_tokens"]),
           "--image-max-tokens", str(CFG["perception_runtime"]["image_max_tokens"]),
           "--video-fps", str(CFG["perception_runtime"]["video_fps"]),
           "--video-ffmpeg-dir", str(Path(FFMPEG).parent)]
    return _spawn(cmd, ART / "perception_server.log")


def _spawn(cmd, logpath):
    log = open(logpath, "w", encoding="utf-8")
    proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
    return proc, log


def wait_health(port, proc, timeout=240):
    for _ in range(timeout):
        try:
            with urllib.request.urlopen(f"http://{HOST}:{port}/health", timeout=3) as r:
                if json.loads(r.read().decode()).get("status") == "ok":
                    return True
        except Exception:
            pass
        if proc.poll() is not None:
            return False
        time.sleep(1)
    return False


def stop_server(proc, log):
    try:
        proc.terminate(); proc.wait(timeout=20)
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


def post_chat(port, messages, max_tokens, request_tag):
    body = json.dumps({"messages": messages, "max_tokens": max_tokens,
                       "temperature": CFG["controller_runtime"]["temperature"],
                       "seed": CFG["controller_runtime"]["seed"], "stream": False}).encode()
    req = urllib.request.Request(f"http://{HOST}:{port}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        data = json.loads(r.read().decode())
    lat = time.time() - t0
    ch = data["choices"][0]
    usage = data.get("usage", {})
    return {"content": ch["message"].get("content", "") or "",
            "reasoning_content": ch["message"].get("reasoning_content", "") or "",
            "finish_reason": ch.get("finish_reason"),
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
            "latency_s": round(lat, 3), "tag": request_tag}


# ---------------- tools ----------------
def get_duration():
    try:
        out = subprocess.run([FFMPEG, "-i", SRC], capture_output=True, text=True, timeout=30)
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", out.stderr)
        if m:
            h, mm, ss = m.groups()
            return int(h) * 3600 + int(mm) * 60 + float(ss)
    except Exception:
        pass
    return 300.0


def extract_frames(start, end, max_frames):
    """Genuine new perception: extract fresh frames at ~2fps within [start,end]
    (plus 2s wider context each side), capped at max_frames."""
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    ctx_start = max(0.0, start - 2.0)
    ctx_end = end + 2.0
    dur = ctx_end - ctx_start
    n = max(2, min(max_frames, int(dur * 2)))
    step = dur / n
    frames = []
    for i in range(n):
        t = ctx_start + i * step
        fp = FRAMES_DIR / f"inspect_{int(start)}_{int(end)}_{i:02d}.jpg"
        subprocess.run([FFMPEG, "-ss", f"{t:.2f}", "-i", SRC, "-frames:v", "1", str(fp), "-y"],
                       capture_output=True, timeout=60)
        if fp.exists():
            frames.append((round(t, 2), str(fp)))
    return frames, ctx_start, ctx_end


def transcript_for(start, end):
    try:
        tr = json.loads(Path(TRANSCRIPT).read_text(encoding="utf-8"))
        segs = [s for s in tr.get("segments", []) if s["start"] < end and s["end"] > start]
        return " ".join(s["text"] for s in segs)
    except Exception:
        return ""


PERCEPTION_CONTRACT = """You are a video perception module. Analyze the provided frames sampled from a video interval (with wider context). Output STRICT JSON only, no prose, with keys:
{
 "directly_observed": ["...timestamped visual facts..."],
 "inferences": ["...label: [strongly inferred]/[tentatively inferred]..."],
 "uncertainties": ["...what cannot be determined..."],
 "transcript_alignment": "how the provided transcript relates (may be imperfect, do not assume sync)"
}
Rules: only report what is visible in THESE frames. Do not identify the game or participants. Do not infer speaker identity from stills. Distinguish sampled visual change from verified cuts. Transcript is provided separately and may be imperfect.
Transcript for this interval: %s"""


_PERC_TS = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*s\b")


def _derive_ts(text, default):
    """Ground a new observation to a source timestamp: prefer an explicit
    'NNs' token in the text, else the interval midpoint. Never None."""
    m = _PERC_TS.search(text or "")
    if m:
        try:
            return float(m.group(1))
        except Exception:
            pass
    return default


def run_perception(start, end, focus, store, step, trace):
    """Unload controller, load perception, run genuine new perception, unload,
    reload controller. Returns list of new evidence ids. New rows are grounded
    to a source timestamp (explicit token or interval midpoint) - never None."""
    frames, ctx_start, ctx_end = extract_frames(start, end, LIM["max_frames_per_inspect"])
    if not frames:
        return [], {"error": "no frames extracted"}
    default_ts = round((ctx_start + ctx_end) / 2.0, 2)
    content = []
    for t, fp in frames:
        b64 = base64.b64encode(open(fp, "rb").read()).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    content.append({"type": "text", "text": (PERCEPTION_CONTRACT % transcript_for(ctx_start, ctx_end))
                    + "\nFrames were sampled at these source timestamps (seconds): "
                    + ", ".join(f"{t:.2f}" for t, _ in frames)})
    # sequential swap: stop controller, start perception
    trace["events"].append({"event": "unload_controller_for_perception", "step": step})
    stop_server(*trace["ctrl_proc"]); trace["ctrl_proc"] = None
    pproc, plog = start_perception()
    trace["perc_proc"] = (pproc, plog)
    if not wait_health(PERC_PORT, pproc):
        stop_server(pproc, plog); trace["perc_proc"] = None
        trace["events"].append({"event": "perception_start_failed", "step": step})
        return [], {"error": "perception server failed to start"}
    pres = post_chat(PERC_PORT, [{"role": "user", "content": content}],
                     LIM["perception_max_tokens"], f"perception_step{step}")
    stop_server(pproc, plog); trace["perc_proc"] = None
    trace["events"].append({"event": "unload_perception", "step": step})
    # reload controller
    cproc, clog = start_controller()
    trace["ctrl_proc"] = (cproc, clog)
    if not wait_health(CTRL_PORT, cproc):
        trace["events"].append({"event": "controller_reload_failed", "step": step})
        return [], {"error": "controller reload failed", "perception": pres}
    # parse perception JSON
    raw = pres["content"].strip()
    m = re.search(r"\{.*\}", raw, re.S)
    parsed = None
    if m:
        try:
            parsed = json.loads(m.group(0))
        except Exception:
            parsed = None
    ids = []
    cfg = {"model": "Qwen3VL-8B-Instruct-Q4_K_M", "interval": [ctx_start, ctx_end],
           "requested": [start, end], "focus": focus, "frames": [t for t, _ in frames],
           "video_fps": CFG["perception_runtime"]["video_fps"], "default_ts": default_ts}
    if parsed:
        for x in parsed.get("directly_observed", []):
            i, _ = store.add(SRC, _derive_ts(x, default_ts), "visual", "observation", x, confidence="directly supported",
                             model=cfg["model"], extraction_config=cfg, provenance="inspect_media")
            ids.append(i)
        for x in parsed.get("inferences", []):
            i, _ = store.add(SRC, _derive_ts(x, default_ts), "visual", "inference", x, confidence="inferred",
                             model=cfg["model"], extraction_config=cfg, provenance="inspect_media")
            ids.append(i)
        for x in parsed.get("uncertainties", []):
            i, _ = store.add(SRC, _derive_ts(x, default_ts), "visual", "uncertainty", x, confidence="unknown",
                             model=cfg["model"], extraction_config=cfg, provenance="inspect_media")
            ids.append(i)
        ta = parsed.get("transcript_alignment")
        if ta:
            i, _ = store.add(SRC, _derive_ts(ta, default_ts), "transcript", "observation", ta, confidence="transcript provided",
                             model=cfg["model"], extraction_config=cfg, provenance="inspect_media")
            ids.append(i)
    else:
        i, _ = store.add(SRC, default_ts, "visual", "observation", raw, confidence="unparsed",
                         model=cfg["model"], extraction_config=cfg, provenance="inspect_media")
        ids.append(i)
    pres["parsed_ok"] = parsed is not None
    return ids, {"perception": pres, "frames": [t for t, _ in frames], "ctx": [ctx_start, ctx_end]}


def do_query_evidence(store, args):
    text = args.get("query")
    modality = args.get("modality")
    t_min = args.get("t_min")
    t_max = args.get("t_max")
    rows = store.query(text=text, modality=modality, t_min=t_min, t_max=t_max, limit=30)
    return rows


# ---------------- action protocol ----------------
ACTION_RE = re.compile(r"\{.*\}", re.S)


def parse_action(content):
    """Strict structured tool-request parse. Returns (action_dict, error)."""
    txt = content.strip()
    m = ACTION_RE.search(txt)
    if not m:
        return None, "no JSON object found"
    try:
        obj = json.loads(m.group(0))
    except Exception as e:
        return None, f"JSON parse error: {e}"
    act = obj.get("action")
    if act == "final":
        if "answer" not in obj:
            return None, "final missing 'answer'"
        return obj, None
    if act == "query_evidence":
        if not obj.get("query"):
            return None, "query_evidence missing 'query'"
        return obj, None
    if act == "inspect_media":
        iv = obj.get("interval")
        if not (isinstance(iv, list) and len(iv) == 2):
            return None, "inspect_media missing 'interval' [start,end]"
        try:
            s, e = float(iv[0]), float(iv[1])
        except Exception:
            return None, "interval not numeric"
        if s < 0 or e <= s:
            return None, "invalid interval"
        obj["_interval"] = (s, e)
        return obj, None
    return None, f"unknown action '{act}'"


TOOL_DOC = """You may respond with EXACTLY ONE JSON object per turn. Choose one action:
- {"action":"final","answer": "<your full structured 10-section analysis>"}
- {"action":"query_evidence","query":"<text to search existing timestamped evidence>","modality":"visual|ocr_hud|transcript|inference|uncertainty (optional)","t_min":<num optional>,"t_max":<num optional>}
- {"action":"inspect_media","interval":[<start_s>,<end_s>],"focus":"<what you want to determine>"}
Rules: inspect_media performs NEW perception on the original media at the interval you choose (you decide the interval; it is not chosen for you). Use it only when existing evidence is insufficient. Do not repeat an identical interval. When you have enough, output action=final."""


def initial_evidence_text(store):
    rows = store.query(limit=200)
    lines = []
    for r in rows:
        ts = r["timestamp_s"]
        lines.append(f"[{ts}s][{r['modality']}/{r['kind']}][{r['confidence']}] {r['text']}")
    return "\n".join(lines)


# ---------------- conditions ----------------
def run_condition_A(store, sampler, trace):
    msgs = [{"role": "system", "content": SYSTEM_MSG},
            {"role": "user", "content": f"{OBJECTIVE}\n\n{OUTPUT_CONTRACT}\n\nINITIAL EVIDENCE (40-90s):\n{initial_evidence_text(store)}"}]
    v, met = safety_ok()
    if v:
        return {"aborted": True, "violations": v, "metrics": met}
    res = post_chat(CTRL_PORT, msgs, LIM["controller_max_tokens_per_step"], "A_passive")
    trace["events"].append({"event": "A_final", "usage": {k: res[k] for k in
                  ("prompt_tokens", "completion_tokens", "total_tokens", "latency_s", "finish_reason")}})
    return {"condition": "A", "final_answer": res["content"], "reasoning_content": res["reasoning_content"][:4000],
            "usage": {k: res[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens", "latency_s", "finish_reason")}}


def run_condition_B(store, sampler, trace):
    t_start = time.time()
    budget = {"tool_calls": 0, "inspect_calls": 0, "inspected_seconds": 0.0,
              "completion_tokens": 0, "loop_steps": 0, "invalid_retries": 0}
    inspected_intervals = []
    msgs = [{"role": "system", "content": SYSTEM_MSG},
            {"role": "user", "content": f"{OBJECTIVE}\n\n{OUTPUT_CONTRACT}\n\n{TOOL_DOC}\n\nINITIAL EVIDENCE (40-90s):\n{initial_evidence_text(store)}"}]
    final_answer = None
    forced = False
    while budget["loop_steps"] < LIM["max_loop_steps"]:
        budget["loop_steps"] += 1
        # budget checks
        if budget["tool_calls"] >= LIM["max_tool_calls"] or \
           budget["completion_tokens"] >= LIM["max_total_completion_tokens"] or \
           (time.time() - t_start) >= LIM["max_wall_clock_seconds"]:
            forced = True
            break
        v, met = safety_ok()
        if v:
            trace["events"].append({"event": "abort_safety", "violations": v, "metrics": met})
            forced = True
            break
        res = post_chat(CTRL_PORT, msgs, LIM["controller_max_tokens_per_step"], f"B_step{budget['loop_steps']}")
        budget["completion_tokens"] += res.get("completion_tokens") or 0
        trace["events"].append({"event": "B_controller", "step": budget["loop_steps"],
                      "usage": {k: res[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens", "latency_s", "finish_reason")},
                      "content_excerpt": res["content"][:600]})
        action, err = parse_action(res["content"])
        retries = 0
        while action is None and retries < LIM["max_invalid_action_retries_per_step"]:
            retries += 1
            budget["invalid_retries"] += 1
            msgs.append({"role": "assistant", "content": res["content"]})
            msgs.append({"role": "user", "content": f"INVALID ACTION: {err}. Respond with exactly one valid JSON object per the rules."})
            res = post_chat(CTRL_PORT, msgs, LIM["controller_max_tokens_per_step"], f"B_step{budget['loop_steps']}_retry{retries}")
            budget["completion_tokens"] += res.get("completion_tokens") or 0
            action, err = parse_action(res["content"])
        if action is None:
            # give up on this step -> force final with best-so-far
            forced = True
            break
        act = action["action"]
        if act == "final":
            final_answer = action["answer"]
            trace["events"].append({"event": "B_final", "step": budget["loop_steps"]})
            break
        # tool call
        budget["tool_calls"] += 1
        if act == "query_evidence":
            rows = do_query_evidence(store, action)
            summary = "\n".join(f"[{r['timestamp_s']}s][{r['modality']}/{r['kind']}] {r['text']}" for r in rows) or "(no matches)"
            store.log_investigation(budget["loop_steps"], "query_evidence",
                                    json.dumps({k: v for k, v in action.items() if k != "_interval"}),
                                    [r["id"] for r in rows], True)
            trace["events"].append({"event": "tool_query_evidence", "step": budget["loop_steps"],
                          "args": {k: v for k, v in action.items() if k != "_interval"}, "n_results": len(rows)})
            msgs.append({"role": "assistant", "content": res["content"]})
            msgs.append({"role": "user", "content": f"TOOL RESULT (query_evidence):\n{summary}"})
        elif act == "inspect_media":
            s, e = action["_interval"]
            # budget checks
            if budget["inspect_calls"] >= LIM["max_inspect_media_calls"]:
                msgs.append({"role": "assistant", "content": res["content"]})
                msgs.append({"role": "user", "content": "TOOL REJECTED: inspect_media call limit reached. Use query_evidence or finalize."})
                store.log_investigation(budget["loop_steps"], "inspect_media", json.dumps(action.get("interval")), [], False, "call limit")
                continue
            if budget["inspected_seconds"] + (e - s) > LIM["max_cumulative_inspected_seconds"]:
                msgs.append({"role": "assistant", "content": res["content"]})
                msgs.append({"role": "user", "content": "TOOL REJECTED: cumulative inspected duration limit reached. Use query_evidence or finalize."})
                store.log_investigation(budget["loop_steps"], "inspect_media", json.dumps(action.get("interval")), [], False, "duration limit")
                continue
            key = (round(s, 1), round(e, 1))
            if key in inspected_intervals:
                msgs.append({"role": "assistant", "content": res["content"]})
                msgs.append({"role": "user", "content": "TOOL REJECTED: identical interval already investigated. Choose a different interval or finalize."})
                store.log_investigation(budget["loop_steps"], "inspect_media", json.dumps(action.get("interval")), [], False, "duplicate")
                continue
            dur = get_duration()
            if e > dur:
                msgs.append({"role": "assistant", "content": res["content"]})
                msgs.append({"role": "user", "content": f"TOOL REJECTED: interval end {e} exceeds media duration {dur:.1f}s."})
                store.log_investigation(budget["loop_steps"], "inspect_media", json.dumps(action.get("interval")), [], False, "out of range")
                continue
            budget["inspect_calls"] += 1
            budget["inspected_seconds"] += (e - s)
            inspected_intervals.append(key)
            ids, meta = run_perception(s, e, action.get("focus"), store, budget["loop_steps"], trace)
            store.log_investigation(budget["loop_steps"], "inspect_media", json.dumps(action.get("interval")), ids, True,
                                    f"focus={action.get('focus')}")
            new_txt = "\n".join(f"[{r['timestamp_s']}s][{r['modality']}/{r['kind']}] {r['text']}"
                                for r in store.query(limit=200) if r["id"] in ids) or "(no new observations parsed)"
            trace["events"].append({"event": "tool_inspect_media", "step": budget["loop_steps"],
                          "interval": [s, e], "focus": action.get("focus"),
                          "new_evidence_ids": ids, "perception": meta.get("perception")})
            msgs.append({"role": "assistant", "content": res["content"]})
            msgs.append({"role": "user", "content": f"TOOL RESULT (inspect_media, NEW perception on {s}-{e}s):\n{new_txt}"})
    # forced final on budget exhaustion
    if final_answer is None:
        forced = True
        msgs.append({"role": "user", "content": "BUDGET EXHAUSTED. Provide your best supported conclusions now in the 10-section format, and explicitly list unresolved uncertainties in section 9."})
        res = post_chat(CTRL_PORT, msgs, LIM["controller_max_tokens_per_step"], "B_forced_final")
        budget["completion_tokens"] += res.get("completion_tokens") or 0
        final_answer = res["content"]
        trace["events"].append({"event": "B_forced_final", "usage": {k: res[k] for k in
                      ("prompt_tokens", "completion_tokens", "total_tokens", "latency_s", "finish_reason")}})
    return {"condition": "B", "final_answer": final_answer, "forced_final": forced,
            "budget": budget, "inspected_intervals": inspected_intervals,
            "wall_clock_s": round(time.time() - t_start, 2)}


# ---------------- main ----------------
def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    global OBJECTIVE
    if which == "B2":
        OBJECTIVE = DIAGNOSTIC_OBJECTIVE
        which = "B"
    if DB_PATH.exists():
        DB_PATH.unlink()
    store = EvidenceStore(DB_PATH)
    n0 = load_initial_evidence(store, TIMELINE, "rust_40_90s")
    print(f"initial evidence loaded: {n0}")
    trace = {"ctrl_proc": None, "perc_proc": None, "events": []}

    sampler = Sampler(); sampler.start()
    baseline = {"ram_avail": ram_avail_bytes(), "commit_free": commit_free_bytes(),
                "vram_used": gpu_dedicated_bytes(), "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

    results = {}
    # Condition A
    if which in ("both", "A"):
        v, met = safety_ok()
        if v:
            results["A"] = {"aborted": True, "violations": v}
        else:
            cproc, clog = start_controller(); trace["ctrl_proc"] = (cproc, clog)
            if not wait_health(CTRL_PORT, cproc):
                results["A"] = {"error": "controller failed to start"}
            else:
                results["A"] = run_condition_A(store, sampler, trace)
            stop_server(cproc, clog); trace["ctrl_proc"] = None
    # Condition B
    if which in ("both", "B"):
        v, met = safety_ok()
        if v:
            results["B"] = {"aborted": True, "violations": v}
        else:
            cproc, clog = start_controller(); trace["ctrl_proc"] = (cproc, clog)
            if not wait_health(CTRL_PORT, cproc):
                results["B"] = {"error": "controller failed to start"}
            else:
                results["B"] = run_condition_B(store, sampler, trace)
            if trace["ctrl_proc"]:
                stop_server(*trace["ctrl_proc"]); trace["ctrl_proc"] = None

    sampler.stop = True; sampler.join(timeout=5)
    post = {"ram_avail": ram_avail_bytes(), "commit_free": commit_free_bytes(),
            "vram_used": gpu_dedicated_bytes(), "peak_vram": sampler.peak_vram,
            "peak_ram_used": sampler.peak_ram_used}

    # persistence check: reopen and count
    store.reopen()
    persisted = store.count()
    conflicts = store.conflicts()
    store.close()

    out = {"baseline": baseline, "post": post, "results": results,
           "persistence": {"reopened_count": persisted, "conflict_groups": conflicts},
           "limits": LIM, "config": CFG}
    (ART / "run_results.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    (TRACES_DIR / "execution_trace.json").write_text(json.dumps(trace["events"], indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"A_final_len": len(results.get("A", {}).get("final_answer", "")),
                      "B_final_len": len(results.get("B", {}).get("final_answer", "")),
                      "B_budget": results.get("B", {}).get("budget"),
                      "persisted": persisted, "conflicts": conflicts}, indent=2))


if __name__ == "__main__":
    main()