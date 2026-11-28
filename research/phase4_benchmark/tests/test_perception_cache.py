"""Persistent cache / checkpoint recovery + temporal grounding tests."""
from research.phase4_benchmark import perception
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


def test_temporal_grounding_not_zero(tmp_path, monkeypatch):
    monkeypatch.setattr(perception.config, "CACHE_DIR", tmp_path / "cache")
    store = Store(tmp_path / "s.sqlite")
    c = _Client({"directly_observed": ["a car"]})
    n = perception.perception_pass(_src(tmp_path), {"duration": 100}, store, None, c,
                                   frame_extractor=_extractor, sample_interval=2, max_frames=10,
                                   out_dir=str(tmp_path))
    assert n == 1
    rows = store.query(limit=10)
    assert rows[0]["timestamp_s"] == 12.0  # batch midpoint, not 0.0
    store.close()


def test_persistent_cache_reused_across_attempts(tmp_path, monkeypatch):
    monkeypatch.setattr(perception.config, "CACHE_DIR", tmp_path / "cache")
    src = _src(tmp_path)
    c = _Client({"directly_observed": ["a car"]})
    s1 = Store(tmp_path / "s1.sqlite")
    perception.perception_pass(src, {"duration": 100}, s1, None, c, frame_extractor=_extractor,
                               sample_interval=2, max_frames=10, out_dir=str(tmp_path))
    s1.close()
    assert c.calls == 1  # computed once

    # new attempt = fresh store; must reuse persistent cache, NOT recompute
    s2 = Store(tmp_path / "s2.sqlite")
    n = perception.perception_pass(src, {"duration": 100}, s2, None, c, frame_extractor=_extractor,
                                   sample_interval=2, max_frames=10, out_dir=str(tmp_path))
    assert c.calls == 1  # client NOT called again (checkpoint recovery)
    assert n == 1 and s2.count() == 1
    s2.close()


def test_raw_responses_persisted(tmp_path, monkeypatch):
    monkeypatch.setattr(perception.config, "CACHE_DIR", tmp_path / "cache")
    store = Store(tmp_path / "s.sqlite")
    src = _src(tmp_path)
    c = _Client({"directly_observed": ["x"], "inferences": ["y"]})
    perception.perception_pass(src, {"duration": 100}, store, None, c,
                               frame_extractor=_extractor, sample_interval=2, max_frames=10,
                               out_dir=str(tmp_path))
    fp = perception.fingerprint(src, 2, 10, mmproj=perception.config.PERC_MMPROJ)
    cached = perception.cache_load(fp)
    assert cached is not None and cached["raw"], "raw model responses persisted"
    store.close()