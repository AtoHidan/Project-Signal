"""Resource safety controller + phase-aware telemetry (PLAN.md v2 9; dir req 3,4).

Restores the validated headroom policy (4 GiB RAM, 4 GiB commit, 2 GiB dedicated
VRAM) and enforces it at STARTUP and PERIODICALLY, including during inference, by
a background thread that aborts the active model subprocess on breach. Thresholds
are read from config.SAFETY and are NEVER relaxed to make a run pass.

Telemetry distinguishes: system memory, commit (RAM+pagefile), dedicated VRAM,
shared GPU memory, and this process's resident memory. Each sample is phase-tagged
(perception / investigation / creative / render / idle).
"""
import ctypes
import os
import threading
import time

_PHASE = "idle"
_PHASE_LOCK = threading.Lock()


def set_phase(name):
    global _PHASE
    with _PHASE_LOCK:
        _PHASE = name


def get_phase():
    with _PHASE_LOCK:
        return _PHASE


def _psutil():
    import psutil
    return psutil


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def _commit_bytes():
    """Commit (RAM + pagefile) total/avail via GlobalMemoryStatusEx (Windows)."""
    try:
        m = _MemoryStatusEx()
        m.dwLength = ctypes.sizeof(_MemoryStatusEx)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return None, None
        return int(m.ullTotalPageFile), int(m.ullAvailPageFile)
    except Exception:
        return None, None


def _gpu_usage():
    """Return (dedicated_used_bytes, shared_used_bytes) summed over adapters."""
    try:
        import subprocess
        ps = ("$d=(Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage' -ErrorAction Stop).CounterSamples | "
              "Measure-Object -Property CookedValue -Sum; "
              "$s=(Get-Counter '\\GPU Adapter Memory(*)\\Shared Usage' -ErrorAction Stop).CounterSamples | "
              "Measure-Object -Property CookedValue -Sum; "
              "'{0}|{1}' -f [int64]$d.Sum, [int64]$s.Sum")
        out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps],
                                      stderr=subprocess.DEVNULL, text=True, timeout=8)
        d, s = out.strip().split("|")
        return int(d or 0), int(s or 0)
    except Exception:
        return None, None


def snapshot(gpu_total_bytes=None):
    """One telemetry sample. Values are bytes unless noted; None if unavailable."""
    psutil = _psutil()
    vm = psutil.virtual_memory()
    proc_rss = None
    try:
        proc_rss = int(psutil.Process(os.getpid()).memory_info().rss)
    except Exception:
        pass
    commit_total, commit_avail = _commit_bytes()
    dedicated, shared = _gpu_usage()
    vram_free = None
    if dedicated is not None and gpu_total_bytes:
        vram_free = max(0, int(gpu_total_bytes) - int(dedicated))
    return {
        "ts": time.time(),
        "phase": get_phase(),
        "ram_total_bytes": int(vm.total),
        "ram_used_bytes": int(vm.total - vm.available),
        "ram_free_bytes": int(vm.available),
        "commit_total_bytes": commit_total,
        "commit_free_bytes": commit_avail,
        "vram_dedicated_used_bytes": dedicated,
        "vram_shared_used_bytes": shared,
        "vram_free_bytes": vram_free,
        "process_rss_bytes": proc_rss,
    }


class SafetyController:
    """Startup + periodic headroom enforcement. Aborts the active proc on breach."""

    def __init__(self, safety, abort_proc=None, logger=None, interval=2.0):
        self.s = safety
        self.min_ram = int(safety["min_ram_free_bytes"])
        self.min_commit = int(safety["min_commit_free_bytes"])
        self.min_vram = int(safety["min_vram_free_bytes"])
        self.gpu_total = int(safety.get("gpu_total_bytes", 0)) or None
        self.abort_on = set(safety.get("abort_on", []))
        self.interval = interval
        self._abort_proc = abort_proc
        self.logger = logger
        self._stop = False
        self._thread = None
        self.violations = []
        self.aborted = False
        self._lock = threading.Lock()

    def check(self):
        t = snapshot(self.gpu_total)
        reasons = []
        if t["ram_free_bytes"] is not None and t["ram_free_bytes"] < self.min_ram:
            reasons.append("ram")
        if t["commit_free_bytes"] is not None and t["commit_free_bytes"] < self.min_commit:
            reasons.append("commit")
        if t["vram_free_bytes"] is not None and t["vram_free_bytes"] < self.min_vram:
            reasons.append("vram")
        if reasons:
            rec = {"reasons": reasons, "phase": t["phase"],
                   "ram_free_bytes": t["ram_free_bytes"], "commit_free_bytes": t["commit_free_bytes"],
                   "vram_free_bytes": t["vram_free_bytes"],
                   "min_ram": self.min_ram, "min_commit": self.min_commit, "min_vram": self.min_vram}
            with self._lock:
                self.violations.append(rec)
            if self.logger:
                self.logger.log("safety_violation", actor="engineering", **rec)
            if "memory_pressure" in self.abort_on:
                self._abort()
            return False, reasons
        return True, []

    def _abort(self):
        with self._lock:
            if self.aborted:
                return
            self.aborted = True
        proc = self._abort_proc() if callable(self._abort_proc) else self._abort_proc
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
        if self.logger:
            self.logger.log("safety_abort", actor="engineering",
                            note="headroom breached; active model subprocess terminated")

    def start(self):
        ok, reasons = self.check()  # startup gate
        if not ok:
            raise RuntimeError(f"resource safety startup check failed: {reasons}")
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def _loop(self):
        while not self._stop:
            time.sleep(self.interval)
            if self._stop:
                break
            try:
                self.check()
            except Exception:
                pass

    def stop(self):
        self._stop = True
        if self._thread:
            self._thread.join(timeout=5)