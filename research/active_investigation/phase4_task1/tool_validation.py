#!/usr/bin/env python3
"""Tool-level validation for inspect_media (Phase 4 Task 1).

Purpose: prove the inspect_media TOOL performs GENUINE new perception (fresh
Qwen3-VL over freshly extracted frames) and that new evidence persists across
store reopen. This is a TOOL CAPABILITY test, NOT the controller-driven A/B
experiment. The interval is chosen by the TEST HARNESS solely to exercise the
tool; it is NOT fed into any controller comparison and does NOT represent a
controller decision.
"""
import base64
import json
import re
import time
from pathlib import Path

import prototype as P
from evidence_store import EvidenceStore, load_initial_evidence

TEST_INTERVAL = (50.0, 56.0)  # harness-chosen to exercise the tool (ambiguous prone-person region)
FOCUS = "determine the state of the prone person and whether anyone is running"


def _derive_ts(text, default):
    m = re.search(r"(\d{1,3}(?:\.\d+)?)\s*s\b", text or "")
    if m:
        try:
            return float(m.group(1))
        except Exception:
            pass
    return default


def main():
    db = P.ART / "tool_validation_store.sqlite"
    if db.exists():
        db.unlink()
    store = EvidenceStore(db)
    n0 = load_initial_evidence(store, P.TIMELINE, "rust_40_90s")
    before = store.count()
    print(f"initial evidence: {n0}, store count before: {before}")

    frames, ctx_start, ctx_end = P.extract_frames(TEST_INTERVAL[0], TEST_INTERVAL[1],
                                                  P.LIM["max_frames_per_inspect"])
    print(f"extracted {len(frames)} fresh frames for context [{ctx_start},{ctx_end}]")
    content = []
    for t, fp in frames:
        b64 = base64.b64encode(open(fp, "rb").read()).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    content.append({"type": "text", "text": (P.PERCEPTION_CONTRACT % P.transcript_for(ctx_start, ctx_end))
                    + "\nFrames were sampled at these source timestamps (seconds): "
                    + ", ".join(f"{t:.2f}" for t, _ in frames)})
    default_ts = round((ctx_start + ctx_end) / 2.0, 2)

    v, met = P.safety_ok()
    if v:
        print("ABORT safety:", v, met); store.close(); return
    pproc, plog = P.start_perception()
    if not P.wait_health(P.PERC_PORT, pproc):
        print("perception failed to start"); P.stop_server(pproc, plog); store.close(); return
    t0 = time.time()
    pres = P.post_chat(P.PERC_PORT, [{"role": "user", "content": content}],
                       P.LIM["perception_max_tokens"], "tool_validation")
    P.stop_server(pproc, plog)
    print(f"perception latency {pres['latency_s']}s finish={pres['finish_reason']} tokens={pres['total_tokens']}")

    raw = pres["content"].strip()
    m = re.search(r"\{.*\}", raw, re.S)
    parsed = None
    if m:
        try:
            parsed = json.loads(m.group(0))
        except Exception:
            parsed = None
    cfg = {"model": "Qwen3VL-8B-Instruct-Q4_K_M", "interval": [ctx_start, ctx_end],
           "requested": list(TEST_INTERVAL), "focus": FOCUS, "frames": [t for t, _ in frames],
           "video_fps": P.CFG["perception_runtime"]["video_fps"], "test_chosen": True,
           "default_ts": default_ts}
    ids = []
    if parsed:
        for x in parsed.get("directly_observed", []):
            i, _ = store.add(P.SRC, _derive_ts(x, default_ts), "visual", "observation", x, "directly supported",
                             cfg["model"], cfg, provenance="inspect_media"); ids.append(i)
        for x in parsed.get("inferences", []):
            i, _ = store.add(P.SRC, _derive_ts(x, default_ts), "visual", "inference", x, "inferred",
                             cfg["model"], cfg, provenance="inspect_media"); ids.append(i)
        for x in parsed.get("uncertainties", []):
            i, _ = store.add(P.SRC, _derive_ts(x, default_ts), "visual", "uncertainty", x, "unknown",
                             cfg["model"], cfg, provenance="inspect_media"); ids.append(i)
        ta = parsed.get("transcript_alignment")
        if ta:
            i, _ = store.add(P.SRC, _derive_ts(ta, default_ts), "transcript", "observation", ta, "transcript provided",
                             cfg["model"], cfg, provenance="inspect_media"); ids.append(i)
    else:
        i, _ = store.add(P.SRC, default_ts, "visual", "observation", raw, "unparsed",
                         cfg["model"], cfg, provenance="inspect_media"); ids.append(i)

    after = store.count()
    # persistence: reopen and confirm new ids retrievable
    store.reopen()
    persisted_new = [i for i in ids if store.query(limit=1000) and any(r["id"] == i for r in store.query(limit=1000))]
    new_rows = [r for r in store.query(limit=1000) if r["provenance"] == "inspect_media"]
    result = {
        "test_interval": TEST_INTERVAL, "focus": FOCUS, "frames": [t for t, _ in frames],
        "perception": {"latency_s": pres["latency_s"], "finish_reason": pres["finish_reason"],
                       "total_tokens": pres["total_tokens"], "parsed_ok": parsed is not None,
                       "raw_excerpt": raw[:800]},
        "new_evidence_ids": ids, "count_before": before, "count_after": after,
        "new_evidence_persisted_after_reopen": len(new_rows),
        "new_rows": [{"id": r["id"], "kind": r["kind"], "modality": r["modality"],
                      "timestamp_s": r["timestamp_s"],
                      "text": r["text"][:200], "provenance": r["provenance"]} for r in new_rows],
        "note": "interval chosen by test harness to exercise the tool; not a controller decision; not part of A/B",
    }
    (P.ART / "tool_validation_result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    store.close()
    print(json.dumps({"new_ids": len(ids), "before": before, "after": after,
                      "persisted_new": len(new_rows), "parsed_ok": parsed is not None}, indent=2))


if __name__ == "__main__":
    main()