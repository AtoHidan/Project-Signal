"""Install the user-approved v0.3 comparison pack locally, without installers."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from signal_studio.artifacts import install_model,install_runtime
from signal_studio.media import ensure_space


if __name__=="__main__":
    root=Path(sys.argv[1] if len(sys.argv)>1 else "validation/models")
    ensure_space(root,10*1024**3,8)
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures=[pool.submit(fn,root,name,lambda message:print(message,flush=True)) for fn,name in
                 [(install_model,"qwen3vl"),(install_model,"large-v3"),(install_runtime,"llama-vulkan"),(install_runtime,"whisper-cpu")]]
        for future in as_completed(futures): print("Installed:",future.result(),flush=True)
