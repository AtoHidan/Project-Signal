import json

import pytest

from signal_studio import native_capture
from signal_studio.capture import Capture
from signal_studio.game_recognition import classify
from signal_studio.preferences import normalize
from signal_studio.store import Store


def game_probe():
    return {'hwnd': 1, 'pid': 2, 'name': 'cs2.exe', 'exe': 'c:/games/cs2.exe', 'title': 'CS2',
            'class': '', 'rect': (0, 0, 1920, 1080), 'product': '', 'description': ''}


def test_automatic_capture_is_opt_in_and_separation_defaults_on():
    values = normalize({})
    assert values['auto_capture'] is False
    assert values['auto_replay'] is False
    assert values['strict_game_separation'] is True


def test_import_native_returns_id_and_deduplicates(tmp_path, monkeypatch):
    store = Store(tmp_path)
    path = tmp_path / 'recording-1.mkv'
    path.write_bytes(b'x')
    calls = []
    monkeypatch.setattr(native_capture, 'ingest', lambda store, p, stable_seconds=0: calls.append(p) or (5, True))
    assert native_capture.import_native(store, path) == 5
    store.execute("INSERT INTO recordings(path,fingerprint,name,info,added) VALUES(?,?,?,?,?)",
                  (str(path.resolve()), 'fp', 'recording-1', '{}', 0.0))
    assert native_capture.import_native(store, path) == 1
    assert len(calls) == 1


def test_backends_expose_session_tracker(tmp_path):
    store = Store(tmp_path)
    assert isinstance(Capture(store).tracker, native_capture.SessionTracker)
    assert isinstance(native_capture.NativeCapture(store).tracker, native_capture.SessionTracker)


def test_recognized_game_enables_auto_capture_and_persists_identity(tmp_path):
    store = Store(tmp_path)
    store.save_settings({'auto_capture': True, 'auto_replay': False})
    capture = native_capture.NativeCapture(store)
    capture.tracker.poll_interval = 0.0
    capture.tracker.poll(now=0.0, probe=game_probe(), running_names=set())
    identity = capture.tracker.current_identity()
    assert identity['kind'] == 'game' and identity['resolved'] == 1
    assert capture.tracker.should_auto_capture(store.settings()) is True
    assert store.rows('SELECT id FROM game_identities WHERE id=?', (identity['id'],))


def test_unrecognized_game_never_auto_captures(tmp_path):
    store = Store(tmp_path)
    store.save_settings({'auto_capture': True})
    capture = native_capture.NativeCapture(store)
    capture.tracker.poll_interval = 0.0
    probe = {'hwnd': 1, 'pid': 3, 'name': 'mygame.exe', 'exe': 'c:/games/mygame.exe', 'title': 'MyGame',
             'class': '', 'rect': (0, 0, 1920, 1080), 'product': '', 'description': ''}
    capture.tracker.poll(now=0.0, probe=probe, running_names=set())
    assert capture.tracker.current_session() is None
    assert capture.tracker.should_auto_capture(store.settings()) is False
    assert classify(probe)['kind'] == 'unknown'
def test_tracker_target_reports_game_window(store):
    capture = native_capture.NativeCapture(store)
    capture.tracker.poll_interval = 0.0
    capture.tracker.poll(now=0.0, probe=game_probe(), running_names=set())
    target = capture.tracker.target()
    assert target is not None and target['hwnd'] == 1 and target['exe'] == 'c:/games/cs2.exe'


def test_begin_auto_writes_isolated_target(tmp_path, monkeypatch):
    import io
    store = Store(tmp_path)
    store.save_settings({'capture_dir': '', 'reserve_gb': 0, 'capture_audio': False,
                         'capture_microphone': False})
    class FakeProcess:
        def __init__(self):
            self.stdin = io.BytesIO()
            self.stdout = io.BytesIO(b'')
            self.stderr = io.BytesIO()
        def poll(self):
            return 0
    monkeypatch.setattr(native_capture, 'spawn', lambda *a, **k: FakeProcess())
    fake_exe = tmp_path / 'worker.exe'
    fake_exe.write_bytes(b'x')
    monkeypatch.setenv('SIGNAL_NATIVE_MEDIA_EXE', str(fake_exe))
    monkeypatch.setenv('SIGNAL_OBS_ROOT', str(tmp_path))
    capture = native_capture.NativeCapture(store)
    capture.begin(store.settings(), auto=True, target={'hwnd': 123, 'exe': 'c:/games/x.exe', 'title': 'X'})
    target = json.loads((capture.folder.parent / (capture.folder.name + '.json')).read_text(encoding='utf-8'))
    assert target['mode'] == 2 and target['hwnd'] == 123 and target['exe'] == 'x.exe'


def test_begin_auto_refuses_without_game_window(tmp_path, monkeypatch):
    store = Store(tmp_path)
    store.save_settings({'capture_dir': '', 'reserve_gb': 0})
    capture = native_capture.NativeCapture(store)
    with pytest.raises(ValueError):
        capture.begin(store.settings(), auto=True, target=None)


def test_ready_event_parses_capabilities(tmp_path):
    store = Store(tmp_path)
    capture = native_capture.NativeCapture(store)
    capture.event('ready', 'caps=game,pause', None)
    assert capture.caps == {'game', 'pause'}
    capture.event('ready', 'caps=monitor', None)
    assert capture.caps == {'monitor'}
