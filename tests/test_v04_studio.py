import json
from pathlib import Path
import pytest

from signal_studio.director import independent_candidates,revision
from signal_studio.learning import add,review,retrieve
from signal_studio.plans import make_plan,validate
from signal_studio.preferences import normalize
from signal_studio.storage import remove_items,cleanup
from signal_studio.publishing import enqueue,set_state
from signal_studio.engine import Service
from test_pipeline import add as recording


def test_reviewed_knowledge_changes_actual_plan_and_queue_key(store,media):
    rid=recording(store,media)
    options=normalize({**store.settings(),'creative_mode':'Montage'})
    initial=store.enqueue(rid,options)
    identity=add(store,str(media),'Montage','Keep the awkward silence. No music.',authorized=True)
    assert retrieve(store,'Montage')==[]
    review(store,identity,'approved')
    assert retrieve(store,'Shitpost')==[]
    later=store.enqueue(rid,options)
    assert later!=initial
    snap=json.loads(store.rows('SELECT options FROM jobs WHERE id=?',(later,))[0]['options'])
    assert snap['_learned_principles'][0]['reference_id']==identity
    features=[{'time':i,'motion':0 if 4<=i<8 else .2,'focus_x':.5} for i in range(12)]
    audio=[.1]*4+[0]*4+[.1]*4
    candidate={'start':0,'end':12}
    assert len(make_plan(candidate,features,audio,[],options)['spans'])==2
    learned=make_plan(candidate,features,audio,[],snap)
    assert len(learned['spans'])==1 and str(identity) in learned['reason']


def test_both_formats_enqueue_independent_jobs_and_long_chapters(store,media):
    rid=recording(store,media)
    first=store.enqueue(rid,{**store.settings(),'output_format':'Both'})
    jobs=store.rows('SELECT options FROM jobs ORDER BY id')
    assert len(jobs)==2
    portrait,landscape=[json.loads(j['options']) for j in jobs]
    assert portrait['output_aspect']=='9:16' and landscape['output_aspect']=='16:9'
    features=[{'time':i,'motion':.2,'hash':str(i)} for i in range(0,1200,5)]
    long=independent_candidates([],features,[],1200,landscape)
    assert long and 'chapter_ranges' in long[0]
    plan=make_plan(long[0],features,[],[],landscape)
    assert len(plan['spans'])>1


def test_deletion_protects_originals_and_unselected_media(store,media,tmp_path):
    rid=recording(store,media)
    with pytest.raises(ValueError,match='confirmation'):remove_items(store,'recordings',[rid],'permanent')
    assert media.exists()
    remove_items(store,'recordings',[rid],'library')
    assert media.exists() and store.rows('SELECT hidden FROM recordings')[0]['hidden']==1
    with pytest.raises(ValueError,match='confirmation'):remove_items(store,'recordings',[rid],'permanent')


def test_clip_deletion_keeps_source_and_job_clearing_keeps_export(store,media):
    rid=recording(store,media)
    jid=store.enqueue(rid)
    Service(store).produce(store.claim())
    clip=store.rows('SELECT * FROM clips')[0]
    store.execute("UPDATE jobs SET archived=1 WHERE id=?",(jid,))
    assert Path(clip['path']).exists()
    remove_items(store,'clips',[clip['id']],'permanent',True)
    assert not Path(clip['path']).exists() and media.exists()


def test_targeted_correction_preserves_sentences_and_previous_plan():
    options=normalize({'creative_mode':'Montage'})
    candidate={'start':0,'end':20}
    plan=make_plan(candidate,[],[],[],options)
    speech=[{'start':5,'end':8,'text':'whole sentence'}]
    with pytest.raises(ValueError,match='speech'):revision(plan,candidate,speech,{'start':6,'end':10,'text':'remove this section'},options)
    changed=revision(plan,candidate,speech,{'start':9,'end':12,'text':'remove this section'},options)
    assert len(changed['spans'])==2 and plan['spans']==[{'start':0,'end':20,'speed':1,'replay':False}]
    with pytest.raises(ValueError,match='specific'):revision(plan,candidate,speech,{'start':9,'end':12,'text':'make this funnier'},options)


def test_assisted_publication_has_review_and_duplicate_guards(store,media):
    rid=recording(store,media);store.enqueue(rid);Service(store).produce(store.claim())
    clip=store.rows('SELECT * FROM clips')[0]
    with pytest.raises(ValueError,match='Approve'):enqueue(store,clip['id'],'YouTube')
    store.execute("UPDATE clips SET state='Approved' WHERE id=?",(clip['id'],))
    first=enqueue(store,clip['id'],'YouTube')
    assert enqueue(store,clip['id'],'YouTube')==first
    with pytest.raises(ValueError,match='HTTPS'):set_state(store,first,'published','https://evil.example/video')
    set_state(store,first,'published','https://youtu.be/test')
    assert len(store.rows('SELECT * FROM publications'))==1


def test_cleanup_never_touches_live_work_or_exports(store,media):
    rid=recording(store,media);jid=store.enqueue(rid)
    active=store.root/'work'/str(jid);active.mkdir();(active/'analysis.wav').write_bytes(b'important')
    output=store.root/'exports'/'keep.mp4';output.write_bytes(b'export')
    cleanup(store,True)
    assert (active/'analysis.wav').exists() and output.exists()


def test_optional_freeze_transitions_and_licensed_music_render_synchronized(store,media,monkeypatch):
    from signal_studio.render import render
    from signal_studio.media import run,ffmpeg,probe
    from test_pipeline import FreeControl
    from signal_studio import assets
    def licensed(folder,mode,control):
        folder=Path(folder);folder.mkdir(parents=True,exist_ok=True);path=folder/'original-test-tone.wav'
        run([ffmpeg(),'-y','-loglevel','error','-f','lavfi','-i','sine=frequency=220:duration=2',path])
        return path,{'license':'CC0','provider':'Original synthetic test fixture'}
    monkeypatch.setattr(assets,'discover',licensed)
    options=normalize({**store.settings(),'creative_mode':'Montage','direction':'Cinematic','creative_direction':'Freeze the last silent frame',
        'online_assets':True,'features':{'freeze_frame':True,'transitions':True,'visual_effects':True,'background_music':True}})
    candidate={'start':0,'end':10,'chapter_ranges':[[0,3],[5,10]]}
    candidate['plan']=make_plan(candidate,[],[],[],options)
    assert candidate['plan']['spans'][-1]['freeze']==.6
    from signal_studio.media import probe
    output,thumb,_,audit=render(media,probe(media),candidate,[],options,store.root/'exports/effects',FreeControl())
    assert abs(probe(output)['duration']-8.6)<.1
    assert audit['quality']['full_decode']=='passed'
    assert audit['creative_assets']['license']=='CC0'
    assert not (Path(output).parent/'temporary-assets/original-test-tone.wav').exists()
