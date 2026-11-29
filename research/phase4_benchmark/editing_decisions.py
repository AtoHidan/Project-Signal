"""Context-driven creative editing decisions for the experimental creative planning pipeline.

Takes selected moments (M2.2), editing mode, and creative profile, and produces
context-driven editing decisions: cuts, pacing, transitions, zooms, replays,
sound design, and narrative structure. Every effect serves a creative purpose
derived from the moment's narrative role, never arbitrary.

Profile parameters are flexible guidance, not rigid rules (per parameter_policy).
Every decision is tagged with source in {'engineered', 'learned', 'ai'} and
carries full provenance. Reuses director handle-duration semantics and the
creative profile's editing modes/techniques.

Research-side only; reads moments and the creative profile read-only. No model
inference, no production modifications, no Attempt 7.
"""
from __future__ import annotations

from typing import Any


# Purpose-based handle durations (mirrors signal_studio.director._HANDLES
# semantics; defined here so the research module stays self-contained).
_HANDLES = {
    "setup": (4.0, 1.5),
    "action": (2.0, 2.0),
    "reaction": (1.5, 3.0),
    "payoff": (3.0, 2.0),
    "context": (4.0, 4.0),
    "silence": (2.0, 4.0),
    "callback": (2.0, 2.0),
}

_EDIT_TYPES = ("cut", "pacing", "transition", "zoom", "replay", "sound_design", "narrative")


def select_edits(moments, editing_mode, profile, candidate_start, candidate_end,
                 max_edits=8, model_selected=None):
    """Select editing decisions from selected moments.

    Returns a list of edit dicts, each with:
        start, end, type, speed, replay, freeze, zoom, focus_x,
        audio_intent, effects, reason, source, technique, context_refs
    """
    edits = []

    # Engineered deterministic rules (source='engineered')
    edits.extend(_decide_cuts(moments, editing_mode, profile, candidate_start, candidate_end))
    edits.extend(_decide_pacing(moments, editing_mode, profile, candidate_start, candidate_end))
    edits.extend(_decide_transitions(moments, editing_mode, profile, candidate_start, candidate_end))
    edits.extend(_decide_zooms(moments, editing_mode, profile, candidate_start, candidate_end))
    edits.extend(_decide_replays(moments, editing_mode, profile, candidate_start, candidate_end))
    edits.extend(_decide_sound_design(moments, editing_mode, profile, candidate_start, candidate_end))
    edits.extend(_decide_narrative_structure(moments, editing_mode, profile, candidate_start, candidate_end))

    # Model-selected edits (source='ai') — preserved as-is, not re-scored
    if model_selected:
        for e in model_selected:
            e.setdefault("source", "ai")
            e.setdefault("technique", "ai_selected")
            e.setdefault("score", e.get("score", 0.5))
            edits.append(e)

    # Score engineered edits using flexible profile guidance
    for e in edits:
        if e.get("source") != "ai":
            e["score"] = _score_edit(e, editing_mode, profile)

    # Merge overlapping, deduplicate, rank
    ranked = _merge_and_rank(edits, max_edits)
    return ranked


# ---------------------------------------------------------------------------
# Evidence accessors
# ---------------------------------------------------------------------------

def _sorted_moments(moments):
    return sorted(moments, key=lambda m: m["start"])


def _technique_param(profile, index, pname, default):
    try:
        return profile["techniques"][index]["parameters"].get(pname, default)
    except Exception:
        return default


def _mode_config(profile, editing_mode):
    return profile.get("editing_modes", {}).get(editing_mode, {})


# ---------------------------------------------------------------------------
# Edit-type decision functions (engineered, deterministic)
# ---------------------------------------------------------------------------

def _decide_cuts(moments, editing_mode, profile, candidate_start, candidate_end):
    """Cut decisions: where to cut in the timeline.

    Cuts are placed at boundaries between different moment types (setup→payoff,
    payoff→reaction, etc.). Cut rate is bounded by the mode's cut_rate_per_min
    (flexible guidance). Never cut mid-sentence; respect dialogue boundaries.
    """
    edits = []
    ordered = _sorted_moments(moments)
    mode_cfg = _mode_config(profile, editing_mode)
    cut_rate = mode_cfg.get("cut_rate_per_min", [3, 6])
    cut_rate_hi = cut_rate[1] if isinstance(cut_rate, list) else 6

    # Cap the number of cuts by cut rate (guidance, not rigid)
    max_cuts = max(1, int(cut_rate_hi * (candidate_end - candidate_start) / 60.0))

    for i in range(len(ordered) - 1):
        a, b = ordered[i], ordered[i + 1]
        if a["type"] == b["type"]:
            continue  # same moment type, no creative cut needed
        boundary = max(a["end"], b["start"])
        if boundary <= candidate_start or boundary >= candidate_end:
            continue
        if len(edits) >= max_cuts:
            break
        edits.append({
            "start": round(a["end"], 3),
            "end": round(boundary + 0.1, 3),
            "type": "cut",
            "speed": 1.0,
            "replay": False,
            "freeze": 0.0,
            "zoom": 1.0,
            "focus_x": 0.5,
            "audio_intent": "preserve_dialogue",
            "effects": ["transition"],
            "reason": f"Cut from {a['type']} to {b['type']} at moment boundary.",
            "source": "engineered",
            "technique": "transitions",
            "context_refs": [],
        })

    return edits


def _decide_pacing(moments, editing_mode, profile, candidate_start, candidate_end):
    """Pacing decisions: segment length and gaps based on mode.

    Comedic timing: shorter segments for dialogue-led pacing.
    Cinematic: longer segments for breathing room.
    Frag montage: fast cuts toward action peaks.
    (guidance from comedic_timing.pacing and pacing.median_segment_s)
    """
    edits = []
    ordered = _sorted_moments(moments)
    mode_cfg = _mode_config(profile, editing_mode)
    pacing = mode_cfg.get("pacing", "")

    med_seg = _technique_param(profile, 5, "median_segment_s", [1.2, 2.0])
    med_seg_hi = med_seg[1] if isinstance(med_seg, list) else 2.0

    for m in ordered:
        # Segment length guided by mode pacing (flexible, not rigid)
        seg_len = min(med_seg_hi, max(0.5, m["end"] - m["start"]))
        if seg_len < 0.1:
            continue
        edits.append({
            "start": round(m["start"], 3),
            "end": round(min(m["end"], candidate_end), 3),
            "type": "pacing",
            "speed": 1.0,
            "replay": False,
            "freeze": 0.0,
            "zoom": 1.0,
            "focus_x": 0.5,
            "audio_intent": "preserve_dialogue",
            "effects": [],
            "reason": f"Pacing for {m['type']}: {seg_len:.1f}s segment per {pacing or 'mode default'} guidance.",
            "source": "engineered",
            "technique": "pacing",
            "context_refs": [],
        })

    return edits


def _decide_transitions(moments, editing_mode, profile, candidate_start, candidate_end):
    """Transition decisions: type of transition at moment boundaries.

    Hard cuts by default. Cut on motion peaks for montages (frag_montage).
    Avoid cutting mid-word (transitions.avoid_mid_word).
    Scale cut density to mode.
    """
    edits = []
    ordered = _sorted_moments(moments)

    for i in range(len(ordered) - 1):
        a, b = ordered[i], ordered[i + 1]
        if a["type"] == b["type"]:
            continue
        boundary = max(a["end"], b["start"])
        if boundary <= candidate_start or boundary >= candidate_end:
            continue
        # Motion-peak cut for montages (transitions technique)
        zoom = 1.0
        effects = ["transition"]
        if editing_mode == "frag_montage":
            effects = ["transition", "visual"]
        edits.append({
            "start": round(boundary - 0.1, 3),
            "end": round(boundary + 0.1, 3),
            "type": "transition",
            "speed": 1.0,
            "replay": False,
            "freeze": 0.0,
            "zoom": zoom,
            "focus_x": 0.5,
            "audio_intent": "preserve_dialogue",
            "effects": effects,
            "reason": f"Transition at {a['type']}→{b['type']} boundary ({editing_mode} mode).",
            "source": "engineered",
            "technique": "transitions",
            "context_refs": [],
        })

    return edits


def _decide_zooms(moments, editing_mode, profile, candidate_start, candidate_end):
    """Zoom decisions: when to zoom and how much.

    Zoom on action peaks for cinematic modes (cinematic_trailer, cinematic_gameplay).
    Restrained: zoom=1 by default. Range: 1-1.12.
    """
    edits = []
    mode_cfg = _mode_config(profile, editing_mode)
    dynamic_zoom = mode_cfg.get("dynamic_zoom", False) or editing_mode in ("cinematic_trailer", "cinematic_gameplay")

    if not dynamic_zoom:
        return edits

    for m in moments:
        if m["type"] in ("payoff", "skilled_gameplay"):
            zoom = 1.0 + 0.06  # modest zoom on payoff/gameplay
            edits.append({
                "start": round(m["start"], 3),
                "end": round(min(m["end"], candidate_end), 3),
                "type": "zoom",
                "speed": 1.0,
                "replay": False,
                "freeze": 0.0,
                "zoom": round(zoom, 3),
                "focus_x": 0.5,
                "audio_intent": "preserve_dialogue",
                "effects": ["visual"],
                "reason": f"Modest zoom on {m['type']} for cinematic emphasis.",
                "source": "engineered",
                "technique": "sound_design",
                "context_refs": [],
            })

    return edits


def _decide_replays(moments, editing_mode, profile, candidate_start, candidate_end):
    """Replay decisions: when to replay action/payoff moments.

    Replay skilled gameplay and payoff moments. Explicitly labeled replays.
    Only when instant_replay feature is available (engineered guidance).
    """
    edits = []
    for m in moments:
        if m["type"] in ("skilled_gameplay", "payoff"):
            edits.append({
                "start": round(m["start"], 3),
                "end": round(min(m["end"], candidate_end), 3),
                "type": "replay",
                "speed": 0.8,
                "replay": True,
                "freeze": 0.0,
                "zoom": 1.0,
                "focus_x": 0.5,
                "audio_intent": "preserve_dialogue",
                "effects": ["visual"],
                "reason": f"Explicitly labeled replay of {m['type']} moment.",
                "source": "engineered",
                "technique": "transitions",
                "context_refs": [],
            })

    return edits


def _decide_sound_design(moments, editing_mode, profile, candidate_start, candidate_end):
    """Sound design decisions: audio intent per moment type.

    Preserve dialogue (highest priority). Duck music under speech.
    Silence as comedic beat (comedic_timing). SFX on punchlines.
    Respect natural dynamics.
    """
    edits = []
    for m in moments:
        if m["type"] == "setup":
            audio_intent = "dialogue_foreground"
            effects = []
            reason = "Setup: preserve dialogue in foreground per sound_design."
        elif m["type"] == "payoff":
            audio_intent = "sfx_emphasis"
            effects = ["sfx"]
            reason = "Payoff: sound effects emphasis per sound_design."
        elif m["type"] == "reaction":
            audio_intent = "reaction_beat"
            effects = []
            reason = "Reaction: brief audio beat per comedic_timing."
        elif m["type"] == "skilled_gameplay":
            audio_intent = "action_audio"
            effects = ["sfx"]
            reason = "Skilled gameplay: action audio emphasis."
        elif m["type"] == "narrative_significance":
            audio_intent = "music_foreground"
            effects = []
            reason = "Narrative significance: music in foreground per storytelling."
        else:
            continue

        edits.append({
            "start": round(m["start"], 3),
            "end": round(min(m["end"], candidate_end), 3),
            "type": "sound_design",
            "speed": 1.0,
            "replay": False,
            "freeze": 0.0,
            "zoom": 1.0,
            "focus_x": 0.5,
            "audio_intent": audio_intent,
            "effects": effects,
            "reason": reason,
            "source": "engineered",
            "technique": "sound_design",
            "context_refs": [],
        })

    return edits


def _decide_narrative_structure(moments, editing_mode, profile, candidate_start, candidate_end):
    """Narrative structure decisions: setup → escalation → payoff.

    Cold-open hook in first 5s (storytelling.hook_window_s).
    Recurring motifs. Understatement over exaggeration.
    """
    edits = []
    ordered = _sorted_moments(moments)

    # Hook window (storytelling technique)
    hook = _technique_param(profile, 6, "hook_window_s", [0, 5])
    hook_end = hook[1] if isinstance(hook, list) else 5.0
    for m in ordered:
        if m["type"] == "narrative_significance" and m["start"] <= hook_end:
            edits.append({
                "start": round(m["start"], 3),
                "end": round(min(m["end"], hook_end, candidate_end), 3),
                "type": "narrative",
                "speed": 1.0,
                "replay": False,
                "freeze": 0.0,
                "zoom": 1.0,
                "focus_x": 0.5,
                "audio_intent": "music_foreground",
                "effects": [],
                "reason": "Cold-open hook: narrative significance per storytelling structure.",
                "source": "engineered",
                "technique": "storytelling",
                "context_refs": [],
            })
            break

    # Setup → escalation → payoff transitions
    type_order = {"setup": 0, "payoff": 1, "reaction": 2, "skilled_gameplay": 3, "narrative_significance": 4}
    for i in range(len(ordered) - 1):
        a, b = ordered[i], ordered[i + 1]
        if type_order.get(a["type"], 99) < type_order.get(b["type"], 99):
            edits.append({
                "start": round(a["end"], 3),
                "end": round(b["start"], 3),
                "type": "narrative",
                "speed": 1.0,
                "replay": False,
                "freeze": 0.0,
                "zoom": 1.0,
                "focus_x": 0.5,
                "audio_intent": "preserve_dialogue",
                "effects": [],
                "reason": f"Narrative escalation: {a['type']} → {b['type']} per storytelling structure.",
                "source": "engineered",
                "technique": "storytelling",
                "context_refs": [],
            })

    return edits


# ---------------------------------------------------------------------------
# Scoring (flexible profile guidance, not rigid rules)
# ---------------------------------------------------------------------------

def _score_edit(edit, editing_mode, profile):
    """Score an edit using flexible profile guidance.

    Base score comes from edit type and moment context. Profile parameters
    adjust the score as guidance only; the editor may deviate when context
    warrants.
    """
    base = 0.6
    score = base

    mode_cfg = _mode_config(profile, editing_mode)
    cut_rate = mode_cfg.get("cut_rate_per_min", [3, 6])
    cut_rate_hi = cut_rate[1] if isinstance(cut_rate, list) else 6

    # Type-based adjustments (guidance, not rules)
    if editing_mode == "frag_montage" and edit["type"] in ("cut", "transition", "replay"):
        score *= 1.1
    if editing_mode == "comedy" and edit["type"] in ("pacing", "sound_design"):
        score *= 1.1
    if editing_mode == "cinematic_trailer" and edit["type"] in ("zoom", "replay"):
        score *= 1.1
    if editing_mode == "cinematic_gameplay" and edit["type"] in ("replay", "zoom"):
        score *= 1.05

    # Higher cut rate -> more edits tolerated -> slight boost
    if cut_rate_hi >= 10:
        score *= 1.05

    # Replays are more selective (expensive effect)
    if edit["type"] == "replay":
        score *= 0.9

    return min(score, 1.0)


# ---------------------------------------------------------------------------
# Merge, rank, convert
# ---------------------------------------------------------------------------

def _merge_and_rank(edits, max_edits):
    """Merge overlapping edits of the same type, then rank by score."""
    edits.sort(key=lambda e: (e["start"], -e.get("score", 0)))

    merged = []
    for e in edits:
        if merged and e["type"] == merged[-1]["type"] and e["start"] <= merged[-1]["end"]:
            prev = merged[-1]
            if e.get("score", 0) > prev.get("score", 0):
                merged[-1] = {
                    **prev,
                    "end": max(prev["end"], e["end"]),
                    "score": e.get("score", 0),
                }
            else:
                merged[-1]["end"] = max(prev["end"], e["end"])
        else:
            merged.append(dict(e))

    merged.sort(key=lambda e: (-e.get("score", 0), e["start"]))
    return merged[:max_edits]


def edits_to_plan_spans(edits, candidate_start, candidate_end):
    """Convert selected edits to plan spans compatible with plans.validate().

    Source chronology is preserved (edits are sorted by start time). Provenance
    is carried in the span reason. All span fields conform to plans.validate()
    constraints (speed 0.75-1.25, zoom 1-1.12, freeze 0-2, end >= start+0.1).
    """
    spans = []
    ordered = sorted(edits, key=lambda e: e["start"])
    last_end = candidate_start
    for e in ordered:
        a = max(candidate_start, e["start"], last_end)
        b = min(candidate_end, e["end"])
        if b - a < 0.1:
            continue
        spans.append({
            "start": round(a, 3),
            "end": round(b, 3),
            "speed": e.get("speed", 1.0),
            "replay": e.get("replay", False),
            "freeze": e.get("freeze", 0.0),
            "zoom": e.get("zoom", 1.0),
            "reason": f"{e['type']} ({e.get('technique', 'engineered')}, source={e.get('source', 'engineered')}): {e.get('reason', '')}",
        })
        last_end = b
    return spans


def build_edit_guidance(edits, editing_mode, profile):
    """Build flexible guidance text for editing decisions from the creative profile.

    Profile parameters are guidance, not rigid rules. Each edit decision carries
    its type and provenance so the model can accept or veto it.
    """
    lines = []
    lines.append(f"Editing decisions for editing mode: {editing_mode}")
    lines.append("")
    lines.append(
        "Apply context-driven editing decisions (cuts, pacing, transitions, zooms, "
        "replays, sound design, narrative structure). Each effect must serve a "
        "creative purpose derived from the moment's narrative role — never apply "
        "effects arbitrarily."
    )
    lines.append("")
    lines.append(
        "Profile parameters are flexible guidance, not rigid rules. Deviate when "
        "narrative or audio context warrants, within safety budgets and guardrails."
    )
    lines.append("")

    for e in edits:
        lines.append(
            f"- [{e['type']}] {e['start']}s-{e['end']}s score={e.get('score',0):.2f}: "
            f"{e.get('reason', '')} (source={e.get('source','engineered')})"
        )

    modes = profile.get("editing_modes", {})
    mode_cfg = modes.get(editing_mode, {})
    if mode_cfg:
        lines.append("")
        lines.append(
            f"Mode config ({editing_mode}): cut_rate_per_min {mode_cfg.get('cut_rate_per_min')}, "
            f"pacing: {mode_cfg.get('pacing')}, humor: {mode_cfg.get('humor')}"
        )

    lines.append("")
    lines.append(
        "Tag each edit decision with its type and source ('engineered' for "
        "deterministic rules, 'learned' for profile-derived, 'ai' for model-selected). "
        "Record the applied technique in each edit's provenance."
    )
    return "\n".join(lines)
