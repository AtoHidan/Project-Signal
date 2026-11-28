"""End-to-end benchmark runner (EXECUTION GATED).

Running ``python run_benchmark.py`` WITHOUT ``--execute`` is a no-op that prints
the gate. The full creative benchmark (real model inference + render) runs only
with ``--execute`` AND after research-director approval + Aristotle sign-off.

Real clients (GPT-OSS controller, Qwen3-VL perception) load sequentially; models
are never loaded simultaneously. No controller optimization.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from . import config, perception, orchestrator, translator, render_wrapper, evaluate
from .logger import Logger, ResourceSampler
from .store import Store


# ---------------- real model clients (sequential; Vulkan) ----------------
def _wait_health(port, proc, timeout=240):
    for _ in range(timeout):
        try:
            with urllib.request.urlopen(f"http://{config.HOST}:{port}/health", timeout=3) as r:
                if json.loads(r.read().decode()).get("status") == "ok":
                    return True
        except Exception:
            pass
        if proc.poll() is not None:
            return False
        time.sleep(1)
    return False


def _spawn(cmd, logpath):
    log = open(logpath, "w", encoding="utf-8")
    return subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT), log


def _stop(proc, log):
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


def _post(port, messages, max_tokens):
    body = json.dumps({"messages": messages, "max_tokens": max_tokens,
                       "temperature": config.CONTROLLER_RUNTIME["temperature"],
                       "seed": config.CONTROLLER_RUNTIME["seed"], "stream": False}).encode()
    req = urllib.request.Request(f"http://{config.HOST}:{port}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        data = json.loads(r.read().decode())
    ch = data["choices"][0]
    return {"content": ch["message"].get("content", "") or "",
            "reasoning_content": ch["message"].get("reasoning_content", "") or "",
            "finish_reason": ch.get("finish_reason"), "usage": data.get("usage", {})}


class GptOssClient(orchestrator.ModelClient):
    def __init__(self, workdir):
        self.workdir = Path(workdir)
        self.proc = None
        self.log = None

    def __enter__(self):
        rt = config.CONTROLLER_RUNTIME
        cmd = [config.EXE, "-m", config.CTRL_MODEL, "--ctx-size", str(rt["ctx"]), "--jinja",
               "-fa", "off", "-b", "2048", "-ub", "512", "-ngl", "99",
               "--n-cpu-moe", str(rt["n_cpu_moe"]), "-ctk", "f16", "-ctv", "f16", "-np", "1",
               "--reasoning-effort", rt["reasoning_effort"],
               "--host", config.HOST, "--port", str(config.CTRL_PORT)]
        self.proc, self.log = _spawn(cmd, self.workdir / "controller.log")
        if not _wait_health(config.CTRL_PORT, self.proc):
            raise RuntimeError("controller failed to start")
        return self

    def __exit__(self, *exc):
        if self.proc:
            _stop(self.proc, self.log)

    def chat(self, messages, max_tokens):
        return _post(config.CTRL_PORT, messages, max_tokens)


class Qwen3VLClient(perception.PerceptionClient):
    def __init__(self, workdir):
        self.workdir = Path(workdir)
        self.proc = None
        self.log = None

    def __enter__(self):
        rt = config.PERCEPTION_RUNTIME
        cmd = [config.EXE, "-m", config.PERC_MODEL, "--mmproj", config.PERC_MMPROJ,
               "-c", str(rt["ctx"]), "-ngl", "99", "--device", "Vulkan0",
               "--host", config.HOST, "--port", str(config.PERC_PORT), "--parallel", "1",
               "-t", str(rt["threads"]), "--cache-ram", "0", "--no-cache-prompt",
               "--ctx-checkpoints", "0", "--image-min-tokens", str(rt["image_min_tokens"]),
               "--image-max-tokens", str(rt["image_max_tokens"]),
               "--video-fps", str(rt["video_fps"]),
               "--video-ffmpeg-dir", str(Path(config.FFMPEG).parent)]
        self.proc, self.log = _spawn(cmd, self.workdir / "perception.log")
        if not _wait_health(config.PERC_PORT, self.proc):
            raise RuntimeError("perception server failed to start")
        return self

    def __exit__(self, *exc):
        if self.proc:
            _stop(self.proc, self.log)

    def perceive(self, frames, transcript_text="", frame_times=None):
        import base64
        content = []
        for t, fp in frames:
            content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(open(fp, "rb").read()).decode()}})
        times = frame_times if frame_times is not None else [t for t, _ in frames]
        content.append({"type": "text", "text": (perception.__dict__.get("_CONTRACT", "Analyze frames; output strict JSON with directly_observed/inferences/uncertainties/transcript_alignment.")
                    + "\nFrames sampled at source timestamps (s): " + ", ".join(f"{x:.2f}" for x in times))})
        res = _post(config.PERC_PORT, [{"role": "user", "content": content}], config.BUDGETS["perception_max_tokens"])
        import re
        m = re.search(r"\{.*\}", res["content"], re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                pass
        return {"directly_observed": [res["content"]]}


class _Control:
    def __init__(self):
        self.destination = None

    def status(self, msg, frac=None):
        print(f"[{frac}] {msg}" if frac is not None else msg)

    def gate(self, proc):
        pass


class _LazyPerception(perception.PerceptionClient):
    """Loads Qwen3-VL only if the model actually elects go-finer inspection.
    When the base perception cache is complete, the base pass makes NO perceive
    call, so Qwen is never loaded (no additional Qwen perception pass)."""

    def __init__(self, workdir, active):
        self.workdir = workdir
        self.active = active
        self._ctx = None
        self._client = None

    def _ensure(self):
        if self._client is None:
            self._ctx = Qwen3VLClient(self.workdir)
            self._client = self._ctx.__enter__()
            self.active["proc"] = self._client.proc
        return self._client

    def perceive(self, frames, transcript_text="", frame_times=None):
        return self._ensure().perceive(frames, transcript_text, frame_times)

    def close(self):
        if self._ctx is not None:
            try:
                self._ctx.__exit__(None, None, None)
            finally:
                self._ctx = None
                self._client = None
                self.active["proc"] = None


def build_report(store, sampler, safety_ctrl, auto, model_spans, axes, error=None):
    rep = {"axes": axes, "autonomous": auto, "conflicts": store.conflicts(),
           "go_finer": store.go_finer(), "first_attempts": store.first_attempts(),
           "resources": {"peak_vram": sampler.peak_vram, "peak_ram_used": sampler.peak_ram_used,
                         "peak_process_rss": sampler.peak_process_rss,
                         "peak_shared_vram": sampler.peak_shared_vram,
                         "min_vram_free": sampler.min_vram_free},
           "safety": {"aborted": safety_ctrl.aborted, "violations": safety_ctrl.violations}}
    if error is not None:
        rep["error"] = error
        rep["partial"] = True
    return rep


def _write_partial(out, store, sampler, safety_ctrl, error):
    rep = build_report(store, sampler, safety_ctrl,
                       {"ok": False, "rendered": None, "reason": "stage failed"}, [], None, error=error)
    (Path(out) / "report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    return rep


def main():
    if "--execute" not in sys.argv:
        print("GATED: full creative benchmark requires --execute AND research-director approval + Aristotle sign-off.")
        return
    from . import safety
    out = config.export_dir(os.environ.get("SIGNAL_RUN_NAME", "run"))
    store = Store(out / "store.sqlite")
    logger = Logger(out / "decisions.jsonl", echo=True)
    sampler = ResourceSampler(gpu_total_bytes=config.SAFETY.get("gpu_total_bytes"))
    sampler.start()
    active = {"proc": None}
    perc = _LazyPerception(out, active)
    safety_ctrl = safety.SafetyController(config.SAFETY, abort_proc=lambda: active["proc"],
                                          logger=logger, interval=2.0)
    control = _Control(); control.destination = str(out)
    report_written = False
    error = None
    try:
        safety_ctrl.start()  # startup headroom gate (never relaxed)
        from signal_studio.media import probe
        info = probe(config.SOURCE_MEDIA)
        store.set_meta("source_info", json.dumps({k: info[k] for k in ("duration", "width", "height", "fps", "codec")}))
        logger.log("setup", actor="engineering", source=config.SOURCE_MEDIA, info={k: info[k] for k in ("duration", "width", "height", "fps")})

        safety.set_phase("perception")
        n = perception.perception_pass(config.SOURCE_MEDIA, info, store, logger, perc,
                                       out_dir=out / "perception")
        logger.log("perception_pass", actor="model", rows=n)
        evidence_text = orchestrator.build_evidence_text(store)

        # model-driven investigation (genuine new perception on model intervals)
        def real_inspect(s, e, focus):
            frames = perception.extract_uniform_frames(config.SOURCE_MEDIA, (e - s) + 4, 0.5,
                                                       config.BUDGETS["max_frames_per_inspect"],
                                                       out / "inspect_frames")
            parsed = perc.perceive(frames, "")
            ids = []
            cfg = {"model": "Qwen3-VL-8B", "interval": [s, e], "focus": focus}
            for x in parsed.get("directly_observed", []) or []:
                ids.append(store.add_evidence(config.SOURCE_MEDIA, s, "visual", "observation", perception._as_text(x), "directly supported", "Qwen3-VL-8B", cfg, "inspect_media"))
            for x in parsed.get("inferences", []) or []:
                ids.append(store.add_evidence(config.SOURCE_MEDIA, s, "visual", "inference", perception._as_text(x), "inferred", "Qwen3-VL-8B", cfg, "inspect_media"))
            return ids

        safety.set_phase("investigation")
        with GptOssClient(out) as model:
            active["proc"] = model.proc
            inv = orchestrator.run_investigation(model, store, logger,
                                                 orchestrator.build_evidence_text(store),
                                                 real_inspect, config.SOURCE_MEDIA, info)
            logger.log("investigation", actor="model", **inv)
            safety.set_phase("creative")
            model_json, ok, raw = orchestrator.run_creative(model, store, logger,
                                                            orchestrator.build_evidence_text(store))
            active["proc"] = None
        candidate = options = None
        auto = {"ok": False, "rendered": None, "reason": "no model plan"}
        model_spans = []
        if ok and model_json:
            candidate, options, t_ok, conflicts = translator.translate(model_json, 0.0, info["duration"], store, logger)
            model_spans = (candidate or {}).get("plan", {}).get("spans", []) if candidate else []
            if t_ok:
                safety.set_phase("render")
                auto = render_wrapper.autonomous_render(config.SOURCE_MEDIA, info, candidate, [], options,
                                                        out, control, store, logger)
            else:
                store.log_first_attempt(1, "autonomous_render", raw, 0, "translation failed; preserved")
        safety.set_phase("evaluate")
        rendered = auto.get("rendered")
        axes = evaluate.score_axes(store, {"model_spans": model_spans}, rendered, auto, baseline_available=False)
        report = build_report(store, sampler, safety_ctrl, auto, model_spans, axes)
        (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        report_written = True
        print(json.dumps({"autonomous_ok": auto["ok"], "axes": {k: v["score"] for k, v in axes.items()}}, indent=2))
    except Exception as exc:
        error = repr(exc)
        raise
    finally:
        # Persist telemetry + a partial report even when rendering (or any stage) fails.
        if not report_written:
            try:
                _write_partial(out, store, sampler, safety_ctrl, error)
                logger.log("partial_report", actor="engineering", error=error,
                           peak_vram=sampler.peak_vram, peak_ram_used=sampler.peak_ram_used)
            except Exception:
                pass
        perc.close()
        safety_ctrl.stop()
        sampler.stop = True; sampler.join(timeout=5)
        store.close()


if __name__ == "__main__":
    main()