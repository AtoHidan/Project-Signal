"""Consumer settings navigation with compact forms and progressive disclosure."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QListWidget,QStackedWidget,
    QScrollArea,QComboBox,QCheckBox,QSpinBox,QDoubleSpinBox,QLineEdit,QPlainTextEdit,QGroupBox)
from .ui import label,button,card
from .preferences import FEATURES,UNAVAILABLE


def build(window):
    w=window;values=w.store.settings();w.fields={};w.feature_fields={};w.device_fields={}
    page=QWidget();root=QVBoxLayout(page);root.setContentsMargins(0,0,0,0)
    root.addWidget(label('Make SIGNAL yours','heading'));root.addWidget(label('These are your defaults. Review each production in Studio before starting.','muted',True))
    row=QHBoxLayout();navigation=QListWidget();navigation.setFixedWidth(214);navigation.setSpacing(4);row.addWidget(navigation)
    w.settings_tabs=QStackedWidget();row.addWidget(w.settings_tabs,1);root.addLayout(row,1)
    pages=[]
    names=['General and appearance','Recording and replay','In-game overlay','Keyboard shortcuts','Performance','AI intelligence','Production defaults','Storage and library','Connected accounts','Privacy and updates']
    for name in names:
        navigation.addItem(name);body=QWidget();layout=QVBoxLayout(body);layout.setContentsMargins(18,10,18,18);layout.setSpacing(14)
        layout.addWidget(label(name,'heading'));panel,content=card();form=QFormLayout();form.setSpacing(13);content.addLayout(form);layout.addWidget(panel);layout.addStretch()
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(body);w.settings_tabs.addWidget(scroll);pages.append((layout,form))
    navigation.currentRowChanged.connect(w.settings_tabs.setCurrentIndex);navigation.setCurrentRow(0)
    w.settings_tabs.currentChanged.connect(navigation.setCurrentRow)
    def field(index,key,text,choices=None,bounds=None):
        value=values[key]
        if choices is not None:
            f=QComboBox();f.addItems(choices);f.setCurrentText(str(value));f.setMaximumWidth(350)
        elif type(value) is bool:f=QCheckBox();f.setChecked(value)
        elif bounds:
            f=QSpinBox() if type(value) is int else QDoubleSpinBox();f.setRange(*bounds);f.setValue(value);f.setMaximumWidth(180)
        else:f=QLineEdit(str(value))
        f.setToolTip(text);w.fields[key]=f;pages[index][1].addRow(text,f);return f
    pages[0][1].addRow(label('Premium dark appearance · Inter typography · follows Windows display scaling','muted',True))
    field(0,'tray_enabled','Keep SIGNAL available in the system tray');field(0,'startup','Start SIGNAL with Windows')
    for key,text,bounds in [('capture_fps','Frames per second',(15,60)),('capture_height','Maximum recording height',(480,2160)),('capture_bitrate','Recording bitrate (kb/s)',(2000,80000)),('replay_seconds','Replay duration (seconds)',(10,300))]:field(1,key,text,bounds=bounds)
    for key,text in [('capture_audio','Record game and system audio'),('capture_microphone','Record microphone'),('auto_record','Record detected games automatically'),('auto_capture','Enable automatic capture (recognized games only)'),('auto_replay','Keep replay buffer active for recognized games'),('replay_enabled','Keep replay buffer enabled')]:field(1,key,text)
    field(1,'capture_dir','Recording folder (blank uses SIGNAL storage)')
    for key,title in [('capture_audio_device','System audio device'),('capture_mic_device','Microphone device')]:
        f=QComboBox();f.addItem('Windows default',-1)
        if values[key]>=0:f.addItem('Previously selected device',values[key]);f.setCurrentIndex(1)
        w.device_fields[key]=f;pages[1][1].addRow(title,f)
    pages[1][1].addRow(button('Refresh audio devices',w.refresh_audio_devices));pages[1][1].addRow(button('Recover interrupted recordings',w.recover_capture))
    pages[2][1].addRow(label('Hidden on the desktop. Summon over a supported active windowed or borderless game. Escape closes it. Exclusive fullscreen and anti-cheat compatibility need game-specific testing.','muted',True))
    field(2,'overlay_position','Position',choices=['Top right','Top left','Bottom right','Bottom left'])
    field(2,'overlay_scale','Overlay size',bounds=(.7,1.5));field(2,'overlay_opacity','Opacity',bounds=(.35,1.0))
    for key,text in [('hotkey_record','Start / stop recording'),('hotkey_replay','Save replay'),('hotkey_bookmark','Bookmark'),('hotkey_overlay','Open / close overlay')]:field(3,key,text)
    profile=field(4,'mode','Resource profile',choices=['Light','Balanced','Unleashed'])
    pages[4][1].addRow(label('Light conserves CPU. Balanced shares resources. Unleashed prioritizes processing speed. Models unload when work ends or pauses.','muted',True))
    for key,text,bounds in [('threads','Worker threads',(1,8)),('cpu_percent','Worker CPU budget (%)',(5,100)),('memory_limit_mb','AI memory budget (MB)',(256,32768))]:field(4,key,text,bounds=bounds)
    for key,text in [('pause_on_stream','Pause heavy work during streaming'),('pause_on_game','Pause heavy work while a game runs')]:field(4,key,text)
    field(4,'game_processes','Additional game processes (comma separated)')
    def resource_profile(name):
        threads,cpu,ram={'Light':(2,25,10000),'Balanced':(4,50,10000),'Unleashed':(8,75,12288)}[name]
        for key,value in [('threads',threads),('cpu_percent',cpu),('memory_limit_mb',ram)]:w.fields[key].setValue(value)
    profile.currentTextChanged.connect(resource_profile)
    field(5,'speech','Understand spoken dialogue');field(5,'model','Speech model',choices=['large-v3','small','base','tiny'])
    field(5,'language','Speech language',choices=['mixed','auto','el','en']);field(5,'vocabulary','Names and gaming vocabulary')
    advanced=QGroupBox('Advanced model selection');advanced.setCheckable(True);advanced.setChecked(False);al=QVBoxLayout(advanced);ab=QWidget();af=QFormLayout(ab);ab.setVisible(False);advanced.toggled.connect(ab.setVisible);al.addWidget(ab)
    for key,title,choices in [('vision_model','Vision model',['qwen3vl8','qwen3vl','vision']),('reasoning_model','Reasoning model',['qwen3vl8','qwen3vl','writer']),('backend','Inference backend',['Auto','Vulkan','CPU'])]:
        f=QComboBox();f.addItems(choices);f.setCurrentText(values[key]);w.fields[key]=f;af.addRow(title,f)
    pages[5][1].addRow(advanced)
    engines=QGroupBox('Installed engines and optional downloads');engines.setCheckable(True);engines.setChecked(False);el=QVBoxLayout(engines);manager=w.models_page();manager.setVisible(False);engines.toggled.connect(manager.setVisible);el.addWidget(manager);pages[5][0].insertWidget(2,engines)
    field(6,'creative_mode','Creative approach',choices=['Shitpost','Montage','AI decides']);field(6,'output_format','Output format',choices=['Long-form','Short-form','Both','Custom aspect'])
    field(6,'short_duration','Portrait duration',choices=['Custom duration','15–30 seconds','30–60 seconds','60–180 seconds']);field(6,'long_duration','Landscape duration',choices=['AI duration','5–10 minutes','10–20 minutes','20–30 minutes'])
    field(6,'resolution','Output resolution',choices=['Source appropriate','720 × 1280','1080 × 1920']);field(6,'audio_mode','Audio treatment',choices=['Original','Balanced','Custom']);field(6,'audio_gain_db','Custom gain (dB)',bounds=(-12,6))
    field(6,'allow_reorder','Allow justified rearrangement');field(6,'online_assets','Allow optional public-domain audio searches')
    field(6,'strict_game_separation','One game per produced video (block unresolved identities)')
    permissions=QGroupBox('Advanced creative permissions');permissions.setCheckable(True);permissions.setChecked(False);vl=QVBoxLayout(permissions);vb=QWidget();vf=QFormLayout(vb);vb.setVisible(False);permissions.toggled.connect(vb.setVisible);vl.addWidget(vb)
    for key in FEATURES:
        f=QCheckBox();f.setChecked(values['features'][key]);f.setEnabled(key not in UNAVAILABLE);vf.addRow(key.replace('_',' ').capitalize(),f);w.feature_fields[key]=f
        if key=='audio_enhancement':vf.setRowVisible(f,False)
    pages[6][1].addRow(permissions)
    pages[6][1].addRow(label('Translations remain unavailable until real-language quality tests pass. Existing English is retained.','muted',True))
    w.export_field=QLineEdit(values['export_dir']);pages[7][1].addRow('Export folder',w.export_field);pages[7][1].addRow(button('Choose export folder',w.choose_export))
    w.watch_field=QPlainTextEdit('\n'.join(values['watch_dirs']));w.watch_field.setMaximumHeight(72);pages[7][1].addRow('Watched recording folders',w.watch_field)
    pages[7][1].addRow(button('Add recording folder',w.choose_watch));field(7,'auto_watch','Import watched recordings automatically')
    field(7,'cache_limit_gb','Cache limit (GiB)',bounds=(.1,100));field(7,'scratch_days','Scratch retention (days)',bounds=(1,90));field(7,'auto_cleanup','Clean disposable processing files');field(7,'model_dir','Central model folder (blank uses SIGNAL storage)')
    pages[7][1].addRow(button('Storage usage and cleanup',w.storage_dialog))
    field(8,'discord_enabled','Share optional Discord activity');field(8,'discord_app_id','Discord application ID')
    pages[8][1].addRow(label('Publishing uses assisted upload with your confirmation. No account password is collected.','muted',True));pages[8][1].addRow(button('Open Publishing',lambda:w.navigate(4)))
    pages[9][1].addRow(label('AI runs locally. Recordings are not uploaded for analysis. Optional public-domain asset searches and assisted publishing use the network. Model responses and production diagnostics stay on this PC.','muted',True))
    pages[9][1].addRow(label('Updates are manual. This release does not install drivers or change system services.','muted',True))
    footer=QHBoxLayout();footer.addStretch();footer.addWidget(button('Save preferences',w.save_settings,True));root.addLayout(footer)
    return page
