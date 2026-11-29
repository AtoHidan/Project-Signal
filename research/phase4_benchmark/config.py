"""Configuration: paths, declared budgets, runtimes, safety thresholds.

Reuses the validated Phase 4 Task 1 model/runtime configuration (no new model
downloads, no controller optimization). Budgets are declared BEFORE the run and
enforced by the orchestrator/wrapper (PLAN.md v2 9).
"""
import hashlib
import json
import os
from pathlib import Path

ART = Path(__file__).resolve().parent
ROOT = ART.parents[1]  # repo root
POC_CONFIG = ROOT / "research" / "active_investigation" / "phase4_task1" / "config.json"

_poc = json.loads(POC_CONFIG.read_text(encoding="utf-8"))


def expand(p):
    return os.path.expandvars(
        str(p).replace("%LOCALAPPDATA%", os.environ.get("LOCALAPPDATA", ""))
        .replace("%USERPROFILE%", os.environ.get("USERPROFILE", ""))
    )


# ---- source + models (read-only) ----
SOURCE_MEDIA = str(ROOT / "media" / "gameplay" / "GTA 6 – CRAZY 5-Star Police Chase & Rampage at Vice Ocean Beach!.webm")
FFMPEG = expand(_poc["ffmpeg"])
EXE = expand(_poc["models"]["llama_server"])
CTRL_MODEL = expand(_poc["models"]["controller"])
PERC_MODEL = expand(_poc["models"]["perception"])
PERC_MMPROJ = expand(_poc["models"]["perception_mmproj"])

# ---- runtimes (inherited verbatim from validated PoC; NO optimization) ----
CONTROLLER_RUNTIME = dict(_poc["controller_runtime"])
PERCEPTION_RUNTIME = dict(_poc["perception_runtime"])

# ---- declared budgets (PLAN.md v2 9) ----
BUDGETS = {
    "perception_sample_interval_s": 2.0,   # uniform deterministic coverage
    "max_perception_frames": 400,          # hard cap on perception frames
    "max_inspect_calls": 3,                # model-driven go-finer cap
    "max_cumulative_inspected_seconds": 30.0,
    "max_frames_per_inspect": 12,
    "max_investigation_steps": 8,
    "max_completion_tokens": 8192,
    "max_wall_clock_seconds": 1800.0,
    "controller_max_tokens_per_step": 2048,
    "perception_max_tokens": 1536,
    "perception_batch_frames": 16,          # frames per perception request (fits ctx; deterministic)
    "short_form_cap_s": 180.0,             # renderer engineering limit (not creative)
}

# ---- adaptive Qwen inspection budgets (Standard review cond 3) ----
# Uniform full-density baseline: 1 frame per 1s across the segment.
# Qwen budget cap = 0.8 × uniform full-density count (below baseline).
# Justified exceptions (important events) may rise to 1.0 × uniform count.
ADAPTIVE_UNIFORM_FPS = 0.25        # low uniform density: 1 frame per 4s (coverage)
ADAPTIVE_TARGETED_FPS = 1.0        # dense targeted sampling inside prioritized windows
UNIFORM_FULL_DENSITY_FPS = 1.0     # uniform full-density baseline definition
ADAPTIVE_BUDGET_RATIO = 0.8        # Qwen budget below uniform baseline
ADAPTIVE_BUDGET_MAX_RATIO = 1.0    # justified exceptions cap

# ---- recalibrated motion thresholds (Standard review cond 2) ----
# SIGNAL frame-diff motion (signal_studio.analysis.visual_features) typical
# range: 0.01-0.15; 0.16 reference scale used in select_candidates.
MOTION_THRESHOLD_HIGH = 0.08       # important event (≈ half of 0.16 reference)
MOTION_THRESHOLD_SUSTAINED = 0.04  # continuous action (≈ quarter of 0.16 reference)
MOTION_SUSTAINED_MIN_SECONDS = 2.0  # sustained high motion must span ≥2s
DIALOGUE_MIN_CONFIDENCE = 0.5      # whisper transcript confidence floor
DIALOGUE_MOTION_MAX = 0.03         # quiet dialogue = low motion window

# ---- pipeline versioning (Vidify evidence pipeline upgrade) ----
PIPELINE_VERSION = "vidify-v1"
CACHE_HASH_PARAMS = {
    "pipeline_version": PIPELINE_VERSION,
    "fps": 1.0,
    "scale": "256:144",
    "scene_threshold": 0.25,
    "sample_rate": 16000,
    "channels": 1,
    "qwen3vl_perception_config": PERCEPTION_RUNTIME,
    "source_identity": str(SOURCE_MEDIA),
}

# Stable hash of the extraction/model configuration for cache fingerprinting.
# Serializes all CACHE_HASH_PARAMS values deterministically so any change to
# extraction or model configuration invalidates the cache.
def cache_config_hash() -> str:
    """Return a deterministic SHA-256 hash of the actual extraction/model config."""
    return hashlib.sha256(
        json.dumps(CACHE_HASH_PARAMS, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()


# Legacy defective cache exclusion (cutpoint-validation-02 audit)
LEGACY_DEFECTIVE_CACHE = {
    "perception_fac20e2f61dd80f1.json": {
        "reason": "sparse 31.9s batch-midpoint sampling; no audio_rms; no cut events",
        "defects": ["sparse_evidence", "no_audio_rms", "no_cuts", "batch_midpoint_timestamps"],
    }
}

# ---- resource safety (PoC pattern) ----
SAFETY = dict(_poc["resource_safety"])

# ---- output isolation ----
EXPORT_DIR = ART / "_export"           # autonomous outputs
CACHE_DIR = ART / "_cache"             # persistent perception cache (cross-attempt reuse)
DIAGNOSTIC_SUFFIX = "__ENGINEERING_DIAGNOSTIC__"  # fallback isolation (req 2)

# ---- ports (sequential; never simultaneous) ----
CTRL_PORT = 8099
PERC_PORT = 8100
HOST = "127.0.0.1"


def export_dir(name="run"):
    d = EXPORT_DIR / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def diagnostic_dir(name="run"):
    d = EXPORT_DIR / (name + DIAGNOSTIC_SUFFIX)
    d.mkdir(parents=True, exist_ok=True)
    return d