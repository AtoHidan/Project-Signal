"""Intent-preservation tests (PLAN.md v2 Corr 1/2/7; director req 1/4)."""
from research.phase4_benchmark import translator
from research.phase4_benchmark.store import Store


def _valid_model():
    return {
        "concept": "keep the chase buildup",
        "kind": "action",
        "spans": [
            {"start": 10, "end": 20, "speed": 1.0, "replay": False, "reason": "buildup"},
            {"start": 30, "end": 40, "speed": 1.0, "replay": False, "reason": "payoff"},
        ],
        "zoom": 1.0, "focus_x": 0.5, "reason": "preserve chronology",
        "audio_intent": "original", "effects": [], "model_evidence": {"concepts": ["chase"]},
    }


def test_valid_plan_preserved_verbatim(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    cand, opts, ok, conflicts = translator.translate(_valid_model(), 0.0, 522.0, store)
    assert ok is True
    assert conflicts == []
    spans = cand["plan"]["spans"]
    assert [(s["start"], s["end"]) for s in spans] == [(10, 20), (30, 40)]
    assert cand["semantic"]["concept"] == "keep the chase buildup"
    store.close()


def test_numeric_clamp_is_minimal_and_logged(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    m = _valid_model()
    m["spans"][0]["speed"] = 1.5  # speed>1 not allowed
    cand, opts, ok, conflicts = translator.translate(m, 0.0, 522.0, store)
    assert ok is True
    assert cand["plan"]["spans"][0]["speed"] == 1.0  # clamped
    assert any(c["field"] == "spans.speed" for c in conflicts)  # logged
    # order/selection preserved
    assert [(s["start"], s["end"]) for s in cand["plan"]["spans"]] == [(10, 20), (30, 40)]
    assert store.conflicts(), "conflict persisted to store"
    store.close()


def test_selection_altering_violation_not_silently_corrected(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    m = _valid_model()
    m["spans"] = [{"start": 0, "end": 200, "speed": 1.0, "replay": False, "reason": "too long"}]
    cand, opts, ok, conflicts = translator.translate(m, 0.0, 522.0, store)
    assert ok is False  # unrenderable preserved as failure
    # span NOT trimmed/dropped (no invented selection)
    assert cand["plan"]["spans"][0]["end"] == 200
    assert any("unrenderable" in (c["reason"] or "") for c in conflicts)
    store.close()


def test_unknown_span_field_dropped_and_logged(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    m = _valid_model()
    m["spans"][0]["bogus"] = 123
    cand, opts, ok, conflicts = translator.translate(m, 0.0, 522.0, store)
    assert ok is True
    assert "bogus" not in cand["plan"]["spans"][0]
    assert any(c["field"] == "spans[0].bogus" for c in conflicts)
    store.close()


def test_invalid_kind_not_silently_changed(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    m = _valid_model()
    m["kind"] = "banana"
    cand, opts, ok, conflicts = translator.translate(m, 0.0, 522.0, store)
    assert ok is False
    assert any(c["field"] == "kind" for c in conflicts)
    store.close()