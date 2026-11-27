import copy
import json

import pytest

from signal_studio import translation as t
from signal_studio.preferences import normalize
from signal_studio.plans import remap_segments


def cue(text="Πού είσαι ρε;", **values):
    return {"start":7.06,"end":8.36,"text":text,"confidence":0.9,"language":"el","words":[],**values}


class Model:
    def __init__(self, text="Where are you, dude?", review=None):
        self.text=text
        self.review=review or {key:True for key in t.CHECK_SCHEMA["properties"]}
        self.calls=0

    def request(self, messages, max_tokens, schema):
        self.calls+=1
        if schema==t.NAME_SCHEMA: return json.dumps({"names":[]})
        return json.dumps({"text":self.text,"unclear":False} if schema==t.SCHEMA else self.review)


def test_release_gate_and_persisted_display_preferences(store):
    options=normalize({"speech":True,"translation":True,"subtitle_mode":"Bilingual","translation_target":"en"})
    assert not options["translation"] and not t.RELEASE_APPROVED
    store.save_settings(options)
    assert store.settings()["subtitle_mode"]=="Bilingual"
    with pytest.raises(t.TranslationError,match="real-world"):
        t.require_approved({**options,"translation":True})


def test_translation_cannot_change_timing_and_english_is_verbatim():
    original=[cue(),cue("Reload, don't push!",start=9,end=10,language="en")]
    before=copy.deepcopy(original)
    model=Model()
    translated,audit=t.translate_segments(original,model)
    assert [(s["start"],s["end"]) for s in translated]==[(7.06,8.36),(9,10)]
    assert translated[1]["text"]==original[1]["text"] and model.calls==3
    assert audit[1]["status"]=="unchanged" and before==original
    plan={"spans":[{"start":6,"end":11,"speed":1,"replay":False}]}
    mapped,_=remap_segments(translated,plan,0)
    assert mapped[0]["start"]==pytest.approx(1.06)


def test_unclear_source_omitted_without_model_request():
    model=Model("Invented dialogue")
    output,audit=t.translate_segments([cue(uncertain=True),cue(confidence=0.3)],model)
    assert output==[] and model.calls==0 and all(a["status"]=="omitted" for a in audit)


@pytest.mark.parametrize("text",["You have 25 kills", "Πού είσαι;", "", "x"*1000])
def test_bad_output_omitted(text):
    output,audit=t.translate_segments([cue()],Model(text))
    assert output==[] and audit[0]["status"]=="omitted"


def test_semantic_check_can_reject_but_does_not_certify_release():
    review={key:True for key in t.CHECK_SCHEMA["properties"]}
    review["same_meaning"]=False
    assert t.translate_segments([cue()],Model(review=review))[0]==[]
    assert t.RELEASE_APPROVED is False


def test_native_alignment_rejects_merged_or_uncertain_dialogue():
    source=[cue(),cue("Hold on",start=9,end=10,language="en")]
    native=[cue("Where are you, dude?",language="en",end=10)]
    result,_=t.align_native(source,native)
    assert len(result)==1 and result[0]["text"]=="Hold on"
    with pytest.raises(t.TranslationError,match="English only"):
        t.align_native(source,native,"el")


def test_native_meaning_critique_can_reject_aligned_high_confidence_error():
    source=[cue()]
    wrong=[cue("Come on, let's go!",language="en")]
    review={key:True for key in t.CHECK_SCHEMA["properties"]}
    review["same_meaning"]=False
    assert t.align_native(source,wrong,model=Model(review=review))[0]==[]


@pytest.mark.parametrize("method",["text","native"])
def test_expanded_nickname_rejected_even_if_self_critique_passes(method):
    class Names(Model):
        def request(self,messages,max_tokens,schema):
            if schema==t.NAME_SCHEMA: return json.dumps({"names":["Ντίμι"]})
            return super().request(messages,max_tokens,schema)
    source=[cue("Ντίμι, πού 'σαι ρε;")]
    wrong="Dimitris, what's up?"
    model=Names(wrong)
    if method=="text": output,audit=t.translate_segments(source,model)
    else: output,audit=t.align_native(source,[cue(wrong,language="en")],model=model)
    assert output==[] and audit[0]["status"]=="omitted"


def test_disabled_translation_never_burns_translated_cues(monkeypatch):
    original=[cue()]; translated=[cue("Where are you, dude?")]
    assert t.display_tracks(original,translated,{"translation":False,"subtitle_mode":"Translated"})==(original,[])
    with pytest.raises(t.TranslationError):
        t.display_tracks(original,translated,{"translation":True,"subtitle_mode":"Bilingual"})
    monkeypatch.setattr(t,"RELEASE_APPROVED",True)
    assert t.display_tracks(original,translated,{"translation":True,"subtitle_mode":"Bilingual"})==(original,translated)
    assert t.display_tracks(original,translated,{"translation":True,"subtitle_mode":"Translated"})==(translated,[])


def test_mixed_greek_english_game_term_is_protected():
    with pytest.raises(t.TranslationError,match="game term"):
        t.validate_text("Μην κάνεις push τώρα", "Don't rush now")
    assert t.validate_text("Μην κάνεις push τώρα", "Don't push now")=="Don't push now"


def test_real_render_subtitle_modes_keep_audio_and_sync(store,media,tmp_path,monkeypatch):
    import hashlib
    import av
    from signal_studio.media import probe
    from signal_studio.render import render
    from test_pipeline import FreeControl
    monkeypatch.setattr(t,"RELEASE_APPROVED",True)  # Test harness only; shipped gate stays closed.
    options={**store.settings(),"speech":True,"translation":True,"layout":"Preserve gameplay"}
    source=[cue(start=1,end=2)]
    translated=[cue("Where are you, dude?",start=1,end=2,language="en")]
    candidate={"start":0,"end":6}
    hashes=[]
    for mode in ("Original","Translated","Bilingual"):
        path,_,_,_=render(media,probe(media),candidate,source,{**options,"subtitle_mode":mode},tmp_path/mode,FreeControl(),translated)
        srt=(path.parent/"captions.srt").read_text(encoding="utf-8-sig")
        assert "00:00:01,000 --> 00:00:02,000" in srt
        assert ("Πού είσαι ρε;" in srt)==(mode!="Translated")
        assert ("Where are you, dude?" in srt)==(mode!="Original")
        with av.open(str(path)) as container:
            hashes.append(hashlib.sha256(b"".join(frame.to_ndarray().tobytes() for frame in container.decode(audio=0))).hexdigest())
    assert len(set(hashes))==1
