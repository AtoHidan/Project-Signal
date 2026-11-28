"""Per-batch checkpoint + interruption recovery tests.

Proves that completed batches are individually checkpointed and recoverable
after an interruption MID-pass (not only after the whole perception pass).
"""
from research.phase4_benchmark import perception
from research.phase4_benchmark.store import Store


class _Client:
    def __init__(self, ret):
        self.ret = ret
        self.calls = 0

    def perceive(self, frames, transcript_text="", frame_times=None):
        self.calls += 1
        return self.ret


class _FlakyClient:
    """Succeeds for the first `fail_after` calls, then simulates a crash."""

    def __init__(self, ret, fail_after):
        self.ret = ret
        self.calls = 0
        self.fail_after = fail_after

    def perceive(self, frames, transcript_text="", frame_times=None):
        self.calls += 1
        if self.calls > self.fail_after:
            raise RuntimeError("simulated interruption")
        return self.ret


def _extractor(source, info, interval, maxf, out):
    # 4 frames -> with batch=2 this is exactly 2 batches.
    return [(10.0, "a.jpg"), (12.0, "b.jpg"), (14.0, "c.jpg"), (16.0, "d.jpg")]


def _src(tmp_path):
    p = tmp_path / "src.bin"
    p.write_bytes(b"0123456789")
    return str(p)


def test_interruption_leaves_recoverable_checkpoint(tmp_path, monkeypatch):
    monkeypatch.setattr(perception.config, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setitem(perception.config.BUDGETS, "perception_batch_frames", 2)
    src = _src(tmp_path)
    store = Store(tmp_path / "s.sqlite")

    # First attempt: batch 0 completes, batch 1 raises (interruption mid-pass).
    flaky = _FlakyClient({"directly_observed": ["x"]}, fail_after=1)
    try:
        perception.perception_pass(src, {"duration": 100}, store, None, flaky,
                                   frame_extractor=_extractor, sample_interval=2,
                                   max_frames=10, out_dir=str(tmp_path))
    except RuntimeError:
        pass
    assert flaky.calls == 2  # batch 0 ok, batch 1 attempted then crashed
    # Batch 0's evidence is already persisted (per-batch store append).
    assert store.count() == 1
    # Checkpoint records 1 of 2 batches done.
    fp = perception.fingerprint(src, 2, 10, mmproj=perception.config.PERC_MMPROJ, batch=2)
    ck = perception.cache_load(fp)
    assert ck["done_batches"] == 1 and ck["total_batches"] == 2
    store.close()


def test_resume_skips_completed_batches_same_store(tmp_path, monkeypatch):
    monkeypatch.setattr(perception.config, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setitem(perception.config.BUDGETS, "perception_batch_frames", 2)
    src = _src(tmp_path)
    store = Store(tmp_path / "s.sqlite")

    try:
        perception.perception_pass(src, {"duration": 100}, store, None,
                                   _FlakyClient({"directly_observed": ["x"]}, fail_after=1),
                                   frame_extractor=_extractor, sample_interval=2,
                                   max_frames=10, out_dir=str(tmp_path))
    except RuntimeError:
        pass
    assert store.count() == 1

    # Resume with a healthy client: only the incomplete batch is computed.
    good = _Client({"directly_observed": ["y"]})
    n = perception.perception_pass(src, {"duration": 100}, store, None, good,
                                   frame_extractor=_extractor, sample_interval=2,
                                   max_frames=10, out_dir=str(tmp_path))
    assert good.calls == 1  # batch 0 NOT recomputed
    assert n == 1           # only batch 1 added
    assert store.count() == 2
    store.close()


def test_resume_into_fresh_store_rehydrates_completed_batches(tmp_path, monkeypatch):
    monkeypatch.setattr(perception.config, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setitem(perception.config.BUDGETS, "perception_batch_frames", 2)
    src = _src(tmp_path)

    s1 = Store(tmp_path / "s1.sqlite")
    try:
        perception.perception_pass(src, {"duration": 100}, s1, None,
                                   _FlakyClient({"directly_observed": ["x"]}, fail_after=1),
                                   frame_extractor=_extractor, sample_interval=2,
                                   max_frames=10, out_dir=str(tmp_path))
    except RuntimeError:
        pass
    s1.close()

    # New attempt = fresh store; completed batch rehydrated, incomplete computed.
    s2 = Store(tmp_path / "s2.sqlite")
    good = _Client({"directly_observed": ["y"]})
    perception.perception_pass(src, {"duration": 100}, s2, None, good,
                               frame_extractor=_extractor, sample_interval=2,
                               max_frames=10, out_dir=str(tmp_path))
    assert good.calls == 1     # batch 0 not recomputed
    assert s2.count() == 2     # rehydrated + newly computed
    s2.close()