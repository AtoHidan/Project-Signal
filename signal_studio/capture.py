"""External Windows desktop capture, disk-backed replay and WASAPI audio.

No injection, hooks into games, drivers or memory inspection. Exclusive/protected
content can be unavailable. Per-application audio isolation is not implemented.
"""
from collections import deque
import csv
import json
import os
from pathlib import Path
import queue
import re
import shutil
import socket
import subprocess
import threading
import time

from .game_recognition import KNOWN_GAMES
from .game_session import SessionTracker
from .media import ffmpeg, ingest, probe, run, spawn

GAMES = KNOWN_GAMES


def active_game(extra=''):
    import psutil
    names={**GAMES,**{s.strip().lower():Path(s.strip()).stem for s in extra.split(',') if s.strip()}}
    for process in psutil.process_iter(['name']):
        name=(process.info['name'] or '').lower()
        if name in names:
            return names[name]
    return ''


def audio_devices():
    import pyaudiowpatch as pa
    with pa.PyAudio() as audio:
        return [{**audio.get_device_info_by_index(i)} for i in range(audio.get_device_count())
                if audio.get_device_info_by_index(i)['maxInputChannels']>0]


def primary_monitor():
    """Monitor enumeration order is not Windows primary-display order."""
    import ctypes
    from ctypes import wintypes
    api=ctypes.windll.user32
    api.MonitorFromPoint.argtypes=[wintypes.POINT,wintypes.DWORD];api.MonitorFromPoint.restype=wintypes.HANDLE
    return int(api.MonitorFromPoint(wintypes.POINT(0,0),1))


class AudioPipe:
    """Timestamped audio to FFmpeg over private loopback TCP. No disk WAV growth."""
    def __init__(self, microphone=False, device=-1):
        import pyaudiowpatch as pa
        self.pa=pa
        self.audio=pa.PyAudio()
        self.server=None
        try:
            if device>=0:
                info=self.audio.get_device_info_by_index(device)
            elif microphone:
                info=self.audio.get_default_input_device_info()
            else:
                info=self.audio.get_default_wasapi_loopback()
            self.rate=int(info['defaultSampleRate'])
            self.channels=min(2,int(info['maxInputChannels']))
            if self.channels<1:
                raise OSError('Selected audio device has no input channels.')
            self.name=info['name']
            self.device=int(info['index'])
            self.error=''
            self.stopping=threading.Event()
            self.server=socket.socket()
            self.server.bind(('127.0.0.1',0));self.server.listen(1);self.server.settimeout(0.5)
            self.port=self.server.getsockname()[1]
            self.thread=threading.Thread(target=self.loop,daemon=True,name='signal-audio')
            self.thread.start()
        except BaseException:
            try:
                if self.server:self.server.close()
            finally:
                self.audio.terminate()
            raise

    def loop(self):
        connection=None;container=None;transport=None;stream=None
        try:
            while not self.stopping.is_set():
                try:
                    connection,_=self.server.accept();break
                except socket.timeout:
                    pass
            if connection is None or self.stopping.is_set():
                return
            connection.settimeout(2)
            stream=self.audio.open(format=self.pa.paInt16,channels=self.channels,rate=self.rate,
                                        input=True,input_device_index=self.device,frames_per_buffer=1024)
            # Raw PCM has no start timestamp. A real timestamped NUT stream gives
            # FFmpeg the same wall-clock origin as Windows Graphics Capture.
            import av
            from fractions import Fraction
            transport=connection.makefile('wb',buffering=0)
            container=av.open(transport,'w',format='nut')
            audio_stream=container.add_stream('pcm_s16le',rate=self.rate)
            audio_stream.layout='stereo' if self.channels==2 else 'mono'
            time_base=Fraction(1,self.rate)
            audio_stream.time_base=time_base
            anchor=None;frames=0
            while not self.stopping.is_set():
                chunk=stream.read(1024,exception_on_overflow=True)
                if anchor is None:
                    anchor=round((time.time()-stream.get_input_latency()-1024/self.rate)*self.rate)
                packet=av.Packet(chunk);packet.stream=audio_stream;packet.time_base=time_base
                packet.pts=packet.dts=anchor+frames;packet.duration=1024
                container.mux(packet);frames+=1024
        except Exception as exc:
            if not self.stopping.is_set():self.error=str(exc)
        finally:
            # The worker owns native audio for its entire lifetime, even if a join times out.
            for cleanup in (container.close if container is not None else None,
                            transport.close if transport is not None else None,
                            stream.stop_stream if stream is not None else None,
                            stream.close if stream is not None else None,
                            connection.close if connection is not None else None,self.server.close):
                if cleanup is not None:
                    try:cleanup()
                    except Exception:pass
            self.audio.terminate()

    def close(self, timeout=3):
        self.stopping.set();self.thread.join(timeout=timeout)
        return not self.thread.is_alive()


class Capture:
    def __init__(self, store, notify=lambda text:None):
        self.store=store;self.notify=notify
        self.requests=queue.Queue();self.stopping=threading.Event()
        self.process=None;self.pipes=[];self.log=None;self.folder=None
        self.session=None;self.manual_since=None;self.started=0;self.game='';self.status='Capture ready'
        self.bookmarks=[];self.options={};self.replay=False;self.auto_session=False
        self.auto_pause=False
        self.worker=None;self.error='';self.last_recording=None
        # The GDI path passed real audio/visual synchronization on this PC.
        # The experimental WGC path remains internal until its timing is reliable.
        self.use_gdi=True;self.last_auto_failure=0
        self.keep_scratch=False
        self.capture_hwnd=0
        self._prune_offset=0;self._prune_rows=deque()
        self.tracker=SessionTracker(store)

    def start(self):
        if self.worker is not None or self.stopping.is_set():return
        self.tracker.recover_open()
        self.worker=threading.Thread(target=self.loop,daemon=True,name='signal-capture');self.worker.start()

    def request(self, action):
        if not self.stopping.is_set():self.requests.put(action)

    @property
    def recording(self):return self.manual_since is not None

    @property
    def buffering(self):return self.process is not None

    def begin(self):
        if os.name!='nt':raise OSError('Desktop capture is supported on Windows only.')
        self.session=None
        options=self.store.settings();self.options=options
        if 'amf_tested' not in options:
            from .media import test_amf
            options['amf_tested']=test_amf()[0];self.store.save_settings({'amf_tested':options['amf_tested']})
        if shutil.disk_usage(self.store.root).free<max(1,options['reserve_gb'])*1024**3:
            raise OSError('Not enough healthy free storage to start recording.')
        self.game=active_game(options['game_processes'])
        identity=self.tracker.current_identity()
        if identity and identity.get('name'):self.game=identity['name']
        current=self.tracker.current_session()
        self.record_session=current['id'] if current else None
        self.folder=self.store.root/'capture'/('session-'+str(time.time_ns()))
        self.folder.mkdir(parents=True)
        self._prune_offset=0;self._prune_rows.clear()
        self.pipes=[]
        try:
            if options['capture_audio']:
                self.pipes.append(AudioPipe(False,options['capture_audio_device']))
            if options['capture_microphone']:
                self.pipes.append(AudioPipe(True,options['capture_mic_device']))
            import ctypes
            width,height=ctypes.windll.user32.GetSystemMetrics(0),ctypes.windll.user32.GetSystemMetrics(1)
            target_h=min(height,options['capture_height']);target_w=int(width*target_h/height)//2*2
            command=[ffmpeg(),'-y','-hide_banner','-nostats','-loglevel','info','-copyts','-start_at_zero','-filter_threads','2','-filter_complex_threads','2','-threads','2','-probesize','32','-analyzeduration','0','-thread_queue_size','128','-use_wallclock_as_timestamps','1']
            if not self.use_gdi:
                # Windows Graphics Capture performs scaling before CPU readback.
                target=f'hwnd={self.capture_hwnd}' if self.capture_hwnd else f'hmonitor={primary_monitor()}'
                source=f'gfxcapture={target}:max_framerate={options["capture_fps"]}:width={target_w}:height={target_h}:resize_mode=scale_aspect'
                command+=['-f','lavfi','-i',source]
            else:
                command+=['-f','gdigrab','-framerate',str(options['capture_fps']),'-draw_mouse','1']
                if self.capture_hwnd:command+=['-i',f'hwnd={self.capture_hwnd}']
                else:command+=['-offset_x','0','-offset_y','0','-video_size',f'{width}x{height}','-i','desktop']
            for pipe in self.pipes:
                command+=['-probesize','4096','-analyzeduration','0','-thread_queue_size','128','-isync','0','-f','nut',
                          '-i',f'tcp://127.0.0.1:{pipe.port}']
            command+=['-map','0:v:0']
            if len(self.pipes)==2:
                command+=['-filter_complex','[1:a]aresample=async=1000:first_pts=0[sys];[2:a]aresample=async=1000:first_pts=0[mic];[sys][mic]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95:latency=1[mix]',
                          '-map','[mix]','-map','1:a','-map','2:a']
            elif self.pipes:command+=['-map','1:a','-af','aresample=async=1000:first_pts=0']
            # Conservative desktop fallback: retain original content, scale only down.
            video_filter='hwdownload,format=bgra,format=nv12' if not self.use_gdi else f'scale={target_w}:{target_h},format=yuv420p'
            command+=['-vf',video_filter,'-r',str(options['capture_fps']),
                      '-c:v','h264_amf' if options.get('amf_tested') else 'libx264']
            if options.get('amf_tested'):command+=['-quality','speed','-b:v',str(options['capture_bitrate'])+'k']
            else:command+=['-preset','ultrafast','-crf','20','-threads','2']
            command+=['-g',str(options['capture_fps']*2),'-force_key_frames','expr:gte(t,n_forced*2)',
                      '-c:a','aac','-b:a','192k',
                      '-f','segment','-segment_time','4','-reset_timestamps','1',
                       '-segment_list',str(self.folder/'segments.csv'),'-segment_list_type','csv','-segment_list_size','0',
                      str(self.folder/'part-%06d.mkv')]
            self.log=open(self.folder/'capture.log','wb')
            self.started=time.monotonic()
            self.process=spawn(command,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=self.log)
            import psutil
            self.session_payload={**options,'_capture_pid':self.process.pid,
                '_capture_process_started':psutil.Process(self.process.pid).create_time(),'_capture_bookmarks':[]}
            self.session=self.store.execute("INSERT INTO capture_sessions(folder,state,game,options,started) VALUES(?,'capturing',?,?,?)",
                (str(self.folder),self.game,json.dumps(self.session_payload),time.time()))
            self.status='Replay buffer active' if self.replay else 'Recording desktop'
        except BaseException:
            self.end_process();raise

    def end_process(self):
        process=self.process
        pipes,self.pipes=self.pipes,[]
        log,self.log=self.log,None
        try:
            if process and process.poll() is None:
                try:
                    if process.stdin and not process.stdin.closed:
                        process.stdin.write(b'q\n');process.stdin.flush()
                except OSError:
                    pass  # FFmpeg may already be exiting; give it a chance to finish.
                try:process.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    process.kill();process.wait(timeout=5)
                    raise OSError('Capture did not stop cleanly; segments retained for recovery.')
        finally:
            if process and process.poll() is not None:self.process=None
            for pipe in pipes:pipe.stopping.set()
            deadline=time.monotonic()+3
            pending=False
            for pipe in pipes:
                pending=not pipe.close(timeout=max(0,deadline-time.monotonic())) or pending
            for stream in (process.stdin if process else None,log):
                if stream is not None:
                    try:stream.close()
                    except OSError:pass
        if pending:raise OSError('Audio capture did not stop cleanly; segments retained for recovery.')

    def parts(self):
        if not self.folder:return []
        path=self.folder/'segments.csv'
        if not path.exists():return []
        with path.open(newline='',encoding='utf-8') as stream:
            return [(self.folder/Path(row[0]).name,float(row[1]),float(row[2])) for row in csv.reader(stream) if len(row)==3]

    def prune(self):
        if self.recording:return
        # FFmpeg appends completed rows for our unlimited CSV segment list.
        # Leave an incomplete final line for the next poll; save/recovery still read the full list.
        try:stream=(self.folder/'segments.csv').open('rb')
        except FileNotFoundError:return
        with stream:
            stream.seek(self._prune_offset)
            for line in stream:
                if not line.endswith(b'\n'):break
                row=next(csv.reader([line.decode('utf-8')]))
                if len(row)==3:self._prune_rows.append((Path(row[0]).name,float(row[2])))
                self._prune_offset+=len(line)
        if not self._prune_rows:return
        threshold=self._prune_rows[-1][1]-self.options['replay_seconds']-8
        if self._prune_rows[0][1]>=threshold:return
        base=self.folder.resolve()
        while self._prune_rows and self._prune_rows[0][1]<threshold:
            path=self.folder/self._prune_rows[0][0]
            if path.resolve().parent==base:
                path.unlink(missing_ok=True)
            self._prune_rows.popleft()

    def save(self, seconds=None):
        audio_errors=[p.error for p in self.pipes if p.error]
        self.end_process()
        if audio_errors:raise OSError('Audio capture failed; session retained for recovery: '+'; '.join(audio_errors))
        rows=[r for r in self.parts() if r[0].exists()]
        if not rows:raise OSError('No completed capture frames. '+self.log_tail())
        end=rows[-1][2]
        start=max(rows[0][1],end-seconds) if seconds is not None else max(0,(self.manual_since or self.started)-self.started)
        selected=[r for r in rows if r[2]>start]
        concat=self.folder/'concat.txt'
        # Container duration may include AAC priming beyond the video boundary.
        # Exact segment-list durations prevent cumulative gaps in long sessions.
        concat.write_text(''.join("file '"+p.name+f"'\nduration {b-a:.6f}\n" for p,a,b in selected),encoding='utf-8')
        output_dir=Path(self.options['capture_dir']) if self.options['capture_dir'] else self.store.root/'recordings'
        output_dir.mkdir(parents=True,exist_ok=True)
        output=output_dir/('SIGNAL-'+time.strftime('%Y-%m-%d_%H-%M-%S')+'-'+str(self.session)+'.mp4')
        self.status='Saving replay' if seconds else 'Saving recording'
        # Trim to the exact requested duration. Re-encode boundaries for frame accuracy.
        command=[ffmpeg(),'-y','-hide_banner','-loglevel','error','-f','concat','-safe','1','-i',concat]
        if seconds is None and start-selected[0][1]<0.1:
            # Capture is already encoded: long sessions finalize without rendering again.
            command+=['-map','0:v','-map','0:a?','-c','copy']
        else:
            command+=['-ss',str(max(0,start-selected[0][1])),'-map','0:v','-map','0:a?',
                 '-c:v','h264_amf' if self.options.get('amf_tested') else 'libx264',
                 *(['-quality','speed','-b:v',str(self.options['capture_bitrate'])+'k'] if self.options.get('amf_tested') else ['-preset','veryfast','-crf','20','-threads','2']),
                 '-c:a','aac','-b:a','192k','-af','aresample=async=1000:first_pts=0']
        run(command+['-movflags','+faststart',output])
        info=probe(output)
        if info['duration']<0.1:raise OSError('Capture did not contain usable frames.')
        rid,_=ingest(self.store,output,stable_seconds=0)
        marks=[{'time':max(0,min(end-0.001,t)-start),'label':'Capture bookmark'} for t in self.bookmarks if start<=t<=end+1]
        self.store.execute('UPDATE recordings SET game=?,manual=? WHERE id=?',(self.game,json.dumps(marks),rid))
        self.tracker.tag_recording(rid,self.session,self.record_session)
        thumbnail=self.store.root/'thumbs'/f'{rid}.jpg'
        run([ffmpeg(),'-y','-loglevel','error','-i',output,'-frames:v','1','-vf','scale=560:-2','-update','1',thumbnail])
        self.store.execute("UPDATE capture_sessions SET state='saved',ended=?,recording_id=? WHERE id=?",(time.time(),rid,self.session))
        if self.options['auto_process_capture']:self.notify('Recording imported. Review production setup in Library to start editing.')
        self.last_recording=rid;self.notify('Saved '+output.name)
        # Only successful, ingested capture scratch is disposable.
        base=(self.store.root/'capture').resolve();target=self.folder.resolve()
        if not self.keep_scratch and target.parent==base and not target.is_symlink():shutil.rmtree(target)
        self.manual_since=None;self.bookmarks=[];self.status='Capture ready'
        return output

    def log_tail(self):
        try:
            with (self.folder/'capture.log').open('rb') as stream:
                size=stream.seek(0,2);stream.seek(max(0,size-8000))
                return stream.read(8000).decode(errors='replace')[-2000:]
        except (OSError,TypeError):return ''

    def timeline_time(self):
        # GDI's first packet and timestamped audio share wall-clock time; process
        # startup precedes capture and must not shift user bookmarks.
        match=re.search(r'Duration: N/A, start: ([0-9.]+)',self.log_tail())
        if match:
            return max(0,time.time()-float(match.group(1)))
        return max(0,time.monotonic()-self.started)

    def handle(self, action):
        if action=='record':
            if self.recording:
                self.save()
                if self.replay and not self.stopping.is_set():self.begin()
            else:
                if self.buffering:self.discard()
                if not self.buffering:self.begin()
                self.manual_since=time.monotonic();self.status='Recording desktop';self.notify('Recording started')
        elif action=='replay':
            if not self.buffering:raise ValueError('Enable the replay buffer before saving recent gameplay.')
            if self.recording:raise ValueError('Stop and save the full session first. Replay saving during a session is not yet available.')
            self.save(self.store.settings()['replay_seconds'])
            if self.replay and not self.stopping.is_set() and not self.auto_pause:self.begin()
        elif action=='buffer':
            self.replay=not self.replay
            self.store.save_settings({'replay_enabled':self.replay})
            if self.replay and not self.buffering:self.begin()
            elif not self.replay and self.buffering and not self.recording:
                self.discard();self.status='Capture ready'
        elif action=='bookmark':
            if not self.buffering:raise ValueError('Start capture before adding a bookmark.')
            offset=self.timeline_time()
            self.bookmarks.append(offset)
            self.tracker.add_bookmark('Capture bookmark',offset)
            self.session_payload['_capture_bookmarks']=self.bookmarks
            self.store.execute('UPDATE capture_sessions SET options=? WHERE id=?',(json.dumps(self.session_payload),self.session))
            self.notify('Moment bookmarked')

    def loop(self):
        try:
            if not self.stopping.is_set() and self.store.settings()['replay_enabled']:
                self.replay=True;self.begin()
        except Exception as exc:
            self.interrupt(exc)
        while not self.stopping.is_set():
            try:
                try:action=self.requests.get(timeout=0.5)
                except queue.Empty:action=None
                if self.stopping.is_set():break
                if action is not None:self.handle(action)
                if self.stopping.is_set():break
                options=self.store.settings()
                if self.buffering:
                    self.options['replay_seconds']=options['replay_seconds']
                auto_enabled=options['auto_record'] or options['auto_capture']
                if auto_enabled or self.recording:
                    self.tracker.poll(extra=options['game_processes'])
                identity=self.tracker.current_identity() if auto_enabled else None
                want=bool(identity) and not self.tracker.paused and (
                    options['auto_record'] or self.tracker.should_auto_capture(options))
                auto_pause=False
                if self.stopping.is_set():break
                current_session=self.tracker.current_session()
                switched=(self.recording and self.record_session is not None and current_session is not None
                          and current_session['id']!=self.record_session)
                if switched:
                    self.auto_session=False;self.handle('record')
                elif want and not self.recording and time.monotonic()-self.last_auto_failure>30:
                    self.handle('record');self.auto_session=True
                elif not want and self.auto_session:
                    if self.recording:
                        self.auto_pause=True;self.handle('record')
                    self.auto_session=False;auto_pause=True
                elif want and options['auto_replay'] and not self.replay and not self.buffering:
                    self.handle('buffer')
                if auto_pause and not self.recording and self.process:
                    self.discard();self.status='Capture ready'
                self.auto_pause=False
                if self.process:
                    if self.process.poll() is not None:
                        if not self.use_gdi and time.monotonic()-self.started<8:
                            was_recording=self.recording;self.end_process();self.use_gdi=True;self.begin()
                            if was_recording:self.manual_since=time.monotonic()
                            self.notify('Windows Graphics Capture unavailable; using the external desktop fallback.')
                            continue
                        raise OSError('Capture process stopped. '+self.log_tail())
                    if any(p.error for p in self.pipes):raise OSError('; '.join(p.error for p in self.pipes if p.error))
                    if shutil.disk_usage(self.folder).free<max(1,self.options['reserve_gb'])*1024**3:
                        raise OSError('Capture stopped because reserved free storage was reached. Recover the session in Settings.')
                    self.prune()
            except Exception as exc:
                self.interrupt(exc)
        try:
            if self.recording:self.save()
            elif self.process:self.discard()
        except Exception as exc:
            self.interrupt(exc)

    def interrupt(self, exc):
        self.error=str(exc)
        try:self.end_process()
        except Exception as cleanup:self.error+='; '+str(cleanup)
        self.manual_since=None;self.replay=False;self.auto_session=False
        self.record_session=None;self.auto_pause=False
        self.last_auto_failure=time.monotonic();self.status='Capture needs attention'
        if self.session:self.store.execute("UPDATE capture_sessions SET state='interrupted',error=? WHERE id=? AND state='capturing'",(self.error,self.session))
        self.notify(self.error)

    def discard(self):
        self.end_process()
        if self.session:
            self.store.execute("UPDATE capture_sessions SET state='discarded',ended=? WHERE id=?",(time.time(),self.session))
        if self.folder:
            base=(self.store.root/'capture').resolve();target=self.folder.resolve()
            if target.parent==base and not target.is_symlink():shutil.rmtree(target,ignore_errors=False)

    def close(self, timeout=20):
        if not self.stopping.is_set():
            self.stopping.set();self.requests.put(None)
        if self.worker is None:
            self.tracker.close();return True
        self.worker.join(timeout=timeout)
        self.tracker.close()
        return not self.worker.is_alive()


def recover(store, identity):
    """Explicit recovery of retained MKV segments after interruption."""
    row=store.rows('SELECT * FROM capture_sessions WHERE id=?',(identity,))[0]
    capture=Capture(store)
    folder=Path(row['folder']).resolve();base=(store.root/'capture').resolve()
    if folder.parent!=base:raise ValueError('Invalid recovery folder.')
    capture.folder=folder;capture.session=identity;capture.game=row['game'];capture.options=json.loads(row['options'])
    import psutil
    if capture.options.get('_capture_pid',0)>0:
        try:
            process=psutil.Process(capture.options['_capture_pid'])
            if process.is_running() and abs(process.create_time()-capture.options.get('_capture_process_started',0))<0.01:
                raise ValueError('Capture is still active. Stop it before attempting recovery.')
        except psutil.Error:pass
    capture.bookmarks=capture.options.get('_capture_bookmarks',[])
    capture.started=time.monotonic();capture.manual_since=capture.started
    # A crash may omit the final CSV entry. Recover every readable segment.
    cursor=0;rows=[];completed={path.name:(a,b) for path,a,b in capture.parts()}
    for path in sorted(folder.glob('part-*.mkv')):
        try:
            if path.name in completed:
                a,b=completed[path.name];cursor=b;rows.append([path.name,a,b])
            else:
                duration=probe(path)['duration'];rows.append([path.name,cursor,cursor+duration]);cursor+=duration
        except Exception:continue
    with (folder/'segments.csv').open('w',newline='',encoding='utf-8') as stream:csv.writer(stream).writerows(rows)
    return capture.save()
