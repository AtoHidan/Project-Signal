"""Bounded playback telemetry and a reusable, explicitly owned media viewer."""
import json,time
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QSlider,QLabel
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
from .ui import label,button,duration
from .playback_controls import add_audio_controls, bind_seek


class PlaybackMonitor:
    def __init__(self,owner,player,store,status):
        self.player=player;self.store=store;self.status=status;self.last_frame=time.monotonic();self.last_position=0;self.warned=False
        self.video_frames=0;self.events=[];self.timer=QTimer(owner);self.timer.setInterval(1000);self.timer.timeout.connect(self.check);self.timer.start()
        player.videoSink().videoFrameChanged.connect(self.frame)
        player.errorOccurred.connect(lambda *a:self.event('error',player.errorString()))
        player.mediaStatusChanged.connect(lambda s:self.event('status',str(s)))
    def frame(self,f):
        if f.isValid():self.last_frame=time.monotonic();self.video_frames+=1;self.warned=False
    def event(self,kind,value):
        self.events.append({'time':time.time(),'kind':kind,'value':value,'position_ms':self.player.position(),'decoded_video_frames':self.video_frames})
        self.events=self.events[-128:]
        folder=self.store.root/'logs';folder.mkdir(exist_ok=True);(folder/'playback-latest.json').write_text(json.dumps(self.events,indent=2),encoding='utf-8')
        if kind=='error':self.status.setText(value+' · Try Open in external player.')
    def check(self):
        position=self.player.position()
        if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState and position>self.last_position+100 and time.monotonic()-self.last_frame>2.5 and not self.warned:
            self.warned=True;self.event('video_stall','Audio/timeline advancing without new decoded video frames');self.status.setText('Video delivery stalled. Pause active production or open this file in your external player.')
        self.last_position=position


class MediaViewer(QWidget):
    def __init__(self,store,parent=None):
        super().__init__(parent);self.store=store;self.path=None;self.waveform=None
        root=QVBoxLayout(self);root.setContentsMargins(0,0,0,0);self.video=QVideoWidget();self.video.setMinimumSize(280,158);root.addWidget(self.video,1)
        self.player=QMediaPlayer(self);self.audio=QAudioOutput(self);self.audio.setVolume(.6);self.player.setAudioOutput(self.audio);self.player.setVideoOutput(self.video)
        controls=QHBoxLayout();controls.addWidget(button('Play / pause',self.toggle));self.seek=QSlider(Qt.Orientation.Horizontal);bind_seek(self.seek,self.player);controls.addWidget(self.seek,1)
        controls.addWidget(button('Stop',self.player.stop))
        add_audio_controls(controls,self.audio,self)
        self.clock=label('00:00 / 00:00','muted');controls.addWidget(self.clock);root.addLayout(controls)
        self.seek.sliderMoved.connect(self.show_position)
        self.player.durationChanged.connect(lambda d:self.seek.setRange(0,d));self.player.positionChanged.connect(self.position)
        self.status=label('Select a completed production to review.','muted',True);root.addWidget(self.status)
        controls=QHBoxLayout();controls.addWidget(button('Open in external player',self.external));controls.addStretch();root.addLayout(controls)
        self.monitor=PlaybackMonitor(self,self.player,store,self.status)
    def load(self,path,marks=()):
        self.player.stop();self.player.setSource(QUrl());self.path=Path(path)
        self.monitor.timer.start()
        if self.waveform:self.waveform.stop();self.layout().removeWidget(self.waveform);self.waveform.deleteLater();self.waveform=None
        if not self.path.is_file():self.status.setText('This file is missing. Locate it in Library.');return
        from .player import Waveform
        self.waveform=Waveform(str(path),self.store);self.waveform.marks=list(marks);self.waveform.follow(self.player);self.layout().insertWidget(1,self.waveform)
        self.player.setSource(QUrl.fromLocalFile(str(self.path)));self.status.setText(self.path.name+' · Ready')
    def position(self,value):
        if self.seek.isSliderDown():return
        self.seek.setValue(value)
        self.show_position(value)
    def show_position(self,value):
        self.clock.setText(duration(value/1000)+' / '+duration(self.player.duration()/1000))
        if self.waveform:self.waveform.set_position(value)
    def toggle(self):self.player.pause() if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState else self.player.play()
    def external(self):
        if self.path and self.path.is_file():self.player.pause();QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path)))
    def stop(self):
        self.player.stop();self.player.setSource(QUrl());self.monitor.timer.stop()
        if self.waveform:self.waveform.stop()
    def hideEvent(self,event):self.player.pause();super().hideEvent(event)
