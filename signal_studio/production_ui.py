"""A reviewable production setup; opening or cancelling never creates a job."""
import copy,json
from pathlib import Path
from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog,QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QComboBox,
    QPlainTextEdit,QCheckBox,QPushButton,QScrollArea,QGroupBox,QDoubleSpinBox,QMessageBox,QSplitter)
from .ui import label,button,card,duration
from .preferences import normalize


class ProductionDialog(QDialog):
    def __init__(self,store,recordings,options,workflow,parent=None):
        super().__init__(parent);self.store=store;self.recordings=recordings;self.options=copy.deepcopy(options);self.workflow=workflow
        self.setWindowTitle(workflow+' · Production setup');self.resize(1140,850);self.setMinimumSize(860,620)
        root=QVBoxLayout(self);root.setContentsMargins(24,22,24,18);root.setSpacing(14)
        root.addWidget(label('Your footage. Your direction.','heading'))
        root.addWidget(label('Review the production before starting. Original recordings stay protected.','muted',True))
        split=QSplitter();root.addWidget(split,1)
        source,sl=card();sl.setContentsMargins(18,18,18,18);split.addWidget(source)
        self.poster=QLabel();self.poster.setMinimumSize(260,180);self.poster.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb=store.root/'thumbs'/f"{recordings[0]['id']}.jpg";pix=QPixmap(str(thumb))
        if not pix.isNull():self.poster.setPixmap(pix.scaled(460,300,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        else:self.poster.setText('Preview available in source player')
        sl.addWidget(self.poster);sl.addWidget(label(recordings[0]['name'],'heading',True))
        total=sum(json.loads(r['info'])['duration'] for r in recordings)
        sl.addWidget(label(f'{len(recordings)} source recording(s) · {duration(total)} total','muted',True))
        for row in recordings[:5]:sl.addWidget(label(row['name'],'muted',True))
        sl.addWidget(button('Preview source',self.preview));sl.addStretch()
        sl.addWidget(label('Auto Produce discovers worthwhile material. Auto Edit works with your selected footage. Each format gets its own plan.','muted',True))
        body=QWidget();form=QVBoxLayout(body);form.setContentsMargins(14,0,5,0);form.setSpacing(16)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(body);split.addWidget(scroll);split.setSizes([420,650])
        form.addWidget(label('Creative approach'))
        self.mode=QComboBox();self.mode.addItems(['Shitpost','Montage','AI decides']);self.mode.setCurrentText(options['creative_mode']);form.addWidget(self.mode)
        form.addWidget(label('Shitpost: dry humor and natural timing. Montage: coherent gameplay. AI decides: choose from the evidence.','muted',True))
        fmt=QFormLayout();self.format=QComboBox()
        for text,value in [('Landscape · long-form','Long-form'),('Portrait · short-form','Short-form'),('Both · independent edits','Both'),('Keep selected aspect','Custom aspect')]:self.format.addItem(text,value)
        self.format.setCurrentIndex(max(0,self.format.findData(options['output_format'])));fmt.addRow('Create',self.format)
        self.short=QComboBox();self.short.addItems(['15–30 seconds','30–60 seconds','60–180 seconds']);self.short.setCurrentText(options['short_duration']);fmt.addRow('Portrait duration',self.short)
        self.long=QComboBox();self.long.addItems(['AI duration','5–10 minutes','10–20 minutes','20–30 minutes']);self.long.setCurrentText(options['long_duration']);fmt.addRow('Landscape duration',self.long);form.addLayout(fmt)
        form.addWidget(label('What should the edit feel like?'))
        self.direction=QPlainTextEdit(options.get('creative_direction',''));self.direction.setPlaceholderText('Describe the timing, humor, pacing and moments you want to keep.');self.direction.setMinimumHeight(120);form.addWidget(self.direction)
        approved=store.rows("SELECT COUNT(*) AS n FROM learning WHERE state IN ('approved','partial')")[0]['n']
        form.addWidget(label(f'{approved} reviewed reference preference(s) available. Relevant preferences are saved in the job snapshot.','muted',True))
        self.captions=QCheckBox('Caption confidently recognized speech');self.captions.setChecked(options['features']['subtitles']);form.addWidget(self.captions)
        opts=QFormLayout();self.language=QComboBox()
        for text,value in [('Automatic · Greek + English','mixed'),('Automatic detection','auto'),('Greek','el'),('English','en')]:self.language.addItem(text,value)
        self.language.setCurrentIndex(max(0,self.language.findData(options['language'])));opts.addRow('Speech language',self.language)
        self.audio=QComboBox();self.audio.addItems(['Original','Balanced','Custom']);self.audio.setCurrentText(options.get('audio_mode','Original'));opts.addRow('Audio treatment',self.audio)
        form.addLayout(opts);form.addWidget(label('Original keeps source dynamics and stereo audio. Balanced only reduces strong peaks. Translation remains unavailable pending quality validation.','muted',True))
        advanced=QGroupBox('Advanced production options');advanced.setCheckable(True);advanced.setChecked(False);av=QVBoxLayout(advanced);inner=QWidget();af=QFormLayout(inner);inner.setVisible(False);advanced.toggled.connect(inner.setVisible);av.addWidget(inner)
        self.resolution=QComboBox();self.resolution.addItems(['Source appropriate','720 × 1280','1080 × 1920']);self.resolution.setCurrentText(options['resolution']);af.addRow('Output resolution',self.resolution)
        self.profile=QComboBox();self.profile.addItems(['Light','Balanced','Unleashed']);self.profile.setCurrentText(options['mode']);af.addRow('Resource profile',self.profile)
        self.gain=QDoubleSpinBox();self.gain.setRange(-12,6);self.gain.setSuffix(' dB');self.gain.setValue(options.get('audio_gain_db',0));self.gain.setEnabled(self.audio.currentText()=='Custom');self.audio.currentTextChanged.connect(lambda t:self.gain.setEnabled(t=='Custom'));af.addRow('Custom audio gain',self.gain)
        self.reorder=QCheckBox('Allow justified sequence rearrangement');self.reorder.setChecked(options.get('allow_reorder',False));af.addRow(self.reorder)
        self.basic=QCheckBox('Basic edit · explicitly skip creative intelligence');self.basic.setChecked(False);self.basic.setToolTip('Produces a clearly labeled mechanical edit. This is never a fallback for failed creative analysis.');af.addRow(self.basic)
        self.effect_fields={}
        for key,text in [('dynamic_zoom','Selective zooms'),('slow_motion','Slow motion'),('freeze_frame','Intentional freeze frames'),('transitions','Transitions'),('background_music','Optional public-domain music'),('sound_effects','Optional sound effects')]:
            w=QCheckBox(text);w.setChecked(options['features'][key]);self.effect_fields[key]=w;af.addRow(w)
        form.addWidget(advanced);form.addStretch()
        self.error=label('','muted',True);root.addWidget(self.error)
        actions=QHBoxLayout();actions.addWidget(button('Cancel',self.reject));actions.addStretch();self.start=button('Start Production',self.start_production,True);actions.addWidget(self.start);root.addLayout(actions)

    def preview(self):
        from .player import SourcePlayer
        SourcePlayer(self.recordings[0],self.store,self).exec()

    def start_production(self):
        try:
            if any(not Path(r['path']).is_file() for r in self.recordings):raise ValueError('A source file is missing. Locate it in Library before starting.')
            values=copy.deepcopy(self.options);values.update(schema_version=5,workflow=self.workflow,creative_mode=self.mode.currentText(),
                output_format=self.format.currentData(),short_duration=self.short.currentText(),long_duration=self.long.currentText(),
                creative_direction=self.direction.toPlainText(),audio_mode=self.audio.currentText(),audio_gain_db=self.gain.value(),
                resolution=self.resolution.currentText(),mode=self.profile.currentText(),language=self.language.currentData(),
                allow_reorder=self.reorder.isChecked(),basic_edit=self.basic.isChecked())
            values['features'].update(subtitles=self.captions.isChecked(),semantic_vision=not self.basic.isChecked(),context_evaluation=not self.basic.isChecked())
            values['features'].update({k:w.isChecked() for k,w in self.effect_fields.items()})
            from . import models,intelligence
            if self.captions.isChecked():
                values['speech']=True
                if models.installed(self.store.models,'large-v3'):values['model']='large-v3'
                elif not models.installed(self.store.models,values['model']):raise ValueError('Captions need an installed speech model. Choose one in AI intelligence settings or disable captions.')
            if not self.basic.isChecked():
                installed=[n for n in ('qwen3vl8','qwen3vl') if intelligence.installed(self.store.models,n)]
                if not installed:raise ValueError('Creative production needs an installed temporal vision model. Open AI intelligence settings, or explicitly choose Basic edit.')
                chosen=values['vision_model'] if values['vision_model'] in installed else installed[0]
                values.update(vision_model=chosen,reasoning_model=chosen)
                values['memory_limit_mb']=max(values['memory_limit_mb'],10000 if chosen=='qwen3vl8' else 6500)
            if self.profile.currentText()!=self.options['mode']:
                threads,cpu={'Light':(2,25),'Balanced':(4,50),'Unleashed':(8,75)}[self.profile.currentText()];values.update(threads=threads,cpu_percent=cpu)
            if any(self.effect_fields[k].isChecked() for k in ('background_music','sound_effects')):values['online_assets']=True
            self.result_options=normalize(values,strict=True);self.accept()
        except Exception as exc:self.error.setText(str(exc))
