"""Lightweight offline tests for creative profile integration (no model inference).

Validates that the reusable creative profile (signal.creative_profile/v1) is loaded,
techniques are selected by editing mode and footage context, guidance is presented
as flexible (not rigid), and profile guidance is injected into the creative planning
prompt while preserving model_evidence provenance.
"""
import json

from research.phase4_benchmark import orchestrator
from research.phase4_benchmark import creative_profile
from research.phase4_benchmark import translator
from research.phase4_benchmark.store import Store
from fakes import FakeModel


def _profile():
    return creative_profile.load_profile()


def test_load_profile_has_expected_schema():
    profile = _profile()
    assert profile["schema"] == "signal.creative_profile/v1"
    assert "editing_modes" in profile
    assert "techniques" in profile
    assert "parameter_policy" in profile
    assert "flexible guidance" in profile["parameter_policy"]
    assert "not mandatory rules" in profile["parameter_policy"]


def test_techniques_for_comedy_mode_are_primary_techniques():
    profile = _profile()
    ids = creative_profile.techniques_for_mode(profile, "comedy")
    expected = profile["comedy_profile"]["primary_techniques"]
    assert ids == expected


def test_techniques_for_named_mode_return_all_candidates():
    profile = _profile()
    for mode in ("cinematic_gameplay", "cinematic_trailer", "frag_montage"):
        ids = creative_profile.techniques_for_mode(profile, mode)
        assert ids == [t["id"] for t in profile["techniques"]]


def test_techniques_for_unknown_mode_return_all_candidates():
    profile = _profile()
    ids = creative_profile.techniques_for_mode(profile, "custom")
    assert ids == [t["id"] for t in profile["techniques"]]


def test_build_guidance_presents_parameters_as_guidance():
    profile = _profile()
    ids = creative_profile.techniques_for_mode(profile, "comedy")
    text = creative_profile.build_guidance(profile, ids, "comedy")
    assert "flexible guidance, not rigid rules" in text
    assert "guidance" in text
    # parameter ranges appear
    assert "median_segment_s" in text or "pre_punchline_pause_s" in text


def test_build_guidance_instructs_source_learned_tagging():
    profile = _profile()
    ids = creative_profile.techniques_for_mode(profile, "comedy")
    text = creative_profile.build_guidance(profile, ids, "comedy")
    assert "source='learned'" in text
    assert "applied_profile" in text
    assert "applied_foundations" in text


def test_build_guidance_includes_footage_context():
    profile = _profile()
    ids = creative_profile.techniques_for_mode(profile, "comedy")
    ctx = {"dialogue_density": 0.8, "action_peaks": [12.0, 34.0]}
    text = creative_profile.build_guidance(profile, ids, "comedy", footage_context=ctx)
    assert "Footage context:" in text
    assert "0.8" in text


def test_profile_summary_returns_expected_fields():
    profile = _profile()
    summary = creative_profile.profile_summary(profile)
    assert summary["schema"] == "signal.creative_profile/v1"
    assert isinstance(summary["editing_modes"], list)
    assert isinstance(summary["techniques"], list)
    assert "flexible guidance" in summary["parameter_policy"]
    assert "not mandatory rules" in summary["parameter_policy"]


def test_run_creative_injects_profile_guidance_into_prompt(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    good = json.dumps({
        "concept": "c", "kind": "general", "spans": [],
        "model_evidence": {"applied_profile": "signal.creative_profile/v1",
                           "applied_foundations": ["conversational_humor"]},
    })
    model = FakeModel([good])
    profile = _profile()
    ids = creative_profile.techniques_for_mode(profile, "comedy")
    guidance = creative_profile.build_guidance(profile, ids, "comedy")
    orchestrator.run_creative(model, store, None, "EVIDENCE TEXT",
                              profile_guidance=guidance)
    prompt = model.last_messages[-1]["content"]
    assert "flexible guidance, not rigid rules" in prompt
    assert "EVIDENCE TEXT" in prompt
    assert "source='learned'" in prompt
    store.close()


def test_run_creative_preserves_model_evidence_provenance(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    good = json.dumps({
        "concept": "c", "kind": "general", "spans": [],
        "model_evidence": {"applied_profile": "signal.creative_profile/v1",
                           "applied_foundations": ["comedic_timing", "pacing"]},
    })
    model = FakeModel([good])
    parsed, ok, raw = orchestrator.run_creative(model, store, None, "EVIDENCE")
    assert ok is True
    assert parsed["model_evidence"]["applied_profile"] == "signal.creative_profile/v1"
    assert "comedic_timing" in parsed["model_evidence"]["applied_foundations"]
    fa = store.first_attempts()
    assert fa[0]["parsed_ok"] == 1
    store.close()


def test_run_creative_without_profile_guidance_still_works(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    good = json.dumps({"concept": "c", "kind": "general", "spans": []})
    model = FakeModel([good])
    parsed, ok, raw = orchestrator.run_creative(model, store, None, "EVIDENCE")
    assert ok is True
    store.close()


def test_runtime_caller_integration_loads_profile_builds_guidance(tmp_path):
    """Demonstrates the actual runtime caller pattern: load profile -> select
    techniques by mode -> build guidance -> call run_creative -> guidance present
    in the prompt and evidence remains bounded."""
    store = Store(tmp_path / "s.sqlite")
    good = json.dumps({"concept": "c", "kind": "general", "spans": []})
    model = FakeModel([good])
    profile = creative_profile.load_profile()
    assert profile["schema"] == "signal.creative_profile/v1"
    ids = creative_profile.techniques_for_mode(profile, "comedy")
    assert ids == profile["comedy_profile"]["primary_techniques"]
    guidance = creative_profile.build_guidance(profile, ids, "comedy",
                                               footage_context={"dialogue_density": 0.8})
    assert "flexible guidance, not rigid rules" in guidance
    orchestrator.run_creative(model, store, None, "EVIDENCE TEXT",
                              profile_guidance=guidance)
    prompt = model.last_messages[-1]["content"]
    assert "flexible guidance, not rigid rules" in prompt
    assert "EVIDENCE TEXT" in prompt
    assert "source='learned'" in prompt
    store.close()


def test_end_to_end_provenance_preserved_through_translator(tmp_path):
    """Demonstrates end-to-end provenance: run_creative model_evidence
    (applied_profile / applied_foundations) flows through translate() into
    candidate.plan.model_evidence unchanged."""
    store = Store(tmp_path / "s.sqlite")
    good = json.dumps({
        "concept": "c", "kind": "general",
        "spans": [{"start": 10.0, "end": 20.0, "speed": 1.0, "replay": False,
                   "freeze": 0.0, "zoom": 1.0, "reason": "buildup"}],
        "model_evidence": {"applied_profile": "signal.creative_profile/v1",
                           "applied_foundations": ["comedic_timing", "pacing"],
                           "source": "learned"},
    })
    model = FakeModel([good])
    parsed, ok, raw = orchestrator.run_creative(model, store, None, "EVIDENCE")
    assert ok is True
    # translate() preserves model_evidence into candidate.plan
    cand, opts, t_ok, conflicts = translator.translate(parsed, 0.0, 522.0, store)
    assert t_ok is True
    me = cand["plan"]["model_evidence"]
    assert me["applied_profile"] == "signal.creative_profile/v1"
    assert me["applied_foundations"] == ["comedic_timing", "pacing"]
    assert me["source"] == "learned"
    store.close()
