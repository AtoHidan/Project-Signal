"""Fetch one CC-BY-4.0 FLEURS sentence for developer validation, never cloud inference."""
import json
from pathlib import Path
import urllib.request


def main():
    root=Path(__file__).resolve().parents[1]
    url="https://datasets-server.huggingface.co/rows?dataset=google/fleurs&config=el_gr&split=validation&offset=0&length=1"
    with urllib.request.urlopen(url,timeout=30) as response:
        result=json.load(response)
    row=result["rows"][0]["row"]
    if row["id"]!=1560:
        raise RuntimeError("Upstream fixture changed. Review license/transcript and update validation rather than silently replacing it.")
    (root/"validation").mkdir(exist_ok=True)
    (root/"samples").mkdir(exist_ok=True)
    (root/"validation"/"greek-source.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    urllib.request.urlretrieve(row["audio"][0]["src"],root/"samples"/"greek-fleurs.wav")


if __name__=="__main__":
    main()
