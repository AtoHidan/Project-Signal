from concurrent.futures import ThreadPoolExecutor

import pytest

from signal_studio import native_capture
from signal_studio.capture import Capture
from signal_studio.store import Store


def test_explicit_rollback_and_backend_selection(tmp_path, monkeypatch):
    store = Store(tmp_path)
    monkeypatch.setenv('SIGNAL_CAPTURE_BACKEND', 'legacy')
    assert isinstance(native_capture.capture_backend(store, print), Capture)
    monkeypatch.setenv('SIGNAL_CAPTURE_BACKEND', 'native')
    assert isinstance(native_capture.capture_backend(store, print), native_capture.NativeCapture)
    monkeypatch.setenv('SIGNAL_CAPTURE_BACKEND', 'invalid')
    with pytest.raises(ValueError):
        native_capture.capture_backend(store, print)


def test_capture_events_preserve_other_output_and_deduplicate_import(tmp_path, monkeypatch):
    store = Store(tmp_path)
    seen = []
    monkeypatch.setattr(native_capture, 'import_native', lambda store, path: seen.append(path.name))
    capture = native_capture.NativeCapture(store)
    capture.folder = tmp_path.resolve()
    (tmp_path / 'recording-1.mkv').write_bytes(b'x')
    (tmp_path / 'Replay-2026-11-28-00-00-00.mkv').write_bytes(b'x')
    with ThreadPoolExecutor(max_workers=1) as pool:
        capture.event('recording', 'recording-1.mkv', pool)
        capture.event('replay-on', '', pool)
        for _ in range(2):
            capture.event('replay-saved', 'Replay-2026-11-28-00-00-00.mkv', pool)
        assert capture.recording
        capture.event('recording-saved', 'recording-1.mkv', pool)
        assert capture.replay and not capture.recording
        with pytest.raises(ValueError):
            capture.event('replay-saved', '../private.mkv', pool)
    assert seen == ['Replay-2026-11-28-00-00-00.mkv', 'recording-1.mkv']
    assert not store.rows('SELECT id FROM jobs')
