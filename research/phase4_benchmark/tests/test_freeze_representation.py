"""Correction 1: freeze-frame prohibition (contract + translator).

Freeze frames are prohibited by director creative policy. A span with freeze >
0 is rejected by validate, regardless of source range validity. The translator
does not preserve freeze intent; freeze frames are never used in autonomous or
development-agent edits. Production validate enforces this unconditionally.
"""
from research.phase4_benchmark import translator, orchestrator
from research.phase4_benchmark.store import Store


def _model(spans):
    return {"concept": "c", "kind": "cinematic", "spans": spans, "zoom": 1.0,
            "focus_x": 0.5, "reason": "r", "audio_intent": "", "effects": [],
            "model_evidence": {}}


def test_contract_documents_freeze_representation():
    c = orchestrator.OUTPUT_CONTRACT
    assert "FREEZE REPRESENTATION" in c
    assert "end >= start + 0.1" in c
    assert "NEVER set start==end" in c


def test_valid_freeze_rejected_verbatim(tmp_path):
    """Freeze frames are prohibited by director creative policy. A span with
    freeze > 0 is rejected by validate, even with a valid source range. The
    model's freeze intent is NOT preserved; freeze frames are never used."""
    store = Store(tmp_path / "s.sqlite")
    m = _model([{"start": 10, "end": 10.1, "speed": 0.8, "replay": False,
                 "freeze": 1, "zoom": 1.1, "reason": "hold on impact"}])
    cand, opts, ok, conf = translator.translate(m, 0.0, 522.0, store)
    assert ok is False, "Freeze frames must be rejected by creative policy"
    assert conf, "Conflict must be logged for rejected freeze span"
    store.close()


def test_freeze_at_point_rejected_not_expanded(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    m = _model([{"start": 334.3, "end": 334.3, "speed": 0.8, "replay": False,
                 "freeze": 1, "zoom": 1.1, "reason": "freeze on police hit"}])
    cand, opts, ok, conf = translator.translate(m, 0.0, 522.0, store)
    assert ok is False
    assert cand is None  # not rendered; no invented source range / duration
    assert any("freeze span requires a valid source range" in (c["reason"] or "") for c in conf)
    assert any("NOT expanded" in (c["reason"] or "") for c in conf)
    store.close()


def test_no_invented_freeze_when_absent(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    m = _model([{"start": 10, "end": 20, "speed": 1.0, "replay": False, "reason": "x"}])
    cand, opts, ok, conf = translator.translate(m, 0.0, 522.0, store)
    assert ok is True
    assert "freeze" not in cand["plan"]["spans"][0]  # no effect duration invented
    store.close()