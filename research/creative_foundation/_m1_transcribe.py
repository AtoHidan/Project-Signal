import time
from research.creative_foundation import analyze as A
from research.phase4_benchmark.safety import SafetyController
from research.phase4_benchmark import safety

GB = 1024 ** 3
safety.set_phase("idle")
ctrl = SafetyController({"min_ram_free_bytes": 4 * GB, "min_commit_free_bytes": 4 * GB,
                         "min_vram_free_bytes": 2 * GB, "gpu_total_bytes": 16 * GB,
                         "abort_on": ["memory_pressure"]}, abort_proc=lambda: None, interval=2.0)
ctrl.start()
try:
    for v in ("zombie", "rust"):
        fp = A.fingerprint(A.VIDEOS[v])
        d = A.CACHE / f"{v}_{fp}"
        safety.set_phase("transcript")
        t0 = time.perf_counter()
        out = A.stage_transcript(v, d, force=False, ctrl=ctrl)
        dt = time.perf_counter() - t0
        s = safety.snapshot(16 * GB)
        print(f"{v}: transcript wall={dt:.1f}s segments={len(out['segments'])} lang={out['language']} "
              f"free(G) ram={s['ram_free_bytes']/GB:.1f} commit={(s['commit_free_bytes'] or 0)/GB:.1f} "
              f"vram={(s['vram_free_bytes'] or 0)/GB:.1f}", flush=True)
finally:
    ctrl.stop()
print("==== transcription done ====", flush=True)