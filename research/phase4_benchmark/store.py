"""Benchmark evidence + decision store (append-only, reopen-persistent).

Research-side only. Separate from production and from the PoC store. Adds the
schema-conflict log, first-attempt log, and go-finer log required by PLAN.md v2
Corr 6. New evidence is immutable; nothing is silently overwritten.
"""
import json
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_identity TEXT NOT NULL,
    timestamp_s REAL,
    modality TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    confidence TEXT,
    model TEXT,
    extraction_config TEXT,
    provenance TEXT NOT NULL,
    created_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schema_conflicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    step INTEGER,
    field TEXT NOT NULL,
    model_value TEXT,
    schema_forced_value TEXT,
    reason TEXT,
    stage TEXT,
    created_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS first_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    step INTEGER,
    stage TEXT,
    raw_output TEXT,
    parsed_ok INTEGER,
    validation_error TEXT,
    reasoning_content TEXT,
    finish_reason TEXT,
    usage TEXT,
    created_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS go_finer (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    step INTEGER,
    interval_start REAL,
    interval_end REAL,
    focus TEXT,
    reason TEXT,
    created_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS investigations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    step INTEGER,
    tool TEXT NOT NULL,
    args_json TEXT,
    result_evidence_ids TEXT,
    valid INTEGER NOT NULL,
    note TEXT,
    created_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS store_meta (key TEXT PRIMARY KEY, value TEXT);
"""


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Store:
    def __init__(self, db_path):
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        self.conn.close()

    def reopen(self):
        self.conn.close()
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def set_meta(self, k, v):
        self.conn.execute(
            "INSERT INTO store_meta(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v)))
        self.conn.commit()

    def get_meta(self, k, default=None):
        r = self.conn.execute("SELECT value FROM store_meta WHERE key=?", (k,)).fetchone()
        return r["value"] if r else default

    # ---- evidence (immutable append) ----
    def add_evidence(self, source_identity, timestamp_s, modality, kind, text,
                     confidence=None, model=None, extraction_config=None, provenance="perception"):
        cur = self.conn.execute(
            "INSERT INTO evidence(source_identity,timestamp_s,modality,kind,text,confidence,"
            "model,extraction_config,provenance,created_utc) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (source_identity, timestamp_s, modality, kind, text, confidence, model,
             json.dumps(extraction_config) if extraction_config is not None else None,
             provenance, _now()))
        self.conn.commit()
        return cur.lastrowid

    def query(self, text=None, modality=None, kind=None, t_min=None, t_max=None, limit=500):
        q = "SELECT * FROM evidence WHERE 1=1"
        p = []
        if text:
            q += " AND (text LIKE ? OR modality LIKE ?)"; p += [f"%{text}%", f"%{text}%"]
        if modality:
            q += " AND modality=?"; p.append(modality)
        if kind:
            q += " AND kind=?"; p.append(kind)
        if t_min is not None:
            q += " AND timestamp_s>=?"; p.append(t_min)
        if t_max is not None:
            q += " AND timestamp_s<=?"; p.append(t_max)
        q += " ORDER BY timestamp_s, id LIMIT ?"; p.append(limit)
        return [dict(r) for r in self.conn.execute(q, p).fetchall()]

    def count(self):
        return self.conn.execute("SELECT COUNT(*) c FROM evidence").fetchone()["c"]

    def perception_cached(self, source_identity):
        return self.conn.execute(
            "SELECT COUNT(*) c FROM evidence WHERE source_identity=? AND provenance='perception'",
            (source_identity,)).fetchone()["c"]

    # ---- decision logs (append-only) ----
    def log_conflict(self, step, field, model_value, schema_forced_value, reason, stage):
        self.conn.execute(
            "INSERT INTO schema_conflicts(step,field,model_value,schema_forced_value,reason,stage,created_utc)"
            " VALUES(?,?,?,?,?,?,?)",
            (step, field, json.dumps(model_value), json.dumps(schema_forced_value), reason, stage, _now()))
        self.conn.commit()

    def log_first_attempt(self, step, stage, raw_output, parsed_ok, validation_error,
                      reasoning_content=None, finish_reason=None, usage=None):
        self.conn.execute(
            "INSERT INTO first_attempts(step,stage,raw_output,parsed_ok,validation_error,"
            "reasoning_content,finish_reason,usage,created_utc) VALUES(?,?,?,?,?,?,?,?,?)",
            (step, stage, raw_output, 1 if parsed_ok else 0, validation_error,
             reasoning_content, finish_reason,
             json.dumps(usage) if usage is not None else None, _now()))
        self.conn.commit()

    def log_go_finer(self, step, interval_start, interval_end, focus, reason):
        self.conn.execute(
            "INSERT INTO go_finer(step,interval_start,interval_end,focus,reason,created_utc)"
            " VALUES(?,?,?,?,?,?)",
            (step, interval_start, interval_end, focus, reason, _now()))
        self.conn.commit()

    def log_investigation(self, step, tool, args_json, result_evidence_ids, valid, note=""):
        self.conn.execute(
            "INSERT INTO investigations(step,tool,args_json,result_evidence_ids,valid,note,created_utc)"
            " VALUES(?,?,?,?,?,?,?)",
            (step, tool, json.dumps(args_json) if args_json is not None else None,
             json.dumps(result_evidence_ids or []), 1 if valid else 0, note, _now()))
        self.conn.commit()

    def conflicts(self):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM schema_conflicts ORDER BY id").fetchall()]

    def first_attempts(self):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM first_attempts ORDER BY id").fetchall()]

    def go_finer(self):
        return [dict(r) for r in self.conn.execute("SELECT * FROM go_finer ORDER BY id").fetchall()]