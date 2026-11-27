"""Versioned, reproducible stage keys. Changes in settings/model artifacts invalidate work."""
import hashlib
import json
from pathlib import Path

PIPELINE_VERSION="0.6.0-1"


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def model_identity(root,name):
    folder=Path(root)/name
    manifest=folder/"verified.json"
    result={"name":name,"manifest":manifest.read_text(encoding="utf-8") if manifest.exists() else "not-installed"}
    if folder.exists():
        result["artifacts"]=[(str(p.relative_to(folder)),p.stat().st_size,p.stat().st_mtime_ns) for p in sorted(folder.glob("*")) if p.suffix in {".bin",".gguf",".json"}]
    return result


def run_key(fingerprint,options,models_root,context=None):
    config={k:v for k,v in options.items() if not k.startswith("_") or k in {"_revision_clip_id","_revision_request","_revision_plan","_learned_principles","_format_variant"}}
    models=[model_identity(models_root,config.get("model","small"))]
    if config.get("features",{}).get("semantic_vision"):
        models.append(model_identity(models_root,config.get("vision_model","vision")))
    if config.get("translation") or any(config.get("features",{}).get(f) for f in ("context_evaluation","ai_titles","ai_descriptions")):
        models.append(model_identity(models_root,config.get("reasoning_model","writer")))
    for runtime in ("whisper-cpu","whisper-vulkan","llama-cpu","llama-vulkan"):
        models.append(model_identity(models_root,runtime))
    return digest({"pipeline":PIPELINE_VERSION,"source":fingerprint,"context":context,"settings":config,"models":models})


def load(path,key):
    path=Path(path)
    if not path.is_file(): return None
    try:
        data=json.loads(path.read_text(encoding="utf-8"))
        return data["value"] if data.get("key")==key else None
    except (OSError,ValueError,KeyError):
        return None


def save(path,key,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"key":key,"value":value},ensure_ascii=False),encoding="utf-8")
    temporary.replace(path)
