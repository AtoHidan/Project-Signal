"""Cache invalidation + coverage (first/last, k==1) tests."""
from research.phase4_benchmark import perception, orchestrator
from research.phase4_benchmark.store import Store


class _Client:
    def __init__(self, ret):
        self.ret = ret
        self.calls = 0

    def perceive(self, frames, transcript_text="", frame_times=None):
        self.calls += 1
        return self.ret


def _extractor(source, info, interval, maxf, out):
    return [(10.0, "a.jpg"), (12.0, "b.jpg"), (14.0, "c.jpg")]


def _src(tmp_path):
    p = tmp_path / "src.bin"
    p.write_bytes(b"0123456789")
    return str(p)


def test_cache_invalidates_on_transcript_change(tmp_path, monkeypatch):
    monkeypatch.setattr(perception.config, "CACHE_DIR", tmp_path / "cache")
    src = _src(tmp_path)
    c = _Client({"directly_observed": ["a car"]})
    s1 = Store(tmp_path / "s1.sqlite")
    perception.perception_pass(src, {"duration": 100}, s1, None, c, transcript_text="A",
                               frame_extractor=_extractor, sample_interval=2, max_frames=10, out_dir=str(tmp_path))
    s1.close()
    # different transcript -> different fingerprint -> recompute (no stale reuse)
    s2 = Store(tmp_path / "s2.sqlite")
    perception.perception_pass(src, {"duration": 100}, s2, None, c, transcript_text="B",
                               frame_extractor=_extractor, sample_interval=2, max_frames=10, out_dir=str(tmp_path))
    assert c.calls == 2
    s2.close()


def test_bound_text_keeps_first_and_last():
    text = "\n".join(f"line {i}" for i in range(100))
    bounded, meta = orchestrator._bound_text(text, token_budget=20)
    lines = bounded.split("\n")
    assert meta["truncated"] is True
    assert lines[0] == "line 0" and lines[-1] == "line 99"  # full-timeline coverage


def test_bound_text_k1_edge():
    text = "\n".join(f"line {i}" for i in range(100))
    bounded, meta = orchestrator._bound_text(text, token_budget=1)
    assert meta["rows_used"] == 1
    assert bounded == "line 0"  # deterministic, no crash at extreme truncation