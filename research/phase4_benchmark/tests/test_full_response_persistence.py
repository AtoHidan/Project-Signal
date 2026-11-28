"""Correction 2: complete model response persistence + channel handling.

content, reasoning_content, finish_reason and usage are persisted. Private
reasoning is NEVER treated as a valid final action.
"""
from research.phase4_benchmark import orchestrator
from research.phase4_benchmark.store import Store
from fakes import FakeModel, FakeInspect


def test_creative_full_response_persisted(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    resp = {"content": "not json", "reasoning_content": "private chain",
            "finish_reason": "length", "usage": {"completion_tokens": 123}}
    model = FakeModel([resp])
    orchestrator.run_creative(model, store, None, "EV")
    fa = store.first_attempts()[0]
    assert fa["raw_output"] == "not json"
    assert fa["reasoning_content"] == "private chain"
    assert fa["finish_reason"] == "length"
    assert "123" in (fa["usage"] or "")
    store.close()


def test_investigation_reasoning_not_treated_as_action(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    # empty FINAL channel; reasoning contains a JSON action that must be ignored
    resp = {"content": "", "reasoning_content": '{"action":"done"}',
            "finish_reason": "stop", "usage": {}}
    model = FakeModel([resp])
    inspect = FakeInspect()
    summary = orchestrator.run_investigation(model, store, None, "EV", inspect, "src", {"duration": 522})
    assert summary["invalid"] is not None  # reasoning NOT accepted as done
    assert inspect.calls == []
    fa = store.first_attempts()[0]
    assert fa["reasoning_content"] == '{"action":"done"}'
    assert fa["finish_reason"] == "stop"
    store.close()


def test_investigation_full_response_persisted(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    resp = {"content": "garbage", "reasoning_content": "why", "finish_reason": "length",
            "usage": {"completion_tokens": 7}}
    model = FakeModel([resp])
    orchestrator.run_investigation(model, store, None, "EV", FakeInspect(), "src", {"duration": 522})
    fa = store.first_attempts()[0]
    assert fa["reasoning_content"] == "why" and fa["finish_reason"] == "length"
    store.close()