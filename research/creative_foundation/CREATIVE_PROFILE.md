# SIGNAL Creative Profile v1

Source-agnostic creative intelligence distilled from two reference videos
(zombie 840 s, rust 894 s) using 720p visual passes, transcripts, cut lists,
and audio envelopes. Stimpee-inspired comedy is **one** specialization; the
profile serves cinematic gameplay, trailers, frag montages, comedy, and custom
styles.

Machine-readable: `creative_profile.json`. Evidence: `_results/m1_metrics.json`.

## Product flow
Autonomous **capture -> understanding -> editing -> production**. The user is
not required to interact until **final video review** and **publishing
approval**. Format may be selected or changed optionally at any time.

## Measured baselines (aggregate, not timestamps)
| Metric | zombie | rust |
|---|---|---|
| cut rate / min | 4.7 | 13.4 |
| speech rate / min | 15.3 | 9.9 |
| median segment s | 1.46 | 1.89 |
| median gap s | 0.40 | 1.85 |
| questions / segments | 42 / 214 | 23 / 147 |
| RMS dynamic range dB | 17.4 | 28.3 |

## Techniques (parameters are flexible guidance, not mandatory rules)
Ranges guide the editor; deviate when narrative/audio context warrants, within
safety budgets and guardrails.
1. **Conversational humor** - short call-and-response turns; median segment
   1.2-2.0 s, gap 0.2-2.0 s, question ratio 0.15-0.25.
2. **Comedic timing & anticipation** - deadpan setup then bait-and-switch;
   pre-punchline pause 0.4-1.5 s; setup-to-payoff 2-8 s.
3. **Punchlines & reactions** - reaction shot/cut 0.5-2.0 s after a punchline;
   never cut mid-word.
4. **Transitions** - hard cuts on action/dialogue; density per mode; cut on
   motion peaks for montages.
5. **Sound design** - dialogue priority; music duck -12..-6 dB; silence as a
   beat; SFX on punchlines.
6. **Pacing** - median segment 1.2-2.0 s, gap 0.3-2.0 s; accelerate to payoff.
7. **Storytelling** - setup -> escalation -> payoff; hook in first 5 s;
   understatement.

## Mode presets
- cinematic_gameplay: 3-6 cuts/min, wide+close-up, score-led.
- cinematic_trailer: 6-12 cuts/min, build->drop->title.
- frag_montage: 10-16 cuts/min on action peaks, beat-synced.
- comedy: 4-14 cuts/min, dialogue-led with beat pauses.
- custom: user-defined.

## Guardrails
No source-specific jokes/timestamps; reuse cached WAV/cuts/audio/transcript/
visual; targeted visual checks guided by dialogue/cuts/audio; minimum headroom
(4 GiB RAM / 4 GiB commit / 2 GiB VRAM **development safeguards only**;
production uses adaptive hardware-agnostic reserves per
`ADAPTIVE-RESOURCE-MANAGEMENT.md`); live progress/ETA; incremental checkpoints;
no production edits, new deps, or
model downloads. Do not start benchmark Attempt 7 (a prior full-pipeline
attempt) without explicit authorization.

## Evidence status
Aggregate metrics (cut/speech rates, segment/gap medians, question counts, RMS
range) are measured. `pre_punchline_pause_s`, `setup_to_payoff_s`,
`reaction_delay_s`, `music_duck_db`, and `hook_window_s` are marked
`to_be_measured` pending full-video annotation. Visual evidence (8 guided
frames per video) is qualitative context only, not a quantitative signal.

## Future requirement
Optional automatic single-beep censorship of spoken slurs (configurable,
default off).