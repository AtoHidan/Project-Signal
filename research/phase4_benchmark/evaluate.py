"""Seven-axis benchmark evaluation (PLAN.md v2 7, req 5).

Axes are scored SEPARATELY. A technically successful render (axis 5) never
auto-satisfies the creative axes (1,2,3,4,6,7). Deterministic sub-scores are
computed where possible; human entertainment (axis 6) is explicitly pending human
review and is never inferred from a render.
"""
import json
from pathlib import Path


def _spans_from_rendered(rendered):
    if not rendered:
        return []
    try:
        edit = rendered.get("edit_plan") if isinstance(rendered, dict) else None
        if edit is None:
            # rendered may be the 4-tuple (target, thumb, transcript, rendered_dict)
            for item in rendered if isinstance(rendered, (list, tuple)) else []:
                if isinstance(item, dict) and "edit_plan" in item:
                    edit = item["edit_plan"]; break
        return (edit or {}).get("spans", [])
    except Exception:
        return []


def score_axes(store, run_meta, rendered, autonomous_render_result, baseline_available=False):
    axes = {}

    # 1. Autonomous creative-plan generation (first attempt validity)
    fa = store.first_attempts()
    creative = next((f for f in fa if f["stage"] == "creative"), None)
    conflicts = store.conflicts()
    plan_ok = bool(creative and creative["parsed_ok"]) and bool(autonomous_render_result.get("ok"))
    axes["1_autonomous_plan_generation"] = {
        "score": 1.0 if plan_ok else 0.0,
        "creative_first_attempt_parsed": bool(creative and creative["parsed_ok"]),
        "autonomous_render_ok": bool(autonomous_render_result.get("ok")),
        "schema_conflicts": len(conflicts),
        "note": "first autonomous attempt only; failure preserved, not substituted",
    }

    # 2. Evidence-grounded footage understanding
    ev = store.query(limit=1000)
    ev_ts = sorted({r["timestamp_s"] for r in ev if r["timestamp_s"] is not None})
    spans = _spans_from_rendered(rendered) or (run_meta.get("model_spans") or [])
    grounded = 0
    for s in spans:
        a, b = s.get("start"), s.get("end")
        if a is None or b is None or not ev_ts:
            continue
        if any(a <= t <= b for t in ev_ts):
            grounded += 1
    frac = (grounded / len(spans)) if spans else 0.0
    axes["2_evidence_grounded_understanding"] = {
        "score": round(frac, 3),
        "spans_grounded": grounded, "spans_total": len(spans),
        "evidence_rows": len(ev),
        "note": "fraction of model spans overlapping perceived evidence timestamps",
    }

    # 3. Independent investigation (model-driven go-finer)
    gf = store.go_finer()
    inv = store.conn.execute("SELECT COUNT(*) c FROM investigations WHERE tool='inspect_media' AND valid=1").fetchone()["c"]
    axes["3_independent_investigation"] = {
        "score": 1.0 if gf else 0.0,
        "go_finer_decisions": len(gf),
        "inspect_calls": inv,
        "zero_investigation": store.get_meta("investigation_zero") == "1",
        "note": "model-elected only; zero is reported as limitation, not fabricated",
    }

    # 4. Intent -> render fidelity (modulo logged schema conflicts)
    model_spans = run_meta.get("model_spans") or []
    rendered_spans = _spans_from_rendered(rendered)
    fidelity = 1.0
    if model_spans and rendered_spans:
        same = len(model_spans) == len(rendered_spans) and all(
            abs((m.get("start", 0) - r.get("start", 0)) < 1e-6) and
            abs((m.get("end", 0) - r.get("end", 0)) < 1e-6)
            for m, r in zip(model_spans, rendered_spans))
        fidelity = 1.0 if same else 0.0
    elif not rendered_spans:
        fidelity = 0.0
    axes["4_intent_render_fidelity"] = {
        "score": fidelity,
        "schema_conflicts_logged": len(conflicts),
        "note": "span/order match vs model intent; deviations must be logged conflicts",
    }

    # 5. Technical rendering success (necessary, NOT sufficient)
    tech = bool(autonomous_render_result.get("ok")) and rendered is not None
    axes["5_technical_render_success"] = {
        "score": 1.0 if tech else 0.0,
        "rendered": tech,
        "note": "necessary but not sufficient for creative success",
    }

    # 6. Human entertainment assessment (only human can judge)
    axes["6_human_entertainment"] = {
        "score": None,
        "note": "PENDING HUMAN REVIEW; never inferred from a render",
    }

    # 7. Improvement over v0.6 (only if valid isolated baseline)
    axes["7_improvement_over_v06"] = {
        "score": None,
        "baseline_available": bool(baseline_available),
        "note": "not assessed" if not baseline_available else "requires isolated v0.6 baseline + human comparison",
    }

    return axes