import json
from pathlib import Path
import textwrap

from .config import STYLES
from .media import ensure_space, ffmpeg, probe, run, MediaError


def clock(seconds, ass=False):
    units = 100 if ass else 1000
    ticks = max(0, round(seconds * units))
    h, rest = divmod(ticks, 3600 * units)
    m, rest = divmod(rest, 60 * units)
    s, sub = divmod(rest, units)
    return f"{h}:{m:02}:{s:02}.{sub:02}" if ass else f"{h:02}:{m:02}:{s:02},{sub:03}"


def clean_ass(text):
    return str(text).replace("\\", "＼").replace("{", "(").replace("}", ")").replace("\n", " ").replace("\r", " ")


def readable_segments(segments):
    result = []
    for segment in segments:
        if len(segment["text"])<=64:
            result.append(segment)
            continue
        words = segment.get("words",[])
        if words:
            group,characters = [],0
            for word in words:
                if group and characters+len(word["word"])>54:
                    result.append({**segment,"start":group[0]["start"],"end":group[-1]["end"],
                                   "text":"".join(w["word"] for w in group).strip(),"words":group})
                    group,characters = [],0
                group.append(word)
                characters += len(word["word"])
            if group:
                result.append({**segment,"start":group[0]["start"],"end":group[-1]["end"],
                               "text":"".join(w["word"] for w in group).strip(),"words":group})
        else:
            chunks = textwrap.wrap(segment["text"],54)
            total = sum(len(chunk) for chunk in chunks)
            cursor = segment["start"]
            for chunk in chunks:
                stop = cursor+(segment["end"]-segment["start"])*len(chunk)/max(1,total)
                result.append({**segment,"start":cursor,"end":stop,"text":chunk,"words":[]})
                cursor = stop
    return result


def captions(segments, start, end, folder, style="Clean", bilingual=None, canvas=(1080,1920),margin_bottom=None):
    theme = STYLES.get(style, STYLES["Clean"])
    cw,ch = canvas
    font_size = max(22,round(theme['font']*min(cw/1080,ch/1400)))
    margin_y = round(ch*(0.20 if ch>cw else 0.08)) if margin_bottom is None else round(margin_bottom)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {cw}
PlayResY: {ch}
WrapStyle: 0
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Segoe UI,{font_size},&H00FFFFFF,{theme['accent']},&H00201815,&H80000000,-1,0,0,0,100,100,0,0,1,{theme['outline']},1,2,{round(cw*0.08)},{round(cw*0.17)},{margin_y},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines, srt, filtered = [], [], []
    for segment in readable_segments(segments):
        a, b = max(start, float(segment["start"])), min(end, float(segment["end"]))
        if b <= a or not segment["text"].strip():
            continue
        original = segment["text"].strip()
        wrapped = "\\N".join(clean_ass(line) for line in textwrap.wrap(original, 27))
        words = [w for w in segment.get("words", []) if a <= w["start"] < b]
        # Word timing drives karaoke only when the transcript still matches the words.
        unchanged = " ".join(original.split()) == " ".join("".join(w["word"] for w in segment.get("words", [])).split())
        if words and unchanged and len(original) < 90:
            chunks, width, cursor = [], 0, a
            for word in words:
                word_start, word_end = max(a, word["start"]), min(b, word["end"])
                if word_start > cursor + 0.02:
                    chunks.append("{\\k" + str(round((word_start - cursor) * 100)) + "} ")
                token = clean_ass(word["word"])
                if width + len(token) > 27:
                    chunks.append("\\N")
                    width = 0
                chunks.append("{\\kf" + str(max(1, round((word_end - word_start) * 100))) + "}" + token)
                width += len(token)
                cursor = word_end
            wrapped = "".join(chunks)
        if bilingual:
            translation = " ".join(t["text"] for t in bilingual if t["start"] < b and t["end"] > a)
            if translation:
                wrapped += "\\N{\\fs"+str(max(18,round(font_size*0.72)))+"}" + clean_ass(translation)
                original += "\n" + translation
        lines.append(f"Dialogue: 0,{clock(a-start, True)},{clock(b-start, True)},Main,,0,0,0,,{{\\fad(80,80)}}{wrapped}")
        srt.append(f"{len(srt)+1}\n{clock(a-start)} --> {clock(b-start)}\n{original}\n")
        filtered.append({**segment, "start": a, "end": b})
    folder = Path(folder)
    (folder / "captions.ass").write_text(header + "\n".join(lines) + "\n", encoding="utf-8-sig")
    (folder / "captions.srt").write_text("\n".join(srt), encoding="utf-8-sig")
    return filtered, bool(lines)


def metadata(recording, segments, start, end, language="English"):
    game = recording.get("game", "").strip()
    subject = game or recording["name"].replace("_", " ")
    texts = [s["text"].strip() for s in segments if s["start"] < end and s["end"] > start and not s.get("uncertain")]
    quote = next((text for text in texts if 8 <= len(text) <= 90), "")
    greek = language == "Ελληνικά"
    title = (f'«{quote}»' if quote else f"{subject} · {'Στιγμιότυπο' if greek else 'Gameplay highlight'}")
    caption = quote or (f"{subject} · {'Από το gameplay μου.' if greek else 'From my gameplay recording.'}")
    if language == "Bilingual" and not quote:
        caption = f"{subject} · Gameplay highlight / Στιγμιότυπο παιχνιδιού"
    tag = "".join(c for c in game if c.isalnum())
    hashtags = "#gaming #gameplay" + (f" #{tag}" if tag else "")
    return {"title": title[:140], "caption": caption, "hashtags": hashtags,
            "metadata_method": "Transcript quotation / factual template; no language model"}


def span_video_filter(span, index, info, fps, plan, creative_options):
    """Build one span's video filter chain. Every span is normalized to a square
    pixel aspect ratio (setsar=1) BEFORE concatenation so zoomed spans (which
    crop+scale) and untouched spans share one SAR. Without this, concat fails on
    non-square-pixel sources with a SAR mismatch. Behavior is otherwise identical
    to the previous inline chain."""
    a, b = span["start"], span["end"]
    video_span = f"[0:v:0]trim=start={a}:end={b},setpts=(PTS-STARTPTS)/{span['speed']}"
    if span.get('zoom', 1) > 1:
        z = span['zoom']
        video_span += f",crop=iw/{z}:ih/{z}:(iw-ow)/2:(ih-oh)/2,scale={info['width']}:{info['height']}"
    if span["replay"]:
        video_span += ",drawtext=text=REPLAY:fontcolor=white:fontsize=32:box=1:boxcolor=black@0.65:x=20:y=20"
    if span.get('freeze'):
        video_span += f",tpad=stop_mode=clone:stop_duration={span['freeze']}"
    if creative_options['features']['transitions'] and plan['kind'] == 'cinematic' and len(plan['spans']) > 1:
        if index > 0:
            video_span += ',fade=t=in:d=0.12'
        if index < len(plan['spans']) - 1:
            video_span += f",fade=t=out:st={max(0,(b-a)/span['speed']-0.12)}:d=0.12"
    video_span += f",setsar=1,fps={fps},tpad=stop_mode=clone:stop_duration={1/fps+.01},trim=duration={span['output_duration']}"
    return video_span


def render(source, info, candidate, segments, options, destination, control, translation=None):
    from .preferences import normalize
    from .plans import make_plan, validate, remap_segments
    options = normalize(options)
    flags = options["features"]
    destination = Path(destination).resolve()
    source = Path(source).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    ensure_space(destination, int((candidate["end"] - candidate["start"]) * 3_000_000), options["reserve_gb"])
    width, height = (720, 1280) if options["resolution"].startswith("720") else (1080, 1920)
    aspect = options["output_aspect"]
    if aspect == "Original":
        ratio = min(1,1920/max(info["width"],info["height"]))
        width,height = max(2,int(info["width"]*ratio)//2*2),max(2,int(info["height"]*ratio)//2*2)
    elif aspect == "1:1":
        height = width
    elif aspect == '16:9':
        width,height=(1280,720) if options['resolution'].startswith('720') else (1920,1080)
    elif aspect == "4:5":
        height = width*5//4//2*2
    if options['resolution']=='Source appropriate' and aspect!='Original':
        ratio=min(1,(info['width']*info['height']/(width*height))**0.5)
        width=max(2,int(width*ratio)//2*2);height=max(2,int(height*ratio)//2*2)
    plan = validate(candidate["plan"],candidate,options) if candidate.get("plan") else make_plan(candidate,[],[],segments,options)
    from .plans import align_frames
    fps=min(60,max(1,info['fps']));plan=validate(align_frames(plan,candidate,fps),candidate,options)
    from .director import resolve
    creative_options=resolve(options,candidate.get('semantic'),segments)
    asset_path=None;asset_provenance=None;asset_delay=0;asset_type='music'
    temporal=candidate.get('semantic',{}).get('temporal',{})
    effect_time=None
    if creative_options['features']['sound_effects'] and temporal.get('payoff_observed') and temporal.get('payoff_frame',-1)>=0:
        observed=temporal['frame_times'][temporal['payoff_frame']]
        cursor=0
        for span in plan['spans']:
            if span['start']<=observed<span['end'] and not span['replay']:
                if not any(s['start']<observed+0.8 and s['end']>observed-0.8 for s in segments):
                    effect_time=cursor+(observed-span['start'])/span['speed']
                break
            cursor+=(span['end']-span['start'])/span['speed']+span.get('freeze',0)
    permitted_music=creative_options['features']['background_music'] and creative_options['_resolved_mode']=='Montage'
    if options.get('online_assets') and (permitted_music or effect_time is not None):
        if not permitted_music:asset_type='sound effect';asset_delay=effect_time
        try:
            from .assets import discover
            control.status('Finding optional public-domain / CC0 audio')
            asset_path,asset_provenance=discover(destination/'temporary-assets','Montage' if permitted_music else 'effect',control)
        except (OSError,ValueError,RuntimeError) as exc:
            asset_provenance={'result':'Online music unavailable; original audio retained.','reason':str(exc)[-300:]}
        (destination/'asset-provenance.json').write_text(json.dumps(asset_provenance,ensure_ascii=False,indent=2),encoding='utf-8')
    mapped, duration = remap_segments(segments,plan,candidate["start"])
    translated,_ = remap_segments(translation or [],plan,candidate["start"])
    from .translation import display_tracks, eligible
    mapped=[s for s in mapped if eligible(s)]
    translated=[s for s in translated if eligible(s)]
    displayed,bilingual=display_tracks(mapped,translated,options)
    caption_margin=None
    from .quality import validate_cues,inspect
    if flags["subtitles"]:
        validate_cues(displayed,candidate["start"],candidate["start"]+duration)
        validate_cues(bilingual,candidate["start"],candidate["start"]+duration)
    selected,has_subtitles = captions(displayed if flags["subtitles"] else [],candidate["start"],candidate["start"]+duration,
                                      destination,options["style"],bilingual,canvas=(width,height),margin_bottom=caption_margin)
    graph_parts,concat_inputs = [],[]
    audio_present = bool(info["audio"])
    for index,span in enumerate(plan["spans"]):
        a,b = span["start"],span["end"]
        graph_parts.append(span_video_filter(span,index,info,fps,plan,creative_options)+f"[v{index}]")
        concat_inputs.append(f"[v{index}]")
        if audio_present:
            span_seconds=(b-a)/span['speed']
            from .audio import span_filters
            audio_span=f"[0:a:{options['audio_track']}]"+span_filters(a,b,span['speed'],index,len(plan['spans']),span.get('freeze',0))
            audio_span+=f",apad,atrim=duration={span['output_duration']}"
            graph_parts.append(audio_span+f'[a{index}]')
            concat_inputs.append(f"[a{index}]")
    graph_parts.append("".join(concat_inputs)+f"concat=n={len(plan['spans'])}:v=1:a={1 if audio_present else 0}[timelinev]"+("[timelinea]" if audio_present else ""))
    if audio_present:
        from .audio import treatment
        graph_parts.append('[timelinea]'+treatment(options)+'[cleana]')
        if asset_path:
            volume=options['music_volume'] if asset_type=='music' else options['sfx_volume']
            treatment='' if asset_type=='music' else f'atrim=duration=2,afade=t=out:st=1.8:d=0.2,adelay={round(asset_delay*1000)}:all=1,apad,'
            graph_parts.extend(['[cleana]asplit=2[voice][side]',
                f"[1:a]{treatment}volume={volume},aresample=48000[music]",
                '[music][side]sidechaincompress=threshold=0.015:ratio=8:attack=15:release=350[ducked]',
                '[voice][ducked]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=0:latency=1[outa]'])
        else:graph_parts.append('[cleana]anull[outa]')
    elif asset_path:
        graph_parts.append(f"[1:a]apad,atrim=duration={duration},asetpts=PTS-STARTPTS,volume={options['music_volume']},aresample=48000[outa]")
    if aspect=="Original" or aspect=='16:9' and info['width']/info['height']>1.7:
        composition = f"[timelinev]scale={width}:{height},setsar=1[composed]"
    elif options["layout"] == "Fill frame (crop)" and flags["intelligent_reframing"]:
        composition = f"[timelinev]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}:x='max(0,min(iw-ow,iw*{plan['focus_x']}-ow/2))':y=(ih-oh)/2,setsar=1[composed]"
    else:
        # Blur at proxy size, then upscale. All original gameplay remains visible.
        bg_h = max(2,round(180*height/width)//2*2)
        composition = (f"[timelinev]split=2[bg][fg];[bg]scale=180:{bg_h}:force_original_aspect_ratio=increase,"
                 f"crop=180:{bg_h},gblur=sigma=9,eq=brightness=-0.13:saturation=0.65,scale={width}:{height}[blur];"
                 f"[fg]scale={width}:{round(height*0.70)//2*2}:force_original_aspect_ratio=decrease,setsar=1[game];"
                 f"[blur][game]overlay=(W-w)/2:(H-h)/2,setsar=1[composed]")
    graph_parts.append(composition)
    fps = min(60,max(1,info["fps"]))
    finish = "[composed]"
    if creative_options['features']['visual_effects'] and plan['kind']=='cinematic':
        finish+='eq=contrast=1.025:saturation=0.96,'
    if plan["zoom"]>1:
        frames = max(1,round(duration*fps))
        finish += f"zoompan=z='1+{plan['zoom']-1}*sin(PI*on/{frames})':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={width}x{height}:fps={fps},"
    finish += ("subtitles=filename=captions.ass," if has_subtitles else "")+"format=yuv420p[outv]"
    graph_parts.append(finish)
    graph = ";".join(graph_parts)
    partial = destination / "clip.partial.mp4"
    target = destination / "clip.mp4"
    if target.resolve() == Path(source).resolve():
        raise MediaError("Output would overwrite source recording.")
    base = [ffmpeg(), "-y", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", str(options["threads"]),
            '-copyts',"-ss", str(min(s['start'] for s in plan['spans'])), "-i", source]
    if asset_path:base+=(['-stream_loop','-1'] if asset_type=='music' else [])+['-i',str(asset_path)]
    base += ["-t", str(duration),
            "-filter_complex_threads", str(options["threads"]), "-filter_complex", graph,
            "-map", "[outv]"]
    if audio_present or asset_path:
        source_rate=info['audio'][options['audio_track']]['rate'] if audio_present else 48000
        base += ["-map", "[outa]", "-c:a", "aac", "-b:a", "192k", "-ar", str(source_rate)]
    else:
        base += ["-an"]
    tail = ["-r", str(fps), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(partial)]
    (destination/'render-command.json').write_text(json.dumps({'base':[str(x) for x in base],'tail':[str(x) for x in tail]},indent=2),encoding='utf-8')
    used_encoder = "libx264"
    try:
        if options["encoder"] == "AMD AMF":
            try:
                run(base + ["-c:v", "h264_amf", "-quality", "balanced", "-b:v", "8M"] + tail, control, cwd=destination)
                used_encoder = "h264_amf"
            except MediaError:
                control.status("AMD encoder unavailable; using CPU fallback")
                run(base + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-threads", str(options["threads"])] + tail, control, cwd=destination)
        else:
            run(base + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-threads", str(options["threads"])] + tail, control, cwd=destination)
        result = probe(partial)
        if result["width"] != width or result["height"] != height or abs(result["duration"] - duration) > 0.5:
            raise MediaError("Rendered video failed dimension or duration validation.")
        quality = inspect(partial,width,height,duration,control,options["threads"],source,plan)
        if audio_present:
            from .audio_validation import compare
            from .quality import QualityError
            expected=info['audio'][options['audio_track']];actual=result['audio'][0]
            if options.get('audio_mode','Original')=='Original' and not asset_path and (actual['rate']!=expected['rate'] or actual['channels']!=expected['channels']):
                raise QualityError('Original audio sample rate or channel count changed unexpectedly')
            try:quality['audio_integrity']=compare(source,partial,plan,options,control)
            except ValueError as exc:raise QualityError('Audio integrity check failed: '+str(exc)) from exc
        partial.replace(target)
        thumbnail = destination / "thumbnail.jpg"
        (destination/"edit-plan.json").write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf-8")
        thumb_h = round(360*height/width)//2*2
        thumbnail_filter = f"fps=1,scale=360:{thumb_h},thumbnail=12"
        if flags["custom_thumbnail"]:
            (destination/"thumbnail-label.txt").write_text("SIGNAL / "+plan["kind"].upper(),encoding="utf-8")
            thumbnail_filter += ",drawbox=x=0:y=0:w=iw:h=45:color=black@0.6:t=fill,drawtext=textfile=thumbnail-label.txt:expansion=none:fontcolor=white:fontsize=18:x=16:y=12"
        run([ffmpeg(), "-y", "-loglevel", "error", "-threads",str(options["threads"]),"-i", target,
             "-frames:v", "1", "-vf", thumbnail_filter, "-update", "1", thumbnail], control,cwd=destination)
        source_selected = [s for s in segments if any(s['start']<span['end'] and s['end']>span['start'] for span in plan['spans'])]
        return target, thumbnail, source_selected, {"encoder": used_encoder, "duration": result["duration"], "fps": result["fps"], "width": width, "height": height,"edit_plan":plan,"quality":quality,'creative_assets':asset_provenance}
    finally:
        partial.unlink(missing_ok=True)
        if asset_path:asset_path.unlink(missing_ok=True)
