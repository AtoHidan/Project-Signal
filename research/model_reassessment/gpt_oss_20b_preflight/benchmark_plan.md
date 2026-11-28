# Benchmark Plan: gpt-oss-20b Creative Intelligence Evaluation

## Diagnostic Cases (from previous research failures)

1. **Stimpee staircase boast** — spectator-state reversal recognition
2. **Ambiguous dialogue** — apology sequence interpretation
3. **BO7 victory recognition** — unsupported final-kill attribution
4. **Rust editorial cutaway** — recognition of inventory transitions
5. **Gaming slang interpretation** — "ez", "gg", "clutch" understanding
6. **Chronological setup/payoff** — temporal ordering validation
7. **Repetition/nontermination** — synthesis stability

## Evaluation Dimensions

| Dimension | Measurement |
|-----------|-------------|
| Perception evidence quality | Completeness of OCR, scene, audio evidence |
| Reasoning quality | Logical consistency of interpretations |
| Humor comprehension | Recognition of comedic mechanisms |
| Editorial intent recognition | Identification of cutaways, perspective shifts |
| Creative editing decisions | Quality of proposed edits |
| Evidence grounding | Citation of timestamp + source for claims |
| Response termination | No repetition, no nontermination |
| Resource efficiency | Time, tokens, VRAM usage per task |

## Evidence-Sufficiency Comparison

**Condition A**: Existing automatically extracted evidence (OCR + scene + audio)
**Condition B**: Richer, independently verified evidence containing same events

This comparison determines whether failures originate from insufficient perception evidence or deficient creative reasoning.

## Held-Out Test Material
Genuinely unseen video segments (not used in Tasks 17-24) will be used for final validation.

## Anti-Leakage
- No expected answers exposed during inference
- No human annotations or rubrics containing answers shared with model
- Evaluation performed post-hoc by independent reviewer