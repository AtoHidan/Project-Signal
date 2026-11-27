"""Research-only comparison from real ASR output, without a human transcript prompt."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from signal_studio.hardware import Measurement
from signal_studio.intelligence import LocalModel
from signal_studio.speech_cpp import decode_cues
from signal_studio.translation import translate_segments,align_native


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("transcript",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--native-report",type=Path);p.add_argument("--root",type=Path,default=Path("validation/models"))
    args=p.parse_args();source=json.loads(args.transcript.read_text(encoding="utf-8"))["segments"]
    measure=Measurement();report={"source":"Actual ASR output; no human reference supplied to translator"}
    try:
        with LocalModel(args.root,"qwen3vl8",measure,4,backend="Vulkan",vision=False,context=8192) as model:
            result,audit=translate_segments(source,model)
            report.update(original=source,separate=result,separate_audit=audit)
            if args.native_report:
                raw=json.loads(args.native_report.read_text(encoding="utf-8"));native=[]
                for item in raw["outputs"]:
                    native.extend(decode_cues(item["result"],item["source_start"],item["source_end"],"en"))
                result,audit=align_native(source,native,model=model)
                report.update(native_raw=native,native_filtered=result,native_audit=audit)
        report["metrics"]=measure.result()
        args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps(report,ensure_ascii=True))
    finally: measure.close()


if __name__=="__main__": main()
