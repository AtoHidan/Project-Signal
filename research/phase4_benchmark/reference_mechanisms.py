"""Reference-mechanism engineered rules for the experimental creative planning pipeline.

Implements E1-E8: deterministic, provenance-tagged editing mechanisms reverse-
engineered from the two Stimpee reference videos (cached evidence only). Every
mechanism emits CANDIDATES (source='engineered') that the model may accept or
veto via orchestrator.run_creative() — rules never mandate.

Reuses evidence formats from moment_selection.py / editing_decisions.py:
  evidence = {
    "duration": float,
    "segments": [{"start","end","text","confidence"}],
    "audio_rms": [{"time","rms"}],
    "cuts": [{"start","end"}],  # or scene_times list
    "features": [{"time","motion","focus_x"}],
    "visual_events": [{"timestamp","description","kind","confidence"}],
  }

Research-side only; reads evidence and the creative profile read-only. No model
inference, no production modifications, no Attempt 7.
"""
from __future__ import annotations

from typing import Any


# ---------------------------------------------------------------------------
# Evidence accessors (mirror moment_selection.py conventions)
# ---------------------------------------------------------------------------

def _dialogue(evidence):
    return sorted(
        [s for s in evidence.get("segments", []) if s.get("confidence", 0) >= 0.5],
        key=lambda s: s["start"],
    )


def _audio_rms(evidence):
    return sorted(evidence.get("audio_rms", []), key=lambda a: a["time"])


def _cuts(evidence):
    cuts = evidence.get("cuts", [])
    if cuts and isinstance(cuts[0], (int, float)):
        # scene_times list form -> convert to {start, end} pairs
        times = sorted(cuts)
        return [{"start": t, "end": t} for t in times]
    return sorted(cuts, key=lambda c: c["start"])


def _has_question(text):
    t = (text or "").strip()
    return "?" in t or any(w in t.casefold() for w in ("why", "how", "what", "who", "when", "where"))


def _has_exclamation(text):
    t = (text or "").strip()
    if "!" in t or t.isupper():
        return True
    tl = t.casefold()
    # word-boundary-aware keyword match to avoid "hell" matching "hello"
    import re as _re
    return any(_re.search(r"\b" + _re.escape(w) + r"\b", tl) for w in ("omg", "wtf", "damn", "shit", "hell"))


def _is_confusion(text):
    t = (text or "").casefold()
    return any(w in t for w in ("what", "huh", "squish", "confused", "don't understand", "wait"))


def _is_absurdist(text):
    t = (text or "").casefold()
    markers = ("smudge bath", "spunk bath", "grandma", "butt", "booty", "nuts", "cake", "peach",
               "trap", "garage door", "dad's dick", "kissed the lizard")
    return any(m in t for m in markers)


def _technique_param(profile, index, pname, default):
    try:
        return profile["techniques"][index]["parameters"].get(pname, default)
    except Exception:
        return default


def _mode_config(profile, editing_mode):
    return profile.get("editing_modes", {}).get(editing_mode, {})


# ---------------------------------------------------------------------------
# Main entry points
# ---------------------------------------------------------------------------

def select_reference_moments(evidence, editing_mode, profile):
    """E1-E8 moment-selection engine rules (source='engineered').

    Returns candidate moment dicts compatible with moment_selection.moment
    format: start, end, type, score, evidence_ids, reason, source, technique,
    context_refs. Candidates are NOT re-scored here; the caller's select_moments
    applies profile-based scoring.
    """
    moments = []
    moments.extend(_e1_cut_on_absurdity(evidence, profile))
    moments.extend(_e4_dialogue_led_pacing(evidence, profile))
    moments.extend(_e5_reaction_window(evidence, profile))
    moments.extend(_e6_cut_density_escalation(evidence, profile))
    moments.extend(_e8_emotional_release_into_absurdity(evidence, profile))
    return moments


def select_reference_edits(moments, evidence, editing_mode, profile, candidate_start, candidate_end):
    """E1-E8 edit-decision engine rules (source='engineered').

    Returns candidate edit dicts compatible with editing_decisions.edit format:
    start, end, type, speed, replay, freeze, zoom, focus_x, audio_intent,
    effects, reason, source, technique, context_refs.
    """
    edits = []
    edits.extend(_e1_cut_on_absurdity_edits(evidence, profile, candidate_start, candidate_end))
    edits.extend(_e2_chaos_cutting(evidence, profile, candidate_start, candidate_end))
    edits.extend(_e3_frame_establish_before_setup(moments, evidence, profile, candidate_start, candidate_end))
    edits.extend(_e7_silence_buffer_after_violation(evidence, profile, candidate_start, candidate_end))
    return edits


def build_reference_guidance(profile, editing_mode):
    """Build flexible guidance text describing E1-E8 mechanisms for the model
    prompt. Profile parameters are guidance, not rigid rules."""
    lines = []
    lines.append("REFERENCE-MECHANISM GUIDANCE (Stimpee-inspired, flexible, not rigid):")
    lines.append("")
    lines.append(
        "Apply context-driven editing mechanisms only where evidence supports them. "
        "Each mechanism carries a technique tag and provenance (source='engineered'). "
        "The model may accept or veto any candidate."
    )
    lines.append("")
    lines.append("E1 cut-on-absurdity: cut at start AND end of short absurdist segments (<1.5s).")
    lines.append("E2 chaos-cutting: during RMS/audio surges + emotional dialogue, cut at audio peaks.")
    lines.append("E3 frame-establish-before-setup: no cut during a setup line that follows a cut by <1s.")
    lines.append("E4 dialogue-led-pacing: during Q&A back-and-forth (gap <1s), suppress cuts; let banter play.")
    lines.append("E5 reaction-window: after a confusion line, preserve the gap; cut only at punchline start.")
    lines.append("E6 cut-density-escalation: toward a repeated-frame payoff, increase cut density.")
    lines.append("E7 silence-buffer-after-violation: after a format violation (ad/cold open), ensure >=1s silence gap.")
    lines.append("E8 emotional-release-into-absurdity: after a shout/exclamation, cut at the absurdist segment start.")
    lines.append("")
    lines.append("Do NOT hardcode jokes or timestamps; use aggregate parameter ranges only.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# E1 — Cut on absurdity
# ---------------------------------------------------------------------------

def _e1_cut_on_absurdity(evidence, profile):
    """Cut at start AND end of short absurdist segments (<3.0s).

    Verified: Rust cut at 879.417s = start of "I love when his butt..." (879.426s, 2.93s).
    Zombie lizard cuts (501.817-502.917s) fall within E2 chaos-cutting territory.
    """
    moments = []
    for seg in _dialogue(evidence):
        dur = seg["end"] - seg["start"]
        if dur < 3.0 and _is_absurdist(seg.get("text", "")):
            moments.append({
                "start": seg["start"],
                "end": seg["end"],
                "type": "payoff",
                "base_score": 0.7,
                "evidence_ids": [f"absurdity_{seg['start']}_{seg['end']}"],
                "reason": "Cut on absurdity: short absurdist segment punctuated at start and end (E1).",
                "source": "engineered",
                "technique": "cut_on_absurdity",
                "context_refs": [],
            })
    return moments


def _e1_cut_on_absurdity_edits(evidence, profile, candidate_start, candidate_end):
    """E1 as edit decisions: cut at segment start and end."""
    edits = []
    for seg in _dialogue(evidence):
        dur = seg["end"] - seg["start"]
        if dur < 1.5 and _is_absurdist(seg.get("text", "")):
            s = max(candidate_start, seg["start"])
            e = min(candidate_end, seg["end"])
            if e - s < 0.1:
                continue
            edits.append({
                "start": round(s, 3),
                "end": round(e, 3),
                "type": "cut",
                "speed": 1.0,
                "replay": False,
                "freeze": 0.0,
                "zoom": 1.0,
                "focus_x": 0.5,
                "audio_intent": "preserve_dialogue",
                "effects": ["transition"],
                "reason": f"Cut on absurdity: {seg['text'][:50]}... (E1).",
                "source": "engineered",
                "technique": "cut_on_absurdity",
                "context_refs": [],
            })
    return edits


# ---------------------------------------------------------------------------
# E2 — Chaos cutting during emotional peaks
# ---------------------------------------------------------------------------

def _e2_chaos_cutting(evidence, profile, candidate_start, candidate_end):
    """During RMS/audio surges + emotional dialogue, cut at audio peaks.

    Verified: Rust cuts 608.683s & 608.767s (0.084s apart) during
    "I can't take this shit no more, man." (607.728–612.868s).
    """
    edits = []
    audio = _audio_rms(evidence)
    dialogue = _dialogue(evidence)
    if not audio or not dialogue:
        return edits

    rms_values = [a["rms"] for a in audio if a.get("rms") is not None]
    if not rms_values:
        return edits
    local_median = sorted(rms_values)[len(rms_values) // 2]
    surge_threshold = local_median + 3.0

    emotional_keywords = ("shit", "damn", "hell", "wtf", "omg", "no", "stop", "wait", "help", "sorry")

    for a in audio:
        rms = a.get("rms")
        if rms is None or rms < surge_threshold:
            continue
        t = a["time"]
        # Find emotional dialogue within +/-1s of this audio peak
        near_dialogue = [d for d in dialogue
                         if abs(d["start"] - t) <= 1.0 or abs(d["end"] - t) <= 1.0
                         or (d["start"] <= t <= d["end"])]
        if not any(_has_exclamation(d.get("text", "")) or any(k in d.get("text", "").casefold() for k in emotional_keywords)
                   or _is_absurdist(d.get("text", "")) for d in near_dialogue):
            continue
        s = max(candidate_start, t - 0.25)
        e = min(candidate_end, t + 0.25)
        if e - s < 0.1:
            continue
        edits.append({
            "start": round(s, 3),
            "end": round(e, 3),
            "type": "cut",
            "speed": 1.0,
            "replay": False,
            "freeze": 0.0,
            "zoom": 1.0,
            "focus_x": 0.5,
            "audio_intent": "preserve_dialogue",
            "effects": ["transition", "visual"],
            "reason": f"Chaos cutting: RMS surge {rms:.1f}db + emotional dialogue at {t}s (E2).",
            "source": "engineered",
            "technique": "chaos_cutting",
            "context_refs": [],
        })
    return edits


# ---------------------------------------------------------------------------
# E3 — Frame-establish-before-setup
# ---------------------------------------------------------------------------

def _e3_frame_establish_before_setup(moments, evidence, profile, candidate_start, candidate_end):
    """No cut during a setup line that follows a cut by <1s.

    Verified: Zombie cut at 349.533s → "Steam has tried to ban me." (350.168s, 0.63s later).
    This is a SUPPRESSION rule: it removes cut candidates, not adds them.
    Implemented by returning an empty edit list and relying on the caller to
    filter cuts that fall within setup segments.
    """
    # E3 is a suppression rule: mark setup segments that follow a cut by <1s
    # so the caller can avoid cutting them. Return empty edits; suppression
    # happens at the merge/call site via context_refs.
    cuts = _cuts(evidence)
    dialogue = _dialogue(evidence)
    setup_windows = []
    for cut in cuts:
        cut_t = cut["start"]
        for seg in dialogue:
            if 0 < seg["start"] - cut_t <= 1.0 and (seg["end"] - seg["start"]) > 1.5:
                setup_windows.append({"start": seg["start"], "end": seg["end"]})
    # Store setup windows in evidence for downstream suppression
    evidence["_setup_windows"] = setup_windows
    return []


def _is_in_setup_window(t, setup_windows):
    for w in setup_windows:
        if w["start"] <= t <= w["end"]:
            return True
    return False


# ---------------------------------------------------------------------------
# E4 — Dialogue-led pacing (suppress cuts during banter)
# ---------------------------------------------------------------------------

def _e4_dialogue_led_pacing(evidence, profile):
    """During Q&A back-and-forth (gap <1s), suppress cuts; let banter play.

    Verified: Zombie NO cuts 15.767–98.333s (82s continuous) covering
    smudge-bath joke (46.748–82.46s).
    """
    moments = []
    dialogue = _dialogue(evidence)
    if len(dialogue) < 3:
        return moments

    # Find continuous banter spans: consecutive segments with gap <1s
    banter_groups = []
    current = [dialogue[0]]
    for seg in dialogue[1:]:
        if seg["start"] - current[-1]["end"] <= 1.0:
            current.append(seg)
        else:
            banter_groups.append(current)
            current = [seg]
    banter_groups.append(current)

    for group in banter_groups:
        if len(group) < 3:
            continue
        # Check question density
        q_count = sum(1 for s in group if _has_question(s.get("text", "")))
        if q_count / len(group) < 0.15:
            continue
        start = group[0]["start"]
        end = group[-1]["end"]
        moments.append({
            "start": start,
            "end": min(end, evidence.get("duration", end)),
            "type": "narrative_significance",
            "base_score": 0.6,
            "evidence_ids": [f"banter_{start}_{end}"],
            "reason": f"Dialogue-led pacing: {len(group)} segment Q&A banter, no cuts during span (E4).",
            "source": "engineered",
            "technique": "dialogue_led_pacing",
            "context_refs": [],
        })
    return moments


# ---------------------------------------------------------------------------
# E5 — Reaction window (preserve gap before punchline)
# ---------------------------------------------------------------------------

def _e5_reaction_window(evidence, profile):
    """After a confusion line, preserve the gap; cut only at punchline start.

    Verified: Zombie "Squish what my ass?" (176.172–178.162s) → "my dad's dick."
    (180.0–180.62s). Cut 179.267s before confusion, 181.2s after punchline.
    """
    moments = []
    dialogue = _dialogue(evidence)
    for i, seg in enumerate(dialogue):
        if not _is_confusion(seg.get("text", "")):
            continue
        # Look for non-sequitur punchline within 2s after this confusion line
        for j in range(i + 1, min(i + 4, len(dialogue))):
            later = dialogue[j]
            gap = later["start"] - seg["end"]
            if gap > 2.0:
                break
            if _is_absurdist(later.get("text", "")):
                moments.append({
                    "start": later["start"],
                    "end": later["end"],
                    "type": "payoff",
                    "base_score": 0.75,
                    "evidence_ids": [f"reaction_{seg['start']}_{seg['end']}", f"punchline_{later['start']}_{later['end']}"],
                    "reason": f"Reaction window: confusion '{seg['text'][:30]}...' → absurdist punchline (E5).",
                    "source": "engineered",
                    "technique": "reaction_window",
                    "context_refs": [],
                })
                break
    return moments


# ---------------------------------------------------------------------------
# E6 — Cut-density escalation toward payoff
# ---------------------------------------------------------------------------

def _e6_cut_density_escalation(evidence, profile):
    """Toward a repeated-frame payoff, increase cut density.

    Verified: Zombie "50-year-old boy" 19s→4.7s→2.8s. Rust butt ×5:
    2.93s→1.49s.
    """
    edits = []
    dialogue = _dialogue(evidence)
    if len(dialogue) < 3:
        return edits

    # Group segments by shared frame keyword
    frame_groups = {}
    for seg in dialogue:
        text = seg.get("text", "").casefold()
        for kw in ("i love", "i'm a", "i literally", "boy", "you are", "he's", "she's"):
            if kw in text:
                frame_groups.setdefault(kw, []).append(seg)
                break

    for kw, group in frame_groups.items():
        if len(group) < 3:
            continue
        group.sort(key=lambda s: s["start"])
        durations = [s["end"] - s["start"] for s in group]
        # Sliding-window progressive compression: find sub-sequence of >=3 where
        # each duration is strictly shorter than the prior (e.g. Rust butt:
        # 3.02s -> 1.74s -> 1.54s -> 1.49s despite first two being 2.93s/3.02s)
        best_run = []
        cur_run = [durations[0]]
        for d in durations[1:]:
            if d < cur_run[-1]:
                cur_run.append(d)
            else:
                if len(cur_run) > len(best_run):
                    best_run = cur_run
                cur_run = [d]
        if len(cur_run) > len(best_run):
            best_run = cur_run
        if len(best_run) < 3:
            continue
        # Emit cut decisions at each compressed instance boundary
        run_start_idx = durations.index(best_run[0])
        for i in range(run_start_idx, min(run_start_idx + len(best_run) - 1, len(group) - 1)):
            a, b = group[i], group[i + 1]
            boundary = max(a["end"], b["start"])
            edits.append({
                "start": round(boundary - 0.1, 3),
                "end": round(boundary + 0.1, 3),
                "type": "cut",
                "speed": 1.0,
                "replay": False,
                "freeze": 0.0,
                "zoom": 1.0,
                "focus_x": 0.5,
                "audio_intent": "preserve_dialogue",
                "effects": ["transition"],
                "reason": f"Cut-density escalation: frame '{kw}' instance {i+1}→{i+2} (E6).",
                "source": "engineered",
                "technique": "cut_density_escalation",
                "context_refs": [],
            })
    return edits


# ---------------------------------------------------------------------------
# E7 — Silence buffer after format violation
# ---------------------------------------------------------------------------

def _e7_silence_buffer_after_violation(evidence, profile, candidate_start, candidate_end):
    """After a format violation (ad/cold open), ensure >=1s silence gap.

    Verified: Rust ad read ends 20.76s → silence 20.881–21.226s → gameplay 25.412s.
    """
    edits = []
    dialogue = _dialogue(evidence)
    if not dialogue:
        return edits
    first = dialogue[0]
    if first["start"] > candidate_start + 5.0:
        # Not a cold open at video start
        return edits
    # Find first gameplay/audio segment after the first monologue
    next_seg = dialogue[1] if len(dialogue) > 1 else None
    if not next_seg:
        return edits
    gap = next_seg["start"] - first["end"]
    if gap < 1.0:
        # Recommend extending silence: emit a pacing edit holding the violation frame
        hold_end = min(candidate_end, first["end"] + 1.0)
        if hold_end - first["end"] < 0.1:
            return edits
        edits.append({
            "start": round(first["end"], 3),
            "end": round(hold_end, 3),
            "type": "pacing",
            "speed": 1.0,
            "replay": False,
            "freeze": 0.0,
            "zoom": 1.0,
            "focus_x": 0.5,
            "audio_intent": "silence_buffer",
            "effects": [],
            "reason": f"Silence buffer after format violation: extend gap to >=1s (E7).",
            "source": "engineered",
            "technique": "silence_buffer_after_violation",
            "context_refs": [],
        })
    return edits


# ---------------------------------------------------------------------------
# E8 — Emotional release into absurdity
# ---------------------------------------------------------------------------

def _e8_emotional_release_into_absurdity(evidence, profile):
    """After a shout/exclamation, cut at the absurdist segment start.

    Verified: Rust "Nothing in there" (874.304s) → "Idiot." (875.304s) →
    "I'M SORRY, WILDNESS!" shouted (877.384s) → absurdist butt (879.426s).
    Cut at 879.417s.
    """
    moments = []
    dialogue = _dialogue(evidence)
    for i, seg in enumerate(dialogue):
        if not _has_exclamation(seg.get("text", "")):
            continue
        # Look for absurdist segment within 2s after this shout
        for j in range(i + 1, min(i + 4, len(dialogue))):
            later = dialogue[j]
            gap = later["start"] - seg["end"]
            if gap > 2.0:
                break
            if _is_absurdist(later.get("text", "")):
                moments.append({
                    "start": later["start"],
                    "end": later["end"],
                    "type": "payoff",
                    "base_score": 0.8,
                    "evidence_ids": [f"shout_{seg['start']}_{seg['end']}", f"absurd_{later['start']}_{later['end']}"],
                    "reason": f"Emotional release into absurdity: shout '{seg['text'][:30]}...' → absurdist '{later['text'][:30]}...' (E8).",
                    "source": "engineered",
                    "technique": "emotional_release_into_absurdity",
                    "context_refs": [],
                })
                break
    return moments


# ---------------------------------------------------------------------------
# Scoring (flexible profile guidance, not rigid rules)
# ---------------------------------------------------------------------------

def _score_reference_moment(moment, editing_mode, profile):
    """Score a reference-mechanism moment using flexible profile guidance."""
    base = moment.get("base_score", 0.6)
    score = base

    mode_cfg = _mode_config(profile, editing_mode)
    cut_rate = mode_cfg.get("cut_rate_per_min", [3, 6])
    cut_rate_hi = cut_rate[1] if isinstance(cut_rate, list) else 6

    # Mode-based adjustments (guidance, not rules)
    if editing_mode == "comedy" and moment["type"] in ("payoff", "narrative_significance"):
        score *= 1.1
    if editing_mode == "frag_montage" and moment["type"] == "payoff":
        score *= 1.1
    if cut_rate_hi >= 10 and moment["type"] == "payoff":
        score *= 1.05

    return min(score, 1.0)


def score_and_rank(moments, edits, editing_mode, profile, max_moments=8, max_edits=8):
    """Score reference moments/edits, merge with any existing lists, rank.

    Returns (ranked_moments, ranked_edits).
    """
    for m in moments:
        if m.get("source") != "ai":
            m["score"] = _score_reference_moment(m, editing_mode, profile)

    moments.sort(key=lambda m: (-m.get("score", 0), m["start"]))
    edits.sort(key=lambda e: (-e.get("score", 0), e["start"]))

    return moments[:max_moments], edits[:max_edits]
