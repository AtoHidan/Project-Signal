"""Focused regression: integrated auto-capture must pause (not terminate) on Alt+Tab.

Drives the real NativeCapture.loop with a fake IPC worker and a controllable
tracker. This is a code-path test, not a substitute for owner validation of the
actual app.
"""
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
        if text:
            self.proc.commands.append(text)
            if text == 'quit':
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
        yield b'SIGNAL1\trecording\trecording-1.mkv\n'
        while not self.proc.quit.wait(0.05):
            pass


class FakeProcess:
    def __init__(self):
        self.commands = []
        self.quit = threading.Event()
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
        self.running = True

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
        return self.running

    def tag_recording(self, *a, **k):
        pass

    def add_bookmark(self, *a, **k):
        pass

    def close(self):
        pass


def _settings(store):
    store.save_settings({'capture_dir': '', 'reserve_gb': 0, 'capture_audio': False,
                         'capture_mic_device': -1, 'capture_microphone': False,
                         'capture_mic_device': -1, 'auto_record': True, 'auto_capture': True,
                         'auto_replay': False, 'replay_enabled': False, 'replay_seconds': 15,
                         'capture_height': 1080, 'capture_fps': 60, 'capture_bitrate': 16000,
                         'game_processes': ''})


def _wait_for(predicate, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def test_alt_tab_pauses_and_resumes_single_recording(tmp_path, monkeypatch):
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
    tracker = FakeTracker()
    capture.tracker = tracker
    capture.start()
    try:
        assert _wait_for(lambda: 'record' in proc.commands), proc.commands
        assert _wait_for(lambda: capture.recording), 'auto recording did not start'

        # Alt+Tab away: game still running, tracker paused, identity lost.
        tracker.paused = True
        tracker.identity = None
        assert _wait_for(lambda: 'pause' in proc.commands), proc.commands
        assert 'quit' not in proc.commands, 'Alt+Tab terminated the worker'
        assert capture.process is not None, 'worker was finalized on focus loss'

        # Focus returns to the same game.
        tracker.paused = False
        tracker.identity = {'id': 1, 'name': 'Game', 'key': 'k', 'exe': 'game.exe',
                            'kind': 'game', 'confidence': 1.0}
        assert _wait_for(lambda: 'resume' in proc.commands), proc.commands
        assert 'quit' not in proc.commands, 'resume terminated the worker'

        # Game closes: finalize exactly once.
        tracker.session = None
        tracker.identity = None
        tracker.running = False
        assert _wait_for(lambda: 'quit' in proc.commands), proc.commands
    finally:
        capture.close()


def test_alt_tab_without_pause_support_finalizes(tmp_path, monkeypatch):
    store = Store(tmp_path)
    _settings(store)
    fake_exe = tmp_path / 'worker.exe'
    fake_exe.write_bytes(b'x')
    monkeypatch.setenv('SIGNAL_NATIVE_MEDIA_EXE', str(fake_exe))
    monkeypatch.setenv('SIGNAL_OBS_ROOT', str(tmp_path))

    class NoPauseProcess(FakeProcess):
        def __init__(self):
            super().__init__()

    proc = NoPauseProcess()
    # Replace stdout with a ready event that lacks pause capability.
    proc.stdout = type('S', (), {
        '__enter__': lambda s: s,
        '__exit__': lambda s, *e: False,
        '__iter__': lambda s: iter([b'SIGNAL1\tready\tcaps=game\n',
                                    b'SIGNAL1\trecording\trecording-1.mkv\n'])})()
    monkeypatch.setattr(native_capture, 'spawn',
                        lambda *a, **k: (Path(a[0][2]).mkdir(parents=True, exist_ok=True), proc)[1])

    capture = native_capture.NativeCapture(store)
    tracker = FakeTracker()
    capture.tracker = tracker
    capture.start()
    try:
        assert _wait_for(lambda: capture.recording), 'auto recording did not start'
        tracker.paused = True
        tracker.identity = None
        assert _wait_for(lambda: 'quit' in proc.commands), proc.commands
    finally:
        capture.close()