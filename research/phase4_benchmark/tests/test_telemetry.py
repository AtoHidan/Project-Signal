"""Correction 4: phase-specific telemetry distinguishes memory categories.

Dedicated VRAM, shared GPU memory, system RAM, commit and process RSS are
separate fields; each sample is phase-tagged.
"""
from research.phase4_benchmark import safety
from research.phase4_benchmark.logger import ResourceSampler


def test_snapshot_distinguishes_categories(monkeypatch):
    monkeypatch.setattr(safety, "_commit_bytes", lambda: (100, 40))
    monkeypatch.setattr(safety, "_gpu_usage", lambda: (16 * 1024 ** 3 - 2 * 1024 ** 3, 512 * 1024 ** 2))
    safety.set_phase("perception")
    t = safety.snapshot(16 * 1024 ** 3)
    assert t["commit_total_bytes"] == 100 and t["commit_free_bytes"] == 40
    assert t["vram_dedicated_used_bytes"] == 16 * 1024 ** 3 - 2 * 1024 ** 3
    assert t["vram_shared_used_bytes"] == 512 * 1024 ** 2
    assert t["vram_free_bytes"] == 2 * 1024 ** 3
    assert t["process_rss_bytes"] > 0
    assert t["ram_free_bytes"] > 0 and t["phase"] == "perception"


def test_phase_setter_roundtrip():
    safety.set_phase("creative")
    assert safety.get_phase() == "creative"
    safety.set_phase("idle")


def test_sampler_has_per_category_peaks():
    s = ResourceSampler(gpu_total_bytes=16 * 1024 ** 3)
    assert hasattr(s, "peak_process_rss")
    assert hasattr(s, "peak_shared_vram")
    assert hasattr(s, "min_vram_free")
    assert s.gpu_total_bytes == 16 * 1024 ** 3