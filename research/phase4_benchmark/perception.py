"""Uniform, cached, single-pass perception (PLAN.md v2 4.1, req 6).

Deterministic uniform sampling (engineering coverage) -> Qwen3-VL (model
perception). Results are cached PERSISTENTLY (cross-attempt) keyed by a source
fingerprint, giving checkpoint recovery for the expensive perception phase. New
evidence is temporally grounded (per-batch frame timestamps; never 0.0). Raw
perception responses are persisted for auditability. The perception CLIENT and
FRAME EXTRACTOR are injectable for offline tests.
"""
import base64
import hashlib
import json
import os
import subprocess
from pathlib import Path

from . import config

CONTRACT_VERSION = "v1"  # bump when the perception prompt contract changes (cache invalidation)


class PerceptionClient:
    """Interface: perceive(frames, transcript_text, frame_times) -> parsed dict
    with keys directly_observed / inferences / uncertainties / transcript_alignment."""

    def perceive(self, frames, transcript_text="", frame_times=None):
        raise NotImplementedError


def extract_uniform_frames(source, duration, interval, max_frames, out_dir, ffmpeg=None):
    """Deterministic uniform coverage across the whole source (no creative
    selection). Returns [(timestamp, path)]."""
    ffmpeg = ffmpeg or config.FFMPEG
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    n = max(1, min(max_frames, int(duration // interval) + 1))
    step = duration / n if n else interval
    frames = []
    for i in range(n):
        t = round(i * step, 2)
        fp = out / f"perc_{i:04d}.jpg"
        subprocess.run([ffmpeg, "-ss", f"{t:.2f}", "-i", source, "-frames:v", "1", str(fp), "-y"],
                       capture_output=True, timeout=60)
        if fp.exists():
            frames.append((t, str(fp)))
    return frames


def _default_extractor(source, info, interval, max_frames, out_dir):
    return extract_uniform_frames(source, info["duration"], interval, max_frames, out_dir)


# ---------------- persistent cache (checkpoint recovery) ----------------
def fingerprint(source, sample_interval, max_frames, model="Qwen3VL-8B-Instruct-Q4_K_M",
                mmproj="", transcript="", batch=16):
    p = Path(source)
    st = p.stat()
    h = hashlib.sha1()
    h.update(f"{st.st_size}|{st.st_mtime_ns}|{sample_interval}|{max_frames}|{model}|"
             f"{mmproj}|{CONTRACT_VERSION}|{batch}|{transcript}".encode())
    return h.hexdigest()[:16]


def _cache_path(fp):
    d = config.CACHE_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d / f"perception_{fp}.json"


def cache_load(fp):
    p = _cache_path(fp)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def cache_save(fp, rows, raw, done_batches=0, total_batches=0):
    """ATOMIC checkpoint. Called after EVERY completed batch so an interruption
    mid-pass leaves a recoverable checkpoint (done_batches < total_batches), not
    only after the whole pass."""
    p = _cache_path(fp)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"rows": rows, "raw": raw,
                               "done_batches": done_batches,
                               "total_batches": total_batches}, ensure_ascii=False),
                   encoding="utf-8")
    os.replace(tmp, p)  # atomic on same filesystem


def perception_pass(source, info, store, logger, client, transcript_text="",
                    sample_interval=None, max_frames=None, out_dir=None,
                    frame_extractor=None, source_identity=None):
    """Run (or resume) uniform perception with PER-BATCH checkpointing.

    Each completed batch is (a) appended to the store and (b) atomically
    checkpointed to the persistent cache BEFORE the next batch starts. An
    interruption mid-pass therefore leaves a recoverable checkpoint; a restart
    resumes from the first incomplete batch and never re-runs completed batches.

    Returns the number of evidence rows added to THIS store during this call.
    """
    sample_interval = sample_interval or config.BUDGETS["perception_sample_interval_s"]
    max_frames = max_frames or config.BUDGETS["max_perception_frames"]
    source_identity = source_identity or str(source)
    out_dir = out_dir or (config.export_dir("perception"))
    batch = config.BUDGETS.get("perception_batch_frames", 16)
    fp = fingerprint(source, sample_interval, max_frames, mmproj=config.PERC_MMPROJ,
                     transcript=transcript_text, batch=batch)

    cached = cache_load(fp)
    cached_rows = list(cached.get("rows", [])) if cached else []
    cached_raw = list(cached.get("raw", [])) if cached else []
    done = int(cached.get("done_batches", 0)) if cached else 0

    extractor = frame_extractor or _default_extractor
    frames = extractor(source, info, sample_interval, max_frames, out_dir)
    total_batches = (len(frames) + batch - 1) // batch if frames else 0

    # Defensive: a stale/corrupt checkpoint that claims more batches than the
    # (deterministic) frame set implies a fingerprint collision -> reset.
    if done > total_batches:
        if logger:
            logger.log("perception_checkpoint_reset", actor="engineering", done_batches=done,
                       total_batches=total_batches, fingerprint=fp)
        cached_rows, cached_raw, done = [], [], 0

    added = 0
    have = store.perception_cached(source_identity)

    # Rehydrate already-completed batches into a FRESH store (cross-attempt reuse,
    # or resume into a new export dir). If the store already holds them (same-run
    # resume) we do not re-add, avoiding duplicates.
    if have == 0 and cached_rows and done > 0:
        for r in cached_rows:
            store.add_evidence(r["source_identity"], r["timestamp_s"], r["modality"], r["kind"],
                               r["text"], r["confidence"], r["model"], r["extraction_config"],
                               r["provenance"]); added += 1
        if logger:
            logger.log("perception_rehydrate", actor="engineering", rows=added,
                       done_batches=done, total_batches=total_batches, fingerprint=fp)

    # Fully checkpointed already (and store consistent) -> nothing to compute.
    if total_batches > 0 and done >= total_batches:
        if logger:
            logger.log("perception_cache_reused", actor="engineering", rows=len(cached_rows),
                       done_batches=done, total_batches=total_batches, fingerprint=fp)
        return added

    # Pathological: store has perception rows but no checkpoint (e.g. legacy run).
    # Treat the store as authoritative to avoid duplicate evidence.
    if have > 0 and not cached_rows and done == 0:
        if logger:
            logger.log("perception_store_authoritative", actor="engineering", rows=have,
                       note="no checkpoint; store treated as complete to avoid duplication")
        return 0

    if logger:
        logger.log("perception_start", actor="engineering", frames=len(frames),
                   sample_interval=sample_interval, fingerprint=fp, batch=batch,
                   done_batches=done, total_batches=total_batches, resuming=done > 0)

    for b in range(done, total_batches):
        chunk = frames[b * batch:(b + 1) * batch]
        ftimes = [t for t, _ in chunk]
        mid = round((ftimes[0] + ftimes[-1]) / 2.0, 2) if ftimes else 0.0
        res = client.perceive(chunk, transcript_text, ftimes) or {}
        cached_raw.append({"batch": b, "frames": ftimes, "response": res})

        batch_rows = []
        for k, kind, conf in (("directly_observed", "observation", "directly supported"),
                              ("inferences", "inference", "inferred"),
                              ("uncertainties", "uncertainty", "unknown")):
            for x in res.get(k, []) or []:
                batch_rows.append({"source_identity": source_identity, "timestamp_s": _ts(x, mid),
                                   "modality": "visual", "kind": kind, "text": _as_text(x),
                                   "confidence": conf, "model": "Qwen3VL-8B-Instruct-Q4_K_M",
                                   "extraction_config": {"sample_interval": sample_interval, "batch_mid": mid},
                                   "provenance": "perception"})
        ta = res.get("transcript_alignment")
        if ta:
            batch_rows.append({"source_identity": source_identity, "timestamp_s": _ts(ta, mid),
                               "modality": "transcript", "kind": "observation", "text": _as_text(ta),
                               "confidence": "transcript provided", "model": "Qwen3VL-8B-Instruct-Q4_K_M",
                               "extraction_config": {"sample_interval": sample_interval, "batch_mid": mid},
                               "provenance": "perception"})

        # (a) persist THIS batch to the store immediately (survives interruption)
        for r in batch_rows:
            store.add_evidence(r["source_identity"], r["timestamp_s"], r["modality"], r["kind"],
                               r["text"], r["confidence"], r["model"], r["extraction_config"],
                               r["provenance"])
            added += 1
        cached_rows.extend(batch_rows)
        done = b + 1
        # (b) ATOMIC per-batch checkpoint BEFORE the next batch (recovery point)
        cache_save(fp, cached_rows, cached_raw, done_batches=done, total_batches=total_batches)
        if logger:
            logger.log("perception_batch", actor="model", batch=b, frames=len(chunk), mid=mid,
                       done_batches=done, total_batches=total_batches, rows=len(batch_rows))

    if logger:
        logger.log("perception_done", actor="model", rows=len(cached_rows), frames=len(frames),
                   fingerprint=fp, cached=True, done_batches=done, total_batches=total_batches)
    return added


def _as_text(x):
    if isinstance(x, str):
        return x
    try:
        return json.dumps(x, ensure_ascii=False)
    except Exception:
        return str(x)


def _ts(text, default=0.0):
    import re
    if not isinstance(text, str):
        try:
            text = json.dumps(text, ensure_ascii=False)
        except Exception:
            text = str(text)
    m = re.search(r"(\d{1,3}(?:\.\d+)?)\s*s\b", text or "")
    if m:
        try:
            return float(m.group(1))
        except Exception:
            pass
    return default