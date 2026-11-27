from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from signal_studio.media import ffmpeg, run
from signal_studio.store import Store


@pytest.fixture
def store(tmp_path):
    result = Store(tmp_path / "data")
    result.save_settings({"reserve_gb": 0, "pause_on_stream": False, "resolution": "720 × 1280", "clip_seconds": 6, "target_count": 1, "threshold": 0.20,'basic_edit':True})
    return result


@pytest.fixture(scope="session")
def media(tmp_path_factory):
    folder = tmp_path_factory.mktemp("media")
    source = folder / "synthetic-test.mkv"
    run([ffmpeg(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24:duration=10",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=10", "-f", "lavfi", "-i", "sine=frequency=880:duration=10",
         "-map", "0:v", "-map", "1:a", "-map", "2:a", "-c:v", "libx264", "-preset", "ultrafast", "-threads", "2", "-c:a", "aac", source])
    return source
