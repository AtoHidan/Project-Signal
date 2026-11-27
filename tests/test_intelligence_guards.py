import json
import time
from types import SimpleNamespace

import pytest

from signal_studio import cache,hardware,intelligence,translation
from signal_studio.engine import Control,Service,YieldResources
from signal_studio.speech_cpp import decode_cues,suspicious
from test_pipeline import add


def test_vulkan_requires_inference_and_current_runtime(monkeypatch,tmp_path):
    root=tmp_path;folder=root/"llama-vulkan";folder.mkdir()
    (folder/"verified.json").write_text('{"revision":1}')
    monkeypatch.setattr(hardware,"adapters",lambda:[{"name":"test","dedicated_mb":16000,"software":False}])
    assert hardware.choose_backend(root)[0]=="CPU"
    evidence={}
    from signal_studio.artifacts import sha256
    evidence["llama-vulkan"]={"inference_executed":True,"runtime_manifest_sha256":sha256(folder/"verified.json"),"adapters":hardware.adapters()}
    (root/"backend-validation.json").write_text(json.dumps(evidence))
    class Counters:
        def sample(self): return {"available":True,"adapter_dedicated_mb":1000}
        def close(self): pass
    monkeypatch.setattr(hardware,"GpuCounters",Counters)
    assert hardware.choose_backend(root)[0]=="Vulkan"
    assert hardware.choose_backend(root,required_mb=14000)[0]=="CPU"
    (folder/"verified.json").write_text('{"revision":2}')
    assert hardware.choose_backend(root)[0]=="CPU"


def test_gpu_failure_releases_worker_and_retries_cpu_once(monkeypatch):
    calls=[]
    class Model:
        def __init__(self,*args,backend,**kwargs): self.backend=backend
        def __enter__(self): calls.append(("start",self.backend));return self
        def __exit__(self,*args): calls.append(("stop",self.backend))
        def request(self,*args,**kwargs):
            if self.backend=="Vulkan": raise RuntimeError("device lost")
            return "CPU result"
    monkeypatch.setattr(intelligence,"LocalModel",Model)
    control=SimpleNamespace(status=lambda *args:None)
    with intelligence.ResilientModel("models","qwen3vl8",control,{"threads":4,"memory_limit_mb":12288},False,"Vulkan","validated") as model:
        assert model.request([])=="CPU result"
        assert model.backend=="CPU" and model.diagnostics
    assert calls==[("start","Vulkan"),("stop","Vulkan"),("start","CPU"),("stop","CPU")]


def test_pause_releases_loaded_gpu_instead_of_suspending_it(store,media):
    rid=add(store,media);store.enqueue(rid);job=store.claim()
    control=Control(Service(store),job,store.settings());control.peak_vram_mb=2048
    control.last_check=time.monotonic()
    control.gpu_counters=SimpleNamespace()
    store.update_job(job["id"],state="paused")
    with pytest.raises(YieldResources) as error:
        control.gate(SimpleNamespace())
    assert error.value.paused


def test_runtime_updates_invalidate_analysis(store):
    options=store.settings();root=store.root/"models"
    first=cache.run_key("recording",options,root)
    path=root/"whisper-vulkan";path.mkdir();(path/"verified.json").write_text('{"build":1}')
    assert cache.run_key("recording",options,root)!=first


def test_speech_credits_and_low_confidence_are_never_rewritten():
    assert suspicious("Subtitles by AUTHORWAVE")
    raw={"transcription":[{"text":"hello","offsets":{"from":0,"to":1000},"tokens":[
        {"text":"hello","p":0.12,"offsets":{"from":100,"to":500}}]}]}
    cue=decode_cues(raw,7,9,"en")[0]
    assert cue["start"]==7.1 and cue["end"]==7.5 and cue["uncertain"]
    assert translation.translate_segments([cue],None)[0]==[]


def test_outcome_copy_falls_back_despite_model_confidence():
    for title in ("Three kills and victory!","Epic boss defeat","Perfect headshot"):
        assert not intelligence.grounded_copy({"confidence":0.99,"title":title},["frame"])[0]
    assert intelligence.grounded_copy({"confidence":0.85,"title":"Along the castle walls","description":"Combat continues on a stone walkway."},["frame"])[0]


def test_speech_checkpoint_reused_across_layout_jobs_and_invalidates_vocabulary(store,tmp_path,monkeypatch):
    from signal_studio import engine
    audio=tmp_path/"audio.wav";audio.write_bytes(b"same decoded audio")
    calls=[]
    monkeypatch.setattr(engine.models,"installed",lambda *args:True)
    monkeypatch.setattr(engine.models,"verify",lambda *args:True)
    monkeypatch.setattr(hardware,"choose_backend",lambda *args:("CPU","selected"))
    expected=[{"start":1,"end":2,"text":"hello"}]
    def worker(command,control):
        calls.append(command)
        # In source mode the output argument follows audio and model paths.
        from pathlib import Path
        Path(command[5]).write_text(json.dumps({"segments":expected}))
    monkeypatch.setattr(engine,"run",worker)
    options=store.settings();control=SimpleNamespace(status=lambda *args:None)
    assert engine.transcribe(audio,store,options,control,tmp_path/"first.json")==expected
    assert engine.transcribe(audio,store,{**options,"layout":"Adaptive studio"},control,tmp_path/"second.json")==expected
    assert len(calls)==1
    engine.transcribe(audio,store,{**options,"vocabulary":"game vocabulary"},control,tmp_path/"third.json")
    assert len(calls)==2
