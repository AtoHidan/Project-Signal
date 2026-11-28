"""Small WAL database. Every operation has its own connection for worker safety."""
import contextlib
import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

from .config import DEFAULTS, data_root


class Store:
    def __init__(self, root=None):
        self.root = Path(root or data_root())
        self.root.mkdir(parents=True, exist_ok=True)
        for name in ("exports", "work", "models", "thumbs"):
            (self.root / name).mkdir(exist_ok=True)
        self.path = self.root / "signal.db"
        with self.connection() as db:
            db.executescript('''
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS profiles(name TEXT PRIMARY KEY, options TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS recordings(
                    id INTEGER PRIMARY KEY, path TEXT NOT NULL, fingerprint TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL, game TEXT DEFAULT '', info TEXT NOT NULL,
                    added REAL NOT NULL, manual TEXT DEFAULT '[]');
                CREATE TABLE IF NOT EXISTS jobs(
                    id INTEGER PRIMARY KEY, recording_id INTEGER REFERENCES recordings(id),
                    state TEXT NOT NULL, stage TEXT DEFAULT 'Waiting', progress REAL DEFAULT 0,
                    options TEXT NOT NULL, checkpoint TEXT DEFAULT '{}', error TEXT DEFAULT '',
                    metrics TEXT DEFAULT '{}', created REAL NOT NULL, updated REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS clips(
                    id INTEGER PRIMARY KEY, recording_id INTEGER REFERENCES recordings(id),
                    job_id INTEGER REFERENCES jobs(id), start REAL, end REAL, score REAL,
                    evidence TEXT, path TEXT UNIQUE, thumbnail TEXT, title TEXT, caption TEXT,
                    hashtags TEXT, transcript TEXT DEFAULT '[]', state TEXT DEFAULT 'Review',
                    feedback TEXT DEFAULT '', style TEXT, created REAL,
                    UNIQUE(job_id,start,end,style));
                CREATE TABLE IF NOT EXISTS analytics(
                    id INTEGER PRIMARY KEY, clip_id INTEGER REFERENCES clips(id),
                    platform TEXT, published TEXT, views INTEGER, likes INTEGER,
                    comments INTEGER, shares INTEGER, watch_seconds REAL,
                    completion REAL, followers INTEGER, imported REAL,
                    UNIQUE(clip_id,platform,published));
            ''')
            # Additive migrations retain all prior IDs, files and library metadata.
            for table, columns in {
                'recordings': {'favorite':'INTEGER DEFAULT 0', 'protected':'INTEGER DEFAULT 1', 'hidden':'INTEGER DEFAULT 0'},
                'clips': {'favorite':'INTEGER DEFAULT 0', 'protected':'INTEGER DEFAULT 0', 'hidden':'INTEGER DEFAULT 0', 'creative_mode':"TEXT DEFAULT 'Shitpost'"},
                'jobs': {'archived':'INTEGER DEFAULT 0'},
            }.items():
                existing = {row[1] for row in db.execute('PRAGMA table_info('+table+')')}
                for name, definition in columns.items():
                    if name not in existing:
                        db.execute('ALTER TABLE '+table+' ADD COLUMN '+name+' '+definition)
            db.executescript('''
                CREATE TABLE IF NOT EXISTS learning(
                    id INTEGER PRIMARY KEY, source TEXT NOT NULL, name TEXT NOT NULL,
                    kind TEXT NOT NULL, style TEXT DEFAULT 'Shitpost', state TEXT DEFAULT 'pending',
                    instruction TEXT DEFAULT '', annotations TEXT DEFAULT '[]',
                    interpretation TEXT DEFAULT '{}', knowledge TEXT DEFAULT '{}',
                    error TEXT DEFAULT '', created REAL NOT NULL, updated REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS publications(
                    id INTEGER PRIMARY KEY, clip_id INTEGER REFERENCES clips(id),
                    platform TEXT NOT NULL, state TEXT NOT NULL, fingerprint TEXT NOT NULL,
                    metadata TEXT NOT NULL, url TEXT DEFAULT '', error TEXT DEFAULT '',
                    created REAL NOT NULL, updated REAL NOT NULL,
                    UNIQUE(platform,fingerprint));
                CREATE TABLE IF NOT EXISTS capture_sessions(
                    id INTEGER PRIMARY KEY, folder TEXT UNIQUE, state TEXT NOT NULL,
                    game TEXT DEFAULT '', options TEXT NOT NULL, started REAL NOT NULL,
                    ended REAL, recording_id INTEGER REFERENCES recordings(id), error TEXT DEFAULT '');
                CREATE TABLE IF NOT EXISTS edit_versions(
                    id INTEGER PRIMARY KEY, clip_id INTEGER REFERENCES clips(id),
                    path TEXT NOT NULL, instruction TEXT DEFAULT '', created REAL NOT NULL);
            ''')
            if 'analysis_depth' not in {column[1] for column in db.execute('PRAGMA table_info(learning)')}:
                db.execute("ALTER TABLE learning ADD COLUMN analysis_depth TEXT NOT NULL DEFAULT 'Standard'")
            # Autonomous collection: persistent game identities and sessions. Additive
            # only; existing recordings, jobs, clips and library IDs are preserved.
            db.executescript('''
                CREATE TABLE IF NOT EXISTS game_identities(
                    id INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'unknown', exe TEXT DEFAULT '', product TEXT DEFAULT '',
                    description TEXT DEFAULT '', confidence REAL DEFAULT 0, resolved INTEGER DEFAULT 0,
                    auto_capture INTEGER, auto_replay INTEGER,
                    first_seen REAL NOT NULL, last_seen REAL NOT NULL, sessions INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS game_sessions(
                    id INTEGER PRIMARY KEY, identity_id INTEGER REFERENCES game_identities(id),
                    game TEXT DEFAULT '', kind TEXT DEFAULT 'unknown', state TEXT NOT NULL,
                    source TEXT DEFAULT 'auto', started REAL NOT NULL, ended REAL,
                    confidence REAL DEFAULT 0, streaming_context TEXT DEFAULT '',
                    capture_session_id INTEGER, recording_ids TEXT DEFAULT '[]',
                    bookmarks TEXT DEFAULT '[]', options TEXT DEFAULT '{}', created REAL NOT NULL);
            ''')
            for table, columns in {
                'recordings': {'game_id': 'INTEGER', 'session_id': 'INTEGER'},
                'capture_sessions': {'game_id': 'INTEGER', 'confidence': 'REAL DEFAULT 0',
                                     'streaming_context': "TEXT DEFAULT ''"},
            }.items():
                existing = {row[1] for row in db.execute('PRAGMA table_info('+table+')')}
                for name, definition in columns.items():
                    if name not in existing:
                        db.execute('ALTER TABLE '+table+' ADD COLUMN '+name+' '+definition)
            definition=db.execute("SELECT sql FROM sqlite_master WHERE name='clips'").fetchone()[0]
            if "UNIQUE(recording_id,start,end,style)" in definition:
                # Preserve IDs and analytics references; old exports remain on disk.
                db.commit()
                backup=self.root/"signal-before-v03.sqlite"
                if not backup.exists():
                    saved=sqlite3.connect(backup)
                    db.backup(saved);saved.close()
                db.execute("PRAGMA foreign_keys=OFF")
                try:
                    db.execute("BEGIN IMMEDIATE")
                    sql=definition.replace("CREATE TABLE clips", "CREATE TABLE clips_v3",1).replace("UNIQUE(recording_id,start,end,style)","UNIQUE(job_id,start,end,style)")
                    db.execute(sql)
                    db.execute("INSERT INTO clips_v3 SELECT * FROM clips")
                    db.execute("DROP TABLE clips")
                    db.execute("ALTER TABLE clips_v3 RENAME TO clips")
                    db.commit()
                except BaseException:
                    db.rollback();raise
                finally:
                    db.execute("PRAGMA foreign_keys=ON")
                if db.execute("PRAGMA foreign_key_check").fetchall():
                    raise RuntimeError("Library migration failed foreign-key verification; backup retained.")

    @contextlib.contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @property
    def models(self):
        override=os.environ.get('SIGNAL_MODELS_DIR','')
        if not override:
            rows=self.rows("SELECT value FROM settings WHERE key='model_dir'")
            if rows:
                try:override=json.loads(rows[0]['value'])
                except ValueError:pass
        return Path(override) if override else self.root/'models'

    def rows(self, sql, args=()):
        with self.connection() as db:
            return [dict(r) for r in db.execute(sql, args)]

    def execute(self, sql, args=()):
        with self.connection() as db:
            cur = db.execute(sql, args)
            return cur.lastrowid

    def settings(self):
        from .preferences import normalize
        values = DEFAULTS.copy()
        for row in self.rows("SELECT * FROM settings"):
            try:
                values[row["key"]] = json.loads(row["value"])
            except (ValueError, TypeError):
                pass
        if not values["export_dir"]:
            values["export_dir"] = str(self.root / "exports")
        return normalize(values)

    def save_settings(self, values):
        values=dict(values)
        if 'clip_seconds' in values and 'short_duration' not in values:
            values['short_duration']='Custom duration'
        with self.connection() as db:
            db.executemany("INSERT OR REPLACE INTO settings VALUES(?,?)",
                           [(k, json.dumps(v, ensure_ascii=False)) for k, v in values.items()])

    def recover(self):
        self.execute("UPDATE jobs SET state='queued',stage='Recovered after interruption',updated=? WHERE state='running'", (time.time(),))

    def enqueue(self, recording_id, options=None):
        from .preferences import merged,normalize
        from .cache import run_key
        if options is None:
            context=self.rows('SELECT game FROM recordings WHERE id=?',(recording_id,))
            if not context:raise ValueError('Recording is no longer available.')
            profile=self.rows('SELECT options FROM profiles WHERE name=? COLLATE NOCASE',(context[0]['game'],))
            options=merged(self.settings(),json.loads(profile[0]['options']) if profile else {})
        if options.get('output_format')=='Both':
            first=self.enqueue(recording_id,{**options,'output_format':'Short-form','output_aspect':'9:16','_format_variant':'portrait'})
            self.enqueue(recording_id,{**options,'output_format':'Long-form','output_aspect':'16:9','_format_variant':'landscape'})
            return first
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            stamp = time.time()
            recording = db.execute("SELECT game,fingerprint,manual FROM recordings WHERE id=?", (recording_id,)).fetchone()
            if recording is None:
                raise ValueError('Recording is no longer in the library.')
            options=normalize(options)
            if options['output_format']=='Long-form':options['output_aspect']='16:9'
            elif options['output_format']=='Short-form':options['output_aspect']='9:16'
            from .learning import retrieve
            options['_learned_principles'] = retrieve(self, options.get('creative_mode', 'Shitpost'), options.get('creative_direction',''))
            key=run_key(recording["fingerprint"],options,self.models,{"game":recording["game"],"manual":recording["manual"]})
            options["_pipeline_key"]=key
            for previous in db.execute("SELECT id,state,options FROM jobs WHERE recording_id=? ORDER BY id DESC",(recording_id,)):
                if json.loads(previous["options"]).get("_pipeline_key")!=key: continue
                if previous["state"] in {"queued","running","paused"}: return previous["id"]
                if previous["state"]=="done":
                    clips=db.execute("SELECT path,state FROM clips WHERE job_id=?",(previous["id"],)).fetchall()
                    if clips and all(c["state"]!="Rejected" and Path(c["path"]).is_file() for c in clips):
                        return previous["id"]
            return db.execute("INSERT INTO jobs(recording_id,state,options,created,updated) VALUES(?,'queued',?,?,?)",
                              (recording_id, json.dumps(options), stamp, stamp)).lastrowid

    def update_job(self, job_id, **fields):
        allowed = {"state", "stage", "progress", "checkpoint", "error", "metrics"}
        assert fields.keys() <= allowed
        fields["updated"] = time.time()
        self.execute("UPDATE jobs SET " + ",".join(k + "=?" for k in fields) + " WHERE id=?", (*fields.values(), job_id))

    def claim(self):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY id LIMIT 1").fetchone()
            if row:
                db.execute("UPDATE jobs SET state='running',updated=? WHERE id=?", (time.time(), row["id"]))
                return dict(row)


def fingerprint(path, gate=lambda: None):
    """Full SHA-256: duplicate detection never relies on file names."""
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        while block := stream.read(4 * 1024 * 1024):
            gate()
            digest.update(block)
    return digest.hexdigest()
