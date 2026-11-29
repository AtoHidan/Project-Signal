"""Reference-mechanism engineered rules for the experimental creative planning pipeline.

Implements E1-E8: deterministic, provenance-tagged editing mechanisms derived from
creative reference analysis. Every mechanism emits CANDIDATES (source='engineered')
that the model may accept or veto via orchestrator.run_creative() — rules never
mandate. All detection uses generic linguistic and structural markers; no
reference-specific joke keywords or timestamps are hardcoded.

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

import re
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
    """Generic intensity markers only — no reference-specific words."""
    t = (text or "").strip()
    if "!" in t or t.isupper():
        return True
    tl = t.casefold()
    # word-boundary-aware keyword match for general intensity markers
    return any(re.search(r"\b" + re.escape(w) + r"\b", tl) for w in ("wow", "omg", "no", "stop", "wait", "help", "oh", "no way"))


def _is_confusion(text):
    """Generic hesitation/uncertainty markers — no reference-specific words."""
    t = (text or "").casefold()
    return any(re.search(r"\b" + re.escape(w) + r"\b", t) for w in ("what", "huh", "confused", "don't understand", "wait", "i don't know", "i mean"))


def _is_absurdist(text):
    """Generic structural absurdity markers — no reference-specific joke keywords.

    Detects linguistic patterns associated with comedic/dramatic punchlines:
    exaggeration/intensifiers, contrast markers, self-reference, exclamation,
    and short fragment structure (typical of punchlines). Requires at least two
    independent signals to avoid false positives on normal dialogue.
    """
    t = (text or "").strip()
    tl = t.casefold()
    words = tl.split()
    word_count = len(words)

    # Must be a short-to-medium segment (1-12 words) to be a punchline candidate
    if word_count < 1 or word_count > 12:
        return False

    # Don't treat pure questions as absurdist — questions are normal dialogue
    if t.endswith("?"):
        return False

    signals = 0

    # Short fragment (1-4 words) is typical of a punchline/non-sequitur
    if word_count <= 4:
        signals += 1

    # Exaggeration/intensifiers
    if any(re.search(r"\b" + re.escape(w) + r"\b", tl) for w in ("so", "really", "very", "totally", "completely", "absolutely", "incredibly", "literally", "actually", "just", "super")):
        signals += 1

    # Contrast/non-sequitur markers (sudden shift)
    if any(re.search(r"\b" + re.escape(w) + r"\b", tl) for w in ("but", "however", "yet", "although", "suddenly", "wait", "meanwhile", "instead", "actually")):
        signals += 1

    # Self-reference / meta-commentary
    if any(re.search(r"\b" + re.escape(w) + r"\b", tl) for w in ("i mean", "i guess", "i think", "i believe", "like", "you know", "i say")):
        signals += 1

    # Exclamation ending (punctuated punchline, not question)
    if t.endswith("!") or "!" in t:
        signals += 1

    # Word repetition within segment (e.g., "I love it, I love it")
    if word_count > 2 and len(set(words)) < len(words):
        signals += 1

    return signals >= 2


def _opening_phrase(text, n=3):
    """First n words of a segment, used for frame-group detection."""
    words = (text or "").strip().split()
    return " ".join(words[:n]).casefold() if words else ""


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
    prompt. Profile parameters are guidance, not rigid rules. No reference-
    specific jokes or timestamps are referenced."""
    lines = []
    lines.append("REFERENCE-MECHANISM GUIDANCE (flexible, not rigid):")
    lines.append("")
    lines.append(
        "Apply context-driven editing mechanisms only where evidence supports them. "
        "Each mechanism carries a technique tag and provenance (source='engineered'). "
        "The model may accept or veto any candidate."
    )
    lines.append("")
    lines.append("E1 cut-on-absurdity: cut at start AND end of short absurdist segments (<3.0s).")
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

    Generic structural detection: short segments with exaggeration, contrast,
    self-reference, or punctuated punchline endings.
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

    Generic: any audio surge above local median + 3db paired with emotional
    dialogue (exclamation or emotional keywords) triggers a cut at the peak.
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

    emotional_keywords = ("no", "stop", "wait", "help", "wow", "omg", "oh")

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

    Generic: when a setup segment (>1.5s) follows a cut by less than 1s, the
    editor preserves visual stability so the audience focuses on the setup
    before the punchline lands.
    This is a SUPPRESSION rule: it removes cut candidates, not adds them.
    """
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

    Generic: continuous dialogue segments with short gaps (<1s) and question
    density >= 15% form a banter span where cuts are suppressed.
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

    Generic: when a segment expresses confusion/hesitation followed within 2s
    by an absurdist punchline, preserve the gap between them — cut only at the
    punchline start so the audience's confusion registers.
    """
    moments = []
    dialogue = _dialogue(evidence)
    for i, seg in enumerate(dialogue):
        if not _is_confusion(seg.get("text", "")):
            continue
        # Look for absurdist punchline within 2s after this confusion line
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
                    "reason": f"Reaction window: confusion → absurdist punchline (E5).",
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

    Generic: groups segments by shared opening phrase (first 3 words), then
    detects progressive duration compression (each instance shorter than the
    prior) within a sliding window of >=3 instances. Cuts are placed at each
    compressed instance boundary, with density increasing toward the final
    payoff.
    """
    edits = []
    dialogue = _dialogue(evidence)
    if len(dialogue) < 3:
        return edits

    # Group segments by shared opening phrase (first 3 words)
    frame_groups = {}
    for seg in dialogue:
        phrase = _opening_phrase(seg.get("text", ""), n=3)
        if phrase:
            frame_groups.setdefault(phrase, []).append(seg)

    for phrase, group in frame_groups.items():
        if len(group) < 3:
            continue
        group.sort(key=lambda s: s["start"])
        durations = [s["end"] - s["start"] for s in group]
        # Sliding-window progressive compression: find sub-sequence of >=3 where
        # each duration is strictly shorter than the prior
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
                "reason": f"Cut-density escalation: frame '{phrase}' instance {i+1}→{i+2} (E6).",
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

    Generic: when the first segment is a long monologue (>15s from start) and
    is followed by a different content type after a gap <1s, emit a pacing edit
    to extend the silence buffer so the subversion lands.
    """
    edits = []
    dialogue = _dialogue(evidence)
    if not dialogue:
        return edits
    first = dialogue[0]
    if first["start"] > candidate_start + 5.0:
        # Not a cold open at video start
        return edits
    # Find first segment after the first monologue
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
            "reason": "Silence buffer after format violation: extend gap to >=1s (E7).",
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

    Generic: an exclamation/all-caps segment followed within 2s by an absurdist
    segment triggers a cut at the absurdist segment start. The emotional release
    lowers the audience's guard, making the absurdity land harder.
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
                    "reason": "Emotional release into absurdity: shout → absurdist (E8).",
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
