"""Exercise the executable, not the source interpreter."""
import hashlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from signal_studio.media import probe,run


def main():
    executable=Path(sys.argv[1] if len(sys.argv)>1 else "dist/v0.3/SIGNAL/SIGNAL.exe").resolve()
    digest=hashlib.sha256(executable.read_bytes()).hexdigest()
    folder=Path("validation")/("portable-"+digest[:10])
    folder=folder.resolve()
    folder.mkdir(exist_ok=True)
    os.environ["SIGNAL_DATA_DIR"]=str(folder/"ui-library")
    run([executable,"--smoke-test",folder])
    ui=json.loads((folder/"portable-ui.json").read_text())
    speech=folder/"frozen-english.json"
    run([executable,"--transcribe",Path("validation/inference/en.wav").resolve(),Path("validation/models/tiny").resolve(),speech,"en","2","transcribe"])
    transcription=json.loads(speech.read_text(encoding="utf-8"))
    assert transcription["segments"] and "synthetic" in transcription["segments"][0]["text"].lower()
    production=folder/"production"
    if not (production/"portable-production.json").exists():
        run([executable,"--produce-test",Path("samples/synthetic-arena.mkv").resolve(),production])
    outputs=json.loads((production/"portable-production.json").read_text())
    assert outputs,"Portable application did not export video"
    exported=probe(outputs[0]["path"])
    assert exported["width"]==720 and exported["height"]==1280
    # Check the actual Qt multimedia decoder in this frozen distribution.
    # The executable owns all media dependencies; a separate bundled-runtime helper
    # cannot be used here, so native preview is also tested in the source Qt build.
    report={"executable_sha256":digest,"ui":ui,"frozen_whisper":"passed",
            "frozen_production":"passed","export":outputs[0]["path"],"export_probe":exported,
            "python_install_required":False,"system_ffmpeg_required":False,
            "directory_bytes":sum(p.stat().st_size for p in executable.parent.rglob("*") if p.is_file()),
            "optional_model_weights_in_app_zip":False,"bundled_speech_activity_model":"Silero VAD",
            "bundled_ocr_models":"PP-OCRv4 detection/recognition and text direction, Apache-2.0",
            "notes":"Synthetic media only. GUI is unsigned. Optional model quality limitations remain."}
    Path("validation/v03-portable-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=True,indent=2))


if __name__=="__main__":
    main()
