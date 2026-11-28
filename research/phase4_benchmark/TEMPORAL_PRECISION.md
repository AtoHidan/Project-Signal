# Temporal Precision Limitation (Phase 4 Benchmark)

Status: known, accepted engineering limitation. Documented per research-director
instruction; not a creative intervention and not a production change.

## What the benchmark does

- Perception samples the source **uniformly and deterministically** across the
  whole footage (`perception_sample_interval_s = 2.0`, capped at
  `max_perception_frames = 400`). Uniform coverage is an engineering choice; the
  model never selects which frames to perceive during the base pass.
- Frames are grouped into batches (`perception_batch_frames = 16`) to fit the
  Qwen3-VL context window. Each batch is one perception request.
- Every evidence row produced by a batch is grounded to that batch's **midpoint
  timestamp** (`batch_mid = (first_frame_t + last_frame_t) / 2`), or to an
  explicit `...s` token parsed from the model text when present
  (`perception._ts`). Rows are never left at `0.0`.

## The limitation

Because a whole batch shares one midpoint timestamp, the **effective temporal
resolution of perception evidence is the batch span, not the individual frame**:

```
batch span ≈ perception_sample_interval_s × perception_batch_frames
           = 2.0 s × 16
           ≈ 32 s
```

So a perception observation is localized to a ~32 s window (its batch), not to a
specific frame or second. Two events inside the same batch are not temporally
separated by the base perception evidence.

## Consequences

- Creative spans reference grounded timestamps, but those timestamps carry up to
  ~±16 s of inherent uncertainty from batching.
- Fine-grained "what happened at second X" questions cannot be answered from the
  base pass alone; the model may elect `inspect_media` (go-finer) on a chosen
  interval, which performs NEW perception at finer sampling
  (`0.5 s` interval, `max_frames_per_inspect = 12`) and is logged as a model
  decision. This is the intended mitigation and is model-driven, not automatic.
- The controller's evidence prompt is additionally bounded to the declared token
  budget via uniform-coverage truncation (`orchestrator._bound_text`, first + last
  always kept) so evidence still spans the entire footage despite the context
  limit; full evidence is never deleted from the store.

## Recovery / checkpointing (related guarantee)

Perception is checkpointed **per batch** (atomic cache write + per-batch store
append) before the next batch starts. An interruption mid-pass leaves a
recoverable checkpoint (`done_batches < total_batches`); a restart resumes from
the first incomplete batch and does not re-run completed batches. See
`perception.perception_pass` and `tests/test_perception_resume.py`.