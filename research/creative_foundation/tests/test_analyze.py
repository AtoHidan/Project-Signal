import json
from pathlib import Path

from research.creative_foundation import analyze as A


def test_fingerprint_stable_and_bounded(tmp_path):
    f = tmp_path / "v.webm"
    f.write_bytes(b"abc")
    fp1 = A.fingerprint(str(f))
    fp2 = A.fingerprint(str(f))
    assert fp1 == fp2
    assert len(fp1) == 16


def test_stage_combined_reuses_valid_cache(tmp_path, monkeypatch):
    d = tmp_path / "c"
    d.mkdir()
    (d / "probe.json").write_text(json.dumps({"duration": 10}), encoding="utf-8")
    (d / "cuts.json").write_text(json.dumps({"threshold": 0.3, "count": 1, "scene_times": [1.0]}), encoding="utf-8")
    (d / "audio.json").write_text(json.dumps({"silences": [], "silence_count": 0, "rms_env": [], "rms_points": 0}), encoding="utf-8")

    def boom(*a, **k):
        raise AssertionError("cache hit must not decode")

    monkeypatch.setattr(A, "run_progress", boom)
    cuts, audio = A.stage_combined("zombie", d, force=False)
    assert cuts["count"] == 1
    assert audio["silence_count"] == 0


def test_stage_combined_explicit_fallback(tmp_path, monkeypatch):
    d = tmp_path / "c"
    d.mkdir()
    (d / "probe.json").write_text(json.dumps({"duration": 10}), encoding="utf-8")
    monkeypatch.setitem(A.VIDEOS, "zombie", "dummy")
    calls = []

    def fake_run(cmd, total, label, cwd=None, **k):
        calls.append(list(cmd))
        if "amf" in cmd:
            (Path(cwd) / "rms.txt").write_text("", encoding="utf-8")
            return "Conversion failed", 1.0
        (Path(cwd) / "rms.txt").write_text("pts_time:0.0\nRMS_level=-20.0\n", encoding="utf-8")
        return "", 1.0

    monkeypatch.setattr(A, "run_progress", fake_run)
    cuts, audio = A.stage_combined("zombie", d, force=True, hwaccel="amf")
    assert any("amf" not in c for c in calls), "software retry must occur"
    assert cuts["count"] == 0
    assert audio["rms_points"] == 1