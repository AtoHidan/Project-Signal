"""Compare decoded edited audio to the corresponding source, with bounded sampling."""
import subprocess
import numpy as np
from .media import ffmpeg


def samples(path,start,duration,rate=16000,audio_track=0):
    result=subprocess.run([ffmpeg(),'-nostdin','-v','error','-threads','2','-ss',str(max(0,start)),
        '-i',str(path),'-t',str(duration),'-map',f'0:a:{audio_track}','-vn','-ac','1','-ar',str(rate),'-f','f32le','pipe:1'],
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=40,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:raise ValueError(result.stderr.decode(errors='replace')[-1000:])
    audio=np.frombuffer(result.stdout,dtype='<f4').astype('float64')
    if not len(audio) or not np.isfinite(audio).all():raise ValueError('Invalid or empty decoded audio')
    return audio


def compare(source,output,plan,options,control=None):
    records=[];cursor=0;spans=plan['spans']
    indexes=set(np.linspace(0,len(spans)-1,min(12,len(spans)),dtype=int).tolist())
    for index,span in enumerate(spans):
        duration=(span['end']-span['start'])/span['speed']
        if index in indexes and span['speed']==1 and duration>1:
            if control:control.gate()
            offset=min(1,duration/4);length=min(3,duration-offset-.1)
            x=samples(source,span['start']+offset,length,audio_track=options.get('audio_track',0));y=samples(output,cursor+offset,length)
            n=1<<(len(x)+len(y)-2).bit_length()
            c=np.fft.irfft(np.fft.rfft(y,n)*np.conj(np.fft.rfft(x,n)),n)
            lags=np.arange(-2400,2401);lag=int(lags[np.argmax(c[lags%n])])
            a=x[max(0,-lag):min(len(x),len(y)-lag)];b=y[max(0,lag):min(len(y),len(x)+lag)]
            rms=lambda z:float(20*np.log10(max(np.sqrt(np.mean(z*z)),1e-12)))
            xr,yr=rms(a),rms(b);corr=float(np.corrcoef(a,b)[0,1]) if np.std(a)>1e-10 and np.std(b)>1e-10 else None
            item={'source_seconds':round(span['start']+offset,3),'output_seconds':round(cursor+offset,3),
                'source_rms_dbfs':round(xr,3),'output_rms_dbfs':round(yr,3),'gain_db':round(yr-xr,3),
                'lag_ms':round(lag/16,3),'correlation':round(corr,5) if corr is not None else None,
                'analysis_resampler_over_range_fraction':float(np.mean(abs(y)>=1))}
            records.append(item)
            original=options.get('audio_mode','Original')=='Original' and not options.get('online_assets')
            if original and xr>-85 and yr-xr>4:raise ValueError('Original audio was unexpectedly amplified: '+str(item))
            if original and xr>-65 and corr is not None and corr<.85:raise ValueError('Original audio differs from the selected source: '+str(item))
            if abs(lag)>=2395:raise ValueError('Audio alignment exceeds the validation window')
        cursor+=span.get('output_duration',duration+span.get('freeze',0))
    return {'method':'Decoded mono waveform correlation; source-aligned selected spans, 16 kHz analysis only',
        'samples':records,'limitations':'Sampled checks; stereo format and full-stream invalid samples checked separately. Intentional timing/effects excluded from identity checks.'}
