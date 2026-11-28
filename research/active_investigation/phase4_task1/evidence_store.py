#!/usr/bin/env python3
"""Isolated persistent research evidence store for Phase 4 Task 1.

Design requirements (from task):
- Source identity + timestamp, modality, observation/inference distinction,
  model + extraction config, supporting evidence references, contradictions and
  uncertainty, investigation provenance.
- New observations are IMMUTABLE. Conflicting observations are NOT silently
  overwritten: they are appended and linked via a shared contradiction_group.
- Survives reopen (pure SQLite file).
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
    modality TEXT NOT NULL,           -- visual | ocr_hud | transcript | audio | inference | uncertainty
    kind TEXT NOT NULL,               -- observation | inference | uncertainty
    text TEXT NOT NULL,
    confidence TEXT,
    model TEXT,
    extraction_config TEXT,           -- JSON string
    supporting_refs TEXT,             -- JSON array of evidence ids / source refs
    contradiction_group TEXT,         -- shared id when conflicting with another row
    provenance TEXT,                  -- initial | query_evidence | inspect_media
    created_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS investigation_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    step INTEGER NOT NULL,
    tool TEXT NOT NULL,
    args_json TEXT,
    result_evidence_ids TEXT,         -- JSON array
    valid INTEGER NOT NULL,
    note TEXT,
    created_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS store_meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class EvidenceStore:
    def __init__(self, db_path):
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        self.conn.close()

    def reopen(self):
        """Close and reopen to prove persistence across reopen."""
        self.conn.close()
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def set_meta(self, key, value):
        self.conn.execute(
            "INSERT INTO store_meta(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self.conn.commit()

    def get_meta(self, key, default=None):
        r = self.conn.execute("SELECT value FROM store_meta WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default

    def add(self, source_identity, timestamp_s, modality, kind, text, confidence=None,
            model=None, extraction_config=None, supporting_refs=None,
            contradiction_group=None, provenance="initial"):
        """Append an immutable observation. Never overwrites. If a conflicting
        observation already exists (same source_identity+timestamp+modality+kind
        but different text), both are linked via a shared contradiction_group."""
        cur = self.conn.execute(
            "INSERT INTO evidence(source_identity,timestamp_s,modality,kind,text,confidence,"
            "model,extraction_config,supporting_refs,contradiction_group,provenance,created_utc) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                source_identity, timestamp_s, modality, kind, text, confidence, model,
                json.dumps(extraction_config) if extraction_config is not None else None,
                json.dumps(supporting_refs) if supporting_refs is not None else None,
                contradiction_group, provenance, _now(),
            ),
        )
        self.conn.commit()
        new_id = cur.lastrowid
        # conflict detection: same identity+ts+modality+kind, different text
        rows = self.conn.execute(
            "SELECT id,text,contradiction_group FROM evidence "
            "WHERE source_identity=? AND timestamp_s=? AND modality=? AND kind=? AND id<>?",
            (source_identity, timestamp_s, modality, kind, new_id),
        ).fetchall()
        conflicts = [r for r in rows if (r["text"] or "").strip() != (text or "").strip()]
        if conflicts:
            cg = contradiction_group or f"cg_{source_identity}_{timestamp_s}_{modality}_{kind}"
            ids = [new_id] + [r["id"] for r in conflicts]
            for i in ids:
                self.conn.execute(
                    "UPDATE evidence SET contradiction_group=? WHERE id=?", (cg, i)
                )
            self.conn.commit()
            return new_id, {"conflict": True, "group": cg, "ids": ids}
        return new_id, {"conflict": False}

    def query(self, text=None, modality=None, kind=None, t_min=None, t_max=None, limit=50):
        q = "SELECT * FROM evidence WHERE 1=1"
        p = []
        if text:
            q += " AND (text LIKE ? OR modality LIKE ?)"
            p += [f"%{text}%", f"%{text}%"]
        if modality:
            q += " AND modality=?"
            p.append(modality)
        if kind:
            q += " AND kind=?"
            p.append(kind)
        if t_min is not None:
            q += " AND timestamp_s>=?"
            p.append(t_min)
        if t_max is not None:
            q += " AND timestamp_s<=?"
            p.append(t_max)
        q += " ORDER BY timestamp_s, id LIMIT ?"
        p.append(limit)
        return [dict(r) for r in self.conn.execute(q, p).fetchall()]

    def conflicts(self):
        rows = self.conn.execute(
            "SELECT contradiction_group, COUNT(*) c FROM evidence "
            "WHERE contradiction_group IS NOT NULL GROUP BY contradiction_group"
        ).fetchall()
        return {r["contradiction_group"]: r["c"] for r in rows}

    def log_investigation(self, step, tool, args_json, result_evidence_ids, valid, note=""):
        self.conn.execute(
            "INSERT INTO investigation_log(step,tool,args_json,result_evidence_ids,valid,note,created_utc) "
            "VALUES(?,?,?,?,?,?,?)",
            (step, tool, args_json, json.dumps(result_evidence_ids or []), 1 if valid else 0, note, _now()),
        )
        self.conn.commit()

    def count(self):
        return self.conn.execute("SELECT COUNT(*) c FROM evidence").fetchone()["c"]


def load_initial_evidence(store, timeline_path, source_identity):
    """Load the committed evidence timeline as the identical initial evidence
    for both conditions. Observations vs inference vs uncertainty preserved."""
    tl = json.loads(Path(timeline_path).read_text(encoding="utf-8"))
    n = 0
    for e in tl["entries"]:
        kind = e.get("kind", "observation")
        if kind in ("visual", "ocr_hud", "transcript"):
            k = "observation"
        elif kind == "inference":
            k = "inference"
        elif kind == "uncertainty":
            k = "uncertainty"
        else:
            k = "observation"
        store.add(
            source_identity=source_identity,
            timestamp_s=e.get("timestamp_s"),
            modality=kind,
            kind=k,
            text=e.get("text", ""),
            confidence=e.get("confidence"),
            model="semantic_coverage_v2 (Qwen3VL-8B + Whisper + RapidOCR)",
            extraction_config={"origin": "evidence_timeline.json", "window": e.get("window")},
            supporting_refs=[e.get("source")],
            provenance="initial",
        )
        n += 1
    store.set_meta("initial_evidence_count", str(n))
    store.set_meta("initial_evidence_source", str(timeline_path))
    return n


if __name__ == "__main__":
    import sys
    db = sys.argv[1] if len(sys.argv) > 1 else "evidence_store.sqlite"
    s = EvidenceStore(db)
    print("store ok, count=", s.count())
    s.close()