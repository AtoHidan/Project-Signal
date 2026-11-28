"""Supervise the optional SIGNAL Capture Engine worker without moving media through Python."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading
import time
import traceback

from .capture import Capture
from .game_session import SessionTracker
from .media import ingest, spawn
from . import diag


def capture_backend(store, notify):
    mode = os.environ.get('SIGNAL_CAPTURE_BACKEND', 'legacy')
    if mode == 'legacy':
        diag.log('backend', backend='legacy')
        return Capture(store, notify)
    if mode != 'native':
        raise ValueError('SIGNAL_CAPTURE_BACKEND must be native or legacy.')
    diag.log('backend', backend='native', diag=diag.enabled())
    return NativeCapture(store, notify)


def import_native(store, path):
    existing = store.rows('SELECT id FROM recordings WHERE path=?', (str(path.resolve()),))
    if existing:
        return existing[0]['id']
    rid, _ = ingest(store, path, stable_seconds=0)
    return rid


def recover_native(store, row):
    folder = Path(row['folder'])
    if not re.fullmatch(r'signal-native-\d+', folder.name) or folder.resolve() != folder:
        raise ValueError('Not a managed native capture folder.')
    files = [path for path in folder.glob('*.mkv') if not path.is_symlink() and is_capture_file(path.name)]
    if not files:
        raise ValueError('No recoverable native recordings in this session.')
    for path in files:
        import_native(store, path)
    store.execute("UPDATE capture_sessions SET state='saved',ended=?,error='' WHERE id=?", (time.time(), row['id']))
    return folder


def is_capture_file(name):
    return bool(re.fullmatch(r'(?:recording-\d+|Replay-[0-9_-]+(?: \(\d+\))?)\.mkv', name))


def valid_capture(path, min_seconds=0.0):
    """Reject only confirmed-invalid output (empty/unreadable), never short or dark clips.

    Zero-frame captures are already discarded at the source by the worker; this is a defensive
    check that preserves legitimate short recordings and recoverable files.
    """
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return False
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        res = subprocess.run([exe, '-i', str(path)], capture_output=True, text=True, timeout=20)
        for line in res.stderr.splitlines():
            if 'Duration' in line:
                match = re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)', line)
                if match:
                    h, m, s = match.groups()
                    return int(h) * 3600 + int(m) * 60 + float(s) >= min_seconds
        return True
    except (OSError, ValueError, subprocess.SubprocessError):
        return True


class NativeCapture:
    def __init__(self, store, notify=lambda message: None):
        self.store, self.notify = store, notify
        self.status = 'SIGNAL Capture Engine ready'
        self.manual_since = None
        self.replay = False
        self.process = self.worker = None
        self.requests = queue.Queue()
        self.events = queue.Queue()
        self.stopping = threading.Event()
        self.folder = self.session = None
        self.imports = {}
        self.markers = []
        self.tracker = SessionTracker(store)
        self.record_session = None
        self.caps = set()
        self.paused = False
        self.auto_target = None
        self.pause_started = None
        self.paused_accum = 0.0
        self.suppress_session = None
        self.last_pid = None
        self.record_pending = False
        self._record_queued = False

    @property
    def recording(self):
        return self.manual_since is not None

    @property
    def elapsed(self):
        """Authoritative active-recording seconds, frozen while paused."""
        if self.manual_since is None:
            return 0.0
        now = time.monotonic()
        paused_for = self.paused_accum
        if self.pause_started is not None:
            paused_for += now - self.pause_started
        return max(0.0, now - self.manual_since - paused_for)

    @property
    def buffering(self):
        return self.process is not None

    def request(self, action):
        if self.stopping.is_set():
            return
        # Deduplicate a record start that is already queued (UI button + global hotkey can both
        # fire). An explicit Stop (recording in progress) is a different intent and passes through.
        if action == 'record':
            if self._record_queued:
                return
            self._record_queued = True
        self.requests.put(action)

    def start(self):
        diag.log('capture-start', backend='native', replay=self.replay, recording=self.recording)
        self.tracker.recover_open()
        self.worker = threading.Thread(target=self.loop, name='signal-native-capture', daemon=True)
        self.worker.start()

    def close(self, timeout=20):
        self.stopping.set()
        self.requests.put(None)
        if self.worker is None:
            self.tracker.close()
            return True
        self.worker.join(timeout)
        self.tracker.close()
        return not self.worker.is_alive()

    def begin(self, settings, auto=False, target=None):
        diag.log('begin', auto=auto, target=target, replay_enabled=settings.get('replay_enabled'),
                 auto_record=settings.get('auto_record'), auto_capture=settings.get('auto_capture'),
                 auto_replay=settings.get('auto_replay'), replay_seconds=settings.get('replay_seconds'),
                 capture_audio=settings.get('capture_audio'), capture_microphone=settings.get('capture_microphone'))
        exe = Path(os.environ.get('SIGNAL_NATIVE_MEDIA_EXE', ''))
        obs = Path(os.environ.get('SIGNAL_OBS_ROOT', ''))
        if os.name != 'nt' or not exe.is_absolute() or not exe.is_file() or not obs.is_absolute():
            raise ValueError('SIGNAL Capture Engine unavailable: configure the local capture worker and OBS installation.')
        if ((settings['capture_audio'] and settings['capture_audio_device'] != -1) or
                (settings['capture_microphone'] and settings['capture_mic_device'] != -1)):
            raise ValueError('Native capture requires Windows default audio devices. Select defaults or use explicit legacy rollback.')
        parent = Path(settings['capture_dir']).expanduser() if settings['capture_dir'] else self.store.root / 'capture'
        parent.mkdir(parents=True, exist_ok=True)
        self.folder = parent.resolve() / f'signal-native-{time.time_ns()}'
        self.reserve = max(1, settings['reserve_gb']) * 1024**3
        if shutil.disk_usage(parent).free < self.reserve:
            raise OSError('Reserved free storage reached.')
        if auto:
            if not target or not target.get('hwnd'):
                raise ValueError('Automatic capture needs a recognized game window; refusing to capture the desktop.')
            (parent / (self.folder.name + '.json')).write_text(
                json.dumps({'mode': 2, 'hwnd': int(target['hwnd']),
                            'exe': os.path.basename(target.get('exe', '')),
                            'title': target.get('title', '')}), encoding='utf-8')
        self.events = queue.Queue()
        self.imports.clear()
        self.session = self.store.execute('INSERT INTO capture_sessions(folder,state,options,started) VALUES(?,?,?,?)',
                                          (str(self.folder), 'capturing', json.dumps({'_native_capture': True}), time.time()))
        log = self.store.root / 'native-capture.log'
        with log.open('wb') as errors:
            self.process = spawn([exe, obs, self.folder, settings['replay_seconds'], '--ipc-v1',
                                  settings['capture_height'], settings['capture_fps'], settings['capture_bitrate'],
                                  int(settings['capture_audio']), int(settings['capture_microphone'])],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors)
        process, events = self.process, self.events

        def read():
            logged = 0
            with process.stdout, (log.parent / 'native-capture-events.log').open('wb') as diagnostics:
                for line in process.stdout:
                    if line.startswith(b'SIGNAL1\t'):
                        kind, _, value = line[8:].rstrip(b'\r\n').partition(b'\t')
                        events.put((kind.decode('ascii', 'replace'), value.decode('utf-8', 'replace')))
                    elif logged < 65536 and line.startswith((b'error:', b'warning:', b'debug: send_', b'Replay saved;', b'Frames rendered=')):
                        diagnostics.write(line[:2048])
                        diagnostics.flush()
                        logged += min(len(line), 2048)
            events.put(('eof', ''))

        threading.Thread(target=read, name='signal-native-events', daemon=True).start()

    def send(self, action):
        diag.log('send', action=action, recording=self.recording, replay=self.replay, paused=self.paused,
                 caps=sorted(self.caps), process=bool(self.process))
        self.process.stdin.write(action.encode('ascii') + b'\n')
        self.process.stdin.flush()

    def event(self, kind, value, pool):
        diag.log('event', kind=kind, value=value, recording=self.recording, replay=self.replay, paused=self.paused,
                 caps=sorted(self.caps))
        if kind == 'recording':
            self.manual_since = time.monotonic()
            self.markers = []
            self.paused = False
            self.pause_started = None
            self.paused_accum = 0.0
            self.record_pending = False
            self.status = 'Recording gameplay (SIGNAL Capture Engine)'
            self.notify('Recording started')
        elif kind in ('recording-saved', 'replay-saved'):
            if not is_capture_file(value):
                raise ValueError('Invalid native output filename.')
            path = self.folder / value
            if path.resolve().parent != self.folder or path.is_symlink():
                raise ValueError('Native output is outside its session.')
            markers = self.markers.copy() if kind == 'recording-saved' else []
            if kind == 'recording-saved':
                self.manual_since = None
                self.paused = False
                self.pause_started = None
                self.paused_accum = 0.0
                self.status = 'Replay enabled' if self.replay else 'SIGNAL Capture Engine ready'
            if value not in self.imports:
                def save():
                    if kind == 'recording-saved' and not valid_capture(path):
                        diag.log('invalid-capture', path=str(path), size=path.stat().st_size if path.exists() else -1)
                        self.notify('Ignored an empty recording')
                        return
                    rid = import_native(self.store, path)
                    if rid is not None:
                        self.tracker.tag_recording(rid, self.session, self.record_session)
                    if markers:
                        self.store.execute("UPDATE recordings SET manual=? WHERE path=? AND manual='[]'",
                                           (json.dumps(markers), str(path)))
                self.imports[value] = pool.submit(save)
                self.notify('Saved recording' if kind == 'recording-saved' else 'Saved replay')
        elif kind in ('replay-on', 'replay-off'):
            self.replay = kind == 'replay-on'
            if not self.recording:
                self.status = 'Replay enabled (allow time to fill)' if self.replay else 'SIGNAL Capture Engine ready'
            self.notify('Replay enabled' if self.replay else 'Replay disabled')
        elif kind == 'notice':
            self.notify(value)
        elif kind == 'ready':
            self.caps = {part for part in value.replace('caps=', '').split(',') if part}
        elif kind == 'paused':
            # The decision path may already have set self.paused before this event arrives, so
            # key the active-clock bookkeeping on pause_started, not on the paused flag.
            if self.pause_started is None:
                self.pause_started = time.monotonic()
            self.paused = True
            self.status = 'Recording paused (game unfocused)'
        elif kind == 'resumed':
            if self.pause_started is not None:
                self.paused_accum += time.monotonic() - self.pause_started
            self.pause_started = None
            self.paused = False
            self.status = 'Recording gameplay (SIGNAL Capture Engine)'
        elif kind == 'error':
            raise OSError(value)
        return kind

    def finish(self, pool, error=''):
        diag.log('finish', error=error, recording=self.recording, replay=self.replay, paused=self.paused,
                 caps=sorted(self.caps), process=bool(self.process), session=self.session,
                 record_session=self.record_session, stack=''.join(traceback.format_stack(limit=8)))
        process = self.process
        if process:
            try:
                if process.poll() is None:
                    self.send('quit')
            except OSError:
                pass
            process.stdin.close()
            deadline = time.monotonic() + 38
            ended = False
            while time.monotonic() < deadline:
                try:
                    kind, value = self.events.get(timeout=.1)
                except queue.Empty:
                    continue
                if kind == 'eof':
                    ended = True
                    break
                try:
                    self.event(kind, value, pool)
                except Exception as exc:
                    error = error or str(exc)
            try:
                process.wait(timeout=3 if ended else 0)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                error = error or 'Native worker timed out; saved files were retained.'
            if process.returncode:
                error = error or f'Native worker exited ({process.returncode}); see native-capture.log.'
        self.process = None
        self.manual_since = None
        self.replay = False
        for future in self.imports.values():
            try:
                future.result()
            except Exception as exc:
                error = error or f'Capture saved but import needs attention: {exc}'
        self.imports.clear()
        if self.session is not None:
            self.store.execute('UPDATE capture_sessions SET state=?,error=?,ended=? WHERE id=?',
                               ('interrupted' if error else 'saved', error, time.time(), self.session))
            self.session = None
        self.record_session = None
        self.paused = False
        self.record_pending = False
        self.pause_started = None
        self.paused_accum = 0.0
        self.status = 'SIGNAL Capture Engine needs attention' if error else 'SIGNAL Capture Engine ready'
        if error:
            self.notify(f'Capture failed: {error}')

    def loop(self):
        auto_session = False
        next_check = 0
        auto_retry = 0
        idle_since = None
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix='signal-capture-import') as pool:
            try:
                if self.store.settings()['replay_enabled']:
                    self.requests.put('restore-buffer')
                while not self.stopping.is_set():
                    try:
                        action = self.requests.get(timeout=.1 if self.process else .5)
                    except queue.Empty:
                        action = None
                    if self.stopping.is_set():
                        break
                    requested = action
                    if requested == 'record':
                        self._record_queued = False
                    if requested == 'record' and not self.recording:
                        # Explicit start/resume clears any Stop suppression.
                        self.suppress_session = None
                        self.record_pending = True
                    try:
                        now = time.monotonic()
                        auto_pause = False
                        if now >= next_check:
                            next_check = now + 1
                            settings = self.store.settings()
                            if self.process and shutil.disk_usage(self.folder).free < self.reserve:
                                raise OSError('Reserved free storage reached.')
                            auto_enabled = settings['auto_record'] or settings['auto_capture']
                            if auto_enabled or self.recording:
                                self.tracker.poll(extra=settings['game_processes'])
                            if not action and auto_enabled and now >= auto_retry:
                                identity = self.tracker.current_identity()
                                current_session = self.tracker.current_session()
                                if current_session is None or current_session['id'] != self.suppress_session:
                                    self.suppress_session = None
                                switched = (self.recording and self.record_session is not None and
                                            current_session is not None and current_session['id'] != self.record_session)
                                want = bool(identity) and not self.tracker.paused and (
                                    settings['auto_record'] or self.tracker.should_auto_capture(settings))
                                game_closed = auto_session and current_session is None
                                pause_capable = 'pause' in self.caps
                                diag.log('decision', identity=(identity or {}).get('name'),
                                         identity_key=(identity or {}).get('key'),
                                         session=(current_session or {}).get('id'),
                                         tracker_paused=self.tracker.paused, want=want, switched=switched,
                                         game_closed=game_closed, auto_session=auto_session, self_paused=self.paused,
                                         caps=sorted(self.caps), recording=self.recording, replay=self.replay,
                                         auto_enabled=auto_enabled,
                                         game_running=self.tracker._game_running(self.tracker.current_identity()))
                                # Authoritative lifecycle: IDLE -> STARTING -> RECORDING <-> PAUSED
                                # -> FINALIZING -> IDLE. Focus loss never finalizes while the target lives.
                                if game_closed:
                                    # Target process/session gone: finalize exactly once, no pause first.
                                    self.finish(pool)
                                    auto_session, idle_since = False, None
                                elif switched:
                                    # Different game: finalize the previous worker and restart on the new target.
                                    self.finish(pool)
                                    auto_session, idle_since = False, None
                                elif want:
                                    if self.paused and pause_capable and self.process:
                                        # Focus regained on the same game: resume the SAME output.
                                        self.send('resume')
                                        self.paused = False
                                    elif (not self.recording and not self.record_pending and not (
                                            current_session and current_session['id'] == self.suppress_session)):
                                        action, auto_session = 'record', True
                                        self.record_pending = True
                                        self.record_session = current_session['id'] if current_session else None
                                        self.auto_target = self.tracker.target()
                                    elif settings['auto_replay'] and self.process and not self.replay:
                                        action = 'buffer'
                                else:
                                    # Focus lost but the target is still running.
                                    if pause_capable:
                                        if self.recording and not self.paused and self.process:
                                            self.send('pause')
                                            self.paused = True
                                        # Already paused (or not recording): keep state; never finalize on focus loss.
                                    elif auto_session and self.recording:
                                        # No pause support: finalize so replay never buffers the desktop.
                                        action, auto_session = 'record', False
                                        auto_pause = True
                        if action in ('record', 'buffer', 'restore-buffer'):
                            diag.log('action', action=action, auto_session=auto_session, auto_pause=auto_pause,
                                     recording=self.recording, paused=self.paused, caps=sorted(self.caps),
                                     process=bool(self.process))
                            if action == 'record' and not self.recording and self.record_pending and self.process:
                                # A start is already in flight; ignore the duplicate start request.
                                continue
                            idle_since = None
                            if not self.process:
                                self.begin(self.store.settings(), auto=auto_session, target=self.auto_target)
                                kind, value = self.events.get(timeout=12)
                                if self.event(kind, value, pool) != 'ready':
                                    raise OSError('Native capture did not start; see native-capture.log.')
                                if auto_session and 'game' not in self.caps:
                                    raise OSError('Isolated game capture unavailable in the installed worker; '
                                                  'automatic capture refused (no desktop fallback). Rebuild the native worker.')
                            if requested == 'record' and self.recording and auto_session and self.process:
                                # Explicit Stop: suppress auto-restart for this session.
                                self.suppress_session = self.record_session
                            self.send('buffer' if action == 'restore-buffer' else action)
                        elif action == 'replay':
                            if self.process and self.replay:
                                self.send(action)
                            else:
                                self.notify('Replay unavailable: enable the buffer first.')
                        elif action == 'bookmark':
                            if self.recording:
                                offset = time.monotonic() - self.manual_since
                                self.markers.append({'time': offset, 'label': 'Capture bookmark'})
                                self.tracker.add_bookmark('Capture bookmark', offset)
                                self.notify('Moment bookmarked')
                            else:
                                self.notify('Start recording before bookmarking in native mode.')
                        while self.process:
                            try:
                                kind, value = self.events.get_nowait()
                            except queue.Empty:
                                break
                            if self.event(kind, value, pool) == 'eof':
                                raise OSError('Native worker stopped; see native-capture.log.')
                            if kind in ('replay-on', 'replay-off'):
                                self.store.save_settings({'replay_enabled': self.replay})
                            if kind in ('recording-saved', 'replay-off') and not self.recording and not self.replay:
                                idle_since = time.monotonic()
                        if self.recording or self.replay:
                            idle_since = None
                        if self.process and self.process.poll() is not None:
                            raise OSError('Native worker stopped; see native-capture.log.')
                        if self.process and idle_since is not None and now - idle_since > 1 and self.requests.empty():
                            self.finish(pool)
                            idle_since = None
                        if auto_pause and not self.recording:
                            # No native pause support: finalize and stop so replay never buffers the desktop.
                            self.finish(pool)
                            idle_since = None
                    except Exception as exc:
                        auto_retry = time.monotonic() + 30
                        auto_session = False
                        idle_since = None
                        self.finish(pool, str(exc))
            finally:
                self.finish(pool)
