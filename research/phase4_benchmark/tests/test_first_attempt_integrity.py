"""First-attempt integrity tests (PLAN.md v2 Corr 3/4; director req 1)."""
from research.phase4_benchmark import orchestrator
from research.phase4_benchmark.store import Store
from fakes import FakeModel, FakeInspect


def test_creative_first_attempt_invalid_no_retry(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    model = FakeModel(["this is not json"])  # invalid first attempt
    parsed, ok, raw = orchestrator.run_creative(model, store, None, "EVIDENCE")
    assert ok is False
    assert model.calls == 1, "no silent retry of creative output"
    fa = store.first_attempts()
    assert len(fa) == 1 and fa[0]["stage"] == "creative" and fa[0]["parsed_ok"] == 0
    assert fa[0]["raw_output"] == "this is not json"  # preserved in full
    store.close()


def test_creative_first_attempt_valid_preserved(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    good = '{"concept":"c","kind":"general","spans":[]}'
    model = FakeModel([good])
    parsed, ok, raw = orchestrator.run_creative(model, store, None, "EVIDENCE")
    assert ok is True and model.calls == 1
    assert store.first_attempts()[0]["parsed_ok"] == 1
    store.close()


def test_investigation_invalid_action_recorded_no_retry(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    model = FakeModel(["not json"])  # invalid action
    inspect = FakeInspect()
    summary = orchestrator.run_investigation(model, store, None, "EVIDENCE", inspect, "src", {"duration": 522})
    assert model.calls == 1, "no silent retry of invalid action"
    assert inspect.calls == [], "no inspection on invalid action"
    assert summary["invalid"] is not None
    assert store.first_attempts(), "invalid first attempt recorded"
    store.close()