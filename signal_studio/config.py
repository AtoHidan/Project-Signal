from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent


def data_root():
    return Path(os.environ.get("SIGNAL_DATA_DIR", str(Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SIGNAL")))


DEFAULTS = {
    "mode": "Light", "threads": 2, "target_count": 3, "clip_seconds": 24,
    "threshold": 0.36, "style": "Clean", "layout": "Adaptive studio",
    "resolution": "Source appropriate", "encoder": "CPU", "speech": False,
    "model": "tiny", "language": "auto", "audio_track": 0,
    "pause_on_stream": True, "game_processes": "", "watch_dirs": [],
    "auto_watch": False, "reserve_gb": 2.0, "export_dir": "",
    "metadata_language": "English", "translation": False,
}

STYLES = {
    "Clean": {"accent": "&H00B8F5C7", "font": 58, "outline": 3},
    "Retro": {"accent": "&H0065D9FF", "font": 60, "outline": 5},
    "Impact": {"accent": "&H00796CFF", "font": 66, "outline": 4},
    "Story": {"accent": "&H00F5CFAC", "font": 54, "outline": 3},
    "Cinematic": {"accent": "&H00FFFFFF", "font": 50, "outline": 2},
}
