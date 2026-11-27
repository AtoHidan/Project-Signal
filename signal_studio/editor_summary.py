"""Factual editor statistics derived from the rendered plan, sidecars and QA."""
import json,re
from pathlib import Path


def build(info,candidate,rendered,options,folder,diagnostics=()):
    spans=rendered['edit_plan']['spans'];folder=Path(folder);cursor=0;decisions=[];used=[]
    for s in spans:
        seconds=s.get('output_duration',(s['end']-s['start'])/s['speed']+s.get('freeze',0))
        decisions.append({'source_start':s['start'],'source_end':s['end'],'output_start':round(cursor,3),'output_end':round(cursor+seconds,3),
            'reason':s.get('reason') or rendered['edit_plan'].get('reason',''),'speed':s['speed'],'zoom':s.get('zoom',1),'freeze':s.get('freeze',0),'replay':s['replay']})
        used.append((s['start'],s['end']));cursor+=seconds
    intervals=[]
    for a,b in sorted(used):
        if intervals and a<=intervals[-1][1]:intervals[-1][1]=max(b,intervals[-1][1])
        else:intervals.append([a,b])
    def stamp(t):
        h,m,s=t.replace(',','.').split(':');return int(h)*3600+int(m)*60+float(s)
    srt=folder/'captions.srt';text=srt.read_text(encoding='utf-8-sig') if srt.exists() else ''
    cues=re.findall(r'(\d\d:\d\d:\d\d,\d{3}) --> (\d\d:\d\d:\d\d,\d{3})',text)
    coverage=sum(stamp(b)-stamp(a) for a,b in cues);duration=rendered['duration']
    assets=rendered.get('creative_assets')
    operations={'source_sections':len(spans),'cuts':sum(abs(b['start']-a['end'])>.05 for a,b in zip(spans,spans[1:])),
        'rearrangements':sum(b['start']<a['start'] for a,b in zip(spans,spans[1:])),
        'zoom_sections':sum(s.get('zoom',1)>1 for s in spans)+(1 if rendered['edit_plan'].get('zoom',1)>1 else 0),
        'slow_motion_sections':sum(s['speed']<1 for s in spans),'replays':sum(s['replay'] for s in spans),
        'freeze_frames':sum(s.get('freeze',0)>0 for s in spans),'caption_cues':len(cues),
        'added_audio':bool(assets and assets.get('license'))}
    summary={'version':1,'production_type':'Basic edit' if options.get('basic_edit') else 'Creative edit',
        'original_seconds':info['duration'],'final_seconds':duration,
        'source_seconds_removed':round(max(0,info['duration']-sum(b-a for a,b in intervals)),3),
        'creative_mode':candidate.get('semantic',{}).get('selected_mode',options['creative_mode']) if options['creative_mode']=='AI decides' else options['creative_mode'],
        'operations':operations,'caption_seconds':round(coverage,3),'caption_percent':round(100*coverage/max(duration,.01),2),
        'audio_treatment':options.get('audio_mode','Original'),'audio_validation':rendered.get('quality',{}).get('audio_integrity'),
        'analysis_limitations':list(diagnostics),'quality':rendered.get('quality',{}),
        'creative_reason':f"Kept {len(spans)} source sections; executed {operations['cuts']} cuts. "+('Explicit basic edit; no creative intelligence claimed.' if options.get('basic_edit') else 'The validated narrative selection controlled this rendered timeline.'),
        'model_rationale':re.sub(r'(?i)duration\s*:.*$','',candidate.get('semantic',{}).get('narrative',{}).get('reason','')).strip(),
        'decisions':decisions,'entertainment_quality':'Human review required; completion is not a claim that the edit is funny.'}
    (folder/'editor-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    return summary
