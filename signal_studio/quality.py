"""Objective export checks; entertainment and semantic correctness remain estimates."""
import math
from pathlib import Path
import re

from .media import MediaError, ffmpeg, probe, run


class QualityError(MediaError):
    pass


def inspect(path, width, height, duration, control, threads, source=None,plan=None):
    import av
    info = probe(path)
    if info["width"]!=width or info["height"]!=height:
        raise QualityError("Output dimensions are incorrect")
    if abs(info["duration"]-duration)>0.35:
        raise QualityError("Output duration differs from the validated edit plan")
    timing = {}
    with av.open(str(path)) as container:
        for stream in container.streams:
            timing[stream.type] = {"start":float((stream.start_time or 0)*stream.time_base),
                                   "duration":float((stream.duration or 0)*stream.time_base)}
    sync_delta = 0
    with av.open(str(path)) as container:
        video=container.streams.video[0];pts=[];previous=None
        for packet in container.demux(video):
            if packet.dts is not None:
                if previous is not None and packet.dts<=previous:raise QualityError('Video decode timestamps are discontinuous')
                previous=packet.dts
            if packet.pts is not None:pts.append(float(packet.pts*video.time_base))
        ordered=sorted(pts);max_gap=max((b-a for a,b in zip(ordered,ordered[1:])),default=0)
        if max_gap>1.6/max(1,info['fps']):raise QualityError('Video presentation timestamps contain a gap')
    if "audio" in timing and "video" in timing:
        sync_delta = abs(timing["audio"]["start"]-timing["video"]["start"])
        end_delta = abs(timing["audio"]["duration"]-timing["video"]["duration"])
        if sync_delta>0.15 or end_delta>0.35:
            raise QualityError("Audio/video stream timing is inconsistent")
    log = run([ffmpeg(),"-nostdin","-hide_banner","-nostats","-v","info","-xerror","-threads",str(threads),
               "-i",path,"-vf","scale=160:-2,blackdetect=d=0.35:pix_th=0.03,freezedetect=n=0.001:d=1",
               *(['-af','astats=metadata=0:reset=0'] if info['audio'] else []),"-f","null","-"],control)
    black = sum(float(value) for value in re.findall(r"black_duration:([0-9.]+)",log))
    if black/max(duration,0.1)>0.85:
        raise QualityError("Most of the exported video is black; candidate rejected")
    if any(float(x)>0 for x in re.findall(r'Number of (?:NaNs|Infs): ([0-9.]+)',log)):
        raise QualityError('Audio contains invalid decoded samples')
    peaks=[float(x) for x in re.findall(r'Peak level dB: (-?[0-9.]+)',log)]
    freezes=[(float(a),float(b)) for a,b in re.findall(r'freeze_start: ([0-9.]+).*?freeze_end: ([0-9.]+)',log,re.S)]
    freeze_review=[]
    if source and plan:
        for start,end in freezes:
            cursor=0
            for span in plan['spans']:
                seconds=(span['end']-span['start'])/span['speed'];stop=cursor+seconds+span.get('freeze',0)
                if cursor<=start<stop:
                    if start>=cursor+seconds-.1 and span.get('freeze',0):freeze_review.append({'start':start,'end':end,'classification':'Intentional plan freeze'});break
                    stamp=span['start']+max(0,start-cursor)*span['speed']
                    # Compare source motion in the same interval; static gameplay is not a render defect.
                    import numpy as np
                    frames=[]
                    with av.open(str(source)) as container:
                        container.streams.video[0].codec_context.thread_count=1;container.seek(int(stamp*1e6))
                        for frame in container.decode(video=0):
                            if frame.time>=stamp:frames.append(frame.to_ndarray(format='gray',width=160,height=90).astype('float32'))
                            if frame.time>=min(span['end'],stamp+min(1,end-start)):break
                    changes=[float(np.mean(abs(b-a))) for a,b in zip(frames,frames[1:])]
                    active=bool(changes and sum(changes)/len(changes)>2)
                    if active and end-start>1.2:raise QualityError('Output froze while corresponding source footage was moving')
                    freeze_review.append({'start':start,'end':end,'classification':'Naturally static source' if not active else 'Short static interval; review','source_start':stamp});break
                cursor=stop
    return {"full_decode":"passed","dimensions":"passed","duration":"passed",
            "av_start_delta_seconds":round(sync_delta,4),"black_seconds":round(black,3),
             'audio_invalid_samples':0,'audio_sample_peak_dbfs':max(peaks) if peaks else None,'freeze_review':freeze_review,
             'max_video_timestamp_gap_seconds':round(max_gap,6),
            "subjective_checks":"Context, humor, payoff, semantic accuracy and professional appeal are not objective technical guarantees."}


def validate_cues(segments,start,end):
    previous = start
    for segment in sorted(segments,key=lambda s:s["start"]):
        a,b = segment["start"],segment["end"]
        if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in (a,b)) or a<start-0.01 or b>end+0.01 or b<=a:
            raise QualityError("Caption timestamps do not fit the output timeline")
        if a<previous-0.05:
            raise QualityError("Caption cues overlap")
        previous = b
    return True
