"""Measure pinned whisper.cpp on local speech; source audio is never modified."""
import argparse
import json
from pathlib import Path
import sys
import wave
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from signal_studio.hardware import Measurement
from signal_studio.media import run


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("audio",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--root",type=Path,default=Path("validation/models"))
    parser.add_argument("--runtime",default="whisper-cpu")
    parser.add_argument("--language",default="auto")
    parser.add_argument("--task",choices=["transcribe","translate"],default="transcribe")
    parser.add_argument("--threads",default=8,type=int)
    parser.add_argument("--vad",action="store_true")
    parser.add_argument("--model-file",type=Path)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    with wave.open(str(args.audio),"rb") as stream:
        rate=stream.getframerate();frames=stream.readframes(stream.getnframes())
    if rate!=16000: raise ValueError("Expected mono PCM16 16k WAV")
    regions=[{"start":0,"end":len(frames)//2}]
    if args.vad:
        import numpy as np
        from faster_whisper.vad import get_speech_timestamps,VadOptions
        regions=get_speech_timestamps(np.frombuffer(frames,dtype="<i2").astype(np.float32)/32768,
                    VadOptions(min_silence_duration_ms=400,speech_pad_ms=350),sampling_rate=rate)
    control=Measurement();outputs=[]
    try:
        for index,region in enumerate(regions):
            audio=args.output/f"speech-{index}.wav"
            with wave.open(str(audio),"wb") as stream:
                stream.setnchannels(1);stream.setsampwidth(2);stream.setframerate(rate)
                stream.writeframes(frames[region["start"]*2:region["end"]*2])
            cli=next((args.root/args.runtime).rglob("whisper-cli.exe"))
            target=(args.output/f"result-{index}").resolve()
            model=args.model_file or args.root/"large-v3/ggml-large-v3-q5_0.bin"
            command=[cli.resolve(),"-m",model.resolve(),"-f",audio.resolve(),
                     "-t",str(args.threads),"-l",args.language,"-ojf","-of",target,"-sns","-bs","5"]
            if args.runtime=="whisper-cpu": command.append("-ng")
            if args.task=="translate": command.append("-tr")
            run(command,control,log_path=args.output/f"runtime-{index}.log")
            result=json.loads(target.with_suffix(".json").read_text(encoding="utf-8"))
            outputs.append({"source_start":region["start"]/rate,"source_end":region["end"]/rate,"result":result})
        report={"task":args.task,"language":args.language,"runtime":args.runtime,"model":str(model),"vad":args.vad,"outputs":outputs,"metrics":control.result()}
        (args.output/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps({"speech_regions":len(regions),"metrics":report["metrics"],"texts":[s["text"] for o in outputs for s in o["result"]["transcription"]]},ensure_ascii=True))
    finally: control.close()


if __name__=="__main__": main()
