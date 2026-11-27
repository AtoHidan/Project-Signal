"""Explicit ownership and bounded scratch storage. Originals are protected by default."""
import ctypes
import json
import os
from pathlib import Path
import shutil
import time

SIDECARS = {'clip.mp4', 'thumbnail.jpg', 'captions.ass', 'captions.srt', 'metadata.txt',
            'manifest.json', 'edit-plan.json', 'thumbnail-label.txt'}


def file_bytes(paths):
    seen, total = set(), 0
    for path in paths:
        try:
            stat = Path(path).stat()
            key = (stat.st_dev, stat.st_ino)
            if key not in seen:
                total += stat.st_size
                seen.add(key)
        except OSError:
            pass
    return total


def usage(store):
    def tree(name):
        return file_bytes(p for p in (store.root/name).rglob('*') if p.is_file())
    return {'Recordings (referenced)':file_bytes(r['path'] for r in store.rows('SELECT path FROM recordings WHERE hidden=0')),
            'Generated exports':file_bytes(r['path'] for r in store.rows('SELECT path FROM clips WHERE hidden=0')),
            'AI models':file_bytes(p for p in store.models.rglob('*') if p.is_file()), 'Learning data':tree('learning'),
            'Temporary assets':tree('assets'), 'Caches':tree('cache')+tree('work'),
            'Replay / capture scratch':tree('capture'), 'Logs':tree('logs'),
            'Library database':store.path.stat().st_size, 'Drive free':shutil.disk_usage(store.root).free}


def recycle(paths):
    """Windows shell Recycle Bin; never silently fall back to permanent deletion."""
    if os.name != 'nt':
        raise OSError('Recycle Bin is available on Windows only.')
    from ctypes import wintypes
    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [('hwnd',wintypes.HWND),('wFunc',wintypes.UINT),('pFrom',wintypes.LPCWSTR),
                    ('pTo',wintypes.LPCWSTR),('fFlags',wintypes.WORD),('fAnyOperationsAborted',wintypes.BOOL),
                    ('hNameMappings',ctypes.c_void_p),('lpszProgressTitle',wintypes.LPCWSTR)]
    payload = '\0'.join(str(p) for p in paths)+'\0\0'
    operation = SHFILEOPSTRUCTW(None,3,payload,None,0x40|0x10|0x400,False,None,'SIGNAL')
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    if code or operation.fAnyOperationsAborted:
        raise OSError(f'Recycle operation cancelled or failed ({code}). Library entries retained.')


def remove_items(store, table, ids, mode='library', confirmed=False):
    if table not in {'recordings','clips'} or mode not in {'library','recycle','permanent'}:
        raise ValueError('Invalid deletion request.')
    if mode == 'permanent' and not confirmed:
        raise ValueError('Permanent deletion requires explicit confirmation.')
    ids = sorted(set(int(i) for i in ids))
    if not ids:
        return 0
    rows = store.rows('SELECT * FROM '+table+' WHERE id IN ('+','.join('?'*len(ids))+')', ids)
    if mode!='library' and any(r['protected'] for r in rows) and not confirmed:
        raise ValueError('Protected files require explicit confirmation before removal.')
    busy = store.rows("SELECT recording_id FROM jobs WHERE state IN ('running','queued','paused')")
    if table == 'recordings' and any(r['id'] in {j['recording_id'] for j in busy} for r in rows):
        raise ValueError('Cancel active recording jobs before removing their source.')
    paths = []
    originals = {Path(r['path']).resolve() for r in store.rows('SELECT path FROM recordings')}
    for row in rows:
        path = Path(row['path']).resolve()
        if table == 'clips':
            if path in originals:
                raise ValueError('Generated clip points to an original; file deletion refused.')
            paths.extend(p for p in path.parent.iterdir() if p.is_file() and (p.name in SIDECARS or p.name == path.name)) if path.parent.is_dir() else None
            publish = path.parent/'publishing'
            if publish.is_dir() and not publish.is_symlink():
                paths.extend(p for p in publish.iterdir() if p.is_file() and p.suffix in {'.json','.txt'})
        elif path.is_file():
            paths.append(path)
    paths = list(dict.fromkeys(paths))
    if table == 'clips' and any(p.resolve() in originals for p in paths):
        raise ValueError('Associated file is an original recording; deletion refused.')
    if table=='clips' and mode!='library':
        other={Path(r[k]).resolve() for r in store.rows('SELECT id,path,thumbnail FROM clips') if r['id'] not in ids
               for k in ('path','thumbnail') if r[k]}
        if any(p.resolve() in other for p in paths):
            raise ValueError('An associated file belongs to another creation. Remove only the library entry, retaining files.')
    if mode == 'recycle' and paths:
        recycle(paths)
    elif mode == 'permanent':
        for path in paths:
            path.unlink(missing_ok=True)
    with store.connection() as db:
        db.executemany('UPDATE '+table+' SET hidden=1 WHERE id=?', [(r['id'],) for r in rows])
    return len(rows)


def cleanup(store, force=False):
    """Remove only terminal job scratch and stale disposable cache files; never model/media files."""
    options = store.settings()
    now = time.time()
    removed = 0
    base = (store.root/'work').resolve()
    for row in store.rows("SELECT id,updated FROM jobs WHERE state IN ('done','cancelled')"):
        if not force and now-row['updated'] < options.get('scratch_days',7)*86400:
            continue
        target = (base/str(row['id'])).resolve()
        if target.parent != base or target.is_symlink():
            raise ValueError('Unsafe scratch path.')
        if target.exists():
            removed += file_bytes(p for p in target.rglob('*') if p.is_file())
            shutil.rmtree(target)
    cache = (store.root/'cache').resolve()
    files = sorted((p for p in cache.rglob('*') if p.is_file() and not p.is_symlink()),key=lambda p:p.stat().st_mtime)
    size = file_bytes(files)
    limit = options.get('cache_limit_gb',2)*1024**3
    active = store.rows("SELECT id FROM jobs WHERE state IN ('running','queued','paused')")
    # Speech caches may be in use by a child process; only prune while idle.
    if not active:
        for path in files:
            stat = path.stat()
            if not force and size <= limit and now-stat.st_mtime < 30*86400:
                continue
            if not path.resolve().is_relative_to(cache):
                continue
            path.unlink(missing_ok=True)
            size -= stat.st_size
            removed += stat.st_size
    return removed
