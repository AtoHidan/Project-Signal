"""Audio treatment is opt-in. Original mode never applies automatic gain."""


def treatment(options):
    mode=options.get('audio_mode','Original')
    if mode=='Original':return 'anull'
    if mode=='Balanced':return 'acompressor=threshold=0.25:ratio=1.5:attack=20:release=250:makeup=1,alimiter=limit=0.95:level=0:latency=1'
    filters=[]
    if options.get('noise_reduction'):filters.append('afftdn=nf=-25')
    gain=options.get('audio_gain_db',0)
    if gain:filters.append(f'volume={gain}dB')
    if gain>0:filters.append('alimiter=limit=0.95:level=0:latency=1')
    return ','.join(filters) or 'anull'


def span_filters(start,end,speed,index,count,freeze=0):
    filters=[f'atrim=start={start}:end={end}','asetpts=PTS-STARTPTS']
    if speed!=1:filters.append(f'atempo={speed}')
    seconds=(end-start)/speed
    if index>0:filters.append('afade=t=in:d=0.002')
    if index<count-1:filters.append(f'afade=t=out:st={max(0,seconds-0.002)}:d=0.002')
    # Freeze is handled by render.py via output_duration (set in align_frames),
    # which already includes freeze duration. Do not apply freeze here to avoid
    // double-padding audio.
    return ','.join(filters)
