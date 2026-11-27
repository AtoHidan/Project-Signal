"""Remove proved duplicate/unused packaging files, never optional AI weights."""
import hashlib
import json
from pathlib import Path
import sys


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    root=Path(sys.argv[1]).resolve();internal=root/'_internal';runtime=internal/'runtimes/whisper-vulkan'
    assert root.name=='SIGNAL' and internal.is_dir() and runtime.is_dir()
    removed=[]
    # CLI workers load their DLLs beside their own executable. PyInstaller also
    # collects these as top-level PE dependencies, despite no Python use of them.
    for name in ('ggml-vulkan.dll','ggml-base.dll','ggml-cpu.dll','ggml.dll','whisper.dll','parakeet.dll'):
        duplicate=internal/name;canonical=runtime/name
        if duplicate.is_file() and canonical.is_file() and sha(duplicate)==sha(canonical):
            removed.append({'file':str(duplicate.relative_to(root)),'bytes':duplicate.stat().st_size,'reason':'Identical worker-local DLL retained'})
            duplicate.unlink()
    # OpenCV is used for image-based OCR. Media I/O uses the shared FFmpeg / PyAV
    # stack; cv2.VideoCapture/VideoWriter are never used by SIGNAL or RapidOCR.
    for path in (internal/'cv2').glob('opencv_videoio_ffmpeg*.dll'):
        removed.append({'file':str(path.relative_to(root)),'bytes':path.stat().st_size,'reason':'Unused OpenCV video backend; image OCR retained'})
        path.unlink()
    report={'removed':removed,'bytes_removed':sum(p['bytes'] for p in removed),
            'verification_required':['Frozen OCR image inference','Frozen Whisper CLI inference','Qt player and capture']}
    (root/'licenses/packaging-optimization.json').parent.mkdir(exist_ok=True)
    (root/'licenses/packaging-optimization.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
