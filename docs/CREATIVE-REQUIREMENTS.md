# SIGNAL Creative Requirements — Director Feedback (M3.3+)

These requirements apply to **all** creative editing in SIGNAL — both autonomous model-driven planning and development-agent editing. They are persistent and must be enforced programmatically, not just through prompting.

## 1. No Freeze Frames (engineered enforcement)

**Requirement:** Freeze frames must never be used in any edit, autonomous or manual.

**Rationale:** Freeze frames interrupt creative momentum and narrative flow. They are not permitted in SIGNAL output.

**Programmatic enforcement:** `signal_studio/plans.py` `validate()` must reject any span with `freeze > 0` regardless of the `freeze_frame` feature flag. The feature flag `freeze_frame` is treated as permanently disabled for creative output.

## 2. Slow Motion — Selective Only

**Requirement:** Slow motion (speed < 1.0) may be used **only** when the underlying moment is genuinely funny or impactful.

**Constraint:** Not for general pacing. Not for filling time. Only for moments where slowing down materially improves the creative impact.

## 3. Subject-Aware Zooms

**Requirement:** Zooms must be subject-aware — targeting character faces during absurd dialogue and funny reactions.

**Constraint:** Generic center-screen zooms are prohibited. Zoom factor must be justified by the subject position within the frame.

## 4. Preserve Dialogue, Comedic Timing, and Continuous Action

**Requirement:** Dialogue must be preserved in full. Comedic timing (gaps, pauses, reaction beats) must not be collapsed. Continuous action sequences must not be interrupted by unnecessary cuts.

**Constraint:** Cuts may only occur at meaningful boundaries (setup→payoff, action transitions, scene changes). Dialogue-heavy spans must play without interruption.

## 5. Every Cut or Effect Must Serve an Identifiable Creative Purpose

**Requirement:** Every span cut, zoom, replay, freeze, slow motion, or sound effect must have a documented creative rationale in the span's `reason` field.

**Constraint:** Unmodified footage is a valid editorial decision. If no creative improvement is possible, the span should pass through unmodified. Arbitrary effects are prohibited.

## 6. Provenance Tagging

**Requirement:** Every creative decision (span, cut, effect, technique) must carry provenance:
- `source ∈ {'engineered', 'learned', 'ai'}`
- `technique`: the specific technique id applied
- `evidence_ids`: supporting evidence timestamps

## 7. Subtitles Disabled for Validation

**Requirement:** Subtitles must be disabled (`subtitles: false`) in all validation renders unless explicitly re-enabled for a specific production use case.

---

### Enforcement Points

| Location | What is enforced |
|----------|-----------------|
| `signal_studio/plans.py` `validate()` | Freeze frame prohibition (freeze > 0 rejected regardless of feature flag) |
| `signal_studio/plans.py` `validate()` | Speed < 1 requires `slow_motion` feature flag |
| `signal_studio/plans.py` `validate()` | Zoom ≠ 1 requires `dynamic_zoom` feature flag |
| `signal_studio/plans.py` `validate()` | Replay requires `instant_replay` feature flag |
| `signal_studio/plans.py` `validate()` | Span reason must be non-empty string ≤ 1000 chars |
| `signal_studio/plans.py` `validate()` | Chronology preserved (non-replay spans ordered) |
| `signal_studio/plans.py` `validate()` | Duration ≤ 180s for Short-form |
