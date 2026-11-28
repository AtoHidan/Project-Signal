"""Foreground game recognition using documented Windows interfaces only.

No process injection, memory reads, hooks or anti-cheat interaction. The probe is
event-driven and cheap: it reads the foreground window, its process executable and
optionally the executable version metadata. Uncertain foregrounds stay unassigned.
"""
import ctypes
import hashlib
import os
from ctypes import wintypes
import time

KNOWN_GAMES = {
    'rustclient.exe': 'Rust', 'dayz_x64.exe': 'DayZ', 'arma reforger.exe': 'Arma Reforger',
    'arma3_x64.exe': 'Arma 3', 'theforest.exe': 'The Forest', 'sonsoftheforest.exe': 'Sons of the Forest',
    'cs2.exe': 'Counter-Strike 2', 'valorant-win64-shipping.exe': 'Valorant',
    'fortniteclient-win64-shipping.exe': 'Fortnite', 'gta5.exe': 'Grand Theft Auto V',
    'eldenring.exe': 'Elden Ring', 'wow.exe': 'World of Warcraft', 'destiny2.exe': 'Destiny 2',
    'overwatch.exe': 'Overwatch', 'rocketleague.exe': 'Rocket League', 'r5apex.exe': 'Apex Legends',
    'crossfire.exe': 'CrossFire', 'crossfire_x64.exe': 'CrossFire',
}

LAUNCHERS = {
    'steam.exe', 'steamservice.exe', 'steamwebhelper.exe', 'epicgameslauncher.exe',
    'epicwebhelper.exe', 'origin.exe', 'eadesktop.exe', 'battle.net.exe',
    'agent.exe', 'goggalaxy.exe', 'galaxysvc.exe', 'xluncher.exe', 'playdead.exe',
}

STREAMING = {
    'obs64.exe', 'obs32.exe', 'obs.exe',
    'tiktok live studio.exe', 'tiktok live studio desktop.exe', 'tiktok live studio launcher.exe',
    'twitch studio.exe', 'streamlabs obs.exe', 'xsplit.core.exe',
}

BROWSERS = {
    'chrome.exe', 'msedge.exe', 'firefox.exe', 'brave.exe', 'opera.exe', 'vivaldi.exe',
}

DESKTOP = {
    'explorer.exe', 'searchhost.exe', 'startmenuexperiencehost.exe', 'shellexperiencehost.exe',
    'applicationframehost.exe', 'textinputhost.exe', 'windowsterminal.exe', 'powershell.exe',
    'cmd.exe', 'code.exe', 'notepad.exe', 'winword.exe', 'excel.exe',
}

STREAMING_BY_EXE = {
    'obs64.exe': 'obs', 'obs32.exe': 'obs', 'obs.exe': 'obs',
    'tiktok live studio.exe': 'tiktok', 'tiktok live studio desktop.exe': 'tiktok',
    'tiktok live studio launcher.exe': 'tiktok', 'twitch studio.exe': 'twitch',
    'streamlabs obs.exe': 'obs', 'xsplit.core.exe': 'xsplit',
}

MIN_GAME_AREA = 640 * 480
HIGH = 0.95
LIKELY = 0.75
UNCERTAIN = 0.5
LOW = 0.2


def _user32():
    api = ctypes.windll.user32
    api.GetForegroundWindow.restype = wintypes.HWND
    for name in ('IsWindow', 'IsIconic', 'IsWindowVisible'):
        getattr(api, name).argtypes = [wintypes.HWND]
    api.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    api.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    api.GetWindowTextLengthW.restype = ctypes.c_int
    api.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    api.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    api.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    return api


def read_version_info(exe):
    """Return (product, description) from the executable version resource."""
    if not exe or os.name != 'nt':
        return '', ''
    try:
        import ctypes
        version = ctypes.WinDLL('version')
        size = version.GetFileVersionInfoSizeW(exe, None)
        if not size:
            return '', ''
        buffer = ctypes.create_string_buffer(size)
        if not version.GetFileVersionInfoW(exe, 0, size, buffer):
            return '', ''
        value = ctypes.c_void_p()
        length = wintypes.UINT()

        def query(block):
            if version.VerQueryValueW(buffer, block, ctypes.byref(value), ctypes.byref(length)) and length.value:
                return ctypes.wstring_at(value, length.value).strip()
            return ''

        product = query(r'\StringFileInfo\040904b0\ProductName') or query(r'\StringFileInfo\040904e4\ProductName')
        description = query(r'\StringFileInfo\040904b0\FileDescription') or query(r'\StringFileInfo\040904e4\FileDescription')
        return product, description
    except (OSError, ValueError):
        return '', ''


def foreground():
    """Read the current foreground window; returns a dict or None off Windows."""
    if os.name != 'nt':
        return None
    api = _user32()
    hwnd = api.GetForegroundWindow()
    if not hwnd or api.IsIconic(hwnd) or not api.IsWindowVisible(hwnd):
        return None
    pid = wintypes.DWORD()
    api.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == os.getpid():
        return None
    length = api.GetWindowTextLengthW(hwnd)
    title = ''
    if length > 0:
        buf = ctypes.create_unicode_buffer(length + 1)
        api.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
    class_buf = ctypes.create_unicode_buffer(256)
    api.GetClassNameW(hwnd, class_buf, 256)
    rect = wintypes.RECT()
    api.GetWindowRect(hwnd, ctypes.byref(rect))
    exe, name, product, description = '', '', '', ''
    try:
        import psutil
        process = psutil.Process(pid.value)
        name = (process.name() or '').lower()
        exe = (process.exe() or '').lower()
    except (psutil.Error, ImportError):
        name = ''
    product, description = read_version_info(exe)
    return {'hwnd': int(hwnd), 'pid': pid.value, 'name': name, 'exe': exe, 'title': title,
            'class': class_buf.value, 'rect': (rect.left, rect.top, rect.right, rect.bottom),
            'product': product, 'description': description}


def parse_extra(extra):
    result = {}
    for token in (extra or '').split(','):
        token = token.strip().lower()
        if token:
            result[os.path.basename(token)] = os.path.splitext(os.path.basename(token))[0].title()
    return result


def identity_key(probe):
    basis = '|'.join((probe.get('exe', ''), probe.get('product', ''), probe.get('description', '')))
    if not basis.strip('|'):
        # Metadata can be unreadable across privilege boundaries; fall back to stable
        # window traits so distinct unknown games still get distinct identities.
        basis = '|'.join((probe.get('name', ''), probe.get('title', ''), probe.get('class', '')))
    return hashlib.sha1(basis.encode('utf-8', 'replace')).hexdigest()


def _game_like(probe):
    left, top, right, bottom = probe.get('rect', (0, 0, 0, 0))
    area = max(0, right - left) * max(0, bottom - top)
    return area >= MIN_GAME_AREA and bool(probe.get('title'))


def streaming_context(running_names):
    found = set()
    for name in running_names:
        context = STREAMING_BY_EXE.get(name.lower())
        if context:
            found.add(context)
    if 'obs' in found and 'tiktok' in found:
        return 'obs+tiktok'
    if found:
        return sorted(found)[0]
    return ''


def classify(probe, extra='', running_names=(), graphics=None):
    """Return a recognition result dict. Uncertain foregrounds stay unassigned."""
    result = {'kind': None, 'name': '', 'confidence': 0.0, 'signals': {},
              'streaming_context': streaming_context(running_names), 'identity': None,
              'hwnd': 0, 'pid': 0, 'exe': '', 'key': ''}
    if not probe:
        return result
    name = probe.get('name', '')
    exe = os.path.basename(probe.get('exe', '')) or name
    result.update(hwnd=probe.get('hwnd', 0), pid=probe.get('pid', 0), exe=probe.get('exe', ''),
                  key=identity_key(probe))
    result['signals'] = {'exe': exe, 'class': probe.get('class', ''), 'title': probe.get('title', '')[:120],
                         'product': probe.get('product', ''), 'description': probe.get('description', '')}
    extra_map = parse_extra(extra)
    if exe in extra_map:
        result.update(kind='game', name=extra_map[exe], confidence=HIGH)
        return result
    if name in KNOWN_GAMES:
        result.update(kind='game', name=KNOWN_GAMES[name], confidence=HIGH)
        return result
    if name in STREAMING or exe in STREAMING:
        result.update(kind='streaming', name=exe, confidence=HIGH)
        return result
    if name in LAUNCHERS or exe in LAUNCHERS:
        result.update(kind='launcher', name=exe, confidence=LIKELY)
        return result
    if name in BROWSERS or exe in BROWSERS:
        result.update(kind='browser', name=exe, confidence=LIKELY)
        return result
    if name in DESKTOP or exe in DESKTOP:
        result.update(kind='desktop', name=exe, confidence=LIKELY)
        return result
    gpu = 0.0
    if graphics is not None:
        try:
            sample = graphics.sample([probe.get('pid', 0)])
            gpu = float(sample.get('process_gpu_engine_percent', 0.0))
        except Exception:
            gpu = 0.0
    result['signals']['gpu_engine_percent'] = round(gpu, 1)
    if _game_like(probe) and (gpu > 0.5 or not graphics):
        stem = os.path.splitext(exe)[0] or 'Unknown'
        result.update(kind='unknown', name=f'Unknown Game ({stem})', confidence=UNCERTAIN)
        return result
    result.update(kind='desktop', name=exe, confidence=LOW)
    return result


class IdentityStore:
    """Persistent game identities with owner resolution and per-game preferences."""

    def __init__(self, store):
        self.store = store

    def get(self, key):
        rows = self.store.rows('SELECT * FROM game_identities WHERE key=?', (key,))
        return rows[0] if rows else None

    def get_by_id(self, identity_id):
        rows = self.store.rows('SELECT * FROM game_identities WHERE id=?', (identity_id,))
        return rows[0] if rows else None

    def upsert(self, result):
        if not result or not result.get('key'):
            return None
        now = time.time()
        existing = self.get(result['key'])
        if existing:
            # A confirmed identity keeps its owner-assigned name, kind and confidence;
            # recognition only refreshes the last-seen timestamp.
            if existing.get('resolved'):
                self.store.execute('UPDATE game_identities SET last_seen=? WHERE id=?', (now, existing['id']))
            else:
                self.store.execute('UPDATE game_identities SET last_seen=?, confidence=?, kind=? WHERE id=?',
                                   (now, result.get('confidence', 0.0), result.get('kind', existing['kind']), existing['id']))
            return self.get_by_id(existing['id'])
        name = result.get('name') or 'Unknown Game'
        kind = result.get('kind') or 'unknown'
        resolved = 1 if kind == 'game' and result.get('confidence', 0) >= HIGH else 0
        identity_id = self.store.execute(
            'INSERT INTO game_identities(key,name,kind,exe,product,description,confidence,resolved,first_seen,last_seen) '
            'VALUES(?,?,?,?,?,?,?,?,?,?)',
            (result['key'], name, kind, result.get('exe', ''),
             result.get('signals', {}).get('product', ''), result.get('signals', {}).get('description', ''),
             result.get('confidence', 0.0), resolved, now, now))
        return self.get_by_id(identity_id)

    def find_by_name(self, name):
        rows = self.store.rows(
            'SELECT * FROM game_identities WHERE name=? COLLATE NOCASE ORDER BY resolved DESC LIMIT 1', (name,))
        return rows[0] if rows else None

    def ensure_named(self, name):
        """Find or create a confirmed game identity from an owner-entered name."""
        name = (name or '').strip()
        if not name:
            raise ValueError('Enter a game name.')
        existing = self.find_by_name(name)
        if existing is not None:
            return existing if existing.get('resolved') else self.resolve(existing['id'], name)
        key = 'manual:' + hashlib.sha1(name.casefold().encode('utf-8', 'replace')).hexdigest()
        existing = self.get(key)
        if existing is not None:
            return existing
        now = time.time()
        identity_id = self.store.execute(
            'INSERT INTO game_identities(key,name,kind,resolved,confidence,first_seen,last_seen) '
            "VALUES(?,?, 'game', 1, 1.0, ?, ?)", (key, name[:200], now, now))
        return self.get_by_id(identity_id)

    def assign_recordings(self, recording_ids, identity):
        """Assign existing recordings to a confirmed identity without touching media files."""
        for recording_id in recording_ids:
            self.store.execute('UPDATE recordings SET game_id=?, game=? WHERE id=?',
                               (identity['id'], identity['name'], recording_id))
        return identity

    def resolve(self, identity_id, name):
        name = (name or '').strip()
        if not name:
            raise ValueError('A game name is required to resolve an identity.')
        self.store.execute("UPDATE game_identities SET name=?, kind='game', resolved=1, confidence=1.0 WHERE id=?",
                           (name[:200], identity_id))
        return self.get_by_id(identity_id)

    def set_prefs(self, identity_id, auto_capture=None, auto_replay=None):
        fields, values = [], []
        if auto_capture is not None:
            fields.append('auto_capture=?')
            values.append(1 if auto_capture else 0)
        if auto_replay is not None:
            fields.append('auto_replay=?')
            values.append(1 if auto_replay else 0)
        if fields:
            values.append(identity_id)
            self.store.execute('UPDATE game_identities SET ' + ','.join(fields) + ' WHERE id=?', tuple(values))
        return self.get_by_id(identity_id)

    def effective_prefs(self, identity, settings):
        auto_capture = settings.get('auto_capture', False)
        auto_replay = settings.get('auto_replay', False)
        if identity:
            if identity.get('auto_capture') is not None:
                auto_capture = bool(identity['auto_capture'])
            if identity.get('auto_replay') is not None:
                auto_replay = bool(identity['auto_replay'])
        return auto_capture, auto_replay

    def unresolved(self):
        return self.store.rows("SELECT * FROM game_identities WHERE resolved=0 ORDER BY last_seen DESC")


def _game_dict(probe, identity):
    return {'hwnd': probe.get('hwnd', 0), 'pid': probe.get('pid', 0),
            'name': (identity or {}).get('name') or probe.get('title') or 'Game',
            'rect': probe.get('rect', (0, 0, 0, 0)), 'identity': identity}


def resolve_foreground(store, extra=''):
    """Resolve the foreground window for the overlay and confirmation.

    Returns a game dict for known games, owner-confirmed identities, and game-like
    unknown candidates (so the owner can confirm them once). Returns None for
    launchers, browsers, desktop and other non-game foregrounds. Never records.
    """
    probe = foreground()
    if not probe:
        return None
    result = classify(probe, extra=extra)
    identity = IdentityStore(store).upsert(result) if result.get('key') else None
    if identity is not None and identity.get('resolved'):
        return _game_dict(probe, identity)
    if result.get('kind') == 'game':
        return _game_dict(probe, identity)
    if result.get('kind') == 'unknown' and identity is not None:
        return _game_dict(probe, identity)
    return None