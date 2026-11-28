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


class Logger:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.t0 = time.time()

    def log(self, event, actor="engineering", **fields):
        rec = {"t": round(time.time() - self.t0, 3), "event": event, "actor": actor}
        rec.update(fields)
        with self._lock:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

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
    """Samples RAM/VRAM during the run; aborts are enforced by the caller."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stop = False
        self.peak_vram = 0
        self.peak_ram_used = 0
        self.samples = []

    def run(self):
        while not self.stop:
            ram = psutil.virtual_memory().used if psutil else 0
            vram = _gpu_dedicated_bytes()
            if vram is not None:
                self.peak_vram = max(self.peak_vram, vram)
            self.peak_ram_used = max(self.peak_ram_used, ram)
            self.samples.append({"t": time.time(), "ram_used": ram, "vram": vram})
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