"""Pinned optional inference artifacts; streamed, resumable, hash-checked downloads."""
import hashlib
import json
from pathlib import Path
import time
import urllib.request
import zipfile

QWEN_REV="1cd86afb9a95c410a6038ab3b40d8b578c892266"
WHISPER_REV="5359861c739e955e79d9a303bcbc70fb988958b1"
ARTIFACTS={
    "qwen3vl8": {"repo":"Qwen/Qwen3-VL-8B-Instruct-GGUF","revision":"f982a07559d4a2f6c8744d840bf6fccab30eea96","license":"Apache-2.0","files":{
        "Qwen3VL-8B-Instruct-Q4_K_M.gguf":("67d1659bfe71b89d50b45a4ad1a9e5b997e5bb16ce5da66a6a6167abd569e9e2",5027784800),
        "mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf":("c6ba85508d82f42590e6eb77d5340369ab6fecf107a7561d809523d8aa5f3bfd",752289728)}},
    "parakeet": {"repo":"ggml-org/parakeet-GGUF","revision":"35156454d1a39de06863303dd209fd2bed6ee079",
        "license":"CC-BY-4.0; original model NVIDIA Corporation; conversion ggml-org","files":{
        "ggml-parakeet-tdt-0.6b-v3-f16.bin":("833bffc9513b2cae867ee9e51633cfd11e4d51aaa5597c8ac02159385a2b426f",1255897319)}},
    "qwen3vl": {"repo":"Qwen/Qwen3-VL-4B-Instruct-GGUF","revision":QWEN_REV,"license":"Apache-2.0","files":{
        "Qwen3VL-4B-Instruct-Q4_K_M.gguf":("66358cb18bb6b3b1b6675aa412c7a88ef01d228f481184d13668e5201c730a0a",2497281664),
        "mmproj-Qwen3VL-4B-Instruct-Q8_0.gguf":("30ba2c7dd3127a4561b6cba9d13d0f711c91bdb38742e2f56d73c8cb596bd06d",453974304)}},
    "large-v3": {"repo":"ggerganov/whisper.cpp","revision":WHISPER_REV,"license":"MIT; upstream Whisper license retained","files":{
        "ggml-large-v3-q5_0.bin":("d75795ecff3f83b5faa89d1900604ad8c780abd5739fae406de19f23ecd98ad1",1081140203)}},
}
RUNTIMES={
    "llama-cpu":("ggml-org/llama.cpp","b12777","llama-b12777-bin-win-cpu-x64.zip","e00a9d36b67edec629ed2649e6cf34f3ebcc46aeafc65377e2b85ddb60a8e75d",25287909),
    "llama-vulkan":("ggml-org/llama.cpp","b12777","llama-b12777-bin-win-vulkan-x64.zip","0c9cdbb1304c413cc1b28103b62de21cfb9291cdae60bc1a2a859e806ae6fac1",39159783),
    "whisper-cpu":("ggml-org/whisper.cpp","b5907","whisper-bin-x64.zip","ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b",9168428),
}


def sha256(path):
    with open(path,"rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def fetch(url,target,expected,size,progress=lambda message:None,cancelled=lambda:False):
    from .media import ensure_space
    target=Path(target)
    if target.is_file() and target.stat().st_size==size and sha256(target)==expected:
        return target
    ensure_space(target.parent,size,4)
    partial=target.with_suffix(target.suffix+".download")
    for attempt in range(4):
        try:
            done=partial.stat().st_size if partial.exists() else 0
            headers={"User-Agent":"SIGNAL/0.3"}
            if done: headers["Range"]=f"bytes={done}-"
            request=urllib.request.Request(url,headers=headers)
            with urllib.request.urlopen(request,timeout=60) as response:
                resume=done>0 and response.status==206
                if not resume: done=0
                last=done
                with open(partial,"ab" if resume else "wb") as stream:
                    while chunk:=response.read(4*1024**2):
                        if cancelled(): raise InterruptedError("Download cancelled")
                        stream.write(chunk);done+=len(chunk)
                        if done-last>=64*1024**2:
                            progress(f"{target.name}: {done/1024**2:.0f}/{size/1024**2:.0f} MiB")
                            last=done
            if partial.stat().st_size!=size or sha256(partial)!=expected:
                partial.unlink(missing_ok=True)
                raise ValueError("Artifact size/SHA-256 mismatch: "+target.name)
            partial.replace(target)
            progress(target.name+": verified")
            return target
        except InterruptedError:
            raise
        except Exception:
            if attempt==3: raise
            time.sleep(min(10,2**attempt))


def install_model(root,name,progress=print,cancelled=lambda:False):
    spec=ARTIFACTS[name];folder=Path(root)/name
    for file,(sha,size) in spec["files"].items():
        fetch(f"https://huggingface.co/{spec['repo']}/resolve/{spec['revision']}/{file}",folder/file,sha,size,progress,cancelled)
    manifest={**{k:v for k,v in spec.items() if k!="files"},"files":{file:{"sha256":info[0],"upstream_verified":True} for file,info in spec["files"].items()}}
    (folder/"verified.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return folder


def install_runtime(root,name,progress=print,cancelled=lambda:False):
    repo,tag,asset,sha,size=RUNTIMES[name]
    folder=Path(root)/name
    if (folder/"verified.json").is_file():
        manifest=json.loads((folder/"verified.json").read_text())
        if manifest.get("files") and manifest.get("archive_sha256")==sha and all((folder/file).is_file() and sha256(folder/file)==info["sha256"] for file,info in manifest["files"].items()):
            return folder
    archive=fetch(f"https://github.com/{repo}/releases/download/{tag}/{asset}",Path(root)/(name+".zip"),sha,size,progress,cancelled)
    folder.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as zipped:
        for item in zipped.infolist():
            if not (folder/item.filename).resolve().is_relative_to(folder.resolve()):
                raise ValueError("Unsafe runtime archive entry")
        zipped.extractall(folder)
    files={str(p.relative_to(folder)).replace("\\","/"):{"sha256":sha256(p)} for p in folder.rglob("*") if p.is_file() and p.name!="verified.json"}
    (folder/"verified.json").write_text(json.dumps({"tag":tag,"repo":repo,"archive_sha256":sha,"files":files},indent=2),encoding="utf-8")
    return folder
