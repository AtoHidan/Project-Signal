"""Versioned, bounded preferences. Untrusted imported JSON is never executable."""
import copy
import json
import math
from pathlib import Path

VERSION = 5
FEATURES = {
    "detect_action": True, "detect_funny": True, "detect_cinematic": True,
    "reaction_analysis": True, "semantic_vision": False, "context_evaluation": True,
    "intelligent_cuts": True, "dynamic_zoom": True, "motion_tracking": True,
    "transitions": False, "slow_motion": False, "instant_replay": False,
    "freeze_frame": False, "visual_effects": False, "sound_effects": False,
    "background_music": False, "subtitles": True, "audio_enhancement": True,
    "intelligent_reframing": True, "ai_titles": True, "ai_descriptions": True,
    "hashtags": True, "custom_thumbnail": True, "creative_evaluation": True,
    "automatic_correction": True, "automatic_export": True,
    "automatic_publishing": False, "require_approval": True,
}
# No permissive settings for functionality that cannot currently execute safely.
UNAVAILABLE = {"automatic_publishing"}


def normalize(values, strict=False):
    from .config import DEFAULTS, STYLES
    if not isinstance(values, dict):
        raise ValueError("Configuration must be a JSON object.")
    version = values.get("schema_version",1)
    if type(version) is not int or version<1:
        raise ValueError("Configuration schema_version must be a positive integer.")
    if version > VERSION:
        raise ValueError("This configuration requires a newer SIGNAL version.")
    result = copy.deepcopy(DEFAULTS)
    result.update({"schema_version": VERSION, "features": FEATURES.copy(), "direction": "Adaptive AI",
                   "editing_intensity": 0.35, "semantic_budget": 3, "cpu_percent": 25,
                   "memory_limit_mb": 2048, "output_aspect": "9:16", "session_overrides": {},
                   "workflow":"Auto Produce","backend":"Auto","language_preferences":"el,en", "vocabulary":"",
                   "vision_model":"vision","reasoning_model":"writer","subtitle_mode":"Original","translation_target":"en",
                   "translation_method":"Separate transcription + translation"})
    result.update(creative_mode='Shitpost', creative_direction='', output_format='Short-form',
                  long_duration='AI duration', short_duration='15–30 seconds',
                  capture_dir='', model_dir='', capture_fps=60, capture_height=1080, capture_bitrate=16000,
                  replay_seconds=120, replay_enabled=False, capture_audio=True, capture_microphone=False,
                  capture_audio_device=-1, capture_mic_device=-1, auto_record=False, auto_process_capture=False,
                   auto_capture=False, auto_replay=False, strict_game_separation=True,
                  pause_on_game=True, tray_enabled=True, startup=False, overlay_opacity=0.95, overlay_scale=1.0,
                  overlay_position='Top right', overlay_indicator=True, animations=False,
                  hotkey_record='Ctrl+Shift+F9',hotkey_replay='Ctrl+Shift+F10',hotkey_bookmark='Ctrl+Shift+F11',hotkey_overlay='Ctrl+Shift+F8',
                  cache_limit_gb=2.0,scratch_days=7, auto_cleanup=True, online_assets=False,
                  music_volume=0.12,sfx_volume=0.25, noise_reduction=False,
                  audio_mode='Original',audio_gain_db=0.0,allow_reorder=False,basic_edit=False,
                  discord_enabled=False,discord_app_id='',discord_humorous=True,discord_game=False,discord_elapsed=True)
    values=copy.deepcopy(values)
    if version<5 and values.get('resolution')=='1080 × 1920':
        values['resolution']='Source appropriate'
    if 'output_format' not in values and values.get('output_aspect') in {'Original','1:1','4:5','16:9'}:
        result['output_format']='Custom aspect'
    if values.get("mode")=="Quality": values["mode"]="Unleashed"
    choices = {"mode": {"Light", "Balanced", "Unleashed"}, "style": set(STYLES),
               "layout": {"Preserve gameplay", "Fill frame (crop)","Adaptive studio"},
               "resolution": {"Source appropriate", "1080 × 1920", "720 × 1280"}, "encoder": {"CPU", "AMD AMF"},
               "audio_mode": {'Original','Balanced','Custom'},
               "model": {"tiny", "base", "small","large-v3"}, "language": {"auto", "el", "en","mixed"},
               "metadata_language": {"English", "Ελληνικά", "Bilingual"},
               "direction": {"Adaptive AI", "Natural / minimal", "Cinematic", "High energy"},
               "output_aspect": {"9:16", "16:9", "Original", "1:1", "4:5"},"workflow":{"Auto Produce","Auto Edit"},
               "creative_mode":{'Shitpost','Montage','AI decides'},
               "output_format":{'Short-form','Long-form','Both','Custom aspect'},
               "long_duration":{'AI duration','5–10 minutes','10–20 minutes','20–30 minutes'},
               "short_duration":{'Custom duration','15–30 seconds','30–60 seconds','60–180 seconds'},
               "overlay_position":{'Top right','Top left','Bottom right','Bottom left'},
               "backend":{"Auto","CPU","Vulkan"},"subtitle_mode":{"Original","Translated","Bilingual"},
               "translation_target":{"en","el","de","fr","es"},
               "translation_method":{"Separate transcription + translation","Native Whisper translation"},
               "vision_model":{"vision","qwen3vl","qwen3vl8"},"reasoning_model":{"writer","qwen3vl","qwen3vl8"}}
    bounds = {"threads": (1,8,int), "target_count": (1,20,int), "clip_seconds": (6,90,int),
              "threshold": (0.1,0.95,float), "reserve_gb": (0,100,float), "audio_track": (0,15,int),
              "editing_intensity": (0,1,float), "semantic_budget": (1,8,int),
              "cpu_percent": (5,100,int), "memory_limit_mb": (256,32768,int),
              'capture_fps':(15,60,int),'capture_height':(480,2160,int),'capture_bitrate':(2000,80000,int),
              'replay_seconds':(10,300,int),'capture_audio_device':(-1,500,int),'capture_mic_device':(-1,500,int),
              'overlay_opacity':(0.35,1,float),'overlay_scale':(0.7,1.5,float),
              'cache_limit_gb':(0.1,100,float),'scratch_days':(1,90,int),
              'music_volume':(0,0.5,float),'sfx_volume':(0,0.8,float),'audio_gain_db':(-12,6,float)}
    for key, value in values.items():
        try:
            if key in choices:
                if value not in choices[key]:
                    raise ValueError("unsupported choice")
                result[key] = value
            elif key in bounds:
                lo, hi, cast = bounds[key]
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not lo <= value <= hi:
                    raise ValueError("out of range")
                result[key] = cast(value)
            elif key == "features":
                if not isinstance(value, dict):
                    raise ValueError("features must be an object")
                for feature, enabled in value.items():
                    if feature in FEATURES:
                        if type(enabled) is not bool:
                            raise ValueError("feature flags must be booleans")
                        result["features"][feature] = enabled and feature not in UNAVAILABLE
            elif key == "watch_dirs":
                if not isinstance(value, list) or len(value) > 20 or any(not isinstance(p,str) for p in value):
                    raise ValueError("invalid watch folders")
                result[key] = value
            elif key in result and isinstance(result[key], bool):
                if type(value) is not bool:
                    raise ValueError("expected boolean")
                result[key] = value
            elif key in {"export_dir", "game_processes","language_preferences","vocabulary",'creative_direction','capture_dir','model_dir','discord_app_id',
                         'hotkey_record','hotkey_replay','hotkey_bookmark','hotkey_overlay'}:
                if not isinstance(value, str) or len(value) > 8192:
                    raise ValueError("invalid text")
                result[key] = value
            elif key in {"amf_tested", "_revision_clip_id",'_revision_request','_learned_principles','_revision_plan','_format_variant'}:
                result[key] = value
        except (ValueError, TypeError) as exc:
            if strict:
                raise ValueError(f"Invalid setting {key}: {exc}") from exc
    if not result["speech"]:
        result["translation"] = False
    from .translation import RELEASE_APPROVED
    if not RELEASE_APPROVED:
        result["translation"] = False
    # A disabled tracking/reframing feature prevents any automated crop or zoom.
    if not result["features"]["intelligent_reframing"]:
        result["layout"] = "Preserve gameplay"
    result["features"]["automatic_publishing"] = False
    return result


def merged(global_settings, game=None, session=None):
    result = copy.deepcopy(global_settings)
    for override in (game or {}, session or {}):
        for key, value in override.items():
            if key == "features":
                result.setdefault("features", {}).update(value)
            else:
                result[key] = value
    return normalize(result)


def export_config(path, settings):
    Path(path).write_text(json.dumps(normalize(settings), ensure_ascii=False, indent=2), encoding="utf-8")


def import_config(path):
    path = Path(path)
    if path.stat().st_size > 1024*1024:
        raise ValueError("Configuration exceeds 1 MB.")
    return normalize(json.loads(path.read_text(encoding="utf-8-sig")), strict=True)
