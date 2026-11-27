"""Managed scratch expiry for explicitly marked validation environments only."""
import json
from pathlib import Path
import shutil
import time

ROOT=Path(__file__).resolve().parents[1]


def mark(folder,days=7):
    folder=Path(folder).resolve()
    if folder.parent!=(ROOT/'validation').resolve():raise ValueError('Validation workspace must be a direct child of validation.')
    folder.mkdir(exist_ok=True)
    (folder/'.signal-validation.json').write_text(json.dumps({'owner':'SIGNAL validation',
        'expire_after':time.time()+days*86400,'disposable':['work','cache'],'preserve':['exports','models','reports','source media']}))


def clean():
    base=(ROOT/'validation').resolve();removed=[]
    for manifest in base.glob('*/.signal-validation.json'):
        data=json.loads(manifest.read_text())
        if data.get('owner')!='SIGNAL validation' or time.time()<data.get('expire_after',float('inf')):continue
        folder=manifest.parent.resolve()
        if folder.parent!=base:continue
        for name in ('work','cache'):
            target=(folder/name).resolve()
            if target.parent==folder and target.is_dir() and not target.is_symlink():
                shutil.rmtree(target);removed.append(str(target))
    return removed


if __name__=='__main__':print(json.dumps(clean()))
