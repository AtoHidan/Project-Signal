# Research Manifest

## Overview
PROJECT SIGNAL research artifacts from Tasks 17-24 and Phase 3 model reassessment.

## Directory Structure
- esearch/model_reassessment/ - Phase 3 model and architecture reassessment
- esearch/narrative_intelligence/ - Task 22 cross-window narrative intelligence
- esearch/humor_editorial_intelligence/ - Task 23 humor and editorial intelligence
- esearch/hybrid_synthesis/ - Task 24 controlled hybrid synthesis
- esearch/semantic_coverage_v2/ - Task 21E.1 evidence timeline and coverage

## Key Reports
- model_reassessment/model_reassessment_report.md - Phase 3 Task 1 report
- model_reassessment/independent_review_011.md - Independent Review 011
- model_reassessment/maximum_capability_research.md - Phase 3 Task 2 (pending)
- 
arrative_intelligence/report.md - Task 22 report
- 
arrative_intelligence/independent_review_008.md - Review 008
- humor_editorial_intelligence/task23_report.md - Task 23 report
- humor_editorial_intelligence/independent_review_009.md - Review 009
- hybrid_synthesis/task24_report.md - Task 24 report
- hybrid_synthesis/independent_review_010.md - Review 010

## Large Artifacts (Local Only, Not in Git)
- Model weights: SIGNAL V0.3 BACKUP/appdata/SIGNAL/models/
- Whisper models: dist/v0.6/SIGNAL/_internal/runtimes/whisper-vulkan/
- Raw model responses: preserved in Kilo temp root
- Frame images: esearch/semantic_coverage_v2/frame_*.jpg

## Research Scripts
- esearch/semantic_coverage_v2/run_coverage_v2.py - Coverage runner
- esearch/semantic_coverage_v2/assemble_timeline.py - Timeline assembler
- esearch/narrative_intelligence/run_task22.py - Task 22 runner
- esearch/humor_editorial_intelligence/run_task23.py - Task 23 runner
- esearch/hybrid_synthesis/run_task24.py - Task 24 runner

## Provisional Model Selection
- gpt-oss-20b MXFP4 (12.11 GB) - recommended for next controlled evaluation
- Gemma 4 12B Q5_K_M (8.41 GB) - comparison baseline
- No model download or inference authorized during this checkpoint

