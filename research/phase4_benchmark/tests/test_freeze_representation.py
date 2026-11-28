"""Correction 1: explicit freeze-frame representation (contract + translator).

A freeze is a held-frame EFFECT on a span with a VALID source range. The
translator preserves legitimate freeze intent but never expands a source span or
invents an effect duration, and production validate is not weakened.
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


def test_valid_freeze_preserved_verbatim(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    m = _model([{"start": 10, "end": 10.1, "speed": 0.8, "replay": False,
                 "freeze": 1, "zoom": 1.1, "reason": "hold on impact"}])
    cand, opts, ok, conf = translator.translate(m, 0.0, 522.0, store)
    assert ok is True and conf == []
    span = cand["plan"]["spans"][0]
    assert span["freeze"] == 1
    assert (span["start"], span["end"]) == (10, 10.1)  # source range unchanged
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