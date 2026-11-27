import json
import sqlite3
import pytest

from signal_studio.cache import run_key
from signal_studio.engine import Service
from signal_studio.store import Store
from test_pipeline import add


def test_rejected_previous_clip_does_not_suppress_new_language_job(store,media):
    rid=add(store,media)
    first=store.enqueue(rid)
    Service(store).produce(store.claim())
    assert len(store.rows("SELECT * FROM clips WHERE job_id=?",(first,)))==1
    assert store.enqueue(rid)==first  # Identical completed export is reusable.
    store.execute("UPDATE clips SET state='Rejected'")
    second=store.enqueue(rid,{**store.settings(),"language":"el"})
    assert second!=first
    Service(store).produce(store.claim())
    assert len(store.rows("SELECT * FROM clips WHERE job_id=?",(second,)))==1


def test_auto_edit_keeps_user_selection_despite_detection_flags(store,media):
    rid=add(store,media,manual=False)
    options=store.settings()
    options.update(workflow="Auto Edit",threshold=0.95)
    options["features"].update(detect_action=False,detect_funny=False,detect_cinematic=False,creative_evaluation=True)
    jid=store.enqueue(rid,options)
    Service(store).produce(store.claim())
    clips=store.rows("SELECT * FROM clips WHERE job_id=?",(jid,))
    duration=json.loads(store.rows("SELECT info FROM recordings WHERE id=?",(rid,))[0]["info"])["duration"]
    assert len(clips)==1 and clips[0]["start"]==0 and clips[0]["end"]==pytest.approx(duration,abs=0.001)


def test_keys_include_language_workflow_translation_model_and_manual_markers(store,media):
    rid=add(store,media)
    options=store.settings()
    base=run_key("source",options,store.root/"models")
    for changes in ({"language":"el"},{"workflow":"Auto Edit"},{"subtitle_mode":"Bilingual"},{"translation_target":"fr"},{"_revision_clip_id":1}):
        assert run_key("source",{**options,**changes},store.root/"models")!=base
    first=store.enqueue(rid)
    store.execute("UPDATE recordings SET manual='[]' WHERE id=?",(rid,))
    assert store.enqueue(rid)!=first
    folder=store.root/"models"/options["model"]
    folder.mkdir()
    (folder/"verified.json").write_text('{"revision":"new"}')
    assert run_key("source",options,store.root/"models")!=base


def test_old_library_migration_preserves_ids_analytics_and_exports(store,media):
    rid=add(store,media)
    jid=store.enqueue(rid)
    Service(store).produce(store.claim())
    clip=store.rows("SELECT * FROM clips")[0]
    store.execute("INSERT INTO analytics(clip_id,platform,published) VALUES(?,'test','today')",(clip["id"],))
    # Reconstruct the exact previous schema without touching the real user library.
    with sqlite3.connect(store.path) as db:
        sql=db.execute("SELECT sql FROM sqlite_master WHERE name='clips'").fetchone()[0]
        db.execute("PRAGMA writable_schema=ON")
        db.execute("UPDATE sqlite_master SET sql=? WHERE name='clips'",(sql.replace("UNIQUE(job_id,start,end,style)","UNIQUE(recording_id,start,end,style)"),))
        db.execute("PRAGMA writable_schema=OFF")
    upgraded=Store(store.root)
    assert (store.root/"signal-before-v03.sqlite").exists()
    assert upgraded.rows("SELECT * FROM clips")==[clip]
    assert upgraded.rows("PRAGMA foreign_key_check")==[]
    assert upgraded.rows("SELECT clip_id FROM analytics")[0]["clip_id"]==clip["id"]
