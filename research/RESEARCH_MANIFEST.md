# Research Manifest

## Overview
PROJECT SIGNAL research artifacts from Tasks 17–24 and the Phase 3 model and architecture reassessment (including Task 5, GPT-OSS 20B creative intelligence evaluation).

## Directory Structure
- `research/model_reassessment/` — Phase 3 model and architecture reassessment
  - `gpt_oss_20b_preflight/` — Task 1 preflight and Windows regression
  - `gpt_oss_20b_creative_evaluation/` — Task 5 creative intelligence evaluation
- `research/narrative_intelligence/` — Task 22 cross-window narrative intelligence
- `research/humor_editorial_intelligence/` — Task 23 humor and editorial intelligence
- `research/hybrid_synthesis/` — Task 24 controlled hybrid synthesis
- `research/semantic_coverage_v2/` — Task 21E.1 evidence timeline and coverage

## Key Reports
- `model_reassessment/model_reassessment_report.md` — Phase 3 Task 1 report
- `model_reassessment/independent_review_011.md` — Independent Review 011
- `model_reassessment/gpt_oss_20b_creative_evaluation/research_report.md` — Phase 3 Task 5 report
- `model_reassessment/gpt_oss_20b_creative_evaluation/independent_review_012.md` — Independent Review 012
- `narrative_intelligence/report.md` — Task 22 report
- `narrative_intelligence/independent_review_008.md` — Review 008
- `humor_editorial_intelligence/task23_report.md` — Task 23 report
- `humor_editorial_intelligence/independent_review_009.md` — Review 009
- `hybrid_synthesis/task24_report.md` — Task 24 report
- `hybrid_synthesis/independent_review_010.md` — Review 010

## Large Artifacts (Local Only, Not in Git)
- Model weights and runtime binaries are stored locally and are not committed.
- Raw model responses (with reasoning traces) are local research evidence; only sanitized final answers and summaries are committed.
- Frame images and source media are local and not committed.

## Research Scripts
- `semantic_coverage_v2/run_coverage_v2.py` — Coverage runner
- `semantic_coverage_v2/assemble_timeline.py` — Timeline assembler
- `narrative_intelligence/run_task22.py` — Task 22 runner
- `humor_editorial_intelligence/run_task23.py` — Task 23 runner
- `hybrid_synthesis/run_task24.py` — Task 24 runner
- `gpt_oss_20b_creative_evaluation/run_evaluation.py` — Task 5 evaluation runner
- `gpt_oss_20b_creative_evaluation/score_responses.py` — Task 5 scorer

## Provisional Model Selection
- gpt-oss-20b MXFP4 — primary creative reasoning research candidate (Task 5: promising, with conditions)
- Gemma 4 12B Q5_K_M — comparison baseline
- No model download or inference is authorized during this documentation checkpoint.

## Next Priority
- Maximum-Capability Pipeline Reassessment — source-code investigation (not yet performed).