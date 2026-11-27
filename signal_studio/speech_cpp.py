"""Bounded speech-isolated whisper.cpp inference with source-offset preservation."""
import json
import math
from pathlib import Path
import re
import wave

from .media import run


def suspicious(text):
    # Common subtitle-credit/no-speech hallucinations; never replace them with dialogue.
    lower=text.casefold()
    return bool(re.search(r"authorwave|amara\.org|subtitles? by|\u03c5\u03c0\u03cc\u03c4\u03b9\u03c4\u03bb\u03bf\u03b9",lower))


def decode_cues(raw,offset,region_end,language):
    result=[]
    for segment in raw.get("transcription",[]):
        text=segment.get("text","").strip()
        if not text or suspicious(text): continue
        a=offset+segment["offsets"]["from"]/1000
        b=min(region_end,offset+segment["offsets"]["to"]/1000)
        if b<=a: continue
        tokens=[t for t in segment.get("tokens",[]) if not t.get("text","").startswith("[_")]
        lexical=[t for t in tokens if any(c.isalnum() for c in t.get("text",""))]
        if lexical:
            a=max(a,offset+min(t["offsets"]["from"] for t in lexical)/1000)
            b=min(b,offset+max(t["offsets"]["to"] for t in lexical)/1000)
            if b<=a: continue
        probabilities=[max(1e-6,min(1,t.get("p",0))) for t in lexical]
        confidence=math.exp(sum(math.log(p) for p in probabilities)/max(1,len(probabilities))) if probabilities else 0
        # Token BPE timing is not word alignment. Do not manufacture karaoke words.
        greek=sum("\u0370"<=c<="\u03ff" for c in text)
        latin=sum(c.isascii() and c.isalpha() for c in text)
        cue_language=("en" if language=="en" else "mixed" if greek and latin>greek*0.4 else language)
        result.append({"start":round(a,3),"end":round(b,3),"text":text,"language":cue_language,
                       "language_evidence":"whisper.cpp","confidence":round(confidence,3),
                       "uncertain":confidence<0.60 or any(p<0.15 for p in probabilities),"words":[],
                       "timing_method":"VAD source anchor + Whisper segment boundaries","model":"large-v3-q5"})
    return result


def transcribe(audio,model,output,language,threads,task,config):
    import numpy as np
    from faster_whisper.vad import get_speech_timestamps,VadOptions
    root=Path(model).parent
    backend=config.get("backend","CPU")
    runtime=root/("whisper-vulkan" if backend=="Vulkan" else "whisper-cpu")
    cli=next(runtime.rglob("whisper-cli.exe"),None)
    if cli is None: raise RuntimeError("Install the matching local Whisper runtime first")
    from .models import verify
    verify(root,runtime.name)
    output=Path(output);work=output.parent/(output.stem+"-regions");work.mkdir(exist_ok=True)
    from . import cache
    from .artifacts import sha256
    identity={"audio":sha256(audio),"model":cache.model_identity(root,Path(model).name),
              "runtime":cache.model_identity(root,runtime.name),"language":language,"task":task,"config":config,"decoder":2}
    result=[];audit=[];detected=language
    with wave.open(str(audio),"rb") as stream:
        if stream.getframerate()!=16000 or stream.getnchannels()!=1 or stream.getsampwidth()!=2:
            raise ValueError("Expected 16 kHz mono PCM16 WAV")
        total=stream.getnframes();position=0
        while position<total:
            stream.setpos(position);raw=stream.readframes(16000*180)
            values=np.frombuffer(raw,dtype="<i2").astype(np.float32)/32768
            speech=get_speech_timestamps(values,VadOptions(min_speech_duration_ms=200,min_silence_duration_ms=650,
                                                         max_speech_duration_s=26,speech_pad_ms=400),sampling_rate=16000)
            # Join adjacent regions while preserving source gaps; cap model context.
            regions=[]
            for item in speech:
                if regions and item["end"]-regions[-1]["start"]<=26*16000 and item["start"]-regions[-1]["end"]<3*16000:
                    regions[-1]["end"]=item["end"]
                else: regions.append(dict(item))
            chunk_language=language
            if language in {"auto","mixed"} and regions:
                # Use broader acoustic context rather than only a short name/question.
                context=work/"language.wav"
                with wave.open(str(context),"wb") as target:
                    target.setnchannels(1);target.setsampwidth(2);target.setframerate(16000)
                    target.writeframes(raw[:16000*30*2])
                command=[cli,"-m",Path(model)/"ggml-large-v3-q5_0.bin","-f",context,"-t",str(threads),"-l","auto","-dl"]
                if backend=="CPU": command.append("-ng")
                log=run(command)
                match=re.search(r"auto-detected language: (\w+) \(p = ([\d.]+)\)",log)
                if match:
                    chunk_language=match.group(1)
                    audit.append({"chunk":position/16000,"language":chunk_language,"probability":float(match.group(2))})
                else: chunk_language="auto"
                context.unlink(missing_ok=True)
            for index,region in enumerate(regions):
                path=work/"speech.wav";prefix=work/f"{position}-{index}"
                key=cache.digest({**identity,"position":position,"region":region})
                saved=cache.load(prefix.with_suffix(".checkpoint.json"),key)
                if saved is not None:
                    result.extend(saved)
                    continue
                with wave.open(str(path),"wb") as target:
                    target.setnchannels(1);target.setsampwidth(2);target.setframerate(16000)
                    target.writeframes(raw[region["start"]*2:region["end"]*2])
                region_language=chunk_language
                if language=="mixed":
                    detection=[cli,"-m",Path(model)/"ggml-large-v3-q5_0.bin","-f",path,"-t",str(threads),"-l","auto","-dl"]
                    if backend=="CPU": detection.append("-ng")
                    evidence=run(detection)
                    match=re.search(r"auto-detected language: (\w+) \(p = ([\d.]+)\)",evidence)
                    if match and float(match.group(2))>=0.70: region_language=match.group(1)
                    audit.append({"region_start":(position+region["start"])/16000,"region_language":region_language,
                                  "method":"High-confidence region detection; broader context retained when uncertain"})
                command=[cli,"-m",Path(model)/"ggml-large-v3-q5_0.bin","-f",path,"-t",str(threads),
                         "-l",region_language,"-ojf","-of",prefix,"-sns","-bs","5"]
                if backend=="CPU": command.append("-ng")
                if task=="translate": command.append("-tr")
                vocabulary=config.get("vocabulary","").strip()
                if vocabulary: command += ["--prompt",vocabulary[:1600]]
                run(command,log_path=prefix.with_suffix(".log"))
                decoded=json.loads(prefix.with_suffix(".json").read_text(encoding="utf-8"))
                detected=decoded.get("result",{}).get("language",chunk_language)
                offset=(position+region["start"])/16000
                cues=decode_cues(decoded,offset,(position+region["end"])/16000,detected)
                result.extend(cues)
                cache.save(prefix.with_suffix(".checkpoint.json"),key,cues)
                path.unlink(missing_ok=True)
            position+=len(values)
    output.write_text(json.dumps({"language":detected,"language_mode":language,"task":task,"backend":backend,
                                 "segments":result,"language_detection":audit,"model":"large-v3-q5"},ensure_ascii=False,indent=2),encoding="utf-8")
