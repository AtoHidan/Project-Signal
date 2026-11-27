"""Temporary authorized direct-video retrieval. No cookies, extraction or access bypass."""
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse
import urllib.request
import uuid
from .media import ensure_space


@contextmanager
def temporary_source(store,row,control):
    if row['kind']!='Authorized direct video':yield Path(row['source']);return
    url=row['source'];parsed=urlparse(url)
    if parsed.scheme!='https' or Path(parsed.path).suffix.lower() not in {'.mp4','.mov','.webm','.mkv'}:
        raise ValueError('Only authorized direct HTTPS video files are supported. Other links remain notes-only references.')
    folder=store.root/'learning'/str(row['id']);folder.mkdir(parents=True,exist_ok=True)
    path=folder/('temporary-authorized-'+uuid.uuid4().hex+Path(parsed.path).suffix.lower())
    reserve=store.settings()['reserve_gb']
    try:
        request=urllib.request.Request(url,headers={'User-Agent':'SIGNAL/0.6'})
        with urllib.request.urlopen(request,timeout=30) as response,path.open('wb') as output:
            if urlparse(response.geturl()).scheme!='https':raise ValueError('Reference redirect must remain HTTPS')
            size=int(response.headers.get('Content-Length','0'));ensure_space(folder,size,reserve)
            while chunk:=response.read(1024*1024):
                control.gate();ensure_space(folder,len(chunk),reserve);output.write(chunk)
        yield path
    finally:path.unlink(missing_ok=True)
