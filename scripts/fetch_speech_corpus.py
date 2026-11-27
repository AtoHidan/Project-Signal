"""Public CC-BY-4.0 FLEURS human-speech validation, not private media upload."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import urllib.parse
import urllib.request

ROOT=Path(__file__).resolve().parents[1]/"validation/corpus-fleurs"


def rows(config,offset=0,length=100):
    query=urllib.parse.urlencode({"dataset":"google/fleurs","config":config,"split":"validation","offset":offset,"length":length})
    with urllib.request.urlopen("https://datasets-server.huggingface.co/rows?"+query,timeout=60) as response:
        return json.load(response)


def main():
    ROOT.mkdir(exist_ok=True)
    selected=[]
    for language,config,count in (("el","el_gr",24),("en","en_us",8)):
        path=ROOT/(config+".json")
        if not path.exists(): path.write_text(json.dumps(rows(config),ensure_ascii=False),encoding="utf-8")
        values=json.loads(path.read_text(encoding="utf-8"))["rows"][:count]
        for item in values:
            row=item["row"]
            selected.append({"language":language,"id":row["id"],"text":row.get("raw_transcription",row["transcription"]),
                             "file":f"{config}-{row['id']}.wav","audio_url":row["audio"][0]["src"],"gender":row.get("gender")})
    def fetch(item):
        path=ROOT/item["file"]
        if not path.exists():
            with urllib.request.urlopen(item["audio_url"],timeout=60) as response,open(path,"wb") as out:
                while chunk:=response.read(1024**2): out.write(chunk)
        return path.name
    with ThreadPoolExecutor(max_workers=4) as pool:
        for name in pool.map(fetch,selected): print(name,flush=True)
    (ROOT/"manifest.json").write_text(json.dumps({"source":"google/fleurs","license":"CC-BY-4.0","split":"validation",
                 "note":"Read human speech; does not establish gaming, humor or within-cue code-switch quality.","items":selected},ensure_ascii=False,indent=2),encoding="utf-8")


if __name__=="__main__": main()
