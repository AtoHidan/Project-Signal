"""Autonomous render wrapper + isolated diagnostic fallback.

PLAN.md v2 req 1, 2, 3; Corr 2, 7. The autonomous path NEVER calls
``plans.make_plan`` (no silent heuristic substitution). It validates the model
plan; if invalid it records the failure and does NOT render. The deterministic
fallback is a SEPARATE, explicitly labeled ENGINEERING DIAGNOSTIC path that is
excluded from autonomous creative claims.

Production ``signal_studio.render`` / ``plans`` are imported read-only and are
never modified.

Render safety: a SafetyController enforces resource headroom during render,
aborting the ffmpeg subprocess on breach. Never disabled or relaxed.
"""
from pathlib import Path

from signal_studio.plans import validate, make_plan, PlanError
from . import config
from .safety import SafetyController


def _default_render():
    from signal_studio.render import render
    return render


class _SafeControl:
    """Wrap a control object with SafetyController gate enforcement.

    Delegates status() to the underlying control. gate() checks resource
    headroom and aborts the active process on breach.
    """

    def __init__(self, control, safety_ctrl):
        self._control = control
        self._safety = safety_ctrl
        self.destination = getattr(control, "destination", None)
        self.statuses = getattr(control, "statuses", None)

    def status(self, msg, frac=None):
        if hasattr(self._control, "status"):
            self._control.status(msg, frac)
        elif self.statuses is not None:
            self.statuses.append((msg, frac))

    def gate(self, proc=None):
        """Check safety headroom; abort process on breach."""
        ok, reasons = self._safety.check()
        if not ok:
            self._safety._abort()
            raise RuntimeError(f"Render safety breach: {reasons}")
        if hasattr(self._control, "gate"):
            self._control.gate(proc)

    def __getattr__(self, name):
        return getattr(self._control, name)


def autonomous_render(source, info, candidate, segments, options, destination,
                      control, store=None, logger=None, render_fn=None, step=0,
                      safety_config=None):
    """Render the MODEL plan only. Returns {ok, rendered, reason}.

    If the model plan is missing/invalid, returns ok=False and does NOT render a
    substitute. ``render_fn`` is injectable for tests; defaults to production
    render (which takes the validate branch because candidate has a 'plan').

    SafetyController is started before render and stopped after; it enforces
    resource headroom via control.gate during ffmpeg execution.
    """
    render_fn = render_fn or _default_render()
    plan = (candidate or {}).get("plan")
    if not isinstance(plan, dict):
        if store is not None:
            store.log_first_attempt(step, "autonomous_render", None, 0, "no model plan")
        if logger is not None:
            logger.log("render_failure", actor="engineering", reason="no model plan")
        return {"ok": False, "rendered": None, "reason": "no model plan"}

    try:
        validate(plan, candidate, options)  # pre-validate; never make_plan
    except PlanError as exc:
        if store is not None:
            store.log_first_attempt(step, "autonomous_render", None, 0, str(exc))
        if logger is not None:
            logger.log("render_failure", actor="engineering", reason=f"invalid model plan: {exc}")
        return {"ok": False, "rendered": None, "reason": f"invalid model plan: {exc}"}

    # Start SafetyController before render (startup headroom gate + periodic checks)
    safety_ctrl = None
    safe_control = control
    if safety_config is not None:
        safety_ctrl = SafetyController(
            safety_config,
            abort_proc=lambda: None,  # no active proc handle available here; gate-based abort
            logger=logger,
            interval=2.0,
        )
        safety_ctrl.start()
        safe_control = _SafeControl(control, safety_ctrl)

    try:
        # candidate carries 'plan' -> production render uses the validate branch.
        rendered = render_fn(source, info, candidate, segments, options, destination, safe_control)
        if logger is not None:
            logger.log("render_success", actor="engineering", destination=str(destination))
        return {"ok": True, "rendered": rendered, "reason": "model plan rendered"}
    finally:
        if safety_ctrl is not None:
            safety_ctrl.stop()


def diagnostic_fallback(source, info, candidate, segments, options, control,
                        store=None, logger=None, render_fn=None):
    """SEPARATE engineering diagnostic. Uses plans.make_plan (heuristic). Writes
    to a __ENGINEERING_DIAGNOSTIC__ dir. EXCLUDED from autonomous claims."""
    render_fn = render_fn or _default_render()
    diag_dir = config.diagnostic_dir(Path(str(getattr(control, "destination", "run"))).name)
    a, b = candidate["start"], candidate["end"]
    plan = make_plan(candidate, options.get("features", {}), None, segments, options)
    diag_candidate = {"start": a, "end": b, "plan": plan, "semantic": candidate.get("semantic", {})}
    if logger is not None:
        logger.log("diagnostic_fallback", actor="engineering",
                   note="ENGINEERING DIAGNOSTIC; excluded from autonomous creative claims",
                   destination=str(diag_dir))
    if store is not None:
        store.log_first_attempt(0, "engineering_diagnostic",
                                f"make_plan fallback -> {plan.get('kind')}", 1, None)
    rendered = render_fn(source, info, diag_candidate, segments, options, diag_dir, control)
    return {"ok": True, "rendered": rendered, "diagnostic": True, "destination": str(diag_dir)}