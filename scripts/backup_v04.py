"""One-time, verified rollback checkpoint. Never copies model weights."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ['LOCALAPPDATA']) / 'SIGNAL'


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def main():
    destination = ROOT.parent / 'SIGNAL Backups' / time.strftime('v0.3-%Y%m%d-%H%M%S')
    destination.mkdir(parents=True)
    expected = json.loads((ROOT/'releases/checksums-v03.json').read_text())
    files = []
    for key in ('source', 'portable'):
        source = ROOT/'releases'/Path(expected[key]['file']).name
        assert sha(source) == expected[key]['sha256'], source
        target = destination/source.name
        shutil.copy2(source, target)
        assert sha(target) == expected[key]['sha256']
        with zipfile.ZipFile(target) as archive:
            assert archive.testzip() is None
            if key == 'source':
                names = archive.namelist()
                assert any(n.endswith('signal_studio/engine.py') for n in names)
                assert any(n.endswith('runtimes/whisper-vulkan/whisper-cli.exe') for n in names)
                assert any(n.endswith('requirements-lock.txt') for n in names)
        files.append({'name': target.name, 'sha256': sha(target), 'bytes': target.stat().st_size})
    shutil.copy2(ROOT/'releases/checksums-v03.json', destination/'checksums-v03.json')
    source = sqlite3.connect(DATA/'signal.db')
    target = sqlite3.connect(destination/'signal.sqlite')
    source.backup(target)
    assert target.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    snapshot = {}
    for table in ('settings', 'profiles', 'recordings'):
        source.row_factory = sqlite3.Row
        snapshot[table] = [dict(row) for row in source.execute('SELECT * FROM '+table)]
    target.close(); source.close()
    (destination/'preferences-markers.json').write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding='utf-8')
    manifests = []
    for path in (DATA/'models').rglob('*'):
        if path.is_file() and path.suffix in {'.json', '.txt', '.md'} and path.stat().st_size < 2*1024*1024:
            relative = path.relative_to(DATA/'models')
            saved = destination/'model-manifests'/relative
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, saved)
            manifests.append(str(relative))
    # A fresh source snapshot protects changes made after the published archive.
    with zipfile.ZipFile(destination/'working-source.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
        for folder in ('signal_studio', 'scripts', 'tests', 'docs', '.github'):
            for path in (ROOT/folder).rglob('*'):
                if path.is_file() and '__pycache__' not in path.parts:
                    archive.write(path, path.relative_to(ROOT))
    with zipfile.ZipFile(destination/'working-source.zip') as archive:
        assert archive.testzip() is None
    for path in destination.rglob('*'):
        if path.is_file() and path.name not in {f['name'] for f in files}:
            files.append({'name': str(path.relative_to(destination)), 'sha256': sha(path), 'bytes': path.stat().st_size})
    report = {'verified': True, 'destination': str(destination), 'files': files,
              'model_manifests': manifests, 'model_weights_duplicated': False}
    (destination/'backup-manifest.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    (ROOT/'validation/v04-backup.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({'verified': True, 'destination': str(destination), 'bytes': sum(f['bytes'] for f in files)}))


if __name__ == '__main__':
    main()
