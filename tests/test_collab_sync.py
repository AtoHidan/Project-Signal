from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'collab_sync.py'


def test_two_developers_notify_fast_forward_and_refuse_conflict(tmp_path):
    remote = tmp_path / 'origin.git'
    a, b = tmp_path / 'alice', tmp_path / 'bob'

    def call(cwd, *args, ok=True):
        p = subprocess.run(list(map(str, args)), cwd=cwd, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=120)
        assert (p.returncode == 0) == ok, (args, p.stdout, p.stderr)
        return p.stdout.strip()

    def git(cwd, *args, **kw):
        return call(cwd, 'git', *args, **kw)

    def sync(cwd, *args, **kw):
        return call(cwd, sys.executable, '-B', SCRIPT, *args, **kw)

    git(tmp_path, 'init', '--bare', '-b', 'main', remote)
    git(tmp_path, 'clone', remote, a)
    git(a, 'config', 'user.name', 'Alice')
    git(a, 'config', 'user.email', 'alice@example.invalid')
    (a/'README.md').write_text('base\n', encoding='utf-8')
    git(a, 'add', 'README.md')
    git(a, 'commit', '-m', 'Base')
    git(a, 'push', 'origin', 'main')
    main = git(a, 'rev-parse', 'HEAD')
    git(tmp_path, 'clone', remote, b)
    git(b, 'config', 'user.name', 'Bob')
    git(b, 'config', 'user.email', 'bob@example.invalid')
    git(a, 'switch', '-c', 'work/alice')
    git(b, 'switch', '-c', 'work/bob')
    (a/'README.md').write_text('Alice edit\n', encoding='utf-8')
    (b/'README.md').write_text('Bob edit\n', encoding='utf-8')
    (a/'private.mp4').write_bytes(b'private data')
    git(a, 'add', 'README.md', 'private.mp4')
    assert 'Outside automatic source allowlist' in sync(a, 'complete', '-m', 'Blocked', ok=False)
    git(a, 'restore', '--staged', 'private.mp4')
    git(b, 'add', 'README.md')
    with ThreadPoolExecutor(max_workers=2) as workers:
        alice = workers.submit(sync, a, 'complete', '-m', 'Alice update')
        bob = workers.submit(sync, b, 'complete', '-m', 'Bob update')
        alice.result()
        bob.result()
    notice = sync(b, 'once')
    assert 'origin/work/alice' in notice and 'Alice: Alice update' in notice
    assert 'Alice update' not in sync(b, 'once')
    assert 'Bob: Bob update' in sync(a, 'once')
    assert git(remote, 'rev-parse', 'main') == main
    git(b, 'switch', '-c', 'work/alice', main)
    before = git(b, 'rev-parse', 'HEAD')
    sync(b, 'once')
    assert git(b, 'rev-parse', 'HEAD') == before
    assert 'Fast-forwarded work/alice' in sync(b, 'idle-once')
    (a/'README.md').write_text('Alice next\n', encoding='utf-8')
    git(a, 'add', 'README.md')
    sync(a, 'complete', '-m', 'Incoming revision')
    (b/'README.md').write_text('Bob unsaved conflict\n', encoding='utf-8')
    sync(b, 'idle-once')
    assert (b/'README.md').read_text() == 'Bob unsaved conflict\n'
    git(b, 'add', 'README.md')
    git(b, 'commit', '-m', 'Local conflicting revision')
    assert 'diverged' in sync(b, 'idle-once', ok=False)
    assert (b/'README.md').read_text() == 'Bob unsaved conflict\n'
    sync(a, 'pause')
    assert 'paused' in sync(a, 'once', ok=False)
    sync(a, 'resume')
    git(a, 'remote', 'set-url', 'origin', tmp_path/'offline.git')
    (a/'README.md').write_text('Offline edit\n', encoding='utf-8')
    git(a, 'add', 'README.md')
    assert 'git push failed' in sync(a, 'complete', '-m', 'Offline checkpoint', ok=False)
    assert git(a, 'log', '-1', '--format=%s') == 'Offline checkpoint'
    git(a, 'remote', 'set-url', 'origin', remote)
    (a/'private.mp4').rename(tmp_path/'private.mp4')
    assert 'Published work/alice' in sync(a, 'idle-once')
    assert git(remote, 'rev-parse', 'work/alice') == git(a, 'rev-parse', 'HEAD')
