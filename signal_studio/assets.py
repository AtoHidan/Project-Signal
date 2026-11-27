"""Optional, bounded Wikimedia Commons audio discovery with explicit free rights.

No private dialogue is used in queries. Other providers are not scraped. API
metadata is retained as provenance; public availability alone is insufficient.
"""
import hashlib
import html
import json
from pathlib import Path
import re
import urllib.parse
import urllib.request


def request_json(query):
    url='https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode(query)
    request=urllib.request.Request(url,headers={'User-Agent':'SIGNAL/0.4 local creative studio (optional Commons audio search)'})
    with urllib.request.urlopen(request,timeout=15) as response:
        return json.loads(response.read(1024*1024))


def discover(folder, mode, control):
    query='instrumental ambient music filetype:audio' if mode=='Montage' else 'short drum sound filetype:audio'
    data=request_json({'action':'query','format':'json','generator':'search','gsrsearch':query,
                       'gsrnamespace':6,'gsrlimit':6,'prop':'imageinfo','iiprop':'url|mime|size|extmetadata'})
    for page in data.get('query',{}).get('pages',{}).values():
        control.gate()
        info=(page.get('imageinfo') or [{}])[0]
        metadata=info.get('extmetadata',{})
        clean=lambda name:html.unescape(re.sub('<[^>]*>','',metadata.get(name,{}).get('value','')))
        license=clean('LicenseShortName')
        if license.casefold() not in {'cc0','cc0 1.0','public domain','pd'}:continue
        if info.get('size',0)>20*1024*1024 or not info.get('mime','').startswith('audio/'):continue
        url=info.get('url','')
        if urllib.parse.urlparse(url).hostname!='upload.wikimedia.org' or not url.startswith('https://'):continue
        suffix=Path(urllib.parse.urlparse(url).path).suffix.lower()
        if suffix not in {'.ogg','.oga','.wav','.mp3','.flac'}:continue
        folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
        target=folder/('asset-'+hashlib.sha256(url.encode()).hexdigest()[:16]+suffix)
        request=urllib.request.Request(url,headers={'User-Agent':'SIGNAL/0.4'})
        with urllib.request.urlopen(request,timeout=20) as response:
            if urllib.parse.urlparse(response.url).hostname!='upload.wikimedia.org':raise ValueError('Unexpected media redirect.')
            payload=response.read(20*1024*1024+1)
        if len(payload)>20*1024*1024:raise ValueError('Creative audio exceeds the temporary download limit.')
        target.write_bytes(payload)
        from .media import probe
        # PyAV's general media probe expects video; inspect audio duration directly.
        import av
        with av.open(str(target)) as container:
            if not container.streams.audio:target.unlink();continue
            duration=(container.duration or 0)/av.time_base
        if not 0.1<duration<=300:target.unlink();continue
        return target,{'provider':'Wikimedia Commons','query':query,'source':info.get('descriptionurl',''),
            'media_url':url,'license':license,'license_url':clean('LicenseUrl'),'author':clean('Artist'),
            'title':page['title'],'sha256':hashlib.sha256(payload).hexdigest(),'duration':duration}
    return None,{'provider':'Wikimedia Commons','query':query,'result':'No suitable verified CC0/public-domain audio found; original audio retained.'}
