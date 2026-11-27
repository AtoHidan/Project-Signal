import importlib.metadata
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from signal_studio.media import ffmpeg,run


def main():
    destination=Path(sys.argv[1] if len(sys.argv)>1 else "dist/v0.3/SIGNAL/licenses")
    destination.mkdir(parents=True,exist_ok=True)
    inventory=[]
    excluded={"pip","setuptools","wheel","pytest","pyinstaller","pyinstaller-hooks-contrib","opencv-python-headless","pyside6-webengine","pyside6-pdf","pyside6"}
    for distribution in importlib.metadata.distributions():
        name=distribution.metadata["Name"]
        if name.lower() in excluded:
            continue
        inventory.append({"name":name,"version":distribution.version,
                          "license":distribution.metadata.get("License-Expression") or distribution.metadata.get("License"),
                          "urls":distribution.metadata.get_all("Project-URL")})
        for file in distribution.files or []:
            path=Path(str(file))
            if any(token in path.name.lower() for token in ("license","copying","copyright","notice")) and path.suffix.lower() in {"",".txt",".md",".rst"}:
                source=distribution.locate_file(file)
                if source.is_file() and source.stat().st_size<2*1024**2:
                    folder=destination/name
                    folder.mkdir(exist_ok=True)
                    # Keep notices with distinct locations; avoid unsafe archive paths.
                    safe="_".join(p for p in path.parts if p not in {"..","."})
                    (folder/safe).write_bytes(source.read_bytes())
    (destination/"inventory.json").write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding="utf-8")
    (destination/"ffmpeg-build.txt").write_text(run([ffmpeg(),"-version"]),encoding="utf-8")


if __name__=="__main__":
    main()
