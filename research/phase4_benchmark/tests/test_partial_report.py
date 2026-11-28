"""Correction: persist telemetry + partial report even when rendering fails."""
import json

from research.phase4_benchmark import run_benchmark as rb
from research.phase4_benchmark.store import Store
from research.phase4_benchmark.logger import ResourceSampler
from research.phase4_benchmark import safety

_SAFETY = {"min_ram_free_bytes": 1, "min_commit_free_bytes": 1, "min_vram_free_bytes": 1,
           "gpu_total_bytes": 16 * 1024 ** 3, "abort_on": []}


def _ctrl():
    return safety.SafetyController(_SAFETY, abort_proc=lambda: None)


def test_build_report_marks_partial_with_error(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    sampler = ResourceSampler(gpu_total_bytes=16 * 1024 ** 3)
    rep = rb.build_report(store, sampler, _ctrl(), {"ok": False}, [], None, error="boom")
    assert rep["partial"] is True and rep["error"] == "boom"
    assert "resources" in rep and "safety" in rep and "first_attempts" in rep
    store.close()


def test_write_partial_persists_report_with_telemetry(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    sampler = ResourceSampler(gpu_total_bytes=16 * 1024 ** 3)
    rb._write_partial(tmp_path, store, sampler, _ctrl(), "render failed (SAR)")
    data = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert data["partial"] is True and data["error"] == "render failed (SAR)"
    assert data["resources"]["peak_vram"] == 0
    assert data["safety"]["aborted"] is False
    store.close()


def test_full_report_not_marked_partial(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    sampler = ResourceSampler(gpu_total_bytes=16 * 1024 ** 3)
    rep = rb.build_report(store, sampler, _ctrl(), {"ok": True}, [], {"1": {"score": 1.0}})
    assert "partial" not in rep and "error" not in rep
    store.close()