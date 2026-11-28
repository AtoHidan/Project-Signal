"""Focused lifecycle-state tests: Stop suppression, active clock, media validity."""
import queue
import threading
import time
from pathlib import Path

from signal_studio import native_capture
from signal_studio.store import Store


class FakeStdin:
    def __init__(self, proc):
        self.proc = proc

    def write(self, data):
        text = data.decode('ascii', 'replace').strip()
        if not text:
            return len(data)
        self.proc.commands.append(text)
        if text == 'record':
            if not self.proc.recording:
                self.proc.recording = True
                self.proc.events.put(b'SIGNAL1\trecording\trecording-1.mkv\n')
            else:
                self.proc.recording = False
                self.proc.events.put(b'SIGNAL1\trecording-saved\trecording-1.mkv\n')
        elif text == 'pause':
            self.proc.events.put(b'SIGNAL1\tpaused\t\n')
        elif text == 'resume':
            self.proc.events.put(b'SIGNAL1\tresumed\t\n')
        elif text == 'quit':
            self.proc.quit.set()
        return len(data)

    def flush(self):
        pass

    def close(self):
        self.proc.quit.set()


class FakeStdout:
    def __init__(self, proc):
        self.proc = proc

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        yield b'SIGNAL1\tready\tcaps=game,pause\n'
        while not self.proc.quit.is_set():
            try:
                yield self.proc.events.get(timeout=0.1)
            except queue.Empty:
                pass


class FakeProcess:
    def __init__(self):
        self.commands = []
        self.events = queue.Queue()
        self.quit = threading.Event()
        self.recording = False
        self.stdin = FakeStdin(self)
        self.stdout = FakeStdout(self)
        self.returncode = 0

    def poll(self):
        return None

    def wait(self, timeout=None):
        self.quit.wait(timeout or 0)
        return 0

    def kill(self):
        self.quit.set()


class FakeTracker:
    def __init__(self):
        self.identity = {'id': 1, 'name': 'Game', 'key': 'k', 'exe': 'game.exe',
                         'kind': 'game', 'confidence': 1.0}
        self.session = {'id': 7}
        self.paused = False

    def recover_open(self):
        pass

    def poll(self, extra=''):
        pass

    def current_identity(self):
        return self.identity

    def current_session(self):
        return self.session

    def should_auto_capture(self, settings):
        return not self.paused

    def target(self):
        return {'hwnd': 1, 'exe': 'game.exe', 'title': 'Game'}

    def _game_running(self, identity):
        return True

    def tag_recording(self, *a, **k):
        pass

    def add_bookmark(self, *a, **k):
        pass

    def close(self):
        pass


def _settings(store):
    store.save_settings({'capture_dir': '', 'reserve_gb': 0, 'capture_audio': False,
                         'capture_microphone': False, 'auto_record': True, 'auto_capture': True,
                         'auto_replay': False, 'replay_enabled': False, 'replay_seconds': 15,
                         'capture_height': 1080, 'capture_fps': 60, 'capture_bitrate': 16000,
                         'game_processes': ''})


def _wait(predicate, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def _wire(tmp_path, monkeypatch):
    store = Store(tmp_path)
    _settings(store)
    fake_exe = tmp_path / 'worker.exe'
    fake_exe.write_bytes(b'x')
    monkeypatch.setenv('SIGNAL_NATIVE_MEDIA_EXE', str(fake_exe))
    monkeypatch.setenv('SIGNAL_OBS_ROOT', str(tmp_path))
    proc = FakeProcess()
    monkeypatch.setattr(native_capture, 'spawn',
                        lambda *a, **k: (Path(a[0][2]).mkdir(parents=True, exist_ok=True), proc)[1])
    capture = native_capture.NativeCapture(store)
    capture.tracker = FakeTracker()
    return store, capture, proc


def test_explicit_stop_suppresses_auto_restart(tmp_path, monkeypatch):
    _store, capture, proc = _wire(tmp_path, monkeypatch)
    capture.start()
    try:
        assert _wait(lambda: capture.recording), proc.commands
        capture.request('record')  # explicit Stop
        assert _wait(lambda: not capture.recording), proc.commands
        time.sleep(2.5)
        assert proc.commands.count('record') == 2, proc.commands  # start + stop only
        assert capture.suppress_session == 7
    finally:
        capture.close()


def test_elapsed_freezes_during_pause(tmp_path, monkeypatch):
    store = Store(tmp_path)
    capture = native_capture.NativeCapture(store)
    capture.manual_since = time.monotonic() - 10.0
    capture.event('paused', '', None)
    frozen = capture.elapsed
    time.sleep(0.3)
    assert abs(capture.elapsed - frozen) < 0.05
    capture.event('resumed', '', None)
    time.sleep(0.1)
    assert capture.elapsed > frozen


def test_valid_capture_rejects_empty_file(tmp_path):
    empty = tmp_path / 'recording-1.mkv'
    empty.write_bytes(b'')
    assert native_capture.valid_capture(empty) is False


def test_focus_loss_while_paused_keeps_one_recording(tmp_path, monkeypatch):
    # Regression (df071fb): an already-paused recording must NOT finalize on continued focus loss.
    _store, capture, proc = _wire(tmp_path, monkeypatch)
    capture.start()
    try:
        assert _wait(lambda: capture.recording), proc.commands
        capture.tracker.paused = True  # focus lost, game still running
        time.sleep(2.5)
        assert 'quit' not in proc.commands, proc.commands
        assert capture.recording, proc.commands
        assert proc.commands.count('pause') == 1, proc.commands
        assert proc.commands.count('record') == 1, proc.commands
    finally:
        capture.close()


def test_game_closed_finalizes_without_pause(tmp_path, monkeypatch):
    # Regression (df071fb): game closure finalizes once and never sends pause to a dying worker.
    _store, capture, proc = _wire(tmp_path, monkeypatch)
    capture.start()
    try:
        assert _wait(lambda: capture.recording), proc.commands
        capture.tracker.identity = None  # game closed
        capture.tracker.session = None
        assert _wait(lambda: 'quit' in proc.commands), proc.commands
        assert 'pause' not in proc.commands, proc.commands
    finally:
        capture.close()


def test_elapsed_frozen_when_decision_presets_paused(tmp_path):
    # Regression: the decision path sets capture.paused before the worker's paused/resumed
    # events arrive. The active clock must still freeze and resume from the frozen value.
    store = Store(tmp_path)
    capture = native_capture.NativeCapture(store)
    capture.manual_since = time.monotonic() - 10.0
    capture.paused = True  # decision block pre-sets the flag before the event
    capture.event('paused', '', None)
    frozen = capture.elapsed
    time.sleep(0.3)
    assert abs(capture.elapsed - frozen) < 0.05
    capture.paused = False  # decision block resumes before the event
    capture.event('resumed', '', None)
    resumed = capture.elapsed
    assert resumed >= frozen
    time.sleep(0.3)
    assert capture.elapsed > resumed


def test_duplicate_start_is_deduped(tmp_path, monkeypatch):
    # Regression (df071fb): UI + hotkey both firing Start must not send two record toggles.
    store, capture, proc = _wire(tmp_path, monkeypatch)
    store.save_settings({'auto_record': False, 'auto_capture': False})
    capture.start()
    try:
        capture.request('record')
        capture.request('record')
        assert _wait(lambda: capture.recording), proc.commands
        time.sleep(1.0)
        assert proc.commands.count('record') == 1, proc.commands
    finally:
        capture.close()