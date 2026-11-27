"""Local ASR/translation evaluation on public human FLEURS audio, with explicit limits."""
import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata
import wave

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from signal_studio.hardware import Measurement
from signal_studio.intelligence import LocalModel
from signal_studio.media import ffmpeg,run
from signal_studio.speech_cpp import transcribe
from signal_studio.translation import translate_segments


def words(text):
    value="".join(c for c in unicodedata.normalize("NFD",text.casefold()) if not unicodedata.combining(c))
    return re.findall(r"\w+",value)


def distance(a,b):
    previous=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        current=[i]
        for j,y in enumerate(b,1): current.append(min(current[-1]+1,previous[j]+1,previous[j-1]+(x!=y)))
        previous=current
    return previous[-1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path("validation/models"))
    parser.add_argument("--corpus",type=Path,default=Path("validation/corpus-fleurs"))
    parser.add_argument("--output",type=Path,default=Path("validation/v03-private/corpus-evaluation"))
    parser.add_argument("--translation",action="store_true")
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    items=json.loads((args.corpus/"manifest.json").read_text(encoding="utf-8"))["items"]
    measure=Measurement();results=[]
    for item in items:
        stem=Path(item["file"]).stem;audio=args.output/(stem+".wav");output=args.output/(stem+".json")
        if not audio.exists(): run([ffmpeg(),"-y","-loglevel","error","-i",args.corpus/item["file"],"-ar","16000","-ac","1","-c:a","pcm_s16le",audio])
        if not output.exists(): transcribe(audio,args.root/"large-v3",output,item["language"],4,"transcribe",{"backend":"Vulkan","vocabulary":""})
        cues=json.loads(output.read_text(encoding="utf-8"))["segments"]
        hypothesis=" ".join(s["text"] for s in cues)
        reference=words(item["text"]);errors=distance(reference,words(hypothesis))
        results.append({**{k:v for k,v in item.items() if k!="audio_url"},"hypothesis":hypothesis,
                        "word_errors":errors,"reference_words":len(reference),"wer":round(errors/max(1,len(reference)),4),
                        "uncertain_cues":sum(s["uncertain"] for s in cues),"segments":cues})
        print(stem,errors,len(reference),flush=True)
    # The same human speakers across a spliced language switch; no claim of real conversation.
    selected=[next(i for i in items if i["language"]==lang) for lang in ("el","en","el")]
    mixed=args.output/"spliced-human-mixed.wav"
    with wave.open(str(mixed),"wb") as target:
        target.setnchannels(1);target.setsampwidth(2);target.setframerate(16000)
        for item in selected:
            with wave.open(str(args.output/(Path(item["file"]).stem+".wav")),"rb") as source:
                target.writeframes(source.readframes(source.getnframes()))
            target.writeframes(b"\0"*(16000*4*2))
    mixout=args.output/"mixed.json"
    transcribe(mixed,args.root/"large-v3",mixout,"mixed",4,"transcribe",{"backend":"Vulkan","vocabulary":""})
    silence=args.output/"silence.wav"
    with wave.open(str(silence),"wb") as target:
        target.setnchannels(1);target.setsampwidth(2);target.setframerate(16000);target.writeframes(b"\0"*16000*10*2)
    silentout=args.output/"silence.json"
    transcribe(silence,args.root/"large-v3",silentout,"auto",4,"transcribe",{"backend":"Vulkan"})
    report={"dataset":"google/fleurs validation, CC-BY-4.0","limits":"Read speech; spliced mixed test is not a real multilingual gaming conversation. No human translation approval inferred.",
            "results":results,"mixed":json.loads(mixout.read_text(encoding="utf-8")),"silence":json.loads(silentout.read_text(encoding="utf-8"))}
    for lang in ("el","en"):
        group=[r for r in results if r["language"]==lang]
        report[lang]={"clips":len(group),"words":sum(r["reference_words"] for r in group),"errors":sum(r["word_errors"] for r in group)}
        report[lang]["wer"]=report[lang]["errors"]/max(1,report[lang]["words"])
    if args.translation:
        en={r["row"]["id"]:r["row"]["raw_transcription"] for r in json.loads((args.corpus/"en_us.json").read_text(encoding="utf-8"))["rows"]}
        with LocalModel(args.root,"qwen3vl8",measure,4,backend="Vulkan",vision=False,context=8192) as model:
            translations=[]
            for item in results:
                if item["language"]!="el" or item["id"] not in en: continue
                source=[{"start":0,"end":10,"text":item["text"],"language":"el","confidence":1,"words":[]}]
                output,audit=translate_segments(source,model)
                translations.append({"id":item["id"],"human_source":item["text"],"parallel_reference":en[item["id"]],"output":output,"audit":audit})
            report["translation_from_human_transcripts"]=translations
    report["metrics"]=measure.result()
    report["metrics"]["sampling_scope"]="GPU/RSS/CPU samples only during translation model requests; wall time includes ASR. Not a corpus ASR performance measurement."
    measure.close()
    (args.output/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({lang:report[lang] for lang in ("el","en")}),flush=True)


if __name__=="__main__": main()
