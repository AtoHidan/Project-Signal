"""Append-only transparency logger (JSONL) + resource sampling.

Records model decisions, tool invocations, evidence acquisition, schema
conflicts, first-attempt failures, go-finer decisions, fallbacks, per-stage
timing and resource samples (PLAN.md v2 4.7, 9). Deterministic engineering
events are labeled as such; model decisions are labeled 'model'.
"""
import json
import threading
import time
from pathlib import Path

try:
    import psutil
except Exception:
    psutil = None


_ECHO_DEFAULT = {
    "setup", "perception_start", "perception_batch", "perception_done", "perception_cache_reused",
    "investigation_done", "investigation_invalid", "go_finer", "creative_first_attempt",
    "render_success", "render_failure", "schema_conflict", "safety_violation", "safety_abort",
}


class Logger:
    def __init__(self, path, echo=False, echo_events=None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.t0 = time.time()
        self.echo = echo
        self.echo_events = echo_events or _ECHO_DEFAULT

    def log(self, event, actor="engineering", **fields):
        rec = {"t": round(time.time() - self.t0, 3), "event": event, "actor": actor}
        rec.update(fields)
        with self._lock:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if self.echo and event in self.echo_events:
            try:
                print(self._fmt(rec), flush=True)
            except Exception:
                pass

    @staticmethod
    def _fmt(rec):
        keys = ("phase", "batch", "done_batches", "total_batches", "rows", "frames", "step",
                "parsed_ok", "finish_reason", "reason", "error", "reasons", "interval", "note")
        bits = [f"{k}={rec[k]}" for k in keys if k in rec and rec[k] not in (None, "")]
        return f"[{rec.get('t', 0):>7}] {rec['event']:<22} " + " ".join(bits)

    def stage(self, name):
        self.log("stage_start", stage=name)
        return _Stage(self, name)


class _Stage:
    def __init__(self, logger, name):
        self.logger = logger
        self.name = name
        self.t0 = time.time()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.logger.log("stage_end", stage=self.name, seconds=round(time.time() - self.t0, 3))


class ResourceSampler(threading.Thread):
    """Phase-aware telemetry sampler. Distinguishes system RAM, commit, dedicated
    VRAM, shared GPU memory and process RSS. Aborts are enforced by the
    SafetyController, not here."""

    def __init__(self, gpu_total_bytes=None):
        super().__init__(daemon=True)
        self.gpu_total_bytes = gpu_total_bytes
        self.stop = False
        self.peak_vram = 0          # dedicated VRAM used (bytes) [back-compat]
        self.peak_ram_used = 0      # system RAM used (bytes) [back-compat]
        self.peak_process_rss = 0
        self.peak_shared_vram = 0
        self.min_vram_free = None
        self.samples = []

    def run(self):
        from . import safety
        while not self.stop:
            t = safety.snapshot(self.gpu_total_bytes)
            self.peak_ram_used = max(self.peak_ram_used, t["ram_used_bytes"] or 0)
            if t["vram_dedicated_used_bytes"] is not None:
                self.peak_vram = max(self.peak_vram, t["vram_dedicated_used_bytes"])
            if t["vram_shared_used_bytes"] is not None:
                self.peak_shared_vram = max(self.peak_shared_vram, t["vram_shared_used_bytes"])
            if t["process_rss_bytes"] is not None:
                self.peak_process_rss = max(self.peak_process_rss, t["process_rss_bytes"])
            if t["vram_free_bytes"] is not None:
                self.min_vram_free = (t["vram_free_bytes"] if self.min_vram_free is None
                                      else min(self.min_vram_free, t["vram_free_bytes"]))
            self.samples.append(t)
            time.sleep(2.0)


def _gpu_dedicated_bytes():
    try:
        import subprocess
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command",
             "(Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage' -ErrorAction Stop).CounterSamples | "
             "Where-Object { $_.CookedValue -gt 0 } | Measure-Object -Property CookedValue -Sum | "
             "Select-Object -ExpandProperty Sum"],
            stderr=subprocess.DEVNULL, text=True, timeout=8)
        return int(float(out.strip() or 0))
    except Exception:
        return None