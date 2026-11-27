"""Explicit relocation with identity verification and a recoverable reference history."""
import hashlib,json,time
from pathlib import Path
from .media import probe


def relocate(store,table,identity,new_path):
    if table not in {'recordings','clips'}:raise ValueError('Invalid media type')
    row=store.rows('SELECT * FROM '+table+' WHERE id=?',(identity,))[0]
    path=Path(new_path).resolve();info=probe(path)
    digest=hashlib.file_digest(path.open('rb'),'sha256').hexdigest()
    if table=='recordings' and digest!=row['fingerprint']:raise ValueError('This file does not match the original recording. Re-import different footage as a new source.')
    with store.connection() as db:
        db.execute('CREATE TABLE IF NOT EXISTS media_relocations(id INTEGER PRIMARY KEY,media_type TEXT,media_id INTEGER,old_path TEXT,new_path TEXT,sha256 TEXT,created REAL)')
        db.execute('INSERT INTO media_relocations(media_type,media_id,old_path,new_path,sha256,created) VALUES(?,?,?,?,?,?)',(table,identity,row['path'],str(path),digest,time.time()))
        if table=='recordings':db.execute('UPDATE recordings SET path=?,info=? WHERE id=?',(str(path),json.dumps(info),identity))
        else:
            original={Path(r['path']).resolve() for r in store.rows('SELECT path FROM recordings')}
            if path in original:raise ValueError('Choose the edited export, not an original recording.')
            thumb=path.parent/'thumbnail.jpg'
            db.execute('UPDATE clips SET path=?,thumbnail=? WHERE id=?',(str(path),str(thumb) if thumb.exists() else row['thumbnail'],identity))
    return {'path':str(path),'sha256':digest,'verification':'Exact source identity' if table=='recordings' else 'Explicit user-selected edited media'}
