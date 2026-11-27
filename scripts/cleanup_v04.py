"""Narrow developer cleanup, after the verified v0.3 rollback checkpoint."""
import json
import os
from pathlib import Path
import shutil
import time

ROOT = Path(__file__).resolve().parents[1]
VALIDATION = (ROOT/'validation').resolve()
DATA = Path(os.environ['LOCALAPPDATA'])/'SIGNAL'


def main():
    backup = json.loads((VALIDATION/'v04-backup.json').read_text())
    assert backup['verified'] and (Path(backup['destination'])/'backup-manifest.json').is_file()
    # File identity, not file name or apparent GB, identifies redundant hard links.
    installed = {(p.stat().st_dev, p.stat().st_ino) for p in (DATA/'models').rglob('*') if p.is_file()}
    linked = []
    for branch in ('v03-private', 'models', 'semantic-data', 'semantic-final-data'):
        for path in (VALIDATION/branch).rglob('*'):
            if not path.is_file():
                continue
            info = path.stat()
            if (info.st_dev, info.st_ino) in installed:
                linked.append(path)
    obsolete = [VALIDATION/'models/large-v3-f16', VALIDATION/'models/parakeet',
                VALIDATION/'tools/sdk-parts', VALIDATION/'tools/whisper-vulkan-build',
                VALIDATION/'tools/vulkan-sdk-1.4.363.1.exe', VALIDATION/'tools/whisper-b5907.zip']
    # Preserve test manifests and measurements before removing rejected test weights.
    reports = VALIDATION/'retired-model-manifests'
    reports.mkdir(exist_ok=True)
    for directory in obsolete[:2]:
        for path in directory.glob('*.json'):
            shutil.copy2(path, reports/(directory.name+'-'+path.name))
    candidates = linked + [p for p in obsolete if p.exists()]
    for path in candidates:
        resolved = path.resolve()
        assert resolved.is_relative_to(VALIDATION) and resolved != VALIDATION
        assert not path.is_symlink()
    before = shutil.disk_usage(ROOT).free
    logical = 0
    for path in candidates:
        if path.is_file():
            logical += path.stat().st_size
            path.unlink()
        elif path.is_dir():
            logical += sum(p.stat().st_size for p in path.rglob('*') if p.is_file())
            shutil.rmtree(path)
    after = shutil.disk_usage(ROOT).free
    report = {'at': time.time(), 'verified_backup': backup['destination'],
              'deleted_hard_links': len(linked), 'deleted_paths': [str(p.relative_to(ROOT)) for p in candidates],
              'logical_bytes_removed': logical, 'free_before': before, 'free_after': after,
              'actual_free_bytes_increase': after-before,
              'preserved': ['production models', 'originals', 'all exports', 'validation reports', 'Vulkan SDK and source', 'v0.2 and v0.3 releases']}
    (VALIDATION/'v04-cleanup.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='deleted_paths'}))


if __name__ == '__main__':
    main()
