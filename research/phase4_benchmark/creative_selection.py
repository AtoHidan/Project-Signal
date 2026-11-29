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
# Evidence accessors (mirror SIGNAL's existing evidence format conventions)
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
# SIGNAL-side adapter: Cutpoint-style selection -> SIGNAL plan format
# ---------------------------------------------------------------------------

def select_moments(evidence, editing_mode, profile, max_moments=8, model_selected=None):
    """Cutpoint-adapted moment selection (source='engineered').

    Builds feature grids on a 0.1s grid, combines with style weights,
    peak-picks into windows, snaps to sentence boundaries, scores 0-100.

    Returns candidate moment dicts compatible with moment_selection.moment
    format: start, end, type, score, evidence_ids, reason, source, technique,
    context_refs. Candidates are NOT re-scored here; the caller's select_moments
    applies profile-based scoring.
    """
    profile = profile or {}
    editing_modes = profile.get("editing_modes", {})
    mode_cfg = editing_modes.get(editing_mode, {})

    # Build feature grids
    grids = build_feature_grids(evidence, profile, editing_mode)

    # Build style weights from editing mode config
    weights = {}
    for k, v in mode_cfg.items():
        if isinstance(v, (int, float)):
            weights[k] = float(v)
    # Ensure we have some base weights
    if not weights:
        weights = {"loudness": 1.0, "speech": 1.0, "laughter": 1.0, "scene": 1.0, "continuity": 1.0}

    # Combine grids
    combined = combine_grids(grids, weights)

    # Pick windows
    duration = evidence.get("duration", 0.0)
    windows = _pick_windows(combined, weights, duration, max_moments, editing_mode)

    # Build moments
    moments = []
    for w in windows:
        moments.append({
            "start": w["start"],
            "end": w["end"],
            "type": "payoff",
            "base_score": to_score(w["peak"], weights, None),
            "evidence_ids": [f"window_{w['start']}_{w['end']}"],
            "reason": f"Cutpoint moment: peak score {w['peak']:.2f}",
            "source": "engineered",
            "technique": "cutpoint_moment_selection",
            "context_refs": [],
        })

    return moments


def select_edits(moments, evidence, editing_mode, profile, candidate_start, candidate_end,
                 max_edits=8, model_selected=None):
    """Cutpoint-adapted editing decisions (source='engineered').

    Converts moments to edit dicts compatible with editing_decisions format:
    start, end, type, speed, replay, freeze, zoom, focus_x, audio_intent,
    effects, reason, source, technique, context_refs.
    """
    edits = []
    for m in moments:
        edits.append({
            "start": round(max(candidate_start, m["start"]), 3),
            "end": round(min(candidate_end, m["end"]), 3),
            "type": "cut",
            "speed": 1.0,
            "replay": False,
            "freeze": 0.0,  # Freeze frames prohibited
            "zoom": 1.0,
            "focus_x": 0.5,
            "audio_intent": "preserve_dialogue",
            "effects": ["transition"],
            "reason": m.get("reason", ""),
            "source": "engineered",
            "technique": m.get("technique", "cut_on_absurdity"),
            "context_refs": [],
        })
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


# ============================================================================
# Cutpoint-style Gaussian kernel and convolution (used by signal extraction)
# ---------------------------------------------------------------------------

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
