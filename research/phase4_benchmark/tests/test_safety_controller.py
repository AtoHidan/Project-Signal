"""Correction 3: resource safety controller (4 GiB RAM/commit, 2 GiB VRAM).

Startup + periodic enforcement, abort on breach, thresholds never relaxed.
"""
import time

from research.phase4_benchmark import safety


def _safety():
    return {"min_ram_free_bytes": 4 * 1024 ** 3, "min_commit_free_bytes": 4 * 1024 ** 3,
            "min_vram_free_bytes": 2 * 1024 ** 3, "gpu_total_bytes": 16 * 1024 ** 3,
            "abort_on": ["memory_pressure", "device_loss", "timeout", "invalid_tool_behavior"]}


class _Logger:
    def __init__(self):
        self.events = []

    def log(self, event, **f):
        self.events.append((event, f))


def _snap(ram_free, commit_free, vram_free, phase="idle"):
    return {"phase": phase, "ram_free_bytes": ram_free, "commit_free_bytes": commit_free,
            "vram_free_bytes": vram_free}


def test_thresholds_are_not_relaxed():
    c = safety.SafetyController(_safety(), abort_proc=lambda: None, logger=_Logger())
    assert c.min_ram == 4 * 1024 ** 3
    assert c.min_commit == 4 * 1024 ** 3
    assert c.min_vram == 2 * 1024 ** 3


def test_startup_gate_raises_on_breach(monkeypatch):
    monkeypatch.setattr(safety, "snapshot",
                        lambda gpu_total=None: _snap(1 * 1024 ** 3, 10 * 1024 ** 3, 10 * 1024 ** 3))
    c = safety.SafetyController(_safety(), abort_proc=lambda: None, logger=_Logger())
    try:
        c.start()
        assert False, "startup must fail on headroom breach"
    except RuntimeError as e:
        assert "startup" in str(e)


def test_startup_gate_passes_when_healthy(monkeypatch):
    monkeypatch.setattr(safety, "snapshot",
                        lambda gpu_total=None: _snap(10 * 1024 ** 3, 10 * 1024 ** 3, 10 * 1024 ** 3))
    c = safety.SafetyController(_safety(), abort_proc=lambda: None, logger=_Logger(), interval=0.05)
    c.start()
    c.stop()


def test_periodic_abort_during_run(monkeypatch):
    state = {"n": 0}

    def snap(gpu_total=None):
        state["n"] += 1
        if state["n"] == 1:  # startup healthy
            return _snap(10 * 1024 ** 3, 10 * 1024 ** 3, 10 * 1024 ** 3)
        return _snap(1 * 1024 ** 3, 10 * 1024 ** 3, 10 * 1024 ** 3, phase="perception")

    monkeypatch.setattr(safety, "snapshot", snap)
    aborted = {"proc": False}

    class P:
        def terminate(self):
            aborted["proc"] = True

    c = safety.SafetyController(_safety(), abort_proc=lambda: P(), logger=_Logger(), interval=0.05)
    c.start()
    time.sleep(0.25)
    c.stop()
    assert aborted["proc"] is True and c.aborted is True and c.violations


def test_vram_threshold_boundary(monkeypatch):
    # exactly at 2 GiB free passes; one byte below aborts
    monkeypatch.setattr(safety, "snapshot",
                        lambda gpu_total=None: _snap(10 * 1024 ** 3, 10 * 1024 ** 3, 2 * 1024 ** 3))
    c = safety.SafetyController(_safety(), abort_proc=lambda: None, logger=_Logger())
    ok, reasons = c.check()
    assert ok is True and reasons == []
    monkeypatch.setattr(safety, "snapshot",
                        lambda gpu_total=None: _snap(10 * 1024 ** 3, 10 * 1024 ** 3, 2 * 1024 ** 3 - 1))
    ok, reasons = c.check()
    assert ok is False and "vram" in reasons