# Baseline — Attempt 6 (preserved) + Inspection + Founder Feedback

Purpose: fixed reference point for future creative improvement. Do not alter the
preserved artifacts; this file only summarizes them.

## Attempt 6 (autonomous benchmark) — preserved
- Location: `research/phase4_benchmark/_export/run_attempt6/` (store.sqlite,
  decisions.jsonl, controller.log, render-command.json, raw responses).
- Perception: reused completed cache (309 evidence rows, 17/17 batches); no Qwen
  base pass.
- Investigation: empty final channel with 742-char reasoning (channel split);
  zero go-finer (logged as limitation, not fabricated).
- Creative: valid plan (5 spans) but the PRODUCTION renderer crashed in ffmpeg
  concat (SAR mismatch). No autonomous video.
- Seven-axis (offline): 1=0, 2=0.2 (1/5 grounded), 3=0, 4=0, 5=0, 6=null, 7=null.

## Engineering replay (corrected renderer) — preserved
- Location: `research/phase4_benchmark/_export/replay_attempt6/clip.mp4`.
- 1920×1080, 59.94 fps, 16.383 s, h264, 48 kHz stereo, SAR 1:1.
- Exact Attempt 6 plan; no new inference, no creative change.

## Inspection findings (read-only)
- The global zoom (plan `zoom=1.08`, one slow in-out) and per-span crop zooms
  (1.05/1.08/1.12/1.05/1.08) are INTENTIONAL AI decisions, faithfully rendered.
- The single ~1.0 s freeze (span 3, `freeze=1.0`) is INTENTIONAL and present at
  ~10.19–11.20 s (global zoom continues over the held frame).
- Cuts at 8.892 s and 11.228 s confirmed; 5.005 s and 14.014 s are soft (similar
  zoom + continuous action). Duration 16.383 s vs expected 16.329 s (Δ +0.054 s,
  frame quantization). No unintended artifacts; no material discrepancies.

## Founder feedback (negative) — baseline to beat
- The founder judged the autonomous creative output NOT good enough: the edit is
  technically valid but not funny/engaging; it does not yet understand or reproduce
  Stimpee-style humor, timing, cuts and transitions.
- This is the quality baseline. Initial target: ~25% of Stimpee's entertainment
  quality, rising over time.

## Implication
Future work must add genuine creative understanding (humor, timing, reactions,
silence, punchlines) from real references — not just valid rendering. See
`research/creative_foundation/PLAN.md` and the analysis artifacts.