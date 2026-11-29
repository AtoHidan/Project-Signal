"""Opt-in Git collaboration for one checkout; Python standard library only."""

import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


SECRET = re.compile(rb'(?i)-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[a-z0-9]{30,}|github_pat_[a-z0-9_]{30,}|hf_[a-z0-9]{25,}|sk-(?:proj-)?[a-z0-9_-]{25,}|(?:AKIA|ASIA)[A-Z0-9]{16}|https?://[^/\s:@]+:[^/\s@]+@|(?:secret|password|token|api_key)\s*[=:]\s*[\x22\x27][^\x22\x27\s]{12,}|[a-z]:[/\\]Users[/\\]|/home/\w+')
ROOT = set('README.md AGENTS.md PROJECT_VISION.md ROADMAP.md HANDOVER.md DEVELOPMENT.md MODEL_SETUP.md THIRD_PARTY.md .gitignore .gitattributes launch.py setup.ps1 SIGNAL.spec requirements.txt requirements-linux-dev.txt requirements-dev.txt requirements-lock.txt'.split()) | {'Setup SIGNAL.cmd', 'Start SIGNAL.cmd'}
REVIEWED_DOCS = {'docs/NATIVE-MEDIA-PHASE-1.md', 'docs/NATIVE-MEDIA-PHASE-2.md'}
NATIVE_SOURCE = re.compile(r'native-media/(?:CMakeLists\.txt|(?:cmake/)?[A-Za-z0-9_-]+\.cmake(?:\.in)?|(?:(?:src|include)/)?[A-Za-z0-9_-]+\.(?:cpp|cc|cxx|h|hpp|hxx))')


class Blocked(RuntimeError):
    pass


def git(*args, check=True):
    creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
    result = subprocess.run(['git', *args], stdin=subprocess.DEVNULL, capture_output=True, timeout=90,
                            creationflags=creationflags)
    if check and result.returncode:
        raise Blocked(f'git {args[0]} failed (exit {result.returncode}); inspect Git status or retry manually.')
    return result


def text(*args):
    return git(*args).stdout.decode('utf-8', errors='replace').strip()


def ancestor(a, b):
    code = git('merge-base', '--is-ancestor', a, b, check=False).returncode
    if code not in (0, 1):
        raise Blocked('Cannot compare Git history.')
    return code == 0


def audit(paths, tree):
    for path in paths:
        name = Path(path).name
        if not (path in ROOT or path in REVIEWED_DOCS or NATIVE_SOURCE.fullmatch(path)
                or re.fullmatch(r'(?:signal_studio|tests|scripts)/[a-zA-Z0-9_]+\.py', path)):
            raise Blocked(f'Outside automatic source allowlist: {path}')
        if name.startswith('validate_') or name in {'creative_rd_probe.py', 'prepare_vulkan_build.py'}:
            raise Blocked(f'Local-only script: {path}')
        if git('check-ignore', '--no-index', '--', path, check=False).returncode != 1:
            raise Blocked(f'Ignored or uncheckable path: {path}')
        spec = f'{tree}:{path}'
        if text('cat-file', '-t', spec) != 'blob' or int(text('cat-file', '-s', spec)) > 1_000_000:
            raise Blocked(f'Not a small source blob: {path}')
        row = text('ls-tree', tree, '--', path)
        if not row.startswith(('100644 blob ', '100755 blob ')):
            raise Blocked(f'Not a regular file: {path}')
        data = git('cat-file', 'blob', spec).stdout
        if b'\0' in data or SECRET.search(data):
            raise Blocked(f'Possible binary, credential or local path: {path}')
        data.decode('utf-8-sig')


class Sync:
    def __init__(self):
        self.gitdir = Path(text('rev-parse', '--absolute-git-dir'))
        self.state = self.gitdir / 'signal-sync.json'
        self.paused = self.gitdir / 'signal-sync.paused'
        self.lock = self.gitdir / 'signal-sync.lock'
        self.log = self.gitdir / 'signal-sync.log'

    @contextlib.contextmanager
    def lease(self):
        try:
            self.lock.mkdir()
        except FileExistsError as exc:
            raise Blocked('Synchronization is busy or has a stale lease.') from exc
        try:
            if self.paused.exists():
                raise Blocked('Synchronization paused.')
            for marker in ('index.lock', 'HEAD.lock', 'MERGE_HEAD', 'REBASE_HEAD', 'CHERRY_PICK_HEAD',
                           'REVERT_HEAD', 'rebase-merge', 'rebase-apply', 'sequencer', 'BISECT_LOG'):
                if (self.gitdir / marker).exists():
                    raise Blocked(f'Git operation in progress: {marker}')
            yield
        finally:
            self.lock.rmdir()

    def notify(self, message):
        message = ''.join(c if c.isprintable() else ' ' for c in message)[:500]
        line = f'{time.strftime("%Y-%m-%d %H:%M:%S")} {message}'
        if self.log.exists() and self.log.stat().st_size > 256_000:
            self.log.replace(self.log.with_suffix('.previous.log'))
        with self.log.open('a', encoding='utf-8') as stream:
            print(line, file=stream)
        print(line, flush=True)
        if message.startswith('origin/') and sys.platform.startswith('linux'):
            try:
                subprocess.run(['notify-send', 'PROJECT SIGNAL', '--', message], timeout=3,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except (OSError, subprocess.TimeoutExpired):
                pass
        if message.startswith('origin/') and sys.platform == 'win32' and os.environ.get('SIGNAL_SYNC_DESKTOP') == '1':
            env = dict(os.environ, SIGNAL_SYNC_MESSAGE=message)
            # Pump the window messages and require the shell's shown event, not just a successful API call.
            command = ('$ErrorActionPreference="Stop"; Add-Type -AssemblyName System.Windows.Forms,System.Drawing; '
                       '$n=New-Object System.Windows.Forms.NotifyIcon; $script:shown=$false; '
                       'try { $n.add_BalloonTipShown({$script:shown=$true}); '
                       '$n.Icon=[System.Drawing.SystemIcons]::Information; $n.Visible=$true; '
                       '$n.ShowBalloonTip(6000,"PROJECT SIGNAL",$env:SIGNAL_SYNC_MESSAGE,"Info"); '
                       '$until=[DateTime]::UtcNow.AddSeconds(8); '
                       'while ([DateTime]::UtcNow -lt $until) { '
                       '[System.Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 100 }; '
                       'if (!$script:shown) { exit 2 } } finally { $n.Dispose() }')
            try:
                creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
                result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-NoLogo', '-WindowStyle', 'Hidden', '-Command', command],
                                        env=env, timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        creationflags=creationflags)
                confirmed = result.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                confirmed = False
            with self.log.open('a', encoding='utf-8') as stream:
                print(f'{line} [Windows shell: {"shown" if confirmed else "not confirmed"}]', file=stream)

    def load(self):
        return json.loads(self.state.read_text(encoding='utf-8')) if self.state.exists() else {'seen': {}, 'queue': {}}

    def save(self, state):
        temp = self.state.with_suffix('.tmp')
        temp.write_text(json.dumps(state), encoding='utf-8')
        temp.replace(self.state)

    def fetch(self):
        # Update remote-tracking branches, never the checked-out branch or index.
        git('-c', 'fetch.writeCommitGraph=false', 'fetch', '--no-tags', '--no-recurse-submodules',
            'origin', '+refs/heads/*:refs/remotes/origin/*')

    def incoming(self, state):
        for row in text('for-each-ref', '--format=%(refname:strip=3) %(objectname)', 'refs/remotes/origin').splitlines():
            branch, tip = row.rsplit(' ', 1)
            previous = state['seen'].get(branch)
            if branch != 'HEAD' and tip != previous:
                known = previous or text('rev-parse', 'HEAD')
                for line in text('log', '-20', '--format=%h %an: %s', tip, '--not', known).splitlines():
                    self.notify(f'origin/{branch} {line}')
            state['seen'][branch] = tip
        self.save(state)

    def current(self):
        branch = text('symbolic-ref', '--short', 'HEAD')
        if branch in ('main', 'master') or not branch.startswith('work/'):
            raise Blocked('Select a work/<topic> feature branch first.')
        return branch

    def publish(self, state, branch):
        tip = state['queue'].get(branch)
        if not tip:
            return
        # Never push arbitrary unreviewed commits made after the completion step.
        if text('rev-parse', f'refs/heads/{branch}') != tip:
            raise Blocked('Feature branch changed after completion; queued push withheld.')
        git('push', '--porcelain', 'origin', f'{tip}:refs/heads/{branch}')
        del state['queue'][branch]
        self.save(state)
        self.notify(f'Published {branch} {tip[:12]}.')

    def complete(self, message):
        branch = self.current()
        state = self.load()
        head = text('rev-parse', 'HEAD')
        remote_ref = f'refs/remotes/origin/{branch}'
        remote = git('rev-parse', '--verify', remote_ref, check=False)
        base = remote.stdout.decode().strip() if remote.returncode == 0 else text('rev-parse', 'refs/remotes/origin/main')
        if head not in (base, state['queue'].get(branch)):
            raise Blocked('Unaudited local commits or incoming changes; review branch manually.')
        # write-tree snapshots the index; deletions and renames require manual review.
        tree = text('write-tree')
        paths = git('diff', '--name-only', '-z', '--no-renames', 'HEAD', tree).stdout.decode().split('\0')[:-1]
        if not paths:
            raise Blocked('Stage the completed files explicitly before calling complete.')
        audit(paths, tree)
        if text('write-tree') != tree or self.current() != branch or text('rev-parse', 'HEAD') != head:
            raise Blocked('Index or branch changed during audit.')
        git('commit', '-m', message)
        if text('rev-parse', 'HEAD^{tree}') != tree or text('rev-parse', 'HEAD^') != head:
            raise Blocked('Commit differs from audited snapshot; not publishing.')
        state['queue'][branch] = text('rev-parse', 'HEAD')
        self.save(state)
        self.publish(state, branch)

    def tick(self, idle):
        self.fetch()
        state = self.load()
        self.incoming(state)
        if not idle:
            return
        branch = self.current()
        if text('status', '--porcelain', '--untracked-files=normal'):
            return
        self.publish(state, branch)
        remote = f'refs/remotes/origin/{branch}'
        result = git('rev-parse', '--verify', remote, check=False)
        if result.returncode:
            return
        tip = result.stdout.decode().strip()
        head = text('rev-parse', 'HEAD')
        if head == tip or ancestor(tip, head):
            return
        if not ancestor(head, tip):
            raise Blocked(f'{branch} diverged; manual review required.')
        git('merge', '--ff-only', '--no-autostash', '--no-overwrite-ignore', tip)
        self.notify(f'Fast-forwarded {branch} to {tip[:12]}.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['watch', 'idle', 'idle-once', 'once', 'complete', 'pause', 'resume'])
    parser.add_argument('--interval', type=int, default=30)
    parser.add_argument('-m', '--message')
    args = parser.parse_args()
    if args.interval < 5 or (args.action == 'complete' and not args.message):
        parser.error('Use an interval of at least five seconds and a message for complete.')
    os.environ.update(GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never', GIT_OPTIONAL_LOCKS='0')
    sync = Sync()
    if args.action == 'pause':
        sync.paused.touch()
        return 0
    if args.action == 'resume':
        sync.paused.unlink(missing_ok=True)
        return 0
    previous_error = None
    while True:
        try:
            with sync.lease():
                if args.action == 'complete':
                    sync.complete(args.message)
                else:
                    sync.tick(args.action in ('idle', 'idle-once'))
            previous_error = None
        except (Blocked, OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
            if str(exc) != previous_error:
                sync.notify(str(exc))
                previous_error = str(exc)
            if args.action in ('complete', 'once', 'idle-once'):
                return 1
        if args.action in ('once', 'complete', 'idle-once'):
            return 0
        time.sleep(args.interval)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
