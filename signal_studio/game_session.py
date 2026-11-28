"""Persistent game sessions with alt-tab tolerance and capture integration.

The tracker is event-driven and cheap. It polls the foreground at a bounded rate,
keeps one open session per game identity, tolerates short focus loss (alt-tab,
menus, loading), closes and reopens on game switching, and survives restarts and
multi-day gaps. It never guesses: uncertain foregrounds leave the session as-is
and are not promoted to a confident game identity.
"""
import json
import os
import time

from .game_recognition import IdentityStore, classify, foreground, LIKELY, HIGH
from . import diag


class SessionTracker:
    def __init__(self, store, recognizer=None, poll_interval=1.0, grace_seconds=8.0,
                 restart_grace=30.0, new_session_gap=1800.0, min_confidence=LIKELY,
                 running_scan_interval=5.0):
        self.store = store
        self.recognizer = recognizer or IdentityStore(store)
        self.poll_interval = poll_interval
        self.grace_seconds = grace_seconds
        self.restart_grace = restart_grace
        self.new_session_gap = new_session_gap
        self.min_confidence = min_confidence
        self.running_scan_interval = running_scan_interval
        self.current = None
        self.streaming = ''
        self.last_poll = 0.0
        self.last_running_scan = 0.0
        self._running = set()
        self._running_exes = set()
        self.focus_loss_since = None
        self.last_game_seen = 0.0
        self.paused = False
        self.last_hwnd = 0
        self.last_title = ''
        self.last_pid = None

    def running_names(self, now):
        if now - self.last_running_scan >= self.running_scan_interval:
            self.last_running_scan = now
            names, exes = set(), set()
            try:
                import psutil
                for process in psutil.process_iter(['name', 'exe']):
                    name = (process.info.get('name') or '').lower()
                    exe = (process.info.get('exe') or '').lower()
                    if name:
                        names.add(name)
                    if exe:
                        exes.add(os.path.basename(exe))
            except (psutil.Error, ImportError):
                names, exes = set(), set()
            self._running = names
            self._running_exes = exes
        return self._running

    def _game_running(self, identity):
        """True while the session's game process is still alive (any focus state).

        Process names from psutil include the ``.exe`` suffix on Windows while a
        confirmed identity name usually does not, and a protected (anti-cheat)
        game's image path may be unreadable so the exe set can be empty. Compare
        both forms with and without the suffix so a live game is never mistaken
        for a closed one during focus loss.
        """
        if not identity:
            return False
        names = {n[:-4] if n.endswith('.exe') else n for n in self._running}
        exes = {e[:-4] if e.endswith('.exe') else e for e in self._running_exes}
        exe = os.path.basename((identity.get('exe') or '').lower())
        if exe:
            base = exe[:-4] if exe.endswith('.exe') else exe
            if exe in self._running_exes or base in exes or base in names:
                return True
        name = (identity.get('name') or '').lower()
        if name:
            base = name[:-4] if name.endswith('.exe') else name
            if name in self._running or base in names or base in exes:
                return True
        return False

    def _open(self, identity, source):
        now = time.time()
        identity_id = identity['id']
        session_id = self.store.execute(
            "INSERT INTO game_sessions(identity_id,game,kind,state,source,started,confidence,streaming_context,created) "
            "VALUES(?,?,?,'active',?,?,?,?,?)",
            (identity_id, identity.get('name', ''), identity.get('kind', 'unknown'), source,
             now, identity.get('confidence', 0.0), self.streaming, now))
        self.current = {'id': session_id, 'identity_id': identity_id, 'game': identity.get('name', ''),
                        'kind': identity.get('kind', 'unknown'), 'state': 'active', 'source': source,
                        'started': now, 'confidence': identity.get('confidence', 0.0),
                        'streaming_context': self.streaming, 'recording_ids': [], 'bookmarks': []}
        return self.current

    def _close(self, state):
        if not self.current:
            return
        now = time.time()
        self.store.execute('UPDATE game_sessions SET state=?, ended=?, streaming_context=? WHERE id=?',
                           (state, now, self.streaming, self.current['id']))
        self.store.execute('UPDATE game_identities SET sessions=sessions+1 WHERE id=?', (self.current['identity_id'],))
        self.current = None
        self.focus_loss_since = None
        self.paused = False

    def poll(self, now=None, probe=None, running_names=None, graphics=None, extra='', source='auto'):
        """Advance the state machine; returns the active identity dict or None."""
        now = time.monotonic() if now is None else now
        if now - self.last_poll < self.poll_interval:
            return self.current_identity()
        self.last_poll = now
        if running_names is None:
            running_names = self.running_names(now)
        else:
            self._running = set(running_names)
        if probe is None:
            probe = foreground()
        result = classify(probe, extra=extra, running_names=running_names, graphics=graphics)
        diag.log('poll', kind=result.get('kind'), key=result.get('key'), hwnd=result.get('hwnd'),
                 confidence=result.get('confidence'), name=result.get('name'), exe=result.get('exe'),
                 title=(result.get('signals', {}) or {}).get('title', '')[:120],
                 current=(self.current or {}).get('id'), paused=self.paused,
                 running=len(self._running), running_exes=len(self._running_exes))
        self.streaming = result.get('streaming_context', '') or self.streaming
        if result.get('hwnd'):
            self.last_hwnd = result.get('hwnd', 0)
            self.last_title = (result.get('signals', {}) or {}).get('title', '')[:120]
        identity = None
        if result.get('key'):
            stored = self.recognizer.upsert(result)
            confirmed = stored is not None and stored.get('resolved')
            recognized = result.get('kind') == 'game' and result.get('confidence', 0.0) >= self.min_confidence
            if confirmed or recognized:
                identity = stored
        if identity is not None:
            self.last_game_seen = now
            self.focus_loss_since = None
            self.paused = False
            if result.get('pid'):
                self.last_pid = result.get('pid')
            if self.current is None:
                self._open(identity, source)
            elif self.current['identity_id'] != identity['id']:
                previous = self.current['game']
                self._close('switched')
                self._open(identity, source)
                self.store.execute("UPDATE game_sessions SET options=? WHERE id=?",
                                   (json.dumps({'previous_game': previous}), self.current['id']))
            else:
                self.current['confidence'] = identity.get('confidence', self.current['confidence'])
                self.current['streaming_context'] = self.streaming
                self.store.execute('UPDATE game_sessions SET confidence=?, streaming_context=? WHERE id=?',
                                   (self.current['confidence'], self.streaming, self.current['id']))
        elif self.current is not None:
            # Focus loss pauses capture but never ends the session while the game runs.
            running = self._game_running(self.current_identity())
            if not running and self.last_pid:
                try:
                    import psutil
                    running = psutil.pid_exists(self.last_pid)
                except (psutil.Error, ImportError):
                    pass
            recent = self.last_game_seen and (now - self.last_game_seen) <= self.grace_seconds
            diag.log('focus-loss', session=self.current['id'], game=self.current.get('game'),
                     identity=self.current_identity(), game_running=running, recent=recent, pid=self.last_pid,
                     running_exes=sorted(self._running_exes)[:40], running_names=sorted(self._running)[:40])
            if running:
                # Tolerate short focus loss (alt-tab/menus) and unreliable process scans.
                self.paused = True
            elif self.last_pid is None and recent:
                # No pid to confirm: fall back to a short grace window.
                self.paused = True
            else:
                self._close('ended')
        return self.current_identity()

    def current_identity(self):
        if not self.current:
            return None
        return self.recognizer.get_by_id(self.current['identity_id'])

    def current_session(self):
        return self.current

    def target(self):
        """Window target for isolated capture, or None when no game window is known."""
        identity = self.current_identity()
        if not self.last_hwnd or identity is None:
            return None
        return {'hwnd': self.last_hwnd, 'exe': identity.get('exe', ''), 'title': self.last_title}

    def should_auto_capture(self, settings):
        identity = self.current_identity()
        if identity is None or self.paused:
            return False
        if identity.get('kind') != 'game' or identity.get('confidence', 0.0) < self.min_confidence:
            return False
        auto_capture, _ = self.recognizer.effective_prefs(identity, settings)
        return bool(auto_capture)

    def should_auto_replay(self, settings):
        identity = self.current_identity()
        if identity is None:
            return False
        _, auto_replay = self.recognizer.effective_prefs(identity, settings)
        return bool(auto_replay)

    def tag_recording(self, recording_id, capture_session_id=None, session_id=None):
        session = self.current
        if session_id is not None:
            rows = self.store.rows('SELECT * FROM game_sessions WHERE id=?', (session_id,))
            session = rows[0] if rows else None
        if not session:
            return None
        ids = list((session.get('recording_ids') or []))
        try:
            ids = json.loads(ids) if isinstance(ids, str) else ids
        except (ValueError, TypeError):
            ids = []
        if recording_id not in ids:
            ids.append(recording_id)
        if session is self.current:
            self.current['recording_ids'] = ids
        self.store.execute('UPDATE game_sessions SET recording_ids=?, capture_session_id=? WHERE id=?',
                           (json.dumps(ids), capture_session_id, session['id']))
        self.store.execute('UPDATE recordings SET game_id=?, session_id=? WHERE id=?',
                           (session['identity_id'], session['id'], recording_id))
        return self.current['id']

    def add_bookmark(self, label='Capture bookmark', time_offset=None):
        if not self.current:
            return None
        mark = {'time': time_offset if time_offset is not None else time.time(), 'label': label}
        bookmarks = list(self.current.get('bookmarks', []))
        bookmarks.append(mark)
        self.current['bookmarks'] = bookmarks
        self.store.execute('UPDATE game_sessions SET bookmarks=? WHERE id=?', (json.dumps(bookmarks), self.current['id']))
        return mark

    def close(self):
        if self.current is not None:
            self._close('ended')

    def recover_open(self):
        """Reconcile a session left open by an interrupted process."""
        rows = self.store.rows("SELECT id FROM game_sessions WHERE state='active'")
        for row in rows:
            self.store.execute("UPDATE game_sessions SET state='interrupted', ended=? WHERE id=?",
                               (time.time(), row['id']))


def resolve_recording_game(store, recording):
    """Return (name, identity, status) with status resolved|uncertain|unassigned."""
    identity = None
    if recording.get('game_id'):
        identity = IdentityStore(store).get_by_id(recording['game_id'])
    if identity is not None:
        if identity.get('resolved') or identity.get('kind') == 'game':
            return identity.get('name', ''), identity, 'resolved'
        return identity.get('name', ''), identity, 'uncertain'
    text = (recording.get('game') or '').strip()
    if text:
        return text, None, 'resolved'
    return '', None, 'unassigned'


def enforce_single_game(store, recording, settings, allow_unassigned=False):
    """Enforce one resolved game per produced video.

    Uncertain identities (a persisted identity that is not yet resolved) block
    automatic production until the owner resolves them. Legacy recordings with no
    identity are left unassigned for compatibility but never guessed.
    """
    name, identity, status = resolve_recording_game(store, recording)
    if not settings.get('strict_game_separation', True):
        return name, status
    if status == 'uncertain' and not allow_unassigned:
        raise ValueError('This recording has an unresolved game identity. Resolve it in the '
                         'Library before producing a video; different games are never mixed.')
    return name, status


def validate_production(store, recording, clip_rows):
    """Verify every produced clip for a job belongs to one recording and game."""
    name, _identity, status = resolve_recording_game(store, recording)
    recording_ids = {row['recording_id'] for row in clip_rows}
    if recording_ids and recording_ids != {recording['id']}:
        raise ValueError('A produced video mixes footage from multiple recordings.')
    return name, status