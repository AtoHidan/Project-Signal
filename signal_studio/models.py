"""Explicit, pinned model acquisition; inference never downloads implicitly."""
import hashlib
import json
from pathlib import Path
import urllib.request

CATALOG = {
    "large-v3": {"repo":"ggerganov/whisper.cpp","mb":1082,"ram":"~2.5 GB CPU / ~2.5 GB VRAM","license":"MIT"},
    "tiny": {"repo": "Systran/faster-whisper-tiny", "mb": 76, "ram": "~0.5 GB", "license": "MIT"},
    "base": {"repo": "Systran/faster-whisper-base", "mb": 145, "ram": "~0.7 GB", "license": "MIT"},
    "small": {"repo": "Systran/faster-whisper-small", "mb": 485, "ram": "~1.5 GB", "license": "MIT"},
}


def installed(root, name):
    folder = Path(root) / name
    if name=="large-v3":
        return (folder/"verified.json").is_file() and (folder/"ggml-large-v3-q5_0.bin").is_file()
    return (folder / "verified.json").is_file() and all((folder / f).is_file() for f in ("model.bin", "config.json", "tokenizer.json"))


def download(root, name, progress=lambda message: None, cancelled=lambda: False):
    if name=="large-v3":
        from .artifacts import install_model,install_runtime
        install_runtime(root,"whisper-cpu",progress,cancelled)
        install_bundled_runtime(root,"whisper-vulkan")
        return install_model(root,name,progress,cancelled)
    from .media import ensure_space
    model = CATALOG[name]
    folder = Path(root) / name
    ensure_space(folder, model["mb"] * 1024**2 * 2, 1)
    request = urllib.request.Request(f"https://huggingface.co/api/models/{model['repo']}?blobs=true", headers={"User-Agent": "SIGNAL/0.1"})
    with urllib.request.urlopen(request, timeout=30) as response:
        manifest = json.load(response)
    revision = manifest["sha"]
    files = [f for f in manifest["siblings"] if f["rfilename"] in {
        "model.bin", "config.json", "tokenizer.json", "vocabulary.json", "vocabulary.txt", "preprocessor_config.json"}]
    verified = {}
    for entry in files:
        if cancelled():
            raise RuntimeError("Download cancelled; partial files can be replaced on retry.")
        name_file = entry["rfilename"]
        target = folder / name_file
        partial = target.with_suffix(target.suffix + ".download")
        digest = hashlib.sha256()
        url = f"https://huggingface.co/{model['repo']}/resolve/{revision}/{name_file}"
        with urllib.request.urlopen(url, timeout=60) as response, open(partial, "wb") as stream:
            total = int(response.headers.get("Content-Length", 0))
            done = 0
            while block := response.read(1024 * 1024):
                if cancelled():
                    raise RuntimeError("Download cancelled.")
                stream.write(block)
                digest.update(block)
                done += len(block)
                progress(f"{name_file}: {done / 1024**2:.1f} MB" + (f" / {total / 1024**2:.1f} MB" if total else ""))
        expected = entry.get("lfs", {}).get("sha256")
        if expected and digest.hexdigest() != expected:
            partial.unlink(missing_ok=True)
            raise RuntimeError(f"SHA-256 mismatch for {name_file}")
        partial.replace(target)
        verified[name_file] = {"sha256": digest.hexdigest(), "upstream_verified": bool(expected)}
    (folder / "verified.json").write_text(json.dumps({"revision": revision, "repo": model["repo"], "files": verified}, indent=2), encoding="utf-8")
    return folder


def verify(root, name):
    folder = Path(root) / name
    manifest = json.loads((folder / "verified.json").read_text(encoding="utf-8"))
    for name_file, info in manifest["files"].items():
        digest = hashlib.sha256()
        with open(folder / name_file, "rb") as stream:
            while block := stream.read(1024 * 1024):
                digest.update(block)
        if digest.hexdigest() != info["sha256"]:
            raise RuntimeError(f"Model integrity check failed: {name_file}. Download again.")
    return True


def install_bundled_runtime(root,name):
    """Copy replaceable application-local runtime files; never install drivers/services."""
    import shutil
    import sys
    base=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent.parent))
    source=base/"runtimes"/name
    if not (source/"verified.json").is_file(): return False
    verify(source.parent,name)
    destination=Path(root)/name
    if source.resolve()!=destination.resolve():
        shutil.copytree(source,destination,dirs_exist_ok=True)
    verify(root,name)
    return True
