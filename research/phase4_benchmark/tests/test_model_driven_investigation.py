"""Model-driven investigation tests (PLAN.md v2 Corr 5; director req 3)."""
import json
from research.phase4_benchmark import orchestrator
from research.phase4_benchmark.store import Store
from fakes import FakeModel, FakeInspect


def test_go_finer_is_model_chosen_and_logged(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    # model elects to inspect [12,18] then finishes
    model = FakeModel([
        json.dumps({"action": "inspect_media", "interval": [12, 18], "focus": "prone person"}),
        json.dumps({"action": "done"}),
    ])
    inspect = FakeInspect(ids=(101, 102))
    orchestrator.run_investigation(model, store, None, "EVIDENCE", inspect, "src", {"duration": 522})
    # engineering never pre-selected: inspect called exactly once, with the MODEL interval
    assert inspect.calls == [(12, 18, "prone person")]
    gf = store.go_finer()
    assert len(gf) == 1 and gf[0]["interval_start"] == 12 and gf[0]["interval_end"] == 18
    inv = store.conn.execute("SELECT COUNT(*) c FROM investigations WHERE tool='inspect_media' AND valid=1").fetchone()["c"]
    assert inv == 1
    store.close()


def test_zero_investigation_reported_as_limitation(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    model = FakeModel([json.dumps({"action": "done"})])
    inspect = FakeInspect()
    summary = orchestrator.run_investigation(model, store, None, "EVIDENCE", inspect, "src", {"duration": 522})
    assert inspect.calls == []
    assert summary["inspections"] == 0
    assert store.go_finer() == []
    assert store.get_meta("investigation_zero") == "1"  # reported, not fabricated
    store.close()


def test_investigation_budget_rejects_excessive_inspection(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    # model asks for a huge interval exceeding cumulative cap
    model = FakeModel([
        json.dumps({"action": "inspect_media", "interval": [0, 100], "focus": "x"}),
        json.dumps({"action": "done"}),
    ])
    inspect = FakeInspect()
    budget = {"max_inspect_calls": 3, "max_cumulative_inspected_seconds": 30.0,
              "controller_max_tokens_per_step": 2048, "max_investigation_steps": 8}
    orchestrator.run_investigation(model, store, None, "EVIDENCE", inspect, "src", {"duration": 522}, budget=budget)
    assert inspect.calls == [], "over-budget inspection rejected by engineering guard"
    store.close()