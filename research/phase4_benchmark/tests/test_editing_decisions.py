"""Focused offline tests for creative editing decisions (no model inference).

Validates that editing decisions are context-driven (cuts, pacing, transitions,
zooms, replays, sound design, narrative structure) with every effect serving a
creative purpose derived from the moment's narrative role. Profile parameters
are flexible guidance; every decision carries provenance (source ∈ {engineered, ai}).
"""
from research.phase4_benchmark import editing_decisions
from research.phase4_benchmark import creative_profile


def _profile():
    return creative_profile.load_profile()


def _moments():
    return [
        {"start": 0.0, "end": 5.0, "type": "narrative_significance", "score": 0.7,
         "evidence_ids": ["hook_0_5"], "reason": "Cold-open hook", "source": "engineered", "technique": "storytelling"},
        {"start": 10.0, "end": 12.0, "type": "setup", "score": 0.65,
         "evidence_ids": ["dialogue_10_12"], "reason": "Dialogue question setup", "source": "engineered", "technique": "conversational_humor"},
        {"start": 12.0, "end": 14.0, "type": "payoff", "score": 0.7,
         "evidence_ids": ["dialogue_12_14"], "reason": "Punchline payoff", "source": "engineered", "technique": "comedic_timing"},
        {"start": 14.0, "end": 16.0, "type": "reaction", "score": 0.6,
         "evidence_ids": ["visual_15"], "reason": "Reaction shot", "source": "engineered", "technique": "punchline_reaction"},
        {"start": 20.0, "end": 23.0, "type": "skilled_gameplay", "score": 0.8,
         "evidence_ids": ["motion_20_23"], "reason": "Sustained high motion", "source": "engineered", "technique": "transitions"},
    ]


def test_select_edits_returns_engineered_provenance():
    profile = _profile()
    moments = _moments()
    edits = editing_decisions.select_edits(moments, "comedy", profile, 0.0, 30.0, max_edits=8)
    assert edits, "should select at least one edit"
    for e in edits:
        assert e["source"] == "engineered"
        assert e["type"] in editing_decisions._EDIT_TYPES
        assert 0.0 <= e["score"] <= 1.0
        assert e["start"] < e["end"]
        assert e["end"] - e["start"] >= 0.1
        assert e["reason"]
        assert e["technique"]
        assert 0.75 <= e["speed"] <= 1.25
        assert 1.0 <= e["zoom"] <= 1.12
        assert 0.0 <= e["freeze"] <= 2.0
        assert type(e["replay"]) is bool


def test_cut_decisions_at_moment_boundaries():
    profile = _profile()
    moments = _moments()
    edits = editing_decisions._decide_cuts(moments, "comedy", profile, 0.0, 30.0)
    cuts = [e for e in edits if e["type"] == "cut"]
    assert cuts, "should detect cuts at moment-type boundaries"
    # Setup(10-12) → Payoff(12-14) boundary at 12s
    boundary_cuts = [c for c in cuts if c["start"] == 12.0]
    assert boundary_cuts, "should cut at setup→payoff boundary"


def test_pacing_decisions_per_moment_type():
    profile = _profile()
    moments = _moments()
    edits = editing_decisions._decide_pacing(moments, "comedy", profile, 0.0, 30.0)
    pacing = [e for e in edits if e["type"] == "pacing"]
    assert pacing, "should create pacing decisions for moments"


def test_transition_decisions_at_boundaries():
    profile = _profile()
    moments = _moments()
    edits = editing_decisions._decide_transitions(moments, "comedy", profile, 0.0, 30.0)
    transitions = [e for e in edits if e["type"] == "transition"]
    assert transitions, "should detect transitions at moment-type boundaries"


def test_zoom_decisions_for_cinematic_modes():
    profile = _profile()
    moments = _moments()
    # Cinematic trailer should boost zoom on payoff/gameplay
    trailer_edits = editing_decisions._decide_zooms(moments, "cinematic_trailer", profile, 0.0, 30.0)
    trailer_zooms = [e for e in trailer_edits if e["type"] == "zoom" and e["zoom"] > 1.0]
    assert trailer_zooms, "cinematic_trailer should zoom on payoff/gameplay moments"
    # Comedy should not zoom
    comedy_edits = editing_decisions._decide_zooms(moments, "comedy", profile, 0.0, 30.0)
    comedy_zooms = [e for e in comedy_edits if e["type"] == "zoom"]
    assert not comedy_zooms, "comedy mode should not add zoom decisions"


def test_replay_decisions_for_skilled_gameplay_and_payoff():
    profile = _profile()
    moments = _moments()
    edits = editing_decisions._decide_replays(moments, "frag_montage", profile, 0.0, 30.0)
    replays = [e for e in edits if e["type"] == "replay"]
    assert replays, "should create replay decisions for skilled_gameplay/payoff"
    for r in replays:
        assert r["replay"] is True
        assert r["type"] == "replay"


def test_sound_design_decisions_per_moment_type():
    profile = _profile()
    moments = _moments()
    edits = editing_decisions._decide_sound_design(moments, "comedy", profile, 0.0, 30.0)
    sound = [e for e in edits if e["type"] == "sound_design"]
    assert sound, "should create sound design decisions"
    # Setup should have dialogue_foreground
    setup_sound = [s for s in sound if "setup" in s.get("reason", "").lower()]
    assert setup_sound, "setup moment should have dialogue foreground sound design"


def test_narrative_structure_decisions():
    profile = _profile()
    moments = _moments()
    edits = editing_decisions._decide_narrative_structure(moments, "comedy", profile, 0.0, 30.0)
    narrative = [e for e in edits if e["type"] == "narrative"]
    assert narrative, "should create narrative structure decisions"
    # Hook window at start
    hooks = [n for n in narrative if n["start"] == 0.0]
    assert hooks, "should detect hook window at start"


def test_scoring_is_flexible_guidance_not_rigid():
    profile = _profile()
    moments = _moments()
    # Frag montage should boost cut/transition/replay edits
    montage_edits = editing_decisions.select_edits(moments, "frag_montage", profile, 0.0, 30.0, max_edits=8)
    # Comedy should boost pacing/sound_design edits
    comedy_edits = editing_decisions.select_edits(moments, "comedy", profile, 0.0, 30.0, max_edits=8)
    for e in montage_edits + comedy_edits:
        assert 0.0 <= e["score"] <= 1.0


def test_edits_to_plan_spans_preserves_chronology():
    profile = _profile()
    moments = _moments()
    edits = editing_decisions.select_edits(moments, "comedy", profile, 0.0, 30.0, max_edits=8)
    spans = editing_decisions.edits_to_plan_spans(edits, 0.0, 30.0)
    assert spans
    # Chronology preserved
    for i in range(1, len(spans)):
        assert spans[i]["start"] >= spans[i - 1]["start"] - 0.01
    # All spans within bounds
    for s in spans:
        assert s["start"] >= 0.0 and s["end"] <= 30.0
        assert s["end"] - s["start"] >= 0.1
        assert s["speed"] == 1.0 or s["speed"] == 0.8


def test_edits_to_plan_spans_filters_too_short():
    edits = [{"start": 10.0, "end": 10.05, "type": "cut", "score": 0.8,
              "evidence_ids": [], "reason": "x", "source": "engineered", "technique": "t"}]
    spans = editing_decisions.edits_to_plan_spans(edits, 0.0, 30.0)
    assert not spans, "sub-0.1s span should be filtered"


def test_build_edit_guidance_presents_flexible_guidance():
    profile = _profile()
    edits = _moments()[:2]  # use moments as edit-like dicts
    edit_dicts = [
        {"start": 0.0, "end": 5.0, "type": "narrative", "score": 0.7,
         "reason": "Cold-open hook", "source": "engineered", "technique": "storytelling"},
    ]
    text = editing_decisions.build_edit_guidance(edit_dicts, "comedy", profile)
    assert "flexible guidance, not rigid rules" in text
    assert "never apply effects arbitrarily" in text
    assert "source" in text


def test_build_edit_guidance_includes_mode_config():
    profile = _profile()
    edit_dicts = [{"start": 0.0, "end": 5.0, "type": "narrative", "score": 0.7,
                   "reason": "x", "source": "engineered", "technique": "t"}]
    text = editing_decisions.build_edit_guidance(edit_dicts, "frag_montage", profile)
    assert "frag_montage" in text
    assert "cut_rate_per_min" in text


def test_model_selected_edits_preserved_as_ai():
    profile = _profile()
    moments = _moments()
    model_edits = [
        {"start": 25.0, "end": 28.0, "type": "zoom", "score": 0.9,
         "evidence_ids": ["model_25_28"], "reason": "model-selected zoom",
         "source": "ai", "technique": "ai_selected"}
    ]
    edits = editing_decisions.select_edits(moments, "comedy", profile, 0.0, 30.0, max_edits=8,
                                           model_selected=model_edits)
    ai_edits = [e for e in edits if e["source"] == "ai"]
    assert ai_edits, "model-selected edits should be preserved with source='ai'"
    assert ai_edits[0]["start"] == 25.0 and ai_edits[0]["end"] == 28.0


def test_max_edits_limits_output():
    profile = _profile()
    moments = _moments()
    edits = editing_decisions.select_edits(moments, "comedy", profile, 0.0, 30.0, max_edits=2)
    assert len(edits) <= 2


def test_empty_moments_returns_empty():
    profile = _profile()
    edits = editing_decisions.select_edits([], "comedy", profile, 0.0, 10.0, max_edits=8)
    assert not edits, "empty moments should produce no edits"


def test_plan_spans_have_valid_fields_for_plans_validate():
    """Spans produced by edits_to_plan_spans must have only fields plans.validate()
    allows: start, end, speed, replay, freeze, zoom, reason, output_duration."""
    profile = _profile()
    moments = _moments()
    edits = editing_decisions.select_edits(moments, "comedy", profile, 0.0, 30.0, max_edits=8)
    spans = editing_decisions.edits_to_plan_spans(edits, 0.0, 30.0)
    allowed = {'start', 'end', 'speed', 'replay', 'freeze', 'zoom', 'reason', 'output_duration'}
    for s in spans:
        assert set(s) <= allowed, f"span has disallowed fields: {set(s) - allowed}"
        assert isinstance(s["replay"], bool)
        assert 0.75 <= s["speed"] <= 1.25
        assert 1.0 <= s["zoom"] <= 1.12
        assert 0.0 <= s["freeze"] <= 2.0
        assert isinstance(s["reason"], str) and len(s["reason"]) <= 1000
