"""Evidence-grounded contextual moment selection for creative planning.

Selects candidate moments (setup, payoff, reaction, skilled gameplay, narrative
significance) from grounded evidence using deterministic, labeled rules.
Profile parameters are flexible guidance, not rigid rules (per parameter_policy).

Every selected moment is tagged with source in {'engineered', 'learned', 'ai'}
and carries full provenance. Reuses director handle-duration semantics and the
creative profile's editing modes/techniques.

Research-side only; reads evidence and the creative profile read-only. No model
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

_MOMENT_TYPES = ("setup", "payoff", "reaction", "skilled_gameplay", "narrative_significance")


def select_moments(evidence, editing_mode, profile, max_moments=8, model_selected=None):
    """Select candidate moments from grounded evidence.

    Returns a list of moment dicts, each with:
        start, end, type, score, evidence_ids, reason, source, technique,
        context_refs
    """
    moments = []

    # Engineered deterministic rules (source='engineered')
    moments.extend(_detect_setup(evidence, profile))
    moments.extend(_detect_payoff(evidence, profile))
    moments.extend(_detect_reaction(evidence, profile))
    moments.extend(_detect_skilled_gameplay(evidence, profile))
    moments.extend(_detect_narrative_significance(evidence, profile))

    # Model-selected moments (source='ai') — preserved as-is, not re-scored
    if model_selected:
        for m in model_selected:
            m.setdefault("source", "ai")
            m.setdefault("technique", "ai_selected")
            m.setdefault("score", m.get("score", 0.5))
            moments.append(m)

    # Score engineered moments using flexible profile guidance
    for m in moments:
        if m.get("source") != "ai":
            m["score"] = _score_moment(m, editing_mode, profile)

    # Merge overlapping, deduplicate, rank
    ranked = _merge_and_rank(moments, max_moments)
    return ranked


# ---------------------------------------------------------------------------
# Evidence accessors
# ---------------------------------------------------------------------------

def _dialogue(evidence):
    return sorted(
        [s for s in evidence.get("segments", []) if s.get("confidence", 0) >= 0.5],
        key=lambda s: s["start"],
    )


def _features(evidence):
    return sorted(evidence.get("features", []), key=lambda f: f["time"])


def _audio_rms(evidence):
    return sorted(evidence.get("audio_rms", []), key=lambda a: a["time"])


def _visual_events(evidence):
    return sorted(evidence.get("visual_events", []), key=lambda v: v["timestamp"])


def _has_question(text):
    t = (text or "").strip()
    return "?" in t or any(w in t.casefold() for w in ("why", "how", "what", "who", "when", "where"))


def _technique_param(profile, index, pname, default):
    try:
        return profile["techniques"][index]["parameters"].get(pname, default)
    except Exception:
        return default


# ---------------------------------------------------------------------------
# Moment-type detectors (engineered, deterministic)
# ---------------------------------------------------------------------------

def _detect_setup(evidence, profile):
    """Detect setup moments: dialogue with questions, hook window, quiet before action.

    Contextual: a quiet dialogue moment is a setup when it precedes action, not
    merely because audio is low.
    """
    moments = []
    dialogue = _dialogue(evidence)
    duration = evidence.get("duration", 0)

    # Storytelling hook window [0, 5s] (flexible guidance, not rigid)
    hook = _technique_param(profile, 6, "hook_window_s", [0, 5])
    hook_end = hook[1] if isinstance(hook, list) else 5.0
    if duration > 0 and hook_end > 0:
        moments.append({
            "start": 0.0,
            "end": min(hook_end, duration),
            "type": "narrative_significance",
            "base_score": 0.7,
            "evidence_ids": [f"hook_0_{hook_end}"],
            "reason": f"Cold-open hook window (first {int(hook_end)}s): narrative significance per storytelling technique.",
            "source": "engineered",
            "technique": "storytelling",
        })

    # Dialogue with questions = conversational setup (conversational_humor)
    for seg in dialogue:
        if _has_question(seg.get("text", "")):
            moments.append({
                "start": seg["start"],
                "end": seg["end"],
                "type": "setup",
                "base_score": 0.6 + 0.2 * min(seg.get("confidence", 0.5), 1.0),
                "evidence_ids": [f"dialogue_{seg['start']}_{seg['end']}"],
                "reason": "Dialogue question: conversational setup per conversational_humor technique.",
                "source": "engineered",
                "technique": "conversational_humor",
            })

    # Dialogue immediately before an action peak = setup for payoff (comedic_timing)
    features = _features(evidence)
    for seg in dialogue:
        after = [f for f in features if seg["end"] <= f["time"] <= seg["end"] + 3.0]
        if after and max(f.get("motion", 0) for f in after) > 0.6:
            moments.append({
                "start": seg["start"],
                "end": seg["end"],
                "type": "setup",
                "base_score": 0.55,
                "evidence_ids": [f"dialogue_{seg['start']}_{seg['end']}"],
                "reason": "Dialogue followed by action peak: setup before payoff.",
                "source": "engineered",
                "technique": "comedic_timing",
            })

    return moments


def _detect_payoff(evidence, profile):
    """Detect payoff moments: action peaks, audio surges, punchlines.

    Contextual: a motion peak is a payoff when it resolves a buildup, not merely
    because motion is high.
    """
    moments = []
    features = _features(evidence)
    audio = _audio_rms(evidence)
    dialogue = _dialogue(evidence)

    # Action/motion peaks = payoff
    for f in features:
        if f.get("motion", 0) > 0.7:
            moments.append({
                "start": max(0, f["time"] - 1.0),
                "end": f["time"] + 1.0,
                "type": "payoff",
                "base_score": 0.5 + 0.3 * min(f["motion"], 1.0),
                "evidence_ids": [f"motion_{f['time']}"],
                "reason": "Motion peak: action payoff.",
                "source": "engineered",
                "technique": "transitions",
            })

    # Audio surges = payoff (sound_design)
    if audio:
        rms_values = [a["rms"] for a in audio if a.get("rms") is not None]
        if rms_values:
            threshold = sum(rms_values) / len(rms_values) * 1.8
            for a in audio:
                if a.get("rms", 0) >= threshold:
                    moments.append({
                        "start": max(0, a["time"] - 0.5),
                        "end": a["time"] + 0.5,
                        "type": "payoff",
                        "base_score": 0.5,
                        "evidence_ids": [f"audio_{a['time']}"],
                        "reason": "Audio surge: payoff.",
                        "source": "engineered",
                        "technique": "sound_design",
                    })

    # Dialogue followed by silence gap = punchline payoff (comedic_timing)
    for i, seg in enumerate(dialogue):
        next_seg = dialogue[i + 1] if i + 1 < len(dialogue) else None
        gap = (next_seg["start"] - seg["end"]) if next_seg else 0
        if 0.3 <= gap <= 2.0:
            moments.append({
                "start": seg["start"],
                "end": seg["end"],
                "type": "payoff",
                "base_score": 0.65,
                "evidence_ids": [f"dialogue_{seg['start']}_{seg['end']}"],
                "reason": "Dialogue followed by silence gap: punchline payoff per comedic_timing.",
                "source": "engineered",
                "technique": "comedic_timing",
            })

    return moments


def _detect_reaction(evidence, profile):
    """Detect reaction moments: visual reactions, dialogue-followed-by-reaction.

    Contextual: a close-up is a reaction when it follows a punchline, not merely
    because a face is visible.
    """
    moments = []
    dialogue = _dialogue(evidence)
    visual = _visual_events(evidence)

    # Visual reaction events (close-ups, facecam, expressive faces)
    for v in visual:
        desc = (v.get("description", "") or "").casefold()
        if any(w in desc for w in ("reaction", "close-up", "close up", "facecam", "face cam", "smiling", "laughing", "laugh")):
            moments.append({
                "start": max(0, v["timestamp"] - 0.5),
                "end": v["timestamp"] + 0.5,
                "type": "reaction",
                "base_score": 0.6 + 0.2 * min(v.get("confidence", 0.5), 1.0),
                "evidence_ids": [f"visual_{v['timestamp']}"],
                "reason": "Visual reaction event: reaction shot per punchline_reaction technique.",
                "source": "engineered",
                "technique": "punchline_reaction",
            })

    # Dialogue followed by later dialogue within reaction_delay_s [0.5, 2.0]
    reaction_delay = _technique_param(profile, 2, "reaction_delay_s", [0.5, 2.0])
    max_delay = reaction_delay[1] if isinstance(reaction_delay, list) else 2.0

    for i, seg in enumerate(dialogue):
        for j in range(i + 1, min(i + 4, len(dialogue))):
            later = dialogue[j]
            delay = later["start"] - seg["end"]
            if 0.5 <= delay <= max_delay:
                moments.append({
                    "start": later["start"],
                    "end": later["end"],
                    "type": "reaction",
                    "base_score": 0.6,
                    "evidence_ids": [f"dialogue_{seg['start']}_{seg['end']}", f"dialogue_{later['start']}_{later['end']}"],
                    "reason": f"Dialogue followed by reaction within {int(max_delay)}s: reaction per punchline_reaction.",
                    "source": "engineered",
                    "technique": "punchline_reaction",
                })
                break

    return moments


def _detect_skilled_gameplay(evidence, profile):
    """Detect skilled gameplay moments: sustained high motion.

    Contextual: sustained elevated motion over multiple seconds indicates skilled
    play, not random activity spikes.
    """
    moments = []
    features = _features(evidence)

    high_motion = [f for f in features if f.get("motion", 0) > 0.6]
    if not high_motion:
        return moments

    # Group consecutive high-motion frames (within 1.5s of each other)
    groups = []
    current = [high_motion[0]]
    for f in high_motion[1:]:
        if f["time"] - current[-1]["time"] <= 1.5:
            current.append(f)
        else:
            groups.append(current)
            current = [f]
    groups.append(current)

    for group in groups:
        if len(group) >= 2:  # sustained, not a single spike
            start = group[0]["time"]
            end = group[-1]["time"]
            avg_motion = sum(f.get("motion", 0) for f in group) / len(group)
            moments.append({
                "start": start,
                "end": min(end + 1.0, evidence.get("duration", end + 1.0)),
                "type": "skilled_gameplay",
                "base_score": 0.55 + 0.25 * min(avg_motion, 1.0),
                "evidence_ids": [f"motion_{start}_{end}"],
                "reason": "Sustained high motion: skilled gameplay.",
                "source": "engineered",
                "technique": "transitions",
            })

    return moments


def _detect_narrative_significance(evidence, profile):
    """Detect narrative significance: hook window, structure transitions.

    Contextual: structure transitions (setup -> escalation -> payoff) matter
    narratively, not just because they occur.
    """
    moments = []
    dialogue = _dialogue(evidence)

    # Dialogue-to-dialogue transitions = narrative escalation (storytelling)
    for i, seg in enumerate(dialogue):
        later = dialogue[i + 1] if i + 1 < len(dialogue) else None
        if later and later["start"] - seg["end"] <= 3.0:
            moments.append({
                "start": seg["end"],
                "end": later["start"],
                "type": "narrative_significance",
                "base_score": 0.5,
                "evidence_ids": [f"dialogue_{seg['start']}_{seg['end']}", f"dialogue_{later['start']}_{later['end']}"],
                "reason": "Dialogue transition: narrative escalation per storytelling structure.",
                "source": "engineered",
                "technique": "storytelling",
            })

    return moments


# ---------------------------------------------------------------------------
# Scoring (flexible profile guidance, not rigid rules)
# ---------------------------------------------------------------------------

def _score_moment(moment, editing_mode, profile):
    """Score a moment using flexible profile guidance.

    Base score comes from evidence strength. Profile parameters adjust the
    score as guidance only; the editor may deviate when context warrants.
    """
    base = moment.get("base_score", 0.5)
    score = base

    mode_config = profile.get("editing_modes", {}).get(editing_mode, {})
    cut_rate = mode_config.get("cut_rate_per_min", [3, 6])
    cut_rate_hi = cut_rate[1] if isinstance(cut_rate, list) else 6

    # Hook window boost (storytelling: hook_window_s [0, 5])
    if moment["type"] == "narrative_significance" and moment["start"] <= 5:
        score *= 1.15

    # Mode-based adjustments (guidance, not rules)
    if editing_mode == "frag_montage" and moment["type"] == "skilled_gameplay":
        score *= 1.1
    if editing_mode == "comedy" and moment["type"] in ("setup", "payoff", "reaction"):
        score *= 1.1
    if editing_mode == "cinematic_trailer" and moment["type"] == "payoff":
        score *= 1.1
    if editing_mode == "cinematic_gameplay" and moment["type"] in ("skilled_gameplay", "payoff"):
        score *= 1.05

    # Higher cut rate -> more moments tolerated -> slight boost
    if cut_rate_hi >= 10:
        score *= 1.05

    return min(score, 1.0)


# ---------------------------------------------------------------------------
# Merge, rank, convert
# ---------------------------------------------------------------------------

def _merge_and_rank(moments, max_moments):
    """Merge overlapping moments of the same type, then rank by score."""
    moments.sort(key=lambda m: (m["start"], -m.get("score", 0)))

    merged = []
    for m in moments:
        if merged and m["type"] == merged[-1]["type"] and m["start"] <= merged[-1]["end"]:
            prev = merged[-1]
            if m.get("score", 0) > prev.get("score", 0):
                merged[-1] = {
                    **prev,
                    "end": max(prev["end"], m["end"]),
                    "score": m.get("score", 0),
                    "evidence_ids": list(dict.fromkeys((prev.get("evidence_ids") or []) + (m.get("evidence_ids") or []))),
                }
            else:
                merged[-1]["end"] = max(prev["end"], m["end"])
        else:
            merged.append(dict(m))

    merged.sort(key=lambda m: (-m.get("score", 0), m["start"]))
    return merged[:max_moments]


def moments_to_plan_spans(moments, candidate_start, candidate_end):
    """Convert selected moments to plan spans compatible with plans.validate().

    Source chronology is preserved (moments are sorted by start time). Provenance
    is carried in the span reason.
    """
    spans = []
    ordered = sorted(moments, key=lambda m: m["start"])
    for m in ordered:
        a = max(candidate_start, m["start"])
        b = min(candidate_end, m["end"])
        if b - a < 0.1:
            continue
        spans.append({
            "start": round(a, 3),
            "end": round(b, 3),
            "speed": 1.0,
            "replay": False,
            "freeze": 0.0,
            "zoom": 1.0,
            "reason": f"{m['type']} ({m.get('technique', 'engineered')}, source={m.get('source', 'engineered')}): {m.get('reason', '')}",
        })
    return spans


def build_moment_guidance(profile, editing_mode, selected_technique_ids=None):
    """Build flexible guidance text for moment selection from the creative profile.

    Profile parameters are guidance, not rigid rules.
    """
    if selected_technique_ids is None:
        selected_technique_ids = [t["id"] for t in profile.get("techniques", [])]

    lines = []
    lines.append(f"Moment selection for editing mode: {editing_mode}")
    lines.append("")
    lines.append(
        "Select contextual moments (setup, payoff, reaction, skilled gameplay, "
        "narrative significance) from grounded evidence. Do NOT select based solely "
        "on visual activity or audio intensity. Understand each moment's narrative "
        "role: what it sets up, what it pays off, how it reacts, what skilled play "
        "it shows, and why it matters narratively."
    )
    lines.append("")
    lines.append(
        "Profile parameters are flexible guidance, not rigid rules. Deviate when "
        "narrative or audio context warrants, within safety budgets and guardrails."
    )
    lines.append("")

    techniques = {t["id"]: t for t in profile.get("techniques", [])}
    for tid in selected_technique_ids:
        t = techniques.get(tid)
        if not t:
            continue
        lines.append(f"- {t['name']} ({tid}): {t['description']}")
        for pname, prange in t.get("parameters", {}).items():
            if isinstance(prange, list) and len(prange) == 2:
                lines.append(f"  {pname}: {prange[0]} to {prange[1]} (guidance)")
            else:
                lines.append(f"  {pname}: {prange}")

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
        "Tag each selected moment with its type and source ('engineered' for "
        "deterministic rules, 'learned' for profile-derived, 'ai' for model-selected). "
        "Record the applied technique in each moment's provenance."
    )
    return "\n".join(lines)
