"""On-demand native playback, real audio waveform and source-range direction."""
import hashlib
import json
from pathlib import Path
import threading
import time

from PySide6.QtCore import QObject,Signal,Qt,QUrl
from PySide6.QtGui import QPainter,QColor,QPen,QPainterPath
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QSlider,
    QDoubleSpinBox,QPlainTextEdit,QComboBox,QCheckBox,QMessageBox,QPushButton,QGroupBox,QLineEdit,QListWidget)

from .ui import Preview,button,label
from .playback_controls import accelerated, add_audio_controls, bind_seek


class WaveBus(QObject):
    loaded=Signal(object)


class Waveform(QLabel):
    seek=Signal(float)
    rangeSelected=Signal(float,float)
    def __init__(self,path,store):
        super().__init__();self.samples=[];self.position=0;self.seconds=0;self.marks=[];self.selection=None;self.drag_start=None;self.setMinimumHeight(65)
        self.setToolTip('Audio waveform · click to seek');self.bus=WaveBus(self);self.bus.loaded.connect(self.ready)
        self.stopping=threading.Event();self.playing=threading.Event()
        self.thread=threading.Thread(target=self.load,args=(Path(path),store),daemon=True);self.thread.start()
    def ready(self,value):self.samples,self.seconds=value;self.update()
    def follow(self,player):
        from PySide6.QtMultimedia import QMediaPlayer
        def playback_state(state):
            if state==QMediaPlayer.PlaybackState.PlayingState:self.playing.set()
            else:self.playing.clear()
        if accelerated():
            player.playbackStateChanged.connect(playback_state)
            playback_state(player.playbackState())
        def duration_changed(milliseconds):
            if milliseconds>0 and not self.samples:
                self.seconds=milliseconds/1000;self.update()
        player.durationChanged.connect(duration_changed)
        duration_changed(player.duration())
        self.seek.connect(lambda seconds:player.setPosition(int(seconds*1000)))
    def set_position(self,milliseconds):
        self.position=milliseconds/1000;self.update()
    def load(self,path,store):
        try:
            stat=path.stat();key=hashlib.sha256(f'{path}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
            cache=store.root/'cache/waveforms'/f'{key}.json'
            if cache.exists():self.bus.loaded.emit(json.loads(cache.read_text()));return
            import av
            import numpy as np
            from .media import probe
            duration=probe(path)['duration'];peaks=[0.0]*min(2048,max(1,int(duration*20)))
            with av.open(str(path)) as container:
                if not container.streams.audio:self.bus.loaded.emit(([],duration));return
                stream=container.streams.audio[0]
                for frame in container.decode(stream):
                    while self.playing.is_set() and not self.stopping.wait(.05):pass
                    if self.stopping.is_set():return
                    stamp=float(frame.time or 0)
                    index=min(len(peaks)-1,max(0,int(stamp/max(duration,0.01)*len(peaks))))
                    data=frame.to_ndarray()
                    peak=float(np.max(np.abs(data.astype(np.float32))))
                    if np.issubdtype(data.dtype,np.integer):peak/=max(abs(np.iinfo(data.dtype).min),np.iinfo(data.dtype).max)
                    peaks[index]=max(peaks[index],min(1,peak))
            result=(peaks,duration);cache.parent.mkdir(parents=True,exist_ok=True);cache.write_text(json.dumps(result))
            if not self.stopping.is_set():self.bus.loaded.emit(result)
        except Exception:
            if not self.stopping.is_set():self.bus.loaded.emit(([],0))
    def paintEvent(self,event):
        painter=QPainter(self);painter.fillRect(self.rect(),QColor('#1b1523'))
        if not self.samples:
            painter.setPen(QColor('#8d7d9d'));painter.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,'No audio waveform available');return
        width=self.width();middle=self.height()/2
        for x in range(0,width,3):
            a=int(x/width*len(self.samples));b=max(a+1,int((x+3)/width*len(self.samples)))
            value=max(self.samples[a:b] or [0]);height=max(1,value*(middle-5))
            painter.setPen(QPen(QColor('#c582f5' if x/width*self.seconds<=self.position else '#685079'),2))
            painter.drawLine(x,int(middle-height),x,int(middle+height))
        painter.setPen(QColor('#f2d9ff'));x=int(min(1,self.position/max(0.01,self.seconds))*width);painter.drawLine(x,0,x,self.height())
        for mark in self.marks:
            x=int(float(mark.get('time',mark.get('start',0)))/max(.01,self.seconds)*width)
            painter.setPen(QColor('#e6bd80'));painter.drawLine(x,0,x,self.height())
        if self.selection and self.seconds>0:
            a,b=sorted(self.selection);painter.fillRect(int(a/self.seconds*width),0,max(1,int((b-a)/self.seconds*width)),self.height(),QColor(174,99,233,65))
    def mousePressEvent(self,event):
        self.drag_start=max(0,min(self.seconds,event.position().x()/self.width()*self.seconds))
    def mouseMoveEvent(self,event):
        if self.drag_start is not None:
            self.selection=(self.drag_start,max(0,min(self.seconds,event.position().x()/self.width()*self.seconds)));self.update()
    def mouseReleaseEvent(self,event):
        end=max(0,min(self.seconds,event.position().x()/self.width()*self.seconds))
        if self.drag_start is not None and abs(end-self.drag_start)>.15:
            a,b=sorted((self.drag_start,end));self.selection=(a,b);self.rangeSelected.emit(a,b)
        else:self.seek.emit(end)
        self.drag_start=None;self.update()
    def stop(self):
        self.stopping.set()
        if not accelerated():self.thread.join(timeout=1)


class SourcePlayer(QDialog):
    def __init__(self,recording,store,parent=None):
        super().__init__(parent)
        from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
        from PySide6.QtMultimediaWidgets import QVideoWidget
        self.recording=recording;self.store=store;self.setWindowTitle(recording['name']+' · SIGNAL');self.resize(1080,800)
        root=QVBoxLayout(self);root.addWidget(label(recording['name'],'heading'))
        video=QVideoWidget();root.addWidget(video,1);self.player=QMediaPlayer(self);self.audio=QAudioOutput(self);self.audio.setVolume(0.6);self.player.setAudioOutput(self.audio);self.player.setVideoOutput(video)
        self.waveform=Waveform(recording['path'],store);self.waveform.follow(self.player);self.player.positionChanged.connect(self.waveform.set_position);root.addWidget(self.waveform)
        self.waveform.marks=json.loads(recording.get('manual','[]'));self.waveform.rangeSelected.connect(self.mark_range)
        controls=QHBoxLayout();controls.addWidget(button('Play / pause',self.toggle));seek=QSlider(Qt.Orientation.Horizontal);bind_seek(seek,self.player);self.player.positionChanged.connect(lambda v:seek.setValue(v) if not seek.isSliderDown() else None);self.player.durationChanged.connect(lambda d:seek.setRange(0,d));controls.addWidget(seek,1)
        controls.addWidget(button('Stop',self.player.stop))
        add_audio_controls(controls,self.audio,self)
        controls.addWidget(button('Bookmark current moment',self.bookmark));root.addLayout(controls)
        self.status=label('Markers are saved on the original source timeline.','muted',True);root.addWidget(self.status)
        self.player.errorOccurred.connect(lambda *args:self.status.setText(self.player.errorString()))
        if parent and hasattr(parent,'open_source_context') and recording['id'] is not None:root.addWidget(button('Game & manual highlights',lambda:parent.open_source_context(recording['id'])))
        root.addWidget(button('Open in external player',lambda:__import__('PySide6.QtGui',fromlist=['QDesktopServices']).QDesktopServices.openUrl(QUrl.fromLocalFile(recording['path']))));root.addWidget(button('Close',self.accept))
        from .playback import PlaybackMonitor
        self.monitor=PlaybackMonitor(self,self.player,store,self.status)
        self.player.setSource(QUrl.fromLocalFile(recording['path']))
    def toggle(self):
        from PySide6.QtMultimedia import QMediaPlayer
        self.player.pause() if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState else self.player.play()
    def bookmark(self):
        marks=json.loads(self.store.rows('SELECT manual FROM recordings WHERE id=?',(self.recording['id'],))[0]['manual'])
        marks.append({'time':round(self.player.position()/1000,3),'label':'Player bookmark'})
        self.store.execute('UPDATE recordings SET manual=? WHERE id=?',(json.dumps(marks),self.recording['id']));self.status.setText('Moment bookmarked for subsequent production.')
        self.waveform.marks=marks;self.waveform.update()
    def mark_range(self,start,end):
        if self.recording['id'] is None:return
        marks=json.loads(self.store.rows('SELECT manual FROM recordings WHERE id=?',(self.recording['id'],))[0]['manual'])
        marks.append({'time':round(start,3),'end':round(end,3),'label':'Player selected range'})
        self.store.execute('UPDATE recordings SET manual=? WHERE id=?',(json.dumps(marks),self.recording['id']))
        self.waveform.marks=marks;self.status.setText(f'Range {start:.2f}–{end:.2f}s bookmarked for production.')
    def done(self,result):self.monitor.timer.stop();self.player.stop();self.player.setSource(QUrl());self.waveform.stop();super().done(result)
    def closeEvent(self,event):self.monitor.timer.stop();self.player.stop();self.player.setSource(QUrl());self.waveform.stop();event.accept()


class Review(Preview):
    def __init__(self,clip,store,parent):
        super().__init__(clip,store,parent)
        self.setWindowTitle('Review · '+(clip['title'] or 'SIGNAL creation'));self.resize(1250,900)
        left=self.layout().itemAt(0).layout()
        self.waveform=Waveform(clip['path'],store);self.player.positionChanged.connect(self.waveform.set_position);self.waveform.follow(self.player);left.insertWidget(1,self.waveform)
        from .playback import PlaybackMonitor
        self.monitor=PlaybackMonitor(self,self.player,store,self.video_error)
        left.addWidget(button("Editor's summary and decisions",self.summary))
        self.direction=QPlainTextEdit();self.direction.setMaximumHeight(65);self.direction.setPlaceholderText('Remove this section. Keep the conversation. Fewer effects. Keep the original audio.')
        left.addWidget(label('Targeted creative correction · source time range','muted'));left.addWidget(self.direction)
        self.range_start=QDoubleSpinBox();self.range_end=QDoubleSpinBox()
        for widget in (self.range_start,self.range_end):widget.setRange(clip['start'],clip['end']);widget.setDecimals(3)
        self.range_start.setValue(clip['start']);self.range_end.setValue(clip['end'])
        self.waveform.rangeSelected.connect(self.select_range)
        row=QHBoxLayout();row.addWidget(label('From'));row.addWidget(self.range_start);row.addWidget(label('To'));row.addWidget(self.range_end);left.addLayout(row)
        self.retain=QCheckBox('Retain this direction for future edits of this creative mode');left.addWidget(self.retain)
        left.addWidget(button('Apply targeted revision',self.correct,True));left.addWidget(button('Recover previous export',self.restore_version))
    def summary(self):
        self.player.pause()
        from .summary_ui import SummaryDialog
        SummaryDialog(self.clip,self.store,self).exec()
    def select_range(self,start,end):
        path=Path(self.clip['path']).parent/'edit-plan.json'
        plan=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'spans':[{'start':self.clip['start'],'end':self.clip['end'],'speed':1}]}
        def source_time(t):
            cursor=0
            for span in plan['spans']:
                length=(span['end']-span['start'])/span['speed']
                if t<=cursor+length:return min(span['end'],span['start']+(t-cursor)*span['speed'])
                cursor+=length+span.get('freeze',0)
            return self.clip['end']
        self.range_start.setValue(source_time(start));self.range_end.setValue(source_time(end))
    def correct(self):
        try:
            clip=self.store.rows('SELECT * FROM clips WHERE id=?',(self.clip['id'],))[0]
            options=json.loads(self.store.rows('SELECT options FROM jobs WHERE id=?',(clip['job_id'],))[0]['options'])
            plan_path=Path(clip['path']).parent/'edit-plan.json'
            if not plan_path.exists():raise ValueError('This export has no recoverable edit plan. Reprocess its source first.')
            request={'text':self.direction.toPlainText(),'start':self.range_start.value(),'end':self.range_end.value()}
            from .director import revision
            plan=revision(json.loads(plan_path.read_text(encoding='utf-8')),clip,json.loads(clip['transcript']),request,options)
            options.update(_revision_clip_id=clip['id'],_revision_plan=plan,_revision_request=request['text'])
            if 'original audio' in request['text'].casefold() or 'sound' in request['text'].casefold():
                options.update(online_assets=False);options['features'].update(background_music=False,sound_effects=False,audio_enhancement=False)
            stamp=time.time();self.store.execute("INSERT INTO jobs(recording_id,state,options,created,updated) VALUES(?,'queued',?,?,?)",(clip['recording_id'],json.dumps(options),stamp,stamp))
            if self.retain.isChecked():
                from .learning import add,review
                identity=add(self.store,'https://signal.invalid/review-direction',clip.get('creative_mode','Shitpost'),request['text']);review(self.store,identity,'approved',request['text'])
            self.player.stop();self.notice.setText('Revision queued; previous export retained.');self.accept()
        except Exception as exc:QMessageBox.warning(self,'Check correction',str(exc))
    def restore_version(self):
        rows=self.store.rows('SELECT * FROM edit_versions WHERE clip_id=? ORDER BY id DESC',(self.clip['id'],))
        available=next((r for r in rows if Path(r['path']).is_file()),None)
        if not available:self.notice.setText('No previous export file is available.');return
        self.player.stop()
        self.store.execute('INSERT INTO edit_versions(clip_id,path,instruction,created) VALUES(?,?,?,?)',(self.clip['id'],self.clip['path'],'Before restoring previous version',time.time()))
        self.store.execute("UPDATE clips SET path=?,thumbnail=?,state='Review' WHERE id=?",(available['path'],str(Path(available['path']).parent/'thumbnail.jpg'),self.clip['id']))
        self.accept()
    def done(self,result):self.monitor.timer.stop();self.waveform.stop();self.player.stop();self.player.setSource(QUrl());super().done(result)
    def closeEvent(self,event):self.monitor.timer.stop();self.waveform.stop();self.player.stop();self.player.setSource(QUrl());super().closeEvent(event)


class ReferenceReview(QDialog):
    def __init__(self,row,store,parent):
        super().__init__(parent);self.row=row;self.store=store;self.setWindowTitle('Reference direction · SIGNAL');self.resize(850,750)
        layout=QVBoxLayout(self);layout.addWidget(label(row['name'],'heading'));layout.addWidget(label(row['kind'],'muted'))
        if row['kind']=='Local audiovisual':
            recording={'name':row['name'],'path':row['source'],'id':None}
            layout.addWidget(button('Play reference',lambda:ReferencePlayer(row,store,self).exec()))
        self.notes=QPlainTextEdit(row['instruction']);self.notes.setPlaceholderText('The conversation is the joke. Keep the silence. Explain what you want to retain or avoid.');layout.addWidget(self.notes)
        layout.addWidget(label('Teach with specific moments','muted'))
        inputs=QHBoxLayout();self.moment_start=QDoubleSpinBox();self.moment_end=QDoubleSpinBox()
        for field in (self.moment_start,self.moment_end):field.setRange(0,86400);field.setSuffix(' s');field.setDecimals(2)
        inputs.addWidget(label('From'));inputs.addWidget(self.moment_start);inputs.addWidget(label('To'));inputs.addWidget(self.moment_end)
        self.moment_kind=QComboBox();self.moment_kind.addItems(['positive','negative']);inputs.addWidget(self.moment_kind);layout.addLayout(inputs)
        self.moment_note=QLineEdit();self.moment_note.setPlaceholderText('Why this moment works, or what to avoid');layout.addWidget(self.moment_note)
        rowlayout=QHBoxLayout();self.moment_link=QLineEdit();self.moment_link.setPlaceholderText('Optional shared link name, e.g. setup-and-payoff');rowlayout.addWidget(self.moment_link);rowlayout.addWidget(button('Add moment',self.add_moment));layout.addLayout(rowlayout)
        self.moments=QListWidget();self.moments.setMaximumHeight(115);layout.addWidget(self.moments)
        advanced=QGroupBox('Advanced annotations and analysis details');advanced.setCheckable(True);advanced.setChecked(False);al=QVBoxLayout(advanced);body=__import__('PySide6.QtWidgets',fromlist=['QWidget']).QWidget();bl=QVBoxLayout(body);body.setVisible(False);advanced.toggled.connect(body.setVisible);al.addWidget(body)
        self.marks=QPlainTextEdit('\n'.join(f"{m['start']} | {m['end']} | {m.get('polarity','positive')} | {m.get('note','')} | {m.get('payoff','')} | {m.get('link_group','')}" for m in json.loads(self.row['annotations'])));self.marks.setMaximumHeight(100);bl.addWidget(self.marks);self.marks.textChanged.connect(self.refresh_moments);self.refresh_moments()
        interpretation=json.loads(self.row['interpretation']);layout.addWidget(label(interpretation.get('method',self.row['kind'])+' · '+interpretation.get('limitation','Review the proposed interpretation against your reference.'),'muted',True))
        proposed=interpretation.get('proposed_principles')
        if proposed:
            try:proposed=json.loads(proposed) if isinstance(proposed,str) else proposed
            except ValueError:pass
            if isinstance(proposed,dict):proposed=proposed.get('principles',proposed)
            text='\n'.join('• '+str(item) for item in proposed) if isinstance(proposed,list) else str(proposed)
            layout.addWidget(label('Suggested techniques · please review','muted'));suggestions=QPlainTextEdit(text);suggestions.setReadOnly(True);suggestions.setMaximumHeight(95);layout.addWidget(suggestions)
        result=QPlainTextEdit(json.dumps(interpretation,ensure_ascii=False,indent=2));result.setReadOnly(True);result.setMaximumHeight(150);bl.addWidget(result);layout.addWidget(advanced)
        actions=QHBoxLayout()
        if row['state'] in {'review','approved','partial'} and row['kind']!='URL metadata only':
            for name,state in [('Confirm','approved'),('Partially approve','partial'),('Reject','rejected')]:actions.addWidget(button(name,lambda checked=False,s=state:self.save(s),state=='approved'))
        if row['kind']!='URL metadata only' and row['state']!='analyzing':
            actions.addWidget(button('Start Learning' if row['state']=='waiting' else 'Analyze / retry',lambda:self.save('pending')))
        layout.addLayout(actions);layout.addWidget(button('Close',self.reject))
    def refresh_moments(self):
        self.moments.clear()
        for line in self.marks.toPlainText().splitlines():
            fields=[s.strip() for s in line.split('|')]
            if len(fields)>=4:self.moments.addItem(f'{fields[0]}–{fields[1]} s · {fields[2]} · {fields[3]}'+(' · Linked: '+fields[5] if len(fields)>5 and fields[5] else ''))
    def add_moment(self):
        if self.moment_end.value()<self.moment_start.value():self.moment_end.setValue(self.moment_start.value())
        self.marks.appendPlainText(f'{self.moment_start.value()} | {self.moment_end.value()} | {self.moment_kind.currentText()} | {self.moment_note.text().replace(chr(124),chr(65372))} | | {self.moment_link.text().replace(chr(124),chr(65372))}')
    def save(self,state):
        try:
            marks=[]
            for line in self.marks.toPlainText().splitlines():
                if not line.strip():continue
                fields=line.split('|',5)
                if len(fields)<4:raise ValueError('Each annotation needs start | end | positive/negative | note.')
                item={'start':float(fields[0]),'end':float(fields[1]),'polarity':fields[2].strip(),'note':fields[3].strip()}
                if len(fields)>4 and fields[4].strip():item['payoff']=float(fields[4])
                if len(fields)>5 and fields[5].strip():item['link_group']=fields[5].strip()
                marks.append(item)
            from .learning import annotations,review
            duration=json.loads(self.row['interpretation']).get('duration')
            marks=annotations(marks,duration)
            self.store.execute('UPDATE learning SET annotations=?,instruction=?,updated=? WHERE id=?',(json.dumps(marks),self.notes.toPlainText(),time.time(),self.row['id']))
            if state=='pending':self.store.execute("UPDATE learning SET state='pending',error='' WHERE id=?",(self.row['id'],))
            else:review(self.store,self.row['id'],state,self.notes.toPlainText())
            self.accept()
        except Exception as exc:QMessageBox.warning(self,'Check reference annotation',str(exc))


class ReferencePlayer(SourcePlayer):
    def __init__(self,row,store,parent):
        super().__init__({'name':row['name'],'path':row['source'],'id':None},store,parent)
        self.row=row
        # Reference annotations live separately from the user's recording library.
        self.status.setText('Pause at a source time, then add it as an annotation in the reference review.')
        self.waveform.marks=json.loads(row['annotations'])
        for action in self.findChildren(QPushButton):
            if action.text()=='Game && manual highlights' or 'Game &' in action.text():action.hide()
    def bookmark(self):
        marks=json.loads(self.store.rows('SELECT annotations FROM learning WHERE id=?',(self.row['id'],))[0]['annotations'])
        value=round(self.player.position()/1000,3);marks.append({'start':value,'end':value,'note':'Reference bookmark','polarity':'positive'})
        self.store.execute('UPDATE learning SET annotations=? WHERE id=?',(json.dumps(marks),self.row['id']))
        parent=self.parent();parent.marks.appendPlainText(f'{value} | {value} | positive | Reference bookmark | ')
        self.status.setText('Reference moment bookmarked.')
        self.waveform.marks=marks;self.waveform.update()
    def mark_range(self,start,end):
        parent=self.parent();parent.marks.appendPlainText(f'{start:.3f} | {end:.3f} | positive | Selected reference range | ')
        self.status.setText('Range added to the reference review. Add a note or link its payoff there, then confirm.')
