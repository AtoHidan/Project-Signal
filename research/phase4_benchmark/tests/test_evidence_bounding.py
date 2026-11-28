"""Evidence-bounding tests (Aristotle assessment fix; deterministic, no controller change)."""
from research.phase4_benchmark import orchestrator
from research.phase4_benchmark.store import Store


def test_bound_text_truncates_to_budget():
    text = "\n".join(f"[{i}s][visual/observation][x] observation number {i} with some text" for i in range(200))
    bounded, meta = orchestrator._bound_text(text, token_budget=100)
    assert meta["truncated"] is True
    assert meta["rows_used"] < meta["rows_total"]
    assert meta["est_tokens"] <= 100 + 5  # within budget (+line slack)
    assert len(bounded) < len(text)


def test_build_evidence_bounded_keeps_store_intact(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    for i in range(120):
        store.add_evidence("src", float(i), "visual", "observation", f"observation {i} " + "x" * 40,
                           "directly supported", "m", {}, "perception")
    total = store.count()
    text, meta = orchestrator.build_evidence_text_bounded(store, token_budget=200)
    assert meta["truncated"] is True
    assert store.count() == total  # full evidence retained in store
    # budget derived from declared runtime is positive and < ctx
    tb = orchestrator.evidence_token_budget(orchestrator.config.BUDGETS)
    assert 0 < tb < orchestrator.config.CONTROLLER_RUNTIME["ctx"]
    store.close()