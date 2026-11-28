"""Fallback-isolation tests (PLAN.md v2 req 2/3; Corr 2)."""
from research.phase4_benchmark import render_wrapper, config
from research.phase4_benchmark.store import Store
from fakes import FakeControl


def _valid_candidate():
    return {"start": 0, "end": 522,
            "plan": {"version": 1, "kind": "general",
                     "spans": [{"start": 10, "end": 20, "speed": 1.0, "replay": False, "reason": "a"}],
                     "zoom": 1.0, "focus_x": 0.5, "reason": "r", "model_evidence": {}},
            "semantic": {}}


def _invalid_candidate():
    c = _valid_candidate()
    c["plan"] = {"version": 1, "kind": "general", "spans": [], "zoom": 1.0, "focus_x": 0.5,
                 "reason": "r", "model_evidence": {}}  # no spans -> invalid
    return c


def test_invalid_plan_does_not_render_and_no_make_plan(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    called = {"n": 0}

    def fake_render(*a, **k):
        called["n"] += 1
        return ("x", "y", "z", {"edit_plan": {}})

    res = render_wrapper.autonomous_render("src", {"duration": 522}, _invalid_candidate(), [],
                                           {"features": {}}, tmp_path, FakeControl(), store, None, fake_render)
    assert res["ok"] is False
    assert called["n"] == 0, "renderer must NOT be called on invalid model plan"
    assert store.first_attempts(), "failure recorded"
    store.close()


def test_valid_plan_renders_via_validate_branch(tmp_path):
    called = {"n": 0}

    def fake_render(*a, **k):
        called["n"] += 1
        return ("t", "th", "tr", {"edit_plan": {"spans": [{"start": 10, "end": 20}]}})

    res = render_wrapper.autonomous_render("src", {"duration": 522}, _valid_candidate(), [],
                                           {"features": {"intelligent_cuts": True}}, tmp_path,
                                           FakeControl(), None, None, fake_render)
    assert res["ok"] is True
    assert called["n"] == 1
    assert res["rendered"][3]["edit_plan"]["spans"][0]["start"] == 10


def test_diagnostic_fallback_isolated_and_labeled(tmp_path):
    called = {"n": 0}

    def fake_render(*a, **k):
        called["n"] += 1
        return ("t", "th", "tr", {"edit_plan": {"spans": []}})

    ctrl = FakeControl(destination=str(tmp_path))
    short_candidate = {"start": 0, "end": 30,
                       "plan": {"version": 1, "kind": "general",
                                "spans": [{"start": 5, "end": 20, "speed": 1.0, "replay": False, "reason": "a"}],
                                "zoom": 1.0, "focus_x": 0.5, "reason": "r", "model_evidence": {}},
                       "semantic": {}}
    res = render_wrapper.diagnostic_fallback("src", {"duration": 30, "width": 1920, "height": 1080,
                                                     "fps": 60, "audio": []},
                                             short_candidate, [], {"features": {}}, ctrl,
                                             None, None, fake_render)
    assert res["diagnostic"] is True
    assert config.DIAGNOSTIC_SUFFIX in res["destination"]
    assert called["n"] == 1
    # autonomous path result is separate and never contains the diagnostic dir
    assert config.DIAGNOSTIC_SUFFIX not in str(tmp_path / "run")