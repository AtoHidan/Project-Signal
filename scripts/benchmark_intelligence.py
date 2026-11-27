"""Compare local CPU/Vulkan text and ordered-frame reasoning on authorized footage."""
import argparse
import base64
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from signal_studio.hardware import Measurement
from signal_studio.intelligence import LocalModel
from signal_studio.media import ffmpeg,run
from signal_studio.translation import translate_segments


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("source",type=Path);parser.add_argument("output",type=Path)
    parser.add_argument("--pack",default="qwen3vl");parser.add_argument("--backend",default="Vulkan")
    parser.add_argument("--root",type=Path,default=Path("validation/models"))
    parser.add_argument("--reference",type=Path,default=Path("validation/v03-private/reference.json"))
    parser.add_argument("--text-only",action="store_true")
    parser.add_argument("--context",type=int,default=8192)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    reference=json.loads(args.reference.read_text(encoding="utf-8"))["segments"]
    assert any(any("\u0370"<=c<="\u03ff" for c in s["text"]) for s in reference),"Greek reference corrupted before inference"
    measure=Measurement();model=LocalModel(args.root,args.pack,measure,4,backend=args.backend,context=args.context,vision=not args.text_only)
    report={"model":args.pack,"backend_requested":args.backend,"reference_source":"human source transcript; isolates translator quality"}
    try:
        with model:
            result,audit=translate_segments(reference,model)
            report.update(translation=result,translation_audit=audit)
            if not args.text_only:
                content=[{"type":"text","text":"Inspect these ordered frames of one gameplay recording. Report only observable action and readable HUD text. Describe the sequence, continuity and possible payoff, distinguishing uncertainty. Do not guess the game title, kills, death, victory, humor or dialogue. Include approximate normalized 0..1000 boxes for the central player/action and HUD regions. State any desktop/window borders. Give concrete visual evidence per timestamp and a factual short English title. No invented outcomes."}]
                for index,stamp in enumerate((1.5,4.8,7.8,10.5)):
                    frame=args.output/f"frame-{index}.jpg"
                    run([ffmpeg(),"-y","-loglevel","error","-ss",str(stamp),"-i",args.source,"-frames:v","1","-vf","scale=1008:-2","-update","1",frame])
                    content.extend([{"type":"text","text":f"Frame {index+1} at {stamp} seconds:"},
                                    {"type":"image_url","image_url":{"url":"data:image/jpeg;base64,"+base64.b64encode(frame.read_bytes()).decode()}}])
                report["vision"]=model.request([{"role":"user","content":content}],max_tokens=900)
        report["metrics"]=measure.result()
        (args.output/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps(report,ensure_ascii=True)[:7500])
    finally:
        (args.output/"runtime.log").write_text(model.runtime_log,encoding="utf-8")
        measure.close()


if __name__=="__main__": main()
