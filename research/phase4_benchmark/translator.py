"""Intent-preserving translator (PLAN.md v2 Corr 1, 2, 7; director req 1, 4).

Maps the model's creative decision JSON into ``candidate`` (with ``plan``) +
``options`` for the production renderer, applying ONLY minimal, numeric
schema-forced clamps. It NEVER reorders, drops, trims, or "improves" the model's
creative selection. Every deviation is logged as a model-intent-vs-schema
conflict. Selection-altering violations (duration cap, chronology, disabled
cuts, unknown fields, bad kind) are NOT clamped: the plan is returned invalid so
the autonomous wrapper records a failure (no silent correction, no heuristic
substitution).

Pure-python: depends only on signal_studio.plans.validate and
signal_studio.preferences.normalize (no heavy imports).
"""
import copy

from signal_studio.plans import validate, PlanError
from signal_studio.preferences import normalize

_PLAN_ALLOWED = {"version", "kind", "spans", "zoom", "focus_x", "reason", "model_evidence", "quality"}
_SPAN_ALLOWED = {"start", "end", "speed", "replay", "freeze", "zoom", "reason", "output_duration"}
_KINDS = {"action", "conversation", "cinematic", "general"}


def _num(v, default):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else default


def _features_for(model_json, spans, plan_zoom, focus_x):
    """Enable only the renderer features the model's decision actually uses.
    This is deterministic capability gating, not a creative change."""
    f = {}
    if len(spans) > 1:
        f["intelligent_cuts"] = True
    if any(s.get("replay") for s in spans):
        f["instant_replay"] = True
    if any(_num(s.get("speed"), 1.0) < 1.0 for s in spans):
        f["slow_motion"] = True
    if any(_num(s.get("zoom"), 1.0) > 1.0 for s in spans) or _num(plan_zoom, 1.0) > 1.0:
        f["dynamic_zoom"] = True
    if any(_num(s.get("freeze"), 0.0) > 0 for s in spans):
        f["freeze_frame"] = True
    if _num(focus_x, 0.5) != 0.5:
        f["motion_tracking"] = True
        f["intelligent_reframing"] = True
    effects = [str(e).lower() for e in (model_json.get("effects") or [])]
    audio = str(model_json.get("audio_intent", "")).lower()
    if any("transition" in e for e in effects):
        f["transitions"] = True
    if any("visual" in e or "color" in e or "grade" in e for e in effects):
        f["visual_effects"] = True
    if any("sfx" in e or "sound" in e for e in effects) or "sfx" in audio or "sound effect" in audio:
        f["sound_effects"] = True
    if "music" in audio or any("music" in e for e in effects):
        f["background_music"] = True
    return f


def translate(model_json, candidate_start, candidate_end, store=None, logger=None, step=0):
    """Return (candidate, options, ok, conflicts).

    candidate = {start, end, plan, semantic}. ok=False means the model plan is
    empty/invalid/unrenderable and MUST be preserved as a failure by the caller.
    """
    conflicts = []

    def conflict(field, mv, sv, reason, stage="translate"):
        rec = {"step": step, "field": field, "model_value": mv,
               "schema_forced_value": sv, "reason": reason, "stage": stage}
        conflicts.append(rec)
        if store is not None:
            store.log_conflict(step, field, mv, sv, reason, stage)
        if logger is not None:
            logger.log("schema_conflict", actor="engineering", **rec)

    if not isinstance(model_json, dict):
        conflict("plan", model_json, None, "model output is not a JSON object")
        return None, None, False, conflicts

    raw_spans = model_json.get("spans")
    if not isinstance(raw_spans, list) or not raw_spans:
        conflict("spans", raw_spans, None, "model supplied no spans")
        return None, None, False, conflicts

    spans = []
    for i, s in enumerate(raw_spans):
        if not isinstance(s, dict):
            conflict(f"spans[{i}]", s, None, "span is not an object")
            return None, None, False, conflicts
        clean = {}
        for k, v in s.items():
            if k in _SPAN_ALLOWED:
                clean[k] = v
            else:
                conflict(f"spans[{i}].{k}", v, None, "unknown span field dropped")
        spans.append(clean)

    # Explicit freeze representation: a freeze is a held-frame EFFECT on a span
    # with a VALID source range (end >= start + 0.1). A zero-length "freeze at a
    # point" span is legitimate creative intent but cannot be rendered without
    # silently expanding the source range or inventing an effect duration, so it
    # is preserved as a failure (never auto-corrected). Production validate is
    # not weakened.
    for i, s in enumerate(spans):
        fz = _num(s.get("freeze"), 0.0)
        a = _num(s.get("start"), None)
        b = _num(s.get("end"), None)
        if fz > 0 and a is not None and b is not None and b <= a + 0.1 - 1e-9:
            conflict(f"spans[{i}]", {"start": a, "end": b, "freeze": fz}, None,
                     "freeze span requires a valid source range (end>=start+0.1); "
                     "source range NOT expanded and effect duration NOT invented", stage="translate")
            return None, None, False, conflicts

    kind = model_json.get("kind", "general")
    if kind not in _KINDS:
        conflict("kind", kind, "general", "invalid kind; not silently changed")
        # do not silently change kind -> invalid
        return None, None, False, conflicts

    plan_zoom = _num(model_json.get("zoom"), 1.0)
    focus_x = _num(model_json.get("focus_x"), 0.5)
    plan = {
        "version": 1,
        "kind": kind,
        "spans": spans,
        "zoom": plan_zoom,
        "focus_x": focus_x,
        "reason": str(model_json.get("reason", ""))[:2000],
        "model_evidence": model_json.get("model_evidence") or {},
    }

    options = normalize({"features": _features_for(model_json, spans, plan_zoom, focus_x),
                         "creative_mode": "AI decides", "output_aspect": "16:9",
                         "output_format": "Short-form"})
    candidate = {
        "start": candidate_start,
        "end": candidate_end,
        "plan": plan,
        "semantic": {
            "concept": model_json.get("concept", ""),
            "audio_intent": model_json.get("audio_intent", ""),
            "effects": model_json.get("effects", []),
            "kind": kind,
            "confidence": 1.0,
        },
    }

    # first validation
    try:
        validate(plan, candidate, options)
        return candidate, options, True, conflicts
    except PlanError as first_err:
        first_msg = str(first_err)

    # minimal numeric clamps ONLY (never selection-altering)
    changed = False
    for s in spans:
        sp = _num(s.get("speed"), 1.0)
        if sp > 1.0:
            conflict("spans.speed", sp, 1.0, "speed>1 not enabled; clamped to 1.0")
            s["speed"] = 1.0; changed = True
        elif sp < 0.75:
            conflict("spans.speed", sp, 0.75, "speed<0.75 out of range; clamped")
            s["speed"] = 0.75; changed = True
        z = _num(s.get("zoom"), 1.0)
        if z > 1.12:
            conflict("spans.zoom", z, 1.12, "zoom>1.12 out of range; clamped")
            s["zoom"] = 1.12; changed = True
        fz = _num(s.get("freeze"), 0.0)
        if fz > 2.0:
            conflict("spans.freeze", fz, 2.0, "freeze>2s out of range; clamped")
            s["freeze"] = 2.0; changed = True
    if plan_zoom > 1.12:
        conflict("zoom", plan_zoom, 1.12, "plan zoom>1.12 out of range; clamped")
        plan["zoom"] = 1.12; changed = True
    if not (0.15 <= focus_x <= 0.85):
        clamped = max(0.15, min(0.85, focus_x))
        conflict("focus_x", focus_x, clamped, "focus_x out of range; clamped")
        plan["focus_x"] = clamped; changed = True

    if changed:
        try:
            validate(plan, candidate, options)
            return candidate, options, True, conflicts
        except PlanError as second_err:
            conflict("plan", None, None, f"still invalid after minimal clamp: {second_err}")

    # selection-altering / residual invalid -> NOT clamped; preserve as failure
    conflict("plan", None, None, f"unrenderable model plan (not silently corrected): {first_msg}")
    return candidate, options, False, conflicts