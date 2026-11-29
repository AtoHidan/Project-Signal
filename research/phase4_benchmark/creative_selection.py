"""Cutpoint-adapted engineered rules for SIGNAL's creative planning pipeline.

Deterministic, provenance-tagged editing mechanisms adapted from Cutpoint
(FerventOrange/cutpoint, MIT license, upstream commit 32b96d85ab3fd4f37c00de25dd423063f48b67ca,
main branch). Every mechanism emits CANDIDATES (source='engineered') that the model
may accept or veto via orchestrator.run_creative() -- rules never mandate.

Profile parameters are flexible guidance, not rigid rules (per
signal.creative_profile/v1 parameter_policy).

Research-side only; reads evidence and the creative profile read-only. No model
inference, no production modifications, no Attempt 7.
"""
from __future__ import annotations

import math
import re as _re
from typing import Any

DT = 0.1  # analysis grid step (s), matches ebur128's 10 Hz momentary output


# ---------------------------------------------------------------------------
# Evidence accessors (mirror moment_selection.py / editing_decisions.py conventions)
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
        times = sorted(cuts)
        return [{"start": t, "end": t} for t in times]
    return sorted(cuts, key=lambda c: c["start"])


def _features(evidence):
    return sorted(evidence.get("features", []), key=lambda f: f["time"])


def _visual_events(evidence):
    return sorted(evidence.get("visual_events", []), key=lambda v: v["timestamp"])


# ---------------------------------------------------------------------------
# Linguistic detectors (generic; no reference-specific joke keywords)
# ---------------------------------------------------------------------------

def _has_question(text):
    t = (text or "").strip()
    return "?" in t or any(w in t.casefold() for w in ("why", "how", "what", "who", "when", "where"))


def _has_exclamation(text):
    t = (text or "").strip()
    if "!" in t or t.isupper():
        return True
    tl = t.casefold()
    return any(_re.search(r"\b" + _re.escape(w) + r"\b", tl) for w in ("wow", "omg", "no", "stop", "wait", "help", "oh", "no way"))


def _is_confusion(text):
    t = (text or "").casefold()
    return any(_re.search(r"\b" + _re.escape(w) + r"\b", t) for w in ("what", "huh", "confused", "don't understand", "wait", "i don't know", "i mean"))


def _is_absurdist(text):
    """Generic structural absurdity markers -- no reference-specific joke keywords.

    Detects linguistic patterns associated with comedic/dramatic punchlines:
    exaggeration/intensifiers, contrast markers, self-reference, exclamation,
    and short fragment structure (typical of punchlines). Requires at least two
    independent signals to avoid false positives on normal dialogue.
    """
    t = (text or "").strip()
    tl = t.casefold()
    words = tl.split()
    word_count = len(words)
    if word_count < 1 or word_count > 12:
        return False
    if t.endswith("?"):
        return False
    signals = 0
    if word_count <= 4:
        signals += 1
    if any(_re.search(r"\b" + _re.escape(w) + r"\b", tl) for w in ("so", "really", "very", "totally", "completely", "absolutely", "incredibly", "literally", "actually", "just", "super")):
        signals += 1
    if any(_re.search(r"\b" + _re.escape(w) + r"\b", tl) for w in ("but", "however", "yet", "although", "suddenly", "wait", "meanwhile", "instead", "actually")):
        signals += 1
    if any(_re.search(r"\b" + _re.escape(w) + r"\b", tl) for w in ("i mean", "i guess", "i think", "i believe", "like", "you know", "i say")):
        signals += 1
    if t.endswith("!") or "!" in t:
        signals += 1
    if word_count > 2 and len(set(words)) < len(words):
        signals += 1
    return signals >= 2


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

def select_moments(evidence, editing_mode, profile, max_moments=8, model_selected=None):
    """Cutpoint-adapted moment selection (source='engineered').

    Combines E1-E8 deterministic techniques:
    E1 cut-on-absurdity, E2 chaos-cutting, E4 dialogue-led pacing,
    E5 reaction-window, E6 cut-density-escalation, E8 emotional-release.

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


def select_edits(moments, evidence, editing_mode, profile, candidate_start, candidate_end,
                 max_edits=8, model_selected=None):
    """Cutpoint-adapted editing decisions (source='engineered').

    Combines E1-E3, E7 deterministic techniques:
    E1 cut-on-absurdity, E2 chaos-cutting, E3 frame-establish-before-setup
    (suppression), E7 silence-buffer-after-violation.

    Returns candidate edit dicts compatible with editing_decisions format:
    start, end, type, speed, replay, freeze, zoom, focus_x, audio_intent,
    effects, reason, source, technique, context_refs.
    """
    edits = []
    edits.extend(_e1_cut_on_absurdity_edits(evidence, profile, candidate_start, candidate_end))
    edits.extend(_e2_chaos_cutting(evidence, profile, candidate_start, candidate_end))
    edits.extend(_e6_cut_density_escalation(evidence, profile))
    edits.extend(_e7_silence_buffer_after_violation(evidence, profile, candidate_start, candidate_end))
    return edits


def build_guidance(profile, editing_mode):
    """Build flexible guidance text describing Cutpoint-adapted mechanisms for
    the model prompt. Profile parameters are guidance, not rigid rules."""
    lines = []
    lines.append("CUTPOINT-INSPIRED ENGINEERED GUIDANCE (flexible, not rigid):")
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
# E1 -- Cut on absurdity (Cutpoint-style: short absurdist segments)
# ---------------------------------------------------------------------------

def _e1_cut_on_absurdity(evidence, profile):
    """Cut at start AND end of short absurdist segments (<3.0s).

    Generic structural detection: exaggeration, contrast, self-reference,
    exclamation, short fragment structure.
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
# E2 -- Chaos cutting during emotional peaks
# ---------------------------------------------------------------------------

def _e2_chaos_cutting(evidence, profile, candidate_start, candidate_end):
    """During RMS/audio surges + emotional dialogue, cut at audio peaks."""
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
# E3 -- Frame-establish-before-setup (suppression rule)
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
    evidence["_setup_windows"] = setup_windows
    return []


def _is_in_setup_window(t, setup_windows):
    for w in setup_windows:
        if w["start"] <= t <= w["end"]:
            return True
    return False


# ---------------------------------------------------------------------------
# E4 -- Dialogue-led pacing (suppress cuts during banter)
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
# E5 -- Reaction window (preserve gap before punchline)
# ---------------------------------------------------------------------------

def _e5_reaction_window(evidence, profile):
    """After a confusion line, preserve the gap; cut only at punchline start.

    Generic: when a segment expresses confusion/hesitation followed within 2s
    by an absurdist punchline, preserve the gap between them -- cut only at
    the punchline start so the audience's confusion registers.
    """
    moments = []
    dialogue = _dialogue(evidence)
    for i, seg in enumerate(dialogue):
        if not _is_confusion(seg.get("text", "")):
            continue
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
                    "reason": f"Reaction window: confusion -> absurdist punchline (E5).",
                    "source": "engineered",
                    "technique": "reaction_window",
                    "context_refs": [],
                })
                break
    return moments


# ---------------------------------------------------------------------------
# E6 -- Cut-density escalation toward payoff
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

    frame_groups = {}
    for seg in dialogue:
        phrase = " ".join((seg.get("text", "").strip().split()[:3])).casefold()
        if phrase:
            frame_groups.setdefault(phrase, []).append(seg)

    for phrase, group in frame_groups.items():
        if len(group) < 3:
            continue
        group.sort(key=lambda s: s["start"])
        durations = [s["end"] - s["start"] for s in group]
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
                "reason": f"Cut-density escalation: frame '{phrase}' instance {i+1}->{i+2} (E6).",
                "source": "engineered",
                "technique": "cut_density_escalation",
                "context_refs": [],
            })
    return edits


# ---------------------------------------------------------------------------
# E7 -- Silence buffer after format violation
# ---------------------------------------------------------------------------

def _e7_silence_buffer_after_violation(evidence, profile, candidate_start, candidate_end):
    """After a format violation (ad/cold open), ensure >=1s silence gap.

    Generic: when the first segment is a long monologue (>15s from start) and
    is followed by a different content type after a gap <1s, emit a pacing edit
    holding the violation frame so the subversion lands.
    """
    edits = []
    dialogue = _dialogue(evidence)
    if not dialogue:
        return edits
    first = dialogue[0]
    if first["start"] > candidate_start + 5.0:
        return edits
    next_seg = dialogue[1] if len(dialogue) > 1 else None
    if not next_seg:
        return edits
    gap = next_seg["start"] - first["end"]
    if gap < 1.0:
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
# E8 -- Emotional release into absurdity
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
                    "reason": f"Emotional release into absurdity: shout -> absurdist (E8).",
                    "source": "engineered",
                    "technique": "emotional_release_into_absurdity",
                    "context_refs": [],
                })
                break
    return moments


# ---------------------------------------------------------------------------
# Cutpoint-style feature grid building (0.1s grid)
# ---------------------------------------------------------------------------

def build_feature_grids(evidence, profile, editing_mode):
    """Build feature grids on a 0.1s grid from evidence, like Cutpoint's
    part_signals().

    Returns a dict of grid name -> list of float (0-1 each), plus
    dialogue segments and audio RMS for downstream use.
    """
    dialogue = _dialogue(evidence)
    audio = _audio_rms(evidence)
    duration = evidence.get("duration", 0.0)
    n = max(1, int(duration / DT) + 1)

    # Build word list for continuity
    words = []
    for seg in dialogue:
        text = seg.get("text", "")
        if not text:
            continue
        start = seg["start"]
        end = seg["end"]
        words_list = text.split()
        if not words_list:
            continue
        dur = end - start
        per_word = dur / len(words_list)
        for i, w in enumerate(words_list):
            words.append({
                "start": start + i * per_word,
                "end": start + (i + 1) * per_word,
                "word": w,
            })

    # Loudness grid from audio RMS (robust z-score, Cutpoint style)
    rms_values = [a.get("rms") for a in audio if a.get("rms") is not None]
    if rms_values:
        med = sorted(rms_values)[len(rms_values) // 2]
        mad = sorted(abs(v - med) for v in rms_values)[len(rms_values) // 2] * 1.4826 + 1.0
        loudness_grid_full = [0.0] * n
        for a in audio:
            i = int(a["time"] / DT)
            if 0 <= i < n:
                loudness_grid_full[i] = min(
                    1.0, max(0.0, (a.get("rms", med) - med) / max(mad, 1.0) / 4.0)
                )
    else:
        loudness_grid_full = [0.0] * n

    # Speech grid from transcript keywords
    kw_hits = []
    for seg in dialogue:
        text = seg.get("text", "")
        if _has_question(text) or _has_exclamation(text):
            kw_hits.append((seg["start"], 0.8, "keyword"))
    speech_grid = keyword_signal(n, kw_hits, cap=1.0)

    # Laughter grid from audio events (audio_rms surges as proxy)
    laughter_grid = [0.0] * n
    for a in audio:
        if a.get("rms", 0) > 0.4:  # loud audio as laugh proxy
            i = int(a["time"] / DT)
            if 0 <= i < n:
                laughter_grid[i] = max(laughter_grid[i], 0.8)

    # Scene grid from visual events or cuts
    scene_grid = [0.0] * n
    cuts = _cuts(evidence)
    for c in cuts:
        i = int(c["start"] / DT)
        if 0 <= i < n:
            scene_grid[i] = max(scene_grid[i], 0.7)
    visual = _visual_events(evidence)
    for v in visual:
        i = int(v["timestamp"] / DT)
        if 0 <= i < n:
            scene_grid[i] = max(scene_grid[i], 0.5)

    # Continuity grid from transcript words (fraction of window covered by speech)
    continuity_grid = continuity_signal(n, words)

    return {
        "loudness": loudness_grid_full,
        "speech": speech_grid,
        "laughter": laughter_grid,
        "scene": scene_grid,
        "continuity": continuity_grid,
    }


def combine_grids(grids: dict[str, list[float]], weights: dict[str, float]) -> list[float]:
    """Weighted sum of grids, like Cutpoint's features.combine()."""
    if not grids:
        return []
    n = len(next(iter(grids.values())))
    total_weight = sum(weights.values()) or 1.0
    result = [0.0] * n
    for name, grid in grids.items():
        w = weights.get(name, 0.0)
        if w == 0:
            continue
        for i in range(n):
            result[i] += w * grid[i]
    return [v / total_weight for v in result]


# ---------------------------------------------------------------------------
# Cutpoint-style scoring
# ---------------------------------------------------------------------------

def to_score(peak: float, weights: dict[str, float], avail: frozenset[str] | None) -> float:
    """Score a peak moment (0-100), like Cutpoint's features.to_score()."""
    divisor = sum(w for k, w in weights.items() if avail is None or k in avail) or 1.0
    return min(100.0, peak / divisor * 100.0)


def _get_style_config(weights: dict[str, float]) -> dict:
    """Derive style config from weights (cut_rate_per_min, etc.)."""
    return {
        "min_len": 1.0,
        "max_len": 30.0,
        "pre_roll": 1.5,
        "post_roll": 2.0,
    }


def _pick_windows(grid: list[float], weights: dict[str, float], duration: float,
                  max_candidates: int, style_name: str) -> list[dict]:
    """Cutpoint-style peak-window selection.

    Finds peaks above floor thresholds, merges overlapping windows.
    """
    if not grid:
        return []
    divisor = sum(weights.values()) or 1.0
    least = 0.05 * divisor
    ref = max(grid) if grid else 0.0
    floor = 0.25 * ref  # PICK_FLOOR of reference

    # Find peaks above floor
    peaks = []
    for i in range(len(grid)):
        if grid[i] > least and grid[i] >= floor:
            is_peak = True
            if i > 0 and grid[i - 1] > grid[i]:
                is_peak = False
            if i < len(grid) - 1 and grid[i + 1] >= grid[i]:
                is_peak = False
            if is_peak:
                peaks.append((i, grid[i]))

    # Sort by peak strength descending
    peaks.sort(key=lambda x: -x[1])

    windows = []
    used = [False] * len(grid)
    for idx, peak_val in peaks:
        if used[idx]:
            continue
        # Find window around this peak that stays above 60% of it
        lo = idx
        while lo > 0 and grid[lo - 1] >= 0.6 * peak_val:
            lo -= 1
        hi = idx
        while hi < len(grid) - 1 and grid[hi + 1] >= 0.6 * peak_val:
            hi += 1
        if any(used[j] for j in range(lo, hi + 1)):
            continue
        t = idx * DT
        start = max(0.0, lo * DT)
        end = min(duration, hi * DT)
        # Apply style min/max len
        style_cfg = _get_style_config(weights)
        min_len = style_cfg.get("min_len", 1.0)
        max_len = style_cfg.get("max_len", 30.0)
        if end - start < min_len:
            end = min(duration, start + min_len)
        if end - start > max_len:
            lead = max_len * style_cfg.get("pre_roll", 1.5) / (
                style_cfg.get("pre_roll", 1.5) + style_cfg.get("post_roll", 2.0)
            )
            start = max(0.0, t - lead)
            end = min(duration, start + max_len)
        for j in range(lo, hi + 1):
            used[j] = True
        windows.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "peak_t": round(t, 3),
            "peak": round(peak_val, 3),
        })
    return windows


# ---------------------------------------------------------------------------
# Sentence-boundary snapping (Cutpoint style)
# ---------------------------------------------------------------------------

def _flat_words(segments: list[dict]) -> list[dict]:
    """Flatten transcript segments into word-level entries."""
    words = []
    for seg in segments:
        text = seg.get("text", "")
        if not text:
            continue
        start = seg["start"]
        end = seg["end"]
        words_list = text.split()
        if not words_list:
            continue
        dur = end - start
        per_word = dur / len(words_list)
        for i, w in enumerate(words_list):
            words.append({
                "start": start + i * per_word,
                "end": start + (i + 1) * per_word,
                "word": w,
            })
    return words


def sentence_bounds(segments: list[dict], gap: float = 0.7) -> tuple[list[float], list[float]]:
    """Sentence start/end times: segment edges at terminal punctuation or pauses."""
    starts = []
    ends = []
    segments = [s for s in segments if s.get("text")]
    for i, seg in enumerate(segments):
        prev = segments[i - 1] if i else None
        nxt = segments[i + 1] if i + 1 < len(segments) else None
        words_list = seg.get("text", "").split()
        if not words_list:
            continue
        if prev is None or prev["text"].rstrip()[-1:] in ".?!" or seg["start"] - prev["end"] >= gap:
            starts.append(seg["start"])
        if nxt is None or seg["text"].rstrip()[-1:] in ".?!" or nxt["start"] - seg["end"] >= gap:
            ends.append(seg["end"])
    return starts, ends


class _SnapIndex:
    """Word-level snap index for sentence-boundary snapping."""

    def __init__(self, segments: list[dict]):
        self.segments = segments
        self.words = _flat_words(segments)
        self.starts = sorted(w["start"] for w in self.words)
        self.ends = sorted(w["end"] for w in self.words)

    def in_speech(self, t: float) -> bool:
        for w in self.words:
            if w["start"] <= t <= w["end"]:
                return True
        return False

    def gap_before(self, t: float) -> float:
        for w in sorted(self.words, key=lambda x: x["end"]):
            if w["end"] <= t:
                return t - w["end"]
        return t

    def gap_after(self, t: float) -> float:
        for w in sorted(self.words, key=lambda x: x["start"]):
            if w["start"] >= t:
                return w["start"] - t
        return 0.0


def snap_to_sentences(c: dict, segments: list[dict], duration: float,
                      style_cfg: dict, index: _SnapIndex | None = None) -> None:
    """Snap window boundaries to sentence edges using Cutpoint's _snap_sentences
    algorithm: move boundaries inside speech to sentence ends, else longest pause."""
    ix = index or _SnapIndex(segments)
    starts, ends = sentence_bounds(segments)

    # Snap start
    if ix.in_speech(c["start"]):
        t = None
        for s in starts:
            if s <= c["start"] and s >= c["start"] - 12:
                t = s
        if t is None:
            for s in starts:
                if s >= c["start"] and s <= c["start"] + 6:
                    t = s
                    break
        if t is None:
            t = c["start"]
        c["start"] = max(0.0, t - min(0.2, ix.gap_before(t) / 2))

    # Snap end
    if ix.in_speech(c["end"]):
        t = None
        for s in sorted(ends, reverse=True):
            if s >= c["end"] and s <= c["end"] + 15:
                t = s
                break
        if t is None:
            for s in sorted(ends, reverse=True):
                if s <= c["end"] and s >= c["end"] - 6 and s > c["start"]:
                    t = s
                    break
        if t is None:
            t = c["end"]
        c["end"] = min(duration, t + min(0.4, ix.gap_after(t) / 2))

    c["start"] = round(max(0.0, c["start"]), 3)
    c["end"] = round(min(duration, c["end"]), 3)


# ---------------------------------------------------------------------------
# Event rescoring (Cutpoint event_boost style)
# ---------------------------------------------------------------------------

def event_boost(cand: dict, events: list[dict], types: tuple,
                style_cfg: dict, segments: list[dict] | None,
                index_map: dict | None = None) -> tuple[float, dict]:
    """Additive boost for events overlapping the candidate, like Cutpoint's
    event_boost(). Returns (boost_points, evidence_dict)."""
    a, b = cand["start"], cand["end"] + 10.0  # LOOKAHEAD_S = 10s
    laugh = 0.0
    scream = 0.0
    dialogue = 0.0
    laughs = 0
    counts = {}
    worth = {}

    names = (style_cfg.get("name", "general"),) if isinstance(style_cfg.get("name"), str) else tuple(style_cfg.get("name", ["general"]))
    scored = {t: t for t in types if t.get("score") is not None}

    for e in events:
        if e["end"] < a or e["start"] > b:
            continue
        kind = e.get("kind", "")
        if kind == "audio":
            label = e.get("label", "").lower()
            if label in ("laughter", "comedic_timing", "punchline_reaction"):
                laugh = max(laugh, e.get("confidence", 0.5))
                laughs += 1 if e.get("confidence") else 0
            elif label in ("sound_design", "transitions"):
                scream = max(scream, e.get("confidence", 0.5))
        elif kind == "text":
            if e.get("type") == "dialogue":
                dialogue = max(dialogue, e.get("confidence", 0.5))
        elif kind in ("ocr", "audio"):
            t = first_match(types, e)
            if t and t.get("name") in scored:
                counts[t["name"]] = counts.get(t["name"], 0) + 1
                worth[t["name"]] = worth.get(t["name"], 0) + 1.0

    laugh_points = min(12.0, 60 * laugh)
    minutes = (b - a) / 60
    boost = laugh_points + min(6.0, 40 * scream) + 3.0 * dialogue

    for name in counts:
        if name in scored:
            n = worth[name]
            points = scored[name].get("score", 0) * min(scored[name].get("max", 1), n / minutes if minutes > 0 else n)
            boost += points

    evidence = {"laughter": round(laugh, 3), "scream": round(scream, 3), **counts}
    if dialogue:
        evidence["dialogue"] = round(dialogue, 3)
    return min(30.0, boost), evidence


def first_match(types: tuple, e: dict):
    """First event type matching the event."""
    for t in types:
        if t.get("kind") == e.get("kind"):
            label = e.get("label", "").upper()
            if t.get("prefix") and any(label.startswith(p) for p in t.get("prefix", ())):
                return t
            if t.get("contains") and any(c in label for c in t.get("contains", ())):
                return t
    return None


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
    profile = profile or {}
    for m in moments:
        if m.get("source") != "ai":
            weights = {}
            for k, v in profile.get("editing_modes", {}).get(editing_mode, {}).items():
                if isinstance(v, (int, float)):
                    weights[k] = float(v)
            if not weights:
                weights = {"loudness": 1.0, "speech": 1.0, "laughter": 1.0, "scene": 1.0, "continuity": 1.0}
            m["score"] = _score_reference_moment(m, editing_mode, profile)
    moments.sort(key=lambda m: (-m.get("score", 0), m["start"]))
    edits.sort(key=lambda e: (-e.get("score", 0), e["start"]))
    return moments[:max_moments], edits[:max_edits]


def score_and_rank_moments_edits(moments, edits, editing_mode, profile,
                                 max_moments=8, max_edits=8):
    """Alias for score_and_rank."""
    return score_and_rank(moments, edits, editing_mode, profile, max_moments, max_edits)


def _impulse_signal(n: int, events: list[tuple[float, float]], sigma_s: float = 1.0):
    """Place weighted impulses, blur them (peak height == weight), then saturate to 0-1."""
    x = [0.0] * n
    for t, w in events:
        i = int(t / DT)
        if 0 <= i < n:
            x[i] += w
    _, k = _gauss_kernel(sigma_s, DT, normalise=False)
    return _conv_same(x, k)


def keyword_signal(n: int, hits: list[tuple[float, float, str]], cap: float | None,
                   sigma_s: float = 1.0) -> list[float]:
    """Keyword excitement curve (0-1).

    Without cap this is _impulse_signal (all nearby hits add up). With a cap,
    at each moment the strongest blurred hit counts fully, the others at 30%,
    and the total is clipped to cap before saturating.
    """
    if cap is None:
        return _impulse_signal(n, [(t, w) for t, w, _ in hits], sigma_s)
    radius = max(1, int(sigma_s / DT))
    _, k = _gauss_kernel(sigma_s, DT, normalise=False)
    total = [0.0] * n
    strongest = [0.0] * n
    for t, w, _ in hits:
        i = int(t / DT)
        lo, hi = max(0, i - radius), min(n, i + radius + 1)
        if lo >= hi:
            continue
        contrib = w
        for j in range(lo, hi):
            total[j] += contrib * k[j - (i - radius)]
        for j in range(lo, hi):
            strongest[j] = max(strongest[j], contrib * k[j - (i - radius)])
    value = [min(cap, s + 0.3 * (t - s)) for s, t in zip(strongest, total)]
    return [1.0 - math.exp(-v) for v in value]


def _gauss_kernel(sigma_s: float, dt: float, normalise: bool = True):
    """Gaussian kernel of width sigma_s seconds, sampled at dt seconds."""
    n = max(1, int(round(sigma_s / dt)))
    x = [i - n for i in range(2 * n + 1)]
    k = [math.exp(-0.5 * (xx / sigma_s) ** 2) for xx in x]
    if normalise:
        s = sum(k)
        k = [v / s for v in k]
    return x, k


def _conv_same(x: list[float], k: list[float]) -> list[float]:
    """Convolve x with kernel k, same length output."""
    n = len(x)
    m = len(k)
    h = m // 2
    out = [0.0] * n
    for i in range(n):
        s = 0.0
        for ki, kv in enumerate(k):
            j = i - h + ki
            if 0 <= j < n:
                s += kv * x[j]
        out[i] = s
    return out


def continuity_signal(n: int, words: list[dict], window_s: float = 10.0) -> list[float]:
    """Fraction of a sliding window covered by spoken words (0-1)."""
    talk = [0.0] * n
    for w in words:
        a = int(w["start"] / DT)
        b = int(w["end"] / DT) + 1
        for i in range(max(0, a), min(n, b)):
            talk[i] = 1.0
    k = max(1, int(window_s / DT))
    kernel = [1.0 / k] * k
    smoothed = _conv_same(talk, kernel)
    return [min(1.0, v * 1.25) for v in smoothed]
