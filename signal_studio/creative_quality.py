"""Inspect actual rendered frames for unrequested menus; never certify humor."""
import base64,json
from pathlib import Path
from .media import ffmpeg,run,probe


def audit(model,output,plan,work,control,options):
    folder=Path(work)/'render-review';folder.mkdir(parents=True,exist_ok=True)
    cursor=0;points=[]
    for span in plan['spans']:
        seconds=span.get('output_duration',(span['end']-span['start'])/span['speed']+span.get('freeze',0))
        points.append(cursor+min(3,seconds*.2));cursor+=seconds
    if len(points)>6:
        import numpy as np
        points=[points[i] for i in np.linspace(0,len(points)-1,6,dtype=int)]
    schema={'type':'object','properties':{'frames':{'type':'array','minItems':len(points),'maxItems':len(points),'items':{
        'type':'object','properties':{'frame_id':{'type':'integer','minimum':0,'maximum':len(points)-1},
        'scene':{'type':'string','enum':['gameplay','settings_menu','scoreboard','loading','unknown']},
        'evidence':{'type':'string','maxLength':180}},'required':['frame_id','scene','evidence'],'additionalProperties':False}},
        'limitations':{'type':'string','maxLength':400}},'required':['frames','limitations'],'additionalProperties':False}
    content=[{'type':'text','text':'Inspect these actual EXPORTED video frames. Classify each visible screen conservatively. A settings menu has options/settings controls; a scoreboard lists players/scores; do not call either active gameplay. A windowed game is gameplay, not desktop. Describe visible evidence only. Do not judge humor, infer speaker tone or invent kills/outcomes. Return exactly one result per supplied frame ID.'}]
    for i,t in enumerate(points):
        p=folder/f'{i}.jpg';run([ffmpeg(),'-y','-v','error','-ss',str(t),'-i',output,'-frames:v','1','-vf','scale=1024:-2','-update','1',p],control)
        content.extend([{'type':'text','text':f'Frame {i}, output time {t:.3f} seconds'},{'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+base64.b64encode(p.read_bytes()).decode()}}])
    result=json.loads(model.request([{'role':'user','content':content}],max_tokens=800,schema=schema))
    if sorted(f['frame_id'] for f in result['frames'])!=list(range(len(points))):raise ValueError('Rendered quality review omitted or duplicated frame evidence')
    for f in result['frames']:f['output_seconds']=round(points[f['frame_id']],3)
    requested='menu' in options.get('creative_direction','').lower() and any(s in options.get('creative_direction','').lower() for s in ('keep the menu','include the menu','preserve the menu'))
    result.update(menu_frames=sum(f['scene']=='settings_menu' for f in result['frames']),
        entertainment_quality='Not certified. Human review required.',sampled_frames=len(points))
    result['blocking']=result['menu_frames']>0 and not requested
    (folder/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result


def check_and_correct(result,source,info,candidate,segments,options,destination,control,translation,models_root,work):
    """One evidence-based replan is allowed; a second failed review blocks completion."""
    import copy
    from . import intelligence
    from .director import propose_sequence
    from .plans import make_plan
    from .render import render
    from .media import MediaError
    for attempt in range(2):
        output,thumbnail,transcript,rendered=result
        control.status('Reviewing actual rendered footage',.97)
        review=rendered.get('quality',{}).get('creative_review') if attempt==0 else None
        if review is None:
            with intelligence.open_model(models_root,options['vision_model'],control,options) as model:
                review=audit(model,output,rendered['edit_plan'],Path(work)/f'creative-review-{attempt}',control,options)
        rendered['quality']['creative_review']=review
        if not review['blocking']:
            rendered['creative_recovery']='One bounded replan after actual rendered menu detection' if attempt else 'No structural creative correction required'
            return (output,thumbnail,transcript,rendered),candidate
        if attempt or not options['features']['automatic_correction']:
            raise MediaError('Creative quality review found unrequested settings-menu footage. The candidate export is retained at '+str(output)+'. It was not approved as a completed creative production. Reconfigure and retry or explicitly choose Basic edit.')
        candidate=copy.deepcopy(candidate);exclusions=[]
        for frame in review['frames']:
            if frame['scene']!='settings_menu':continue
            cursor=0;source_time=None
            for span in rendered['edit_plan']['spans']:
                seconds=span.get('output_duration',(span['end']-span['start'])/span['speed']+span.get('freeze',0))
                if cursor<=frame['output_seconds']<cursor+seconds:source_time=span['start']+(frame['output_seconds']-cursor)*span['speed'];break
                cursor+=seconds
            chapters=candidate.get('observations',{}).get('chapters',[])
            chapter=next((c for c in chapters if c['start']<=source_time<c['end']),None)
            exclusions.append({'start':chapter['start'] if chapter else span['start'],'end':chapter['end'] if chapter else span['end'],
                'reason':'Actual exported settings menu: '+frame['evidence']})
        candidate['quality_exclusions']=exclusions
        control.status('Correcting the creative plan from actual exported-frame evidence',.61)
        semantic=candidate['semantic']
        with intelligence.open_model(models_root,options['reasoning_model'],control,options,vision=False) as model:
            semantic['narrative']=propose_sequence(model,candidate,segments,semantic,options)
        candidate['plan']=make_plan(candidate,[],[],segments,options,semantic)
        result=render(source,info,candidate,segments,options,Path(destination)/'creative-correction',control,translation)
