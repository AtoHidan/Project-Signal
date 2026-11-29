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
CREATE TABLE IF NOT EXISTS candidate_moments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    start REAL NOT NULL,
    end REAL NOT NULL,
    peak REAL,
    base_score REAL,
    score REAL,
    evidence_ids TEXT,
    event_evidence TEXT,
    reason TEXT,
    source TEXT,
    technique TEXT,
    context_refs TEXT,
    model_input_trace TEXT,
    created_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS candidate_edits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    moment_id INTEGER,
    start REAL NOT NULL,
    end REAL NOT NULL,
    score REAL,
    technique TEXT,
    reason TEXT,
    created_utc TEXT NOT NULL,
    FOREIGN KEY(moment_id) REFERENCES candidate_moments(id)
);
CREATE TABLE IF NOT EXISTS evidence_validation (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    source_identity TEXT NOT NULL,
    valid INTEGER NOT NULL,
    coverage_ratio REAL,
    audio_rms_count INTEGER,
    cut_count INTEGER,
    visual_frame_count INTEGER,
    gap_max REAL,
    reason TEXT,
    created_utc TEXT NOT NULL
);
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

    def query(self, text=None, modality=None, kind=None, t_min=None, t_max=None,
              source_identity=None, limit=500):
        q = "SELECT * FROM evidence WHERE 1=1"
        p = []
        if source_identity is not None:
            q += " AND source_identity=?"; p.append(source_identity)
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

    # ---- cache invalidation (Phase A) ----
    def is_cache_valid(self, source_identity, pipeline_version, extraction_config_hash):
        """Return True if cached evidence is valid for this pipeline version and config hash.

        Legacy defective caches (batch-midpoint sampling, no audio_rms, no cuts) are
        permanently excluded regardless of version match.
        """
        # Legacy defective caches are permanently excluded
        if self.get_meta(f"legacy_defective:{source_identity}") == "1":
            return False

        cache_key = f"cache_valid:{source_identity}:{pipeline_version}:{extraction_config_hash}"
        cached = self.get_meta(cache_key)
        if cached is not None:
            return cached == "1"

        # No valid cache entry exists yet
        return False

    def mark_cache_valid(self, source_identity, pipeline_version, extraction_config_hash):
        """Mark cached evidence as valid for this pipeline version and config hash."""
        cache_key = f"cache_valid:{source_identity}:{pipeline_version}:{extraction_config_hash}"
        self.set_meta(cache_key, "1")

    def mark_cache_invalid(self, source_identity, pipeline_version, extraction_config_hash):
        """Invalidate the marker before revalidation, including formerly valid caches."""
        cache_key = f"cache_valid:{source_identity}:{pipeline_version}:{extraction_config_hash}"
        self.set_meta(cache_key, "0")

    def mark_legacy_defective(self, source_identity):
        """Permanently exclude a legacy defective cache from future benchmarks."""
        self.set_meta(f"legacy_defective:{source_identity}", "1")

    # ---- candidate persistence (Phase D) ----
    def add_candidate_moment(self, run_id, moment):
        """Persist a Cutpoint candidate moment with full trace for audit."""
        cur = self.conn.execute(
            "INSERT INTO candidate_moments(run_id,start,end,peak,base_score,score,"
            "evidence_ids,event_evidence,reason,source,technique,context_refs,model_input_trace,created_utc)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, moment["start"], moment["end"], moment.get("peak"),
             moment.get("base_score"), moment.get("score"),
             json.dumps(moment.get("evidence_ids", [])),
             json.dumps(moment.get("event_evidence", {})),
             moment.get("reason", ""), moment.get("source", ""),
             moment.get("technique", ""),
             json.dumps(moment.get("context_refs", [])),
             moment.get("model_input_trace", ""), _now()))
        self.conn.commit()
        return cur.lastrowid

    def add_candidate_edit(self, run_id, edit, moment_id=None):
        """Persist a Cutpoint candidate edit with full trace for audit."""
        cur = self.conn.execute(
            "INSERT INTO candidate_edits(run_id,moment_id,start,end,score,technique,reason,created_utc)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (run_id, moment_id, edit["start"], edit["end"], edit.get("score"),
             edit.get("technique", ""), edit.get("reason", ""), _now()))
        self.conn.commit()
        return cur.lastrowid

    # ---- evidence validation (Phase C) ----
    def add_evidence_validation(self, run_id, source_identity, valid, coverage_ratio,
                                audio_rms_count, cut_count, visual_frame_count, gap_max, reason):
        """Persist evidence quality validation result before candidate selection."""
        cur = self.conn.execute(
            "INSERT INTO evidence_validation(run_id,source_identity,valid,coverage_ratio,"
            "audio_rms_count,cut_count,visual_frame_count,gap_max,reason,created_utc)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (run_id, source_identity, 1 if valid else 0, coverage_ratio,
             audio_rms_count, cut_count, visual_frame_count, gap_max, reason, _now()))
        self.conn.commit()
        return cur.lastrowid

    def get_latest_validation(self, source_identity):
        """Return the most recent evidence validation result for a source."""
        return self.conn.execute(
            "SELECT * FROM evidence_validation WHERE source_identity=? ORDER BY id DESC LIMIT 1",
            (source_identity,)).fetchone()
