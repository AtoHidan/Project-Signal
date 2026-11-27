"""Local-only research comparison. Never opens the production translation gate.

Inputs are private WAV, ASR JSON and optional human reference cue JSON. Reports
stay in the explicitly supplied output folder and must not enter public bundles.
"""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from signal_studio import intelligence, translation
from signal_studio.media import run


class Control:
    def __init__(self):
        self.peak=0

    def gate(self,process=None):
        import psutil
        current=psutil.Process()
        memory=0
        for child in [current,*current.children(recursive=True)]:
            try: memory+=child.memory_info().rss
            except psutil.Error: pass
        self.peak=max(memory,self.peak)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio",type=Path)
    parser.add_argument("asr",type=Path)
    parser.add_argument("models",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--speech-model",default="small")
    parser.add_argument("--text-model",default="writer")
    parser.add_argument("--language",default="auto",choices=["auto","el","en","mixed"])
    parser.add_argument("--reference",type=Path)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    original=json.loads(args.asr.read_text(encoding="utf-8"))["segments"]
    report={"release_enabled":False,"language_mode":args.language,"review_status":"FAILED: insufficient real-world coverage; human meaning review required",
            "native_large_v3":"Not tested: model unavailable; download approval required",
            "coverage_missing":["multiple real Greek speakers","mixed-language conversations","English-only preservation on real audio",
                                "humor/slang/profanity","gaming vocabulary/names","silence/overlap/noisy unclear speech"],"methods":{}}
    control=Control();started=time.monotonic()
    native_file=args.output/"native.json"
    if "turbo" not in args.speech_model and (args.models/args.speech_model).is_dir():
        run([sys.executable,"-m","signal_studio.transcribe",str(args.audio),str(args.models/args.speech_model),
             str(native_file),args.language,"2","translate"],control)
        native=json.loads(native_file.read_text(encoding="utf-8"))["segments"]
        aligned,audit=translation.align_native(original,native)
        report["methods"]["native"]={"model":args.speech_model,"raw":native,"aligned":aligned,"audit":audit,
                "wall_seconds":round(time.monotonic()-started,2),"peak_process_tree_mb":round(control.peak/1024**2,1)}
    if intelligence.installed(args.models,args.text_model):
        control=Control();started=time.monotonic()
        with intelligence.LocalModel(args.models,args.text_model,control,2) as model:
            result,audit=translation.translate_segments(original,model)
            separate={"model":args.text_model,"cues":result,"audit":audit}
            if args.reference:
                reference=json.loads(args.reference.read_text(encoding="utf-8"))["segments"]
                isolated,isolated_audit=translation.translate_segments(reference,model)
                separate["human_reference_diagnostic"]={"cues":isolated,"audit":isolated_audit,
                    "note":"Uses human source text to isolate translator behavior; not an end-to-end ASR success."}
        separate.update(wall_seconds=round(time.monotonic()-started,2),peak_process_tree_mb=round(control.peak/1024**2,1))
        report["methods"]["separate"]=separate
    (args.output/"comparison.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"release_enabled":False,"methods":list(report["methods"]),"report":str(args.output/"comparison.json")}))


if __name__=="__main__": main()
