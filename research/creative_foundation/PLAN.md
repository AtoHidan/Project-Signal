# Next Research Phase — Creative Foundation & Reference Learning

Status: PREPARATION ONLY. No Attempt 7. No controller-optimization cycle. No new
inference, downloads, or production changes are authorized by this document.

## 1. Objective
Combine three distinguishable creative sources into one editing brain:
1. **Engineered editing techniques** (hardcoded, deterministic, explicitly labeled).
2. **Reference-derived creative profiles** (learned from real reference videos, labeled).
3. **AI reasoning** (the existing controller/perception stack) that selects and
   combines the above under evidence.

The system must produce edits that are funny, well-timed, and conversationally
coherent — not merely technically valid.

## 2. Hard constraints
- Start with **two Stimpee reference videos**; expand to 10–20 only after the
  pipeline is validated on the first two.
- **Engineered and learned behavior must remain distinguishable** at every layer
  (data, plan, logs, report). A creative decision is always tagged
  `source ∈ {engineered, learned, ai}` with provenance.
- Local-only; no auto-download of models or media; reference files are private.
- No production modifications in this phase; research-side modules only.
- Do not begin Attempt 7 or any controller optimization until this phase's
  milestones are reviewed.

## 3. Priorities (what "good" means)
Humor comprehension · conversational context · comedic timing · cuts · transitions ·
reactions · silence · punchlines. These are the evaluation axes and the feature
targets for both engineered rules and learned profiles.

## 4. Reference corpus
- **M1a:** ingest exactly two Stimpee reference videos (director supplies local
  paths). Extract per-reference: transcript, shot/cut boundaries, reaction shots,
  silence/pause intervals, punchline candidates, pacing/tempo.
- **M1b:** aggregate into a `ReferenceProfile` with explicit provenance
  (`reference_id`, source hash, extraction config). Store raw + summary; never
  ship raw footage.
- **M4:** expand to 10–20 references only after M1–M3 pass review.

## 5. Engineered creative foundations (hardcoded, labeled `engineered`)
Deterministic, inspectable rules — no model required:
- **Comedic timing:** setup→beat→punchline spacing; hold/reaction windows.
- **Cut cadence:** cut on action peaks; avoid cutting inside a spoken punchline.
- **Transition grammar:** hard cut for beats, brief fade for time jumps; no
  gratuitous effects.
- **Reactions & silence:** insert reaction shots and deliberate pauses before
  punchlines; protect dialogue.
- **Punchline placement:** align the final beat to the clip end; optional labeled
  freeze on the payoff.
Each rule emits a provenance-tagged candidate the AI may accept/veto.

## 6. Reference-derived creative profiles (learned, labeled `learned`)
From the reference corpus, learn distributions (not verbatim copying):
punchline density, average setup length, reaction frequency, silence ratio, cut
rate, transition mix. A `CreativeProfile` is a versioned, attributed artifact
(`profile_version`, `reference_ids`, `confidence`). The AI may condition on it but
every applied learned parameter is logged with `source=learned` + `profile_version`.

## 7. AI reasoning integration
The controller receives: evidence + engineered candidates + the active
`CreativeProfile`. It returns the same structured plan (unchanged contract), and
the plan's `model_evidence` carries `applied_foundations` (engineered rule ids) and
`applied_profile` (profile_version + fields). The translator/render path is
unchanged; provenance is preserved end-to-end.

## 8. Distinguishability (acceptance gate)
A report must break down every span/effect by `source` and show engineered vs
learned vs ai contributions separately. Mixing without labels is a failure.

## 9. Evaluation
Score on the priority axes (humor, context, timing, cuts, transitions, reactions,
silence, punchlines) with human review for entertainment; automated proxies for
timing/cadence. Compare engineered-only vs learned-only vs combined.

## 10. Milestones
- M0 (this doc): plan approved.
- M1: ingest 2 Stimpee refs; extract + profile (labeled).
- M2: engineered foundations module (labeled, deterministic) + tests.
- M3: AI integration consuming foundations + profile; provenance preserved.
- M4: expand to 10–20 refs; re-validate.
- M5: evaluation + human review; report.

## 11. Non-goals
No Attempt 7, no controller optimization, no production edits, no model downloads,
no automatic reference acquisition.