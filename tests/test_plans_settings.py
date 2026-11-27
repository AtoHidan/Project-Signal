import copy
import json
from pathlib import Path

import pytest

from signal_studio.plans import PlanError, make_plan, remap_segments, validate
from signal_studio.preferences import FEATURES, import_config, merged, normalize
from signal_studio.render import render
from signal_studio.media import probe
from signal_studio.engine import Service
from signal_studio.store import Store
from test_pipeline import FreeControl, add


def test_configuration_migration_and_invalid_values(tmp_path):
    result = normalize({"threads":2,"speech":False,"threshold":0.4})
    assert result["schema_version"] == 5 and result["features"]["subtitles"] is True
    assert normalize({"speech":True,"model":"tiny","translation":True})["translation"] is False
    invalid = tmp_path/"invalid.json"
    invalid.write_text('{"threads": 1000}',encoding="utf-8")
    with pytest.raises(ValueError,match="threads"):
        import_config(invalid)
    invalid.write_text('{"features": {"subtitles": "false"}}',encoding="utf-8")
    with pytest.raises(ValueError):
        import_config(invalid)
    invalid.write_text('{"schema_version": 999}',encoding="utf-8")
    with pytest.raises(ValueError,match="newer"):
        import_config(invalid)
    invalid.write_text('{bad',encoding="utf-8")
    with pytest.raises(ValueError):
        import_config(invalid)


def test_profiles_global_and_session_preferences_are_independent(store,media):
    rid = add(store,media)
    store.execute("UPDATE recordings SET game='Example game' WHERE id=?",(rid,))
    store.save_settings({"threads":2,"clip_seconds":24})
    store.execute("INSERT INTO profiles VALUES(?,?)",("Example game",json.dumps({"clip_seconds":12,"features":{"dynamic_zoom":False}})))
    jid = store.enqueue(rid)
    snapshot = json.loads(store.rows("SELECT options FROM jobs WHERE id=?",(jid,))[0]["options"])
    assert snapshot["clip_seconds"]==12 and snapshot["features"]["dynamic_zoom"] is False
    global_settings = store.settings()
    session = merged(global_settings,{"clip_seconds":12},{"clip_seconds":8,"threads":1})
    assert session["clip_seconds"]==8 and store.settings()["threads"]==2 and store.settings()["clip_seconds"]==24
    reopened = Store(store.root)
    assert reopened.settings()["clip_seconds"]==24


def test_disabled_and_unavailable_effects_are_rejected(store):
    options = normalize({**store.settings(),"features":{key:False for key in FEATURES}})
    candidate = {"start":5.0,"end":15.0}
    plan = make_plan(candidate,[],[],[],options)
    assert plan["zoom"]==1 and len(plan["spans"])==1
    malicious = copy.deepcopy(plan)
    malicious["command"]="powershell"
    with pytest.raises(PlanError):
        validate(malicious,candidate,options)
    bad_zoom = {**plan,"zoom":1.1}
    with pytest.raises(PlanError,match="Zoom"):
        validate(bad_zoom,candidate,options)
    bad_replay = copy.deepcopy(plan)
    bad_replay["spans"].append({"start":10,"end":12,"speed":1,"replay":True})
    with pytest.raises(PlanError,match="Replay"):
        validate(bad_replay,candidate,options)
    assert normalize({"features":{"automatic_publishing":True}})["features"]["automatic_publishing"] is False


def test_context_sensitive_plans_and_real_timeline_mapping(store):
    candidate = {"start":0.0,"end":20.0}
    features = [{"time":i,"motion":0.0 if 6<=i<10 else 0.2,"focus_x":0.7} for i in range(20)]
    audio = [0.1]*6+[0]*4+[0.1]*10
    settings = normalize({**store.settings(),'creative_mode':'Montage'})
    plan = make_plan(candidate,features,audio,[],settings)
    assert len(plan["spans"])==2
    speech = [{"start":5,"end":12,"text":"Keep this sentence intact.","words":[]}]
    conversation = make_plan(candidate,features,audio,speech,settings)
    assert len(conversation["spans"])==1
    settings["direction"]="Natural / minimal"
    minimal = make_plan(candidate,features,audio,[],settings)
    assert len(minimal["spans"])==1
    cues,duration = remap_segments([{"start":12,"end":14,"text":"Later speech","words":[]}],plan,0)
    assert duration<20 and cues[0]["start"]<12 and cues[0]["end"]<=duration


def test_actual_disabled_feature_export(store,media,tmp_path):
    options = normalize({**store.settings(),"features":{key:False for key in FEATURES}})
    options["features"]["automatic_export"]=True
    options["layout"]="Fill frame (crop)"
    candidate = {"start":0,"end":6}
    output,thumb,_,details = render(media,probe(media),candidate,[{"start":1,"end":3,"text":"This must not be embedded","words":[]}],options,tmp_path/"disabled",FreeControl())
    folder = Path(output).parent
    ass = (folder/"captions.ass").read_text(encoding="utf-8-sig")
    assert "Dialogue:" not in ass
    assert not (folder/"thumbnail-label.txt").exists()
    assert details["edit_plan"]["zoom"]==1
    assert details["edit_plan"]["focus_x"]==0.5
    assert details["quality"]["full_decode"]=="passed"


def test_cuts_replay_slowmotion_and_square_output_render(store,media,tmp_path):
    settings = normalize({**store.settings(),"output_aspect":"1:1", "features":{"instant_replay":True,"slow_motion":True}})
    candidate = {"start":0,"end":8,"plan":{"version":1,"kind":"action","spans":[
        {"start":0,"end":2,"speed":1,"replay":False},
        {"start":4,"end":8,"speed":1,"replay":False},
        {"start":5,"end":7,"speed":0.8,"replay":True}],"zoom":1,"focus_x":0.5,"reason":"Synthetic test"}}
    output,_,_,details = render(media,probe(media),candidate,[],settings,tmp_path/"edited",FreeControl())
    info = probe(output)
    assert (info["width"],info["height"])==(720,720)
    assert abs(info["duration"]-8.5)<0.2
    assert details["quality"]["full_decode"]=="passed"


def test_automatic_export_disabled_saves_plan_without_video(store,media):
    rid = add(store,media)
    settings = store.settings()
    settings["features"]["automatic_export"]=False
    jid = store.enqueue(rid,settings)
    Service(store).produce(store.claim())
    assert not store.rows("SELECT * FROM clips")
    assert (store.root/"work"/str(jid)/"analysis.json").exists()
    assert "export disabled" in store.rows("SELECT stage FROM jobs WHERE id=?",(jid,))[0]["stage"]


def test_motion_framing_and_restrained_zoom_render(store,media,tmp_path):
    settings = normalize({**store.settings(),"layout":"Fill frame (crop)"})
    candidate={"start":0,"end":6,"plan":{"version":1,"kind":"action","spans":[
        {"start":0,"end":6,"speed":1,"replay":False}],"zoom":1.04,"focus_x":0.65,"reason":"Render test"}}
    output,_,_,details=render(media,probe(media),candidate,[],settings,tmp_path/"zoom",FreeControl())
    assert probe(output)["height"]==1280
    assert details["edit_plan"]["focus_x"]==0.65 and details["quality"]["full_decode"]=="passed"


def test_all_inference_features_disabled_prevent_model_use(store,media,monkeypatch):
    import signal_studio.intelligence as module
    def forbidden(*args,**kwargs):
        raise AssertionError("Disabled inference must never start")
    monkeypatch.setattr(module,"LocalModel",forbidden)
    monkeypatch.setattr(module,"installed",lambda *args:True)
    rid = add(store,media)
    settings = store.settings()
    for key in ("semantic_vision","context_evaluation","ai_titles","ai_descriptions"):
        settings["features"][key]=False
    store.enqueue(rid,settings)
    Service(store).produce(store.claim())
    clip = store.rows("SELECT * FROM clips")[0]
    assert clip["title"]=="" and clip["caption"]==""
