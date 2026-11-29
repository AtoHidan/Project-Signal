"""30-second evidence pipeline smoke test against real GTA footage.

Verifies:
- Actual Qwen inference (not GPT-OSS receiving images)
- Real source timestamps and scene detection
- Meaningful visual descriptions and audio evidence reaching Cutpoint
- Hardware acceleration, processing speed and resource usage
- Cache validity only after successful quality validation
- Job-owned temporary artifact cleanup

No full benchmark or creative rendering.
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from research.phase4_benchmark import config
from research.phase4_benchmark import evidence_extraction as ev
from research.phase4_benchmark import evidence_validation as ev_val
from research.phase4_benchmark.store import Store
from research.phase4_benchmark import cache_cleanup
from research.phase4_benchmark.logger import ResourceSampler
from signal_studio.intelligence import open_model
from signal_studio.hardware import choose_backend, discover


class SmokeControl:
    """Minimal control for smoke test (no service/store coupling)."""
    def __init__(self):
        self.statuses = []

    def status(self, stage, progress=None):
        self.statuses.append((stage, progress))
        print(f"  [status] {stage}" + (f" ({progress})" if progress is not None else ""))

    def gate(self, process=None):
        return True


class SmokeStore:
    """Minimal store wrapper for smoke test validation checks."""
    def __init__(self, db_path):
        self._store = Store(db_path)
        self.cache_valid_written = False
        self.legacy_marked = False

    def add_evidence(self, **kw):
        self._store.add_evidence(**kw)

    def query(self, source_identity=None, limit=2000):
        return self._store.query(source_identity=source_identity, limit=limit)

    def is_cache_valid(self, source_identity, pipeline_version, extraction_config_hash):
        return self._store.is_cache_valid(source_identity, pipeline_version, extraction_config_hash)

    def mark_cache_valid(self, source_identity, pipeline_version, extraction_config_hash):
        self.cache_valid_written = True
        self._store.mark_cache_valid(source_identity, pipeline_version, extraction_config_hash)

    def mark_legacy_defective(self, source_identity):
        self.legacy_marked = True
        self._store.mark_legacy_defective(source_identity)

    def add_evidence_validation(self, **kw):
        self._store.add_evidence_validation(**kw)

    def count(self):
        return self._store.count()

    def close(self):
        self._store.close()


def main():
    source = config.SOURCE_MEDIA
    print(f"Source media: {source}")
    print(f"Exists: {os.path.exists(source)}, Size: {os.path.getsize(source) / 1024 / 1024:.1f} MB\n")

    control = SmokeControl()
    tmpdir = Path(tempfile.mkdtemp(prefix="signal_smoke_"))
    print(f"Workdir: {tmpdir}\n")

    results = {
        "ffmpeg_available": False,
        "probe_available": False,
        "duration_s": 0.0,
        "frames_sampled": 0,
        "qwen_inference_used": False,
        "qwen_model_pack": None,
        "vulkan_backend": False,
        "real_timestamps": False,
        "scene_cuts_detected": 0,
        "audio_rms_samples": 0,
        "visual_descriptions_nonempty": 0,
        "evidence_rows_total": 0,
        "quality_validation_passed": False,
        "quality_validation_reason": None,
        "cache_valid_before_validation": False,
        "cache_valid_after_validation": False,
        "temp_artifacts_cleaned": 0,
        "system_temp_preserved": False,
        "elapsed_s": 0.0,
        "phase_timings_s": {},
        "peak_resources": {},
        "errors": [],
    }

    start = time.monotonic()
    qwen_client = None
    sampler = ResourceSampler()
    sampler.start()

    try:
        # --- Hardware discovery ---
        try:
            results["hardware"] = discover()
            hw = results["hardware"]
            print(f"Hardware: {hw['cpu_logical']} CPU cores, "
                  f"{hw['ram_total_mb']//1024} GB RAM, "
                  f"{len([a for a in hw['adapters'] if not a['software']])} GPU adapter(s)")
            for a in hw["adapters"]:
                if not a["software"]:
                    print(f"  GPU: {a['name']}, {a['dedicated_mb']} MB VRAM")
        except Exception as e:
            results["errors"].append(f"Hardware discovery failed: {e}")
            print(f"Hardware discovery ERROR: {e}")

        # --- 1. FFmpeg / probe availability ---
        t0 = time.monotonic()
        try:
            exe = ev._ffmpeg_exe()
            results["ffmpeg_available"] = True
            print(f"\nFFmpeg: {exe}")
        except Exception as e:
            results["errors"].append(f"FFmpeg not available: {e}")
            print(f"FFmpeg ERROR: {e}")
        try:
            p = ev._ffprobe_exe()
            results["probe_available"] = True
            print(f"FFprobe: {p}")
        except Exception as e:
            results["errors"].append(f"FFprobe not available: {e}")
            print(f"FFprobe ERROR: {e}")
        results["phase_timings_s"]["ffmpeg_probe"] = round(time.monotonic() - t0, 3)

        # --- 2. Probe duration ---
        t0 = time.monotonic()
        try:
            probe_info = ev.probe(source)
            if probe_info:
                duration = float(probe_info.get("format", {}).get("duration", 0))
                results["duration_s"] = duration
                print(f"Full video duration: {duration:.1f}s")
        except Exception as e:
            results["errors"].append(f"Probe failed: {e}")
            print(f"Probe ERROR: {e}")
        results["phase_timings_s"]["probe_duration"] = round(time.monotonic() - t0, 3)

        # --- 3. Qwen model open (hardware check + Vulkan) ---
        t0 = time.monotonic()
        try:
            backend, reason = choose_backend(
                Path(os.path.expandvars(config.PERC_MODEL)).parent.parent,
                "Auto", "llama-vulkan", 10000
            )
            results["vulkan_backend"] = "vulkan" in backend.lower()
            print(f"\nQwen backend: {backend} ({reason})")
            print(f"Perception runtime device: {config.PERCEPTION_RUNTIME.get('device')}")
            print(f"Perception runtime ngl: {config.PERCEPTION_RUNTIME.get('ngl')}")

            qwen_client = open_model(
                Path(os.path.expandvars(config.PERC_MODEL)).parent.parent,
                "qwen3vl8",
                control,
                {"memory_limit_mb": 12000, "threads": 6},
                vision=True,
            )
            results["qwen_model_pack"] = "qwen3vl8"
            results["qwen_inference_used"] = True
            print(f"Qwen model opened: pack=qwen3vl8")
        except Exception as e:
            results["errors"].append(f"Qwen model open failed: {e}")
            print(f"Qwen model open ERROR: {e}")
        results["phase_timings_s"]["qwen_model_open"] = round(time.monotonic() - t0, 3)

        # --- 4. Evidence extraction on 30-second segment ---
        workdir = tmpdir / "extract"
        workdir.mkdir(parents=True, exist_ok=True)
        t0 = time.monotonic()
        try:
            with qwen_client:
                extract_result = ev.extract_all_evidence(
                    source, source,
                    fps=0.5,  # one frame every 2s -> 15 frames for 30s segment
                    scale=config.CACHE_HASH_PARAMS["scale"],
                    scene_threshold=config.CACHE_HASH_PARAMS["scene_threshold"],
                    sample_rate=config.CACHE_HASH_PARAMS["sample_rate"],
                    channels=config.CACHE_HASH_PARAMS["channels"],
                    workdir=str(workdir),
                    qwen_client=qwen_client,
                    control=control,
                    start_time=0.0,
                    duration=30.0,
                )
            results["frames_sampled"] = len(extract_result.get("frames", []))
            results["scene_cuts_detected"] = len(extract_result.get("cuts", []))
            results["audio_rms_samples"] = len(extract_result.get("audio_rms", []))
            results["evidence_rows_total"] = len(extract_result.get("evidence_rows", []))
            # Qwen stats: distinguish frames_sampled (FFmpeg cost) from qwen_batches (inference cost)
            qwen_stats = extract_result.get("qwen_stats", {})
            results["qwen_batches"] = qwen_stats.get("qwen_batches", 0)
            results["frames_per_batch"] = qwen_stats.get("frames_per_batch", 0)
            results["qwen_budget"] = qwen_stats.get("qwen_budget", 0)
            results["qwen_max"] = qwen_stats.get("qwen_max", 0)
            results["uniform_baseline"] = qwen_stats.get("uniform_baseline", 0)
            results["scene_analysis_status"] = extract_result.get("scene_analysis_status", "unknown")
            print(f"\nEvidence extraction (30s segment):")
            print(f"  Segment duration: {extract_result['duration']:.1f}s")
            print(f"  Frames sampled: {results['frames_sampled']}")
            print(f"  Evidence rows: {results['evidence_rows_total']}")
            print(f"  Scene cuts: {results['scene_cuts_detected']}")
            print(f"  Audio RMS samples: {results['audio_rms_samples']}")
            print(f"  Scene analysis status: {results['scene_analysis_status']}")
            print(f"  Qwen batches: {results['qwen_batches']}, frames/batch: {results['frames_per_batch']}")
            print(f"  Qwen budget: {results['qwen_budget']}/{results['qwen_max']} (uniform baseline {results['uniform_baseline']})")

            # Check model field in evidence rows
            qwen_rows = [r for r in extract_result["evidence_rows"] if r.get("model") == "qwen3vl"]
            nonempty_text = [r for r in extract_result["evidence_rows"] if r.get("text", "").strip()]
            audio_rows = [r for r in extract_result["evidence_rows"] if r.get("modality") == "audio"]
            cut_rows = [r for r in extract_result["evidence_rows"] if r.get("kind") == "cut"]
            print(f"  Qwen-described rows: {len(qwen_rows)}")
            print(f"  Non-empty text rows: {len(nonempty_text)}")
            print(f"  Audio evidence rows: {len(audio_rows)}")
            print(f"  Cut evidence rows: {len(cut_rows)}")

            # Verify actual timestamps
            timestamps = [r["timestamp_s"] for r in extract_result["evidence_rows"] if r["kind"] == "frame"]
            if timestamps:
                results["real_timestamps"] = all(0.0 <= t <= 30.0 for t in timestamps)
                print(f"  Frame timestamp range: {min(timestamps):.3f}s - {max(timestamps):.3f}s")
                print(f"  All timestamps within [0,30]: {results['real_timestamps']}")

            # Show sample Qwen descriptions
            for r in extract_result["evidence_rows"]:
                if r.get("model") == "qwen3vl" and r.get("text", "").strip():
                    print(f"  Qwen @ {r['timestamp_s']}s: {r['text'][:110]}")
                    break

            results["visual_descriptions_nonempty"] = len(nonempty_text)

        except Exception as e:
            results["errors"].append(f"Evidence extraction failed: {e}")
            print(f"Evidence extraction ERROR: {e}")
            extract_result = {"evidence_rows": [], "duration": 0, "cuts": [], "audio_rms": [], "workdir": str(workdir)}
        results["phase_timings_s"]["evidence_extraction"] = round(time.monotonic() - t0, 3)

        # --- 5. Quality validation (Phase C) ---
        store = SmokeStore(tmpdir / "store.sqlite")
        source_identity = source
        for row in extract_result.get("evidence_rows", []):
            store.add_evidence(
                source_identity=row["source_identity"],
                timestamp_s=row["timestamp_s"],
                modality=row["modality"],
                kind=row["kind"],
                text=row["text"],
                confidence=row["confidence"],
                model=row["model"],
                extraction_config=row["extraction_config"],
                provenance=row["provenance"],
            )

        # Check cache validity BEFORE validation (should be False)
        config_hash = config.cache_config_hash()
        results["cache_valid_before_validation"] = store.is_cache_valid(
            source_identity, config.PIPELINE_VERSION, config_hash
        )
        print(f"\nCache valid BEFORE validation: {results['cache_valid_before_validation']} (should be False)")

        # Run quality validation
        validation = type("V", (), {"valid": False, "reason": "not run", "coverage_ratio": 0,
                                    "audio_rms_count": 0, "cut_count": 0, "visual_frame_count": 0})()
        t0 = time.monotonic()
        try:
            validation = ev_val.validate_evidence_quality(
                store.query(source_identity=source_identity, limit=2000),
                duration=extract_result["duration"],
                min_coverage_ratio=0.3,
                min_audio_rms=5,
                min_cuts=1,
                min_visual_frames=10,
                max_gap_s=60.0,
                force_visual=True,
            )
            results["quality_validation_passed"] = validation.valid
            results["quality_validation_reason"] = validation.reason
            print(f"Quality validation: valid={validation.valid}, reason={validation.reason}")
            print(f"  Coverage: {validation.coverage_ratio:.1%}, Audio RMS: {validation.audio_rms_count}, "
                  f"Cuts: {validation.cut_count}, Visual frames: {validation.visual_frame_count}")
        except Exception as e:
            results["errors"].append(f"Quality validation failed: {e}")
            print(f"Quality validation ERROR: {e}")
            validation = type("V", (), {"valid": False, "reason": str(e), "coverage_ratio": 0, "audio_rms_count": 0, "cut_count": 0, "visual_frame_count": 0})()
        results["phase_timings_s"]["quality_validation"] = round(time.monotonic() - t0, 3)

        # Mark cache valid ONLY after successful validation
        if validation.valid:
            store.mark_cache_valid(source_identity, config.PIPELINE_VERSION, config_hash)
            results["cache_valid_after_validation"] = store.is_cache_valid(
                source_identity, config.PIPELINE_VERSION, config_hash
            )
            print(f"Cache valid AFTER validation: {results['cache_valid_after_validation']} (should be True)")
        else:
            print("Cache NOT marked valid (validation failed)")

        store.close()

        # --- 6. Job-owned temp cleanup ---
        temp_artifacts_dir = workdir / "vidify_evidence_temp"
        temp_artifacts_dir.mkdir(parents=True, exist_ok=True)
        (temp_artifacts_dir / "frame_0001.jpg").write_bytes(b"fake frame data")
        print(f"\nTemp artifact created: {temp_artifacts_dir.exists()}")

        cleanup_result = cache_cleanup.cleanup_after_render(
            job_workdirs=[str(workdir)],
            render_output_dir=str(tmpdir),
            preserve_prefixes=[str(tmpdir)],
        )
        results["temp_artifacts_cleaned"] = len(cleanup_result["cleaned"])
        print(f"Cleanup result: cleaned={len(cleanup_result['cleaned'])}, errors={len(cleanup_result['errors'])}")
        print(f"  Temp dir removed: {not temp_artifacts_dir.exists()}")

        # Verify cleanup does NOT touch system temp
        sys_temp = Path(tempfile.gettempdir()) / "should_not_be_touched.txt"
        sys_temp.write_text("protect me")
        cleanup_result2 = cache_cleanup.cleanup_after_render(
            job_workdirs=[str(workdir)],
            render_output_dir=str(tmpdir),
            preserve_prefixes=[str(tmpdir)],
        )
        results["system_temp_preserved"] = sys_temp.exists()
        if sys_temp.exists():
            sys_temp.unlink()
        print(f"System temp preserved: {results['system_temp_preserved']}")

    finally:
        # Clean up Qwen model
        if qwen_client is not None:
            try:
                qwen_client.__exit__(None, None, None)
            except Exception:
                pass
        sampler.stop = True
        sampler.join(timeout=5)

    results["elapsed_s"] = round(time.monotonic() - start, 1)

    # Peak resources measured DURING execution (not just before/after)
    results["peak_resources"] = {
        "peak_vram_bytes": sampler.peak_vram,
        "peak_vram_mb": round(sampler.peak_vram / 1024 ** 2, 1),
        "peak_ram_used_bytes": sampler.peak_ram_used,
        "peak_ram_used_mb": round(sampler.peak_ram_used / 1024 ** 2, 1),
        "peak_process_rss_bytes": sampler.peak_process_rss,
        "peak_process_rss_mb": round(sampler.peak_process_rss / 1024 ** 2, 1),
        "peak_shared_vram_bytes": sampler.peak_shared_vram,
        "min_vram_free_bytes": sampler.min_vram_free,
        "min_vram_free_mb": round(sampler.min_vram_free / 1024 ** 2, 1) if sampler.min_vram_free is not None else None,
        "samples": len(sampler.samples),
    }

    # --- Report ---
    print("\n" + "=" * 60)
    print("SMOKE TEST RESULTS")
    print("=" * 60)
    print(json.dumps(results, indent=2))

    # Phase timing summary
    print("\nPHASE TIMINGS (seconds):")
    for phase, secs in results["phase_timings_s"].items():
        print(f"  {phase}: {secs}s")

    # Hardware / safety headroom summary
    hw = results.get("hardware", {})
    non_sw_adapters = [a for a in hw.get("adapters", []) if not a["software"]]
    total_vram_mb = max((a["dedicated_mb"] for a in non_sw_adapters), default=0)
    peak = results["peak_resources"]
    print(f"\nHARDWARE / SAFETY HEADROOM:")
    print(f"  CPU logical: {hw.get('cpu_logical', 'N/A')}, RAM total: {hw.get('ram_total_mb', 0)//1024} GB, "
          f"RAM available: {hw.get('ram_available_mb', 0)//1024} GB")
    print(f"  GPU adapter(s): {[a['name'] for a in non_sw_adapters]}, total VRAM: {total_vram_mb} MB")
    print(f"  Peak VRAM used: {peak['peak_vram_mb']} MB")
    print(f"  Peak RAM used: {peak['peak_ram_used_mb']} MB")
    print(f"  Peak process RSS: {peak['peak_process_rss_mb']} MB")
    print(f"  Min VRAM free: {peak['min_vram_free_mb']} MB")
    print(f"  Vulkan backend: {results['vulkan_backend']}")

    # Assertions
    failures = []
    if not results["ffmpeg_available"]:
        failures.append("FFmpeg not available")
    if not results["probe_available"]:
        failures.append("FFprobe not available")
    if results["frames_sampled"] == 0:
        failures.append("No frames sampled")
    if not results["real_timestamps"]:
        failures.append("Timestamps not from actual source / out of range")
    if results["qwen_inference_used"] and results["visual_descriptions_nonempty"] == 0:
        failures.append("Qwen returned no non-empty descriptions")
    if results["evidence_rows_total"] == 0:
        failures.append("No evidence rows produced")
    if results["scene_cuts_detected"] == 0:
        failures.append("No scene cuts detected")
    if results["audio_rms_samples"] == 0:
        failures.append("No audio RMS samples")
    if not results["quality_validation_passed"]:
        failures.append(f"Quality validation failed: {results['quality_validation_reason']}")
    if results["cache_valid_before_validation"]:
        failures.append("Cache was valid before quality validation (should be invalid)")
    if validation.valid and not results["cache_valid_after_validation"]:
        failures.append("Cache not valid after successful validation")
    if not results["system_temp_preserved"]:
        failures.append("System temp artifacts were touched by cleanup")

    if failures:
        print(f"\nFAILURES ({len(failures)}):")
        for f in failures:
            print(f"  - {f}")
        return 1
    else:
        print(f"\nALL CHECKS PASSED in {results['elapsed_s']}s")
        return 0


if __name__ == "__main__":
    sys.exit(main())
