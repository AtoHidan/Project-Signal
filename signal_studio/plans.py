"""Safe edit representation. The renderer accepts values, never model-written filters."""
import copy
import math


class PlanError(ValueError):
    pass


def number(value, lo, hi, name):
    if type(value) not in (int, float) or not math.isfinite(value) or not lo <= value <= hi:
        raise PlanError(f"Invalid {name}")
    return float(value)


def validate(plan, candidate, options):
    from .preferences import normalize
    options = normalize(options)
    features = options["features"]
    if not isinstance(plan, dict) or type(plan.get("version")) is not int or plan.get("version") != 1:
        raise PlanError("Unsupported edit plan version")
    if set(plan) - {"version", "kind", "spans", "zoom", "focus_x", "reason", "model_evidence", "quality"}:
        raise PlanError("Unknown edit plan fields")
    if plan.get("kind") not in {"action", "conversation", "cinematic", "general"}:
        raise PlanError("Invalid content kind")
    spans = plan.get("spans")
    if not isinstance(spans, list) or not 1 <= len(spans) <= 64:
        raise PlanError("Plan needs one to 64 spans")
    previous_end = candidate["start"]
    result = copy.deepcopy(plan)
    duration = 0
    for span in spans:
        if not isinstance(span, dict) or set(span)-{'start','end','speed','replay','freeze','zoom','reason','output_duration'} or not {'start','end','speed','replay'}<=set(span):
            raise PlanError("Invalid edit span fields")
        a = number(span["start"], candidate["start"], candidate["end"], "span start")
        b = number(span["end"], a+0.1, candidate["end"], "span end")
        speed = number(span["speed"], 0.75, 1.25, "speed")
        if type(span["replay"]) is not bool:
            raise PlanError("Replay must be boolean")
        if span["replay"] and not features["instant_replay"]:
            raise PlanError("Replay is disabled")
        reordered=options.get('allow_reorder') and bool(plan.get('model_evidence',{}).get('narrative',{}).get('reorder_reason'))
        if not span["replay"] and a < previous_end - 0.01 and not reordered:
            raise PlanError("Source chronology must be preserved")
        span_zoom=number(span.get('zoom',1),1,1.12,'span zoom')
        if span_zoom!=1 and not features['dynamic_zoom']:raise PlanError('Zoom is disabled')
        if not isinstance(span.get('reason',''),str) or len(span.get('reason',''))>1000:raise PlanError('Invalid span rationale')
        if speed < 1 and not features["slow_motion"]:
            raise PlanError("Slow motion is disabled")
        if speed > 1:
            raise PlanError("Speed-up is not enabled in this version")
        if not span["replay"]:
            previous_end = b
        duration += (b-a)/speed
        freeze=number(span.get('freeze',0),0,2,'freeze duration')
        if freeze and not features['freeze_frame']:raise PlanError('Freeze frames are disabled')
        duration+=freeze
        if 'output_duration' in span:
            aligned=number(span['output_duration'],(b-a)/speed+freeze-.001,(b-a)/speed+freeze+.1,'aligned duration')
            duration+=aligned-((b-a)/speed+freeze)
    if duration > (1800 if options.get('output_format')=='Long-form' else 180):
        raise PlanError("Edited output is too long")
    if not features["intelligent_cuts"] and (len([s for s in spans if not s["replay"]]) != 1 or spans[0]["start"] != candidate["start"] or spans[0]["end"] != candidate["end"]):
        raise PlanError("Cuts are disabled")
    zoom = number(plan.get("zoom", 1), 1, 1.12, "zoom")
    if zoom != 1 and not features["dynamic_zoom"]:
        raise PlanError("Zoom is disabled")
    focus = number(plan.get("focus_x", 0.5), 0.15, 0.85, "focus")
    if focus != 0.5 and not features["motion_tracking"]:
        raise PlanError("Tracking is disabled")
    if not isinstance(plan.get("reason", ""), str) or len(plan.get("reason", "")) > 2000:
        raise PlanError("Invalid rationale")
    return result


def make_plan(candidate, features, audio, segments, options, semantic=None):
    from .preferences import normalize
    options = normalize(options)
    from .director import resolve
    options=resolve(options,semantic,segments)
    flags = options["features"]
    semantic = semantic or {}
    a, b = candidate["start"], candidate["end"]
    speech = [s for s in segments if s["start"] < b and s["end"] > a]
    speech_seconds = sum(max(0, min(b,s["end"])-max(a,s["start"])) for s in speech)
    kind = semantic.get("kind", "general") if semantic.get("confidence", 0) >= 0.65 else "general"
    if speech_seconds > (b-a)*0.5:
        kind = "conversation"
    if options["direction"] == "Cinematic":
        kind = "cinematic"
    gaps = []
    # Remove at most two internal intervals supported by quiet audio AND low motion.
    # The first/last context and any transcribed sentence are always protected.
    if flags["intelligent_cuts"] and audio and options["direction"] != "Natural / minimal" and not options['_preserve_silence']:
        quiet_start = None
        for second in range(math.ceil(a+2), math.floor(b-2)):
            near = [f for f in features if abs(f["time"]-second) <= 1.1]
            silent = audio[min(second,len(audio)-1)] < 0.008
            still = near and max(f["motion"] for f in near) < 0.008
            talking = any(s["start"] < second+1 and s["end"] > second for s in speech)
            if silent and still and not talking:
                if quiet_start is None:
                    quiet_start = second
            elif quiet_start is not None:
                if second-quiet_start >= 2:
                    gaps.append((quiet_start+0.2,second-0.2))
                quiet_start = None
        gaps = gaps[:2]
    spans, cursor = [], a
    for left, right in gaps:
        if left-cursor >= 0.2:
            spans.append({"start": cursor, "end": left, "speed": 1, "replay": False})
        cursor = right
    spans.append({"start": cursor, "end": b, "speed": 1, "replay": False})
    if candidate.get('chapter_ranges') and flags['intelligent_cuts']:
        spans=[{'start':left,'end':right,'speed':1,'replay':False} for left,right in candidate['chapter_ranges']]
    narrative=semantic.get('narrative')
    if narrative and flags['intelligent_cuts']:
        spans=copy.deepcopy(narrative['edits']) if narrative.get('edits') else [{'start':left,'end':right,'speed':1,'replay':False} for left,right in narrative['ranges']]
    reason = "Preserve buildup and payoff; keep original pacing."
    if options['_resolved_mode']=='Shitpost':
        reason='Shitpost: preserve dialogue, awkward silence and natural timing; omit gratuitous zooms, replays and sound effects.'
    else:
        reason='Montage: prioritize observed gameplay, remove supported inactive gaps and retain complete dialogue.'
    if options.get('_learned_principles'):
        reason+=' Applied reviewed reference preferences: '+', '.join(str(p['reference_id']) for p in options['_learned_principles'])+'.'
    if narrative:reason+=' Local narrative reasoning: '+narrative['reason']
    if gaps:
        reason = f"Remove {len(gaps)} internal silent, visually inactive intervals; protect speech and boundaries."
    # Opt-in replay and slow motion require strong model support and an action peak.
    # The replay is explicitly labeled in the rendered output.
    temporal=semantic.get("temporal",{})
    action = kind == "action" and semantic.get("confidence",0) >= 0.8
    payoff=temporal.get("payoff_observed") is True and temporal.get("payoff_frame",-1)>=0
    peaks = [f for f in features if a+2 < f["time"] < b-2]
    if action and payoff and peaks and flags["instant_replay"] and options["editing_intensity"] >= 0.5:
        peak = temporal["frame_times"][temporal["payoff_frame"]]
        spans.append({"start": max(a,peak-1), "end": min(b,peak+1),
                      "speed": 0.8 if flags["slow_motion"] else 1, "replay": True})
        reason += " Add one explicitly labeled action replay."
    focus = 0.5
    if flags["motion_tracking"] and flags["intelligent_reframing"] and options["layout"] in {"Fill frame (crop)","Adaptive studio"} and peaks:
        import statistics
        focus = max(0.25,min(0.75,statistics.median(f.get("focus_x",0.5) for f in peaks)))
        points=temporal.get("subject_points",[])
        xs=[p["x"]/1000 for p in points]
        # Stable positions in at least three distinct frames may guide composition.
        if len({p["frame_id"] for p in points})>=3 and max(xs)-min(xs)<0.20 and abs(statistics.median(xs)-focus)<0.10:
            focus=max(0.35,min(0.65,0.75*focus+0.25*statistics.median(xs)))
            reason+=" Frame-consistent subject positions agree with measured motion and guide restrained framing."
        elif points:
            reason+=" Unconfirmed model subject positions do not override measured framing."
    if temporal:
        reason+=" Ordered-frame context considered; " + ("possible payoff remains unverified." if payoff else "no completed payoff established.")
    # Cropped output alone may zoom. Gameplay-preserving layout retains every source edge.
    zoom = 1.0
    if action and flags["dynamic_zoom"] and options["layout"] == "Fill frame (crop)" and options["direction"] != "Natural / minimal":
        zoom = 1 + 0.10*options["editing_intensity"]
    plan = {"version": 1, "kind": kind, "spans": spans, "zoom": zoom, "focus_x": focus,
            "reason": reason, "model_evidence": semantic, "quality": {"subjective": "Estimated; human entertainment review remains useful."}}
    if flags['freeze_frame'] and 'freeze' in options.get('creative_direction','').casefold() and not any(s['end']>b-0.4 for s in speech):
        plan['spans'][-1]['freeze']=0.6
        plan['reason']+=' User-directed brief freeze after the selected source moment; original dialogue finishes first.'
    return validate(plan, candidate, options)


def remap_segments(segments, plan, origin):
    mapped, cursor = [], 0
    for span in plan["spans"]:
        for segment in segments:
            a, b = max(span["start"],segment["start"]), min(span["end"],segment["end"])
            if b <= a:
                continue
            shift = lambda t: origin+cursor+(t-span["start"])/span["speed"]
            mapped.append({**segment, "start": shift(a), "end": shift(b),
                           "words": [{**w,"start":shift(max(a,w["start"])),"end":shift(min(b,w["end"]))}
                                     for w in segment.get("words",[]) if w["start"] < b and w["end"] > a]})
        cursor += span.get('output_duration',(span["end"]-span["start"])/span["speed"]+span.get('freeze',0))
    return mapped, cursor


def align_frames(plan,candidate,fps):
    """Use one video-frame clock for edits, captions and concat audio padding."""
    result=copy.deepcopy(plan);previous=None
    for span in result['spans']:
        original_end=span['end']
        a=max(candidate['start'],math.floor(span['start']*fps+1e-7)/fps)
        b=min(candidate['end'],math.ceil(span['end']*fps-1e-7)/fps)
        if previous is not None and not span['replay'] and span['start']>=previous['original_end'] and a<previous['end']:a=previous['end']
        span.update(start=a,end=b,output_duration=math.ceil(((b-a)/span['speed']+span.get('freeze',0))*fps-1e-7)/fps)
        previous={'original_end':original_end,'end':b}
    return result
