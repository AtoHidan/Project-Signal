"""Persistent assisted publishing. External approval and account actions remain explicit."""
import json
from pathlib import Path
import time

UPLOADS = {'YouTube':'https://www.youtube.com/upload',
           'YouTube Shorts':'https://www.youtube.com/upload',
           'TikTok':'https://www.tiktok.com/tiktokstudio/upload',
           'Instagram Reels':'https://www.instagram.com/create/select/'}


def enqueue(store, clip_id, platform):
    from .store import fingerprint
    if platform not in UPLOADS:raise ValueError('Unsupported platform.')
    clip=store.rows('SELECT * FROM clips WHERE id=? AND hidden=0',(clip_id,))[0]
    if not Path(clip['path']).is_file():raise ValueError('Finished video is missing.')
    if clip['state']!='Approved':raise ValueError('Approve this video in review before preparing publication.')
    digest=fingerprint(clip['path'])
    existing=store.rows('SELECT id,state FROM publications WHERE platform=? AND fingerprint=?',(platform,digest))
    if existing:return existing[0]['id']
    metadata={k:clip[k] for k in ('path','thumbnail','title','caption','hashtags')}
    stamp=time.time()
    return store.execute("INSERT INTO publications(clip_id,platform,state,fingerprint,metadata,created,updated) VALUES(?,?,'ready for assisted upload',?,?,?,?)",
                         (clip_id,platform,digest,json.dumps(metadata,ensure_ascii=False),stamp,stamp))


def set_state(store, identity, state, url=''):
    if state not in {'ready for assisted upload','awaiting platform confirmation','cancelled','published'}:
        raise ValueError('Unsupported publication state.')
    if state=='published':
        from urllib.parse import urlparse
        parsed=urlparse(url)
        allowed={'youtube.com','www.youtube.com','youtu.be','www.tiktok.com','tiktok.com','www.instagram.com','instagram.com'}
        if parsed.scheme!='https' or parsed.hostname not in allowed:raise ValueError('Paste the actual published HTTPS video link.')
    store.execute('UPDATE publications SET state=?,url=?,updated=? WHERE id=?',(state,url,time.time(),identity))


def packages(folder, metadata, video="clip.mp4", thumbnail="thumbnail.jpg"):
    folder = Path(folder)/"publishing"
    folder.mkdir(exist_ok=True)
    shared = {"video":"../"+video,"thumbnail":"../"+thumbnail,"requires_manual_upload":True,
              "suggested_time":None,"time_reason":"No supported timing analysis has been performed."}
    tags = metadata["hashtags"].split()
    records = {
        "tiktok": {**shared,"platform":"TikTok","caption":"\n".join(s for s in (metadata["caption"],metadata["hashtags"]) if s)},
        "youtube": {**shared,"platform":"YouTube Shorts","title":metadata["title"][:100],
                    "description":metadata["caption"],"tags":[tag.lstrip("#") for tag in tags]},
        "instagram": {**shared,"platform":"Instagram Reels","caption":"\n".join(s for s in (metadata["caption"],metadata["hashtags"]) if s)},
    }
    for name,record in records.items():
        (folder/(name+".json")).write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8")
        text = "\n\n".join(record.get(key,"") for key in ("title","caption","description") if record.get(key))
        if record.get("tags"):
            text += "\n\n"+" ".join("#"+tag for tag in record["tags"])
        (folder/(name+".txt")).write_text(text,encoding="utf-8")
    return records
