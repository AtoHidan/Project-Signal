"""Package verified deliverables without copying models, recordings, or environments."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile


def archive(path, entries):
    with zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as output:
        for source,name in entries:
            output.write(source,str(name).replace("\\","/"))
    with zipfile.ZipFile(path) as checked:
        bad=checked.testzip()
        if bad:
            raise RuntimeError(f"Archive CRC check failed: {bad}")
    digest=hashlib.sha256()
    with open(path,"rb") as stream:
        while block:=stream.read(4*1024*1024):
            digest.update(block)
    return {"file":str(path),"bytes":path.stat().st_size,"sha256":digest.hexdigest(),"crc":"passed"}


def main():
    root=Path(__file__).resolve().parents[1]
    release=root/"releases"
    release.mkdir(exist_ok=True)
    sys.path.insert(0,str(root))
    from signal_studio import __version__
    series='v'+'.'.join(__version__.split('.')[:2])
    application=root/"dist"/series/"SIGNAL"
    portable=archive(release/f"SIGNAL-{__version__}-windows-x64.zip",[(p,Path("SIGNAL")/p.relative_to(application)) for p in application.rglob("*") if p.is_file()])
    sources=[]
    for folder in ("signal_studio","scripts","tests","docs",".github"):
        for p in (root/folder).rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix!=".pyc":
                sources.append((p,Path("SIGNAL-source")/p.relative_to(root)))
    for p in root.iterdir():
        if p.is_file() and (p.suffix in {".md",".ps1",".cmd",".txt"} or p.name in {"LICENSE","launch.py",".gitignore"}):
            sources.append((p,Path("SIGNAL-source")/p.name))
    # Rebuildable portable source package: optional large weights stay excluded.
    # The small MIT runtime, notices and hashes also work without an installed SDK.
    for p in (application/"_internal/runtimes/whisper-vulkan").rglob("*"):
        if p.is_file():
            sources.append((p,Path("SIGNAL-source/runtimes/whisper-vulkan")/p.relative_to(application/"_internal/runtimes/whisper-vulkan")))
    for p in (application/"validation").glob("*"):
        if p.is_file():
            sources.append((p,Path("SIGNAL-source")/"validation"/p.name))
    source=archive(release/f"SIGNAL-{__version__}-source.zip",sources)
    report={"portable":portable,"source":source,"private_recordings_in_archives":False,
            "optional_model_weights_in_archives":False,"bundled_speech_activity_model":"Silero VAD",
            "bundled_ocr_models":"PP-OCRv4 detection/recognition and text direction, Apache-2.0",
            "application_executable":f"dist/{series}/SIGNAL/SIGNAL.exe",
            'extracted_application_bytes':sum(p.stat().st_size for p in application.rglob('*') if p.is_file())}
    (release/('checksums-'+series.replace('.','')+'.json')).write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
