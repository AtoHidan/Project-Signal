import copy,json
from pathlib import Path
import pytest
from signal_studio.preferences import normalize
from signal_studio.plans import make_plan,validate,remap_segments
from signal_studio.structured import validate as structured_validate,StructuredOutputError
from signal_studio.audio import span_filters,treatment
from signal_studio.engine import Service
from test_pipeline import add


def test_original_audio_has_no_gain_resampling_or_tempo():
    o=normalize({})
    assert o['audio_mode']=='Original' and o['resolution']=='Source appropriate'
    assert treatment(o)=='anull'
    filters=span_filters(0,12,1,0,1)
    assert all(s not in filters for s in ['atempo','afade','aresample','loudnorm'])
    assert 'atempo=0.8' in span_filters(0,12,.8,0,1)
    assert 'afade' in span_filters(10,20,1,1,3)


def test_balanced_only_attenuates_and_custom_gain_is_bounded():
    assert 'makeup=1' in treatment(normalize({'audio_mode':'Balanced'}))
    assert 'level=0' in treatment(normalize({'audio_mode':'Balanced'}))
    with pytest.raises(ValueError):normalize({'audio_gain_db':40},strict=True)


def test_narrative_controls_long_form_even_with_chapters_and_silence_preference():
    o=normalize({'output_format':'Long-form','creative_mode':'Shitpost','_learned_principles':[{'preserve_silence':True,'reference_id':1}]})
    c={'start':0,'end':120,'chapter_ranges':[[0,120]]}
    semantic={'confidence':.9,'kind':'action','narrative':{'ranges':[[4,10],[92,108]],'reason':'Setup followed by a source-supported payoff'}}
    plan=make_plan(c,[],[],[],o,semantic)
    assert [(s['start'],s['end']) for s in plan['spans']]==[(4,10),(92,108)]
    mapped,duration=remap_segments([{'start':93,'end':95,'text':'complete sentence'}],plan,0)
    assert duration==22 and mapped[0]['start']==7 and mapped[0]['end']==9


def test_invalid_visual_ids_and_truncated_json_are_rejected():
    schema={'type':'object','properties':{'ids':{'type':'array','items':{'type':'integer','minimum':0,'maximum':5}}},'required':['ids'],'additionalProperties':False}
    assert structured_validate({'ids':[0,5]},schema)
    for bad in [{'ids':[613]},{'ids':[True]},{'ids':[0],'extra':0}]:
        with pytest.raises(StructuredOutputError):structured_validate(bad,schema)


def test_failed_creative_analysis_never_exports_mechanical_fallback(store,media):
    rid=add(store,media);store.enqueue(rid,{**store.settings(),'basic_edit':False})
    with pytest.raises(Exception,match='Creative analysis could not be completed'):Service(store).produce(store.claim())
    assert not store.rows('SELECT * FROM clips')


def test_job_snapshot_cannot_be_updated_through_store_api(store,media):
    rid=add(store,media);jid=store.enqueue(rid)
    with pytest.raises(AssertionError):store.update_job(jid,options='{}')


def test_source_relocation_requires_exact_identity(store,media,tmp_path):
    from signal_studio.media_recovery import relocate
    import shutil
    rid=add(store,media);copy_path=tmp_path/'renamed.mkv';shutil.copy2(media,copy_path)
    result=relocate(store,'recordings',rid,copy_path)
    assert result['verification']=='Exact source identity'
    assert store.rows('SELECT path FROM recordings WHERE id=?',(rid,))[0]['path']==str(copy_path.resolve())


def test_bounded_structured_recovery_preserves_raw_response_and_finish_reason(tmp_path):
    from signal_studio.intelligence import LocalModel
    class Control:audit_dir=tmp_path
    model=LocalModel(tmp_path,'writer',Control());attempts=[]
    model.prompt_tokens=lambda messages: 10
    def request(messages,max_tokens,schema):
        attempts.append(max_tokens);raw='{"ok":' if len(attempts)==1 else '{"ok":true}'
        model.last_completion={'choices':[{'message':{'content':raw},'finish_reason':'length' if len(attempts)==1 else 'stop'}]};return raw
    model._request_once=request
    schema={'type':'object','properties':{'ok':{'type':'boolean'}},'required':['ok'],'additionalProperties':False}
    assert json.loads(model.request([{'role':'user','content':'test'}],100,schema))=={'ok':True}
    assert len(attempts)==2 and len(list((tmp_path/'inference').glob('*.json')))==2


def test_rearrangement_requires_explicit_permission_and_rationale():
    o=normalize({'output_format':'Long-form'});c={'start':0,'end':50}
    p={'version':1,'kind':'general','spans':[{'start':30,'end':35,'speed':1,'replay':False},{'start':4,'end':9,'speed':1,'replay':False}],
       'model_evidence':{'narrative':{'reorder_reason':'An explicitly contextualized callback'}}}
    with pytest.raises(ValueError,match='chronology'):validate(p,c,o)
    assert validate(p,c,{**o,'allow_reorder':True})


def test_source_window_schema_cannot_select_excluded_window_or_invent_anchor():
    branches=[]
    for window,anchors in [(1,[75,90,110]),(2,[150,170,200])]:
        branches.append({'type':'object','properties':{'window':{'type':'integer','enum':[window]},'start':{'type':'number','enum':anchors}},'required':['window','start'],'additionalProperties':False})
    schema={'oneOf':branches}
    assert structured_validate({'window':1,'start':90},schema)
    for value in [{'window':0,'start':0},{'window':1,'start':170},{'window':1,'start':91}]:
        with pytest.raises(StructuredOutputError):structured_validate(value,schema)


def test_frame_clock_is_shared_with_caption_remapping_without_mutating_plan():
    from signal_studio.plans import align_frames
    plan={'spans':[{'start':1.017,'end':2.019,'speed':1,'replay':False},{'start':4.011,'end':5.013,'speed':1,'replay':False}]}
    original=copy.deepcopy(plan);aligned=align_frames(plan,{'start':0,'end':10},30)
    mapped,duration=remap_segments([{'start':4.2,'end':4.5,'text':'Actual speech'}],aligned,0)
    assert plan==original
    assert duration==pytest.approx(sum(s['output_duration'] for s in aligned['spans']))
    assert mapped[0]['start']==pytest.approx(aligned['spans'][0]['output_duration']+4.2-aligned['spans'][1]['start'])


def test_repeated_render_review_failure_blocks_completion(tmp_path):
    from signal_studio.creative_quality import check_and_correct
    from signal_studio.media import MediaError
    class Control:
        def status(self,*args):pass
    review={'blocking':True,'frames':[]}
    rendered={'quality':{'creative_review':review}}
    with pytest.raises(MediaError,match='not approved as a completed creative production'):
        check_and_correct((tmp_path/'clip.mp4',None,[],rendered),None,None,{},[],{'features':{'automatic_correction':False}},tmp_path,Control(),[],tmp_path,tmp_path)


def test_whole_chapter_assembly_is_not_accepted_as_creative_editing():
    from signal_studio.director import validate_editorial_selection
    windows=[{'start':i*75,'end':(i+1)*75} for i in range(4)]
    with pytest.raises(StructuredOutputError,match='mechanical'):
        validate_editorial_selection(windows,windows)
    validate_editorial_selection([{'start':5,'end':18},{'start':90,'end':120},{'start':160,'end':190}],windows)
