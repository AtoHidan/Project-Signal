"""SIGNAL's native media studio. Real library media, queue state and OS capture."""
import ctypes
import json
import os
from pathlib import Path
import threading
import time

from PySide6.QtCore import Qt,QTimer,QSize,QUrl,QAbstractNativeEventFilter,QObject,Signal,QItemSelectionModel
from PySide6.QtGui import QIcon,QPixmap,QPainter,QColor,QLinearGradient,QPainterPath,QDesktopServices,QAction
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QFrame,QVBoxLayout,QHBoxLayout,QGridLayout,
    QLabel,QPushButton,QStackedWidget,QListWidget,QListWidgetItem,QAbstractItemView,QComboBox,QLineEdit,
    QTabWidget,QScrollArea,QDialog,QFormLayout,QPlainTextEdit,QCheckBox,QSpinBox,QDoubleSpinBox,QSlider,
    QFileDialog,QMessageBox,QMenu,QSystemTrayIcon,QProgressBar,QGroupBox,QSplitter,QInputDialog)

from .ui import Window as Foundation,Preview,label,button,card,table,populate,duration,Bus
from .engine import Service
from .brand import icon

STYLE='''
QWidget { color:#ece9f4; font-family:Inter; font-size:13px; }
QMainWindow,QDialog { background:#101015; }
QFrame#sidebar { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #191820,stop:1 #111116); border-right:1px solid #2c2935; }
QFrame#card { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #222129,stop:1 #18181e); border:1px solid #38343f; border-radius:13px; }
QLabel#muted { color:#a8a1b7; }
QLabel#eyebrow { color:#b8a6cf; font-size:10px; letter-spacing:1px; }
QLabel#heading { font-size:26px; font-weight:650; }
QLabel#sectionTitle { font-size:16px; font-weight:650; color:#eee8f6; }
QPushButton#link { border:0; background:transparent; color:#c798ec; padding:2px 5px; }
QPushButton#link:hover { color:#e8c9ff; }
QLabel#heroTitle { font-size:32px; font-weight:750; color:#ede2ff; }
QLabel#pill { background:#352342; color:#dbc1ff; border:1px solid #664486; border-radius:9px; padding:4px 9px; }
QPushButton { background:#2b2833; border:1px solid #494251; border-radius:7px; padding:9px 13px; font-weight:550; }
QPushButton:hover { background:#3c314c; border-color:#a176cd; }
QPushButton:pressed { background:#251b33; }
QPushButton:disabled { color:#726c7e; background:#211e28; border-color:#302b39; }
QPushButton#primary { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #8251b4,stop:1 #442365); border:1px solid #bc81f5; color:#faf5ff; }
QPushButton#primary:hover { background:#8452b7; }
QPushButton#nav { text-align:left; padding:12px 15px; background:transparent; border:1px solid transparent; color:#beb6cb; font-weight:500; }
QPushButton#nav:checked { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #62358b,stop:1 #2b203c); border:1px solid #8052ac; color:white; }
QPushButton#nav:hover { background:#2b2238; color:#f3e8ff; }
QLineEdit,QPlainTextEdit,QSpinBox,QDoubleSpinBox,QComboBox { background:#17151e; border:1px solid #494151; border-radius:6px; padding:7px; selection-background-color:#65418a; }
QLineEdit:focus,QPlainTextEdit:focus,QSpinBox:focus,QComboBox:focus { border-color:#af70e8; }
QComboBox QAbstractItemView { background:#241e2e; selection-background-color:#583678; }
QListWidget { background:transparent; border:0; outline:0; }
QListWidget::item { background:#201e27; border:1px solid #393340; border-radius:9px; padding:8px; }
QListWidget::item:hover { background:#302539; border-color:#85619f; }
QListWidget::item:selected { background:#3c2852; border-color:#b780ed; }
QTableWidget { background:#19161f; alternate-background-color:#211c28; border:1px solid #3b3345; border-radius:8px; selection-background-color:#4a2f63; gridline-color:#302937; }
QHeaderView::section { background:#292331; color:#c4b5d5; padding:10px; border:0; font-size:11px; }
QTableWidget::item { padding:7px; }
QScrollArea { background:transparent; border:0; }
QScrollArea > QWidget > QWidget { background:transparent; }
QScrollBar:vertical { background:#15121b; width:7px; }
QScrollBar::handle:vertical { background:#554460; border-radius:3px; min-height:28px; }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }
QProgressBar { border:0; background:#393140; border-radius:3px; height:6px; color:transparent; }
QProgressBar::chunk { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #8d40d2,stop:1 #d5a6ff); border-radius:3px; }
QCheckBox { spacing:9px; }
QCheckBox::indicator { width:17px; height:17px; background:#21192b; border:1px solid #756281; border-radius:4px; }
QCheckBox::indicator:checked { background:#a562d9; border-color:#dcafff; }
QTabWidget::pane { border:0; margin-top:10px; }
QTabBar::tab { padding:10px 20px; background:transparent; color:#ada1bb; border-bottom:2px solid transparent; }
QTabBar::tab:selected { color:#e4c9ff; border-bottom:2px solid #b66aff; }
QGroupBox { border:1px solid #403548; border-radius:8px; margin-top:15px; padding-top:15px; }
QGroupBox::title { color:#cfb3e8; subcontrol-origin:margin; padding:0 8px; }
QSlider::groove:horizontal { height:4px; background:#42354d; border-radius:2px; }
QSlider::handle:horizontal { background:#c383f5; width:12px; margin:-4px 0; border-radius:6px; }
QToolTip,QMenu { background:#2b2036; color:#efe3fc; border:1px solid #705186; padding:6px; }
QMenu::item { padding:7px 18px; }
QMenu::item:selected { background:#563474; }
'''

NAV_PATHS=[
 'M3 10 12 3l9 7M5 9v12h5v-7h4v7h5V9',
 'M3 6h7l2 3h9v12H3zM3 6V3h7l2 3h9v3',
 'M3 8h18v13H3zM3 3h18v5H3zM8 3 5 8m9-5-3 5m9-5-3 5',
 'm12 3 10 5-10 5L2 8zm-9 9 9 5 9-5m-18 5 9 5 9-5',
 'M12 16V3m-5 5 5-5 5 5M4 14v7h16v-7',
 'M4 21V12m6 9V7m6 14V3m5 18V9',
 'm10 3 4 0 1 3 3 1 3-1 2 4-2 2v3l2 2-2 4-3-1-3 1-1 3h-4l-1-3-3-1-3 1-2-4 2-2v-3l-2-2 2-4 3 1 3-1zm2 6a4 4 0 1 0 0 8 4 4 0 0 0 0-8',
 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18m0 5a4 4 0 1 0 0 8 4 4 0 0 0 0-8',
 'm12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5zm8-2v5m-2.5-2.5h5']


def nav_icon(index):
    from PySide6.QtSvg import QSvgRenderer
    image=QPixmap(24,24);image.fill(Qt.GlobalColor.transparent)
    painter=QPainter(image)
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 26"><path d="{NAV_PATHS[index]}" fill="none" stroke="#d2bfdc" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    QSvgRenderer(svg.encode()).render(painter);painter.end()
    return QIcon(image)


class Hero(QFrame):
    def __init__(self):
        super().__init__();self.image=QPixmap();self.setMinimumHeight(190)
    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path=QPainterPath();path.addRoundedRect(self.rect().adjusted(0,0,-1,-1),14,14);painter.setClipPath(path)
        painter.fillRect(self.rect(),QColor('#21192d'))
        if not self.image.isNull():
            image=self.image.scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatioByExpanding,Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap((self.width()-image.width())//2,(self.height()-image.height())//2,image)
        shade=QLinearGradient(0,0,self.width(),0);shade.setColorAt(0,QColor(17,15,24,247));shade.setColorAt(1,QColor(21,13,32,100))
        painter.fillRect(self.rect(),shade);painter.setPen(QColor('#51405f'));painter.drawPath(path)


def media_list(strip=False):
    widget=QListWidget();widget.setViewMode(QListWidget.ViewMode.IconMode)
    widget.setResizeMode(QListWidget.ResizeMode.Adjust);widget.setMovement(QListWidget.Movement.Static)
    widget.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    widget.setIconSize(QSize(264,149));widget.setGridSize(QSize(282,228));widget.setSpacing(7)
    widget.setWordWrap(True)
    if strip:
        widget.setWrapping(False);widget.setFixedHeight(151);widget.setIconSize(QSize(156,88));widget.setGridSize(QSize(174,143))
        widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    from .media_cards import MediaCards
    widget.setItemDelegate(MediaCards(widget,strip))
    return widget


def fill_media(widget,rows,store,clips=False):
    selected={i.data(Qt.ItemDataRole.UserRole) for i in widget.selectedItems()}
    widget.clear()
    for row in rows:
        path=Path(row['path']);exists=path.is_file()
        thumbnail=Path(row['thumbnail']) if clips else store.root/'thumbs'/f"{row['id']}.jpg"
        name=row.get('title') or row.get('name') or path.stem
        if clips:detail=f"{row.get('creative_mode','Shitpost')} · {row['state']}"
        else:
            info=json.loads(row['info']);detail=f"{duration(info['duration'])} · {info['bytes']/1024**3:.2f} GB"
        if row.get('protected'):detail+=' · Protected'
        name=('★ ' if row.get('favorite') else '')+name
        item=QListWidgetItem(QIcon(str(thumbnail)),name+'\n'+(detail if exists else 'File unavailable · locate or re-import'))
        item.setData(Qt.ItemDataRole.UserRole,row['id']);item.setToolTip(str(path)+'\n'+detail)
        if not exists:item.setForeground(QColor('#8d819b'))
        widget.addItem(item)
        if row['id'] in selected:item.setSelected(True)


class Hotkeys(QAbstractNativeEventFilter):
    def __init__(self,window):super().__init__();self.window=window;self.actions={};self.errors=[]
    def register(self):
        from .desktop import shortcut
        self.close();self.errors=[]
        for index,action in enumerate(('record','replay','bookmark','overlay'),1):
            try:
                modifiers,key=shortcut(self.window.store.settings()['hotkey_'+action])
                if not ctypes.windll.user32.RegisterHotKey(None,0x5100+index,modifiers,key):raise OSError('Shortcut is in use by another application.')
                self.actions[0x5100+index]=action
            except Exception as exc:self.errors.append(action+': '+str(exc))
    def nativeEventFilter(self,event_type,message):
        from ctypes import wintypes
        msg=wintypes.MSG.from_address(int(message))
        if msg.message==0x312 and msg.wParam in self.actions:
            action=self.actions[msg.wParam]
            self.window.toggle_overlay() if action=='overlay' else self.window.capture.request(action)
            return True,0
        return False,0
    def close(self):
        for identity in self.actions:ctypes.windll.user32.UnregisterHotKey(None,identity)
        self.actions={}


class Overlay(QDialog):
    def __init__(self,window):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint)
        self.window=window;self.setWindowTitle('SIGNAL overlay');self.setStyleSheet(STYLE)
        options=window.store.settings();self.resize(int(420*options['overlay_scale']),310)
        self.setWindowOpacity(options['overlay_opacity'])
        root=QVBoxLayout(self);root.setContentsMargins(15,15,15,15)
        frame,layout=card();root.addWidget(frame)
        heading=QHBoxLayout();mark=QLabel();mark.setPixmap(icon().pixmap(32,32));heading.addWidget(mark)
        heading.addWidget(label('SIGNAL','heading'));heading.addStretch();heading.addWidget(button('×',self.dismiss));layout.addLayout(heading)
        self.status=label('Capture ready','muted',True);layout.addWidget(self.status)
        row=QHBoxLayout()
        self.record=button('Record',lambda:window.capture.request('record'),True);row.addWidget(self.record)
        row.addWidget(button('Save replay',lambda:window.capture.request('replay')));layout.addLayout(row)
        row=QHBoxLayout();row.addWidget(button('Bookmark',lambda:window.capture.request('bookmark')))
        self.buffer=button('Enable replay',lambda:window.capture.request('buffer'));row.addWidget(self.buffer);layout.addLayout(row)
        form=QFormLayout();self.duration=QSpinBox();self.duration.setRange(10,300)
        self.duration.setValue(options['replay_seconds']);self.duration.valueChanged.connect(lambda value:window.save_quick('replay_seconds',value))
        form.addRow('Replay duration (seconds)',self.duration)
        mic=QCheckBox('Microphone on next capture');mic.setChecked(options['capture_microphone']);mic.toggled.connect(lambda v:window.save_quick('capture_microphone',v))
        form.addRow(mic);layout.addLayout(form)
        system=QCheckBox('Game / system audio on next capture');system.setChecked(options['capture_audio']);system.toggled.connect(lambda v:window.save_quick('capture_audio',v));form.addRow(system)
        layout.addWidget(button('Review most recent creation',lambda:(self.dismiss(),window.review_latest())))
        layout.addWidget(button('Capture settings',lambda:(self.hide(),window.showNormal(),window.navigate(6),window.settings_tabs.setCurrentIndex(1))))
        self.recent=label('','muted',True);layout.addWidget(self.recent)
        self.thumbnail=QLabel();self.thumbnail.setMaximumHeight(78);layout.addWidget(self.thumbnail)
        self.thumbnail.setPixmap(window.hero.image.scaled(136,77,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        latest=window.store.rows('SELECT name FROM recordings WHERE hidden=0 ORDER BY id DESC LIMIT 1')
        self.recent.setText('Recent: '+latest[0]['name'][:45] if latest else 'No recordings yet')
        self.game=None;self.focus_timer=QTimer(self);self.focus_timer.setInterval(120);self.focus_timer.timeout.connect(self.check_game)
    def check_game(self):
        from .game_context import context_active
        if self.game and not context_active(self.game['hwnd'],int(self.winId())):self.hide()
    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape:self.dismiss();event.accept()
        else:super().keyPressEvent(event)
    def dismiss(self):
        if self.game:
            from .game_context import restore
            restore(self.game['hwnd'],int(self.winId()))
        self.hide()
    def hideEvent(self,event):self.focus_timer.stop();super().hideEvent(event)
    def showEvent(self,event):
        super().showEvent(event)
        options=self.window.store.settings();position=options['overlay_position']
        if self.game:
            left,top,right,bottom=self.game['rect'];self.move(left+24 if 'left' in position else right-self.width()-24,top+24 if 'Top' in position else bottom-self.height()-24);self.focus_timer.start()
        else:self.hide()


class StudioWindow(Foundation):
    def __init__(self,store,start_service=True):
        QMainWindow.__init__(self)
        self.store=store;self.service=Service(store);self.tasks=[];self.bus=Bus(self)
        self.bus.done.connect(self.task_done);self.bus.error.connect(self.show_error);self.bus.message.connect(self.set_notice)
        self.busy=False;self.library_ids=[];self.job_ids=[];self.clip_ids=[];self.publish_ids=[]
        self.last_signature=None;self.session_overrides={};self.quitting=False;self.started_service=start_service
        from .native_capture import capture_backend
        self.capture=capture_backend(store,self.bus.message.emit);self.overlay=None;self.hotkeys=None;self.tray=None
        self.service.capture=self.capture
        self.discord=None;self.discord_worker=None;self.last_discord=0
        self.indicator=None
        self.shutdown_timer=None
        self.setWindowTitle('SIGNAL · Gaming Studio');self.setWindowIcon(icon());self.setMinimumSize(960,640)
        available=QApplication.primaryScreen().availableGeometry();self.resize(min(1480,available.width()-32),min(960,available.height()-48));self.setAcceptDrops(True)
        central=QWidget();self.setCentralWidget(central);root=QHBoxLayout(central);root.setContentsMargins(0,0,0,0);root.setSpacing(0)
        side=QFrame();side.setObjectName('sidebar');side.setFixedWidth(197);nav=QVBoxLayout(side);nav.setContentsMargins(12,22,12,18);nav.setSpacing(7)
        brand=QHBoxLayout();mark=QLabel();mark.setPixmap(icon().pixmap(45,45));brand.addWidget(mark)
        title=QVBoxLayout();project=label('P R O J E C T','eyebrow');title.addWidget(project)
        name=label('SIGNAL');name.setStyleSheet('font-size:24px;font-weight:800;letter-spacing:2px;');title.addWidget(name);brand.addLayout(title);nav.addLayout(brand);nav.addSpacing(28)
        self.nav_buttons=[]
        for index,name in enumerate(('Home','Library','Studio','Learning','Publishing','Analytics','Settings')):
            action=button('  '+name,lambda checked=False,n=index:self.navigate(n));action.setIcon(nav_icon(index));action.setIconSize(QSize(22,22));action.setObjectName('nav');action.setCheckable(True)
            nav.addWidget(action);self.nav_buttons.append(action)
        nav.addStretch()
        resources,content=card();content.setContentsMargins(12,13,12,13)
        content.addWidget(label('AI Engine','eyebrow'));self.resource_label=label('','muted',True);content.addWidget(self.resource_label)
        self.queue_count=label('','muted');content.addWidget(self.queue_count);self.memory=label('','muted');content.addWidget(self.memory);nav.addWidget(resources)
        from . import __version__
        nav.addWidget(label('SIGNAL  '+__version__,'muted'));root.addWidget(side)
        main=QVBoxLayout();main.setContentsMargins(21,16,21,12);main.setSpacing(10)
        top=QHBoxLayout();self.breadcrumb=label('HOME','eyebrow');top.addWidget(self.breadcrumb);top.addStretch()
        self.capture_status=label('Capture ready','muted');top.addWidget(self.capture_status)
        top.addWidget(button('Overlay',self.toggle_overlay));top.addWidget(button('Import footage  +',self.import_files));main.addLayout(top)
        self.pages=QStackedWidget()
        for page in (self.home(),self.media_library(),self.studio(),self.learning_page(),self.publishing(),self.analytics_page(),self.settings()):self.pages.addWidget(page)
        main.addWidget(self.pages,1);self.notice=label('Ready. Capture gameplay or import a recording.','muted');self.notice.setWordWrap(True);main.addWidget(self.notice)
        root.addLayout(main,1);self.navigate(0)
        self.timer=QTimer(self);self.timer.timeout.connect(self.refresh);self.timer.start(2000);self.refresh()
        self.indicator_timer=QTimer(self);self.indicator_timer.setInterval(500);self.indicator_timer.timeout.connect(self.update_indicator);self.indicator_timer.start()
        if start_service:
            self.service.start();self.capture.start();self.hotkeys=Hotkeys(self);self.hotkeys.register();QApplication.instance().installNativeEventFilter(self.hotkeys)
            self.setup_tray()
            if self.hotkeys.errors:self.set_notice('Global shortcut setup: '+'; '.join(self.hotkeys.errors))

    def navigate(self,index):
        self.pages.setCurrentIndex(index)
        for n,b in enumerate(self.nav_buttons):b.setChecked(n==index)
        self.breadcrumb.setText(('HOME','LIBRARY','STUDIO','LEARNING','PUBLISHING','ANALYTICS','SETTINGS')[index])
        if index==5:self.refresh_analytics()

    def home(self):
        page=QWidget();layout=QGridLayout(page);layout.setContentsMargins(0,0,0,0);layout.setSpacing(13);layout.setColumnStretch(0,7);layout.setColumnStretch(1,4)
        self.hero=Hero();hero=QVBoxLayout(self.hero);hero.setContentsMargins(23,24,23,20);hero.setSpacing(9)
        self.hero.setMaximumHeight(220)
        hero.addWidget(label('Welcome to <span style="color:#bf7afa">SIGNAL</span>','heroTitle'))
        hero.addWidget(label('Capture. Create. Learn. Publish.','muted'));hero.addStretch()
        actions=QHBoxLayout();actions.setSpacing(9)
        self.record_button=button('Record gameplay',lambda:self.capture.request('record'),True);self.record_button.setIcon(nav_icon(7))
        self.produce=button('Auto Produce',self.produce_all);self.produce.setIcon(nav_icon(8))
        edit=button('Auto Edit',self.begin_edit);edit.setIcon(nav_icon(2));reference=button('From reference',lambda:self.navigate(3));reference.setIcon(nav_icon(3))
        for action in (self.record_button,self.produce,edit,reference):
            action.setMinimumHeight(67);actions.addWidget(action)
        hero.addLayout(actions);layout.addWidget(self.hero,0,0)
        queue_frame,queue_layout=card();self.queue_layout=queue_layout
        heading=QHBoxLayout();heading.addWidget(label('Production Queue','sectionTitle'));heading.addStretch();heading.addWidget(button('View all →',lambda:self.navigate(2)));queue_layout.addLayout(heading)
        self.home_jobs=[]
        for _ in range(3):
            frame=QFrame();row=QHBoxLayout(frame);row.setContentsMargins(0,3,0,3);text=QVBoxLayout();name=label('');stage=label('','muted');stage.setWordWrap(True);progress=QProgressBar();progress.setRange(0,1000)
            text.addWidget(name);text.addWidget(progress);text.addWidget(stage);row.addLayout(text,1);pause=button('Ⅱ');row.addWidget(pause);queue_layout.addWidget(frame);self.home_jobs.append((frame,name,stage,progress,pause))
        self.queue_empty=label('Your production queue is clear.','muted',True);queue_layout.addWidget(self.queue_empty);queue_layout.addStretch();layout.addWidget(queue_frame,0,1)
        recordings,rl=card();rl.setContentsMargins(12,12,12,5);heading=QHBoxLayout();heading.addWidget(label('Recent Recordings','sectionTitle'));heading.addStretch();heading.addWidget(button('View library →',lambda:self.navigate(1)));rl.addLayout(heading)
        self.recent_recordings=media_list(True);self.recent_recordings.itemDoubleClicked.connect(lambda item:self.open_recording(item.data(Qt.ItemDataRole.UserRole)))
        rl.addWidget(self.recent_recordings);layout.addWidget(recordings,1,0)
        learning,ll=card();ll.addWidget(label('Continue Learning','sectionTitle'));self.learning_summary=label('Teach SIGNAL what makes a moment work.','muted',True);ll.addWidget(self.learning_summary)
        ll.addWidget(button('Open Learning Studio →',lambda:self.navigate(3)));ll.addStretch();layout.addWidget(learning,1,1)
        creations,cl=card();cl.setContentsMargins(12,12,12,5);heading=QHBoxLayout();heading.addWidget(label('Recent Creations','sectionTitle'));heading.addStretch();heading.addWidget(button('View creations →',lambda:(self.navigate(1),self.library_tabs.setCurrentIndex(1))));cl.addLayout(heading)
        self.recent_creations=media_list(True);self.recent_creations.itemDoubleClicked.connect(lambda item:self.open_creation(item.data(Qt.ItemDataRole.UserRole)));cl.addWidget(self.recent_creations);layout.addWidget(creations,2,0)
        quick,ql=card();ql.addWidget(label('Quick Capture Settings','sectionTitle'));form=QFormLayout()
        options=self.store.settings();self.quick_duration=QSpinBox();self.quick_duration.setRange(10,300);self.quick_duration.setValue(options['replay_seconds'])
        self.quick_duration.valueChanged.connect(lambda value:self.save_quick('replay_seconds',value));form.addRow('Replay duration (seconds)',self.quick_duration)
        self.quick_quality=QComboBox();self.quick_quality.addItems(['1080p · 60 FPS','1440p · 60 FPS','1080p · 30 FPS','720p · 30 FPS']);self.quick_quality.setCurrentText(f"{options['capture_height']}p · {options['capture_fps']} FPS")
        self.quick_quality.currentTextChanged.connect(self.set_quality);form.addRow('Recording quality',self.quick_quality)
        self.quick_mic=QCheckBox('Microphone');self.quick_mic.setChecked(options['capture_microphone']);self.quick_mic.toggled.connect(lambda v:self.save_quick('capture_microphone',v));form.addRow(self.quick_mic)
        ql.addLayout(form);self.buffer_button=button('Enable replay buffer',lambda:self.capture.request('buffer'));ql.addWidget(self.buffer_button);ql.addWidget(label('Audio and quality changes apply to the next capture.','muted',True));layout.addWidget(quick,2,1)
        continuation,co=card();co.setContentsMargins(15,12,15,12);co.addWidget(label('Continue Project','sectionTitle'));self.continue_project=label('Import or capture your next session.','muted',True);co.addWidget(self.continue_project)
        co.addWidget(button('Open project library →',lambda:self.navigate(1)));layout.addWidget(continuation,3,0)
        publish,pl=card();pl.setContentsMargins(15,12,15,12);pl.addWidget(label('Ready to Publish','sectionTitle'));self.publish_summary=label('','muted',True);pl.addWidget(self.publish_summary)
        self.review_ready=button('Review creation →',self.review_latest,True);pl.addWidget(self.review_ready);layout.addWidget(publish,3,1)
        layout.setRowStretch(0,4);layout.setRowStretch(1,3);layout.setRowStretch(2,3);layout.setRowStretch(3,1)
        for control in page.findChildren(QPushButton):
            if control.text().startswith(('View ','Open Learning')):control.setObjectName('link')
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(page);return scroll

    def media_library(self):
        page,layout=self.page('Your library','Recordings and creations, with originals protected by default.')
        controls=QHBoxLayout();self.search=QLineEdit();self.search.setPlaceholderText('Search recordings, titles or games…');self.search.textChanged.connect(self.refresh_media);controls.addWidget(self.search,1)
        self.media_filter=QComboBox();self.media_filter.addItems(['All media','Favorites','Protected','Review','Approved','Rejected','Missing files']);self.media_filter.currentTextChanged.connect(self.refresh_media);controls.addWidget(self.media_filter)
        self.media_sort=QComboBox();self.media_sort.addItems(['Newest first','Oldest first','Name']);self.media_sort.currentTextChanged.connect(self.refresh_media);controls.addWidget(self.media_sort);layout.addLayout(controls)
        self.library_tabs=QTabWidget();self.recording_list=media_list();self.clip_list=media_list()
        self.recording_list.itemDoubleClicked.connect(lambda item:self.open_recording(item.data(Qt.ItemDataRole.UserRole)))
        self.clip_list.itemDoubleClicked.connect(lambda item:self.open_creation(item.data(Qt.ItemDataRole.UserRole)))
        for widget in (self.recording_list,self.clip_list):
            widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);widget.customContextMenuRequested.connect(lambda pos,w=widget:self.media_menu(w,pos))
            remove=QAction('Remove selected media…',widget);remove.setShortcut('Delete');remove.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut);remove.triggered.connect(self.delete_media);widget.addAction(remove)
        self.library_tabs.addTab(self.recording_list,'Recordings');self.library_tabs.addTab(self.clip_list,'Creations');layout.addWidget(self.library_tabs,1)
        actions=QHBoxLayout()
        for text,callback in [('Auto Produce',self.produce_selected),('Auto Edit',self.edit_selected),('Review',self.review_selected),('Locate file',self.locate_media),('Assign game…',self.assign_game),('Favorite',lambda:self.flag_media('favorite')),('Remove…',self.delete_media)]:actions.addWidget(button(text,callback,text=='Auto Produce'))
        layout.addLayout(actions);return page

    def studio(self):
        page,layout=self.page('Make something worth watching','Creative direction is optional. Each output format receives its own edit from the original recording.')
        setup,sl=card();form=QFormLayout();options=self.store.settings()
        self.creative_mode=QComboBox();self.creative_mode.addItems(['Shitpost','Montage','AI decides']);self.creative_mode.setCurrentText(options['creative_mode'])
        self.output_format=QComboBox();self.output_format.addItems(['Short-form','Long-form','Both','Custom aspect']);self.output_format.setCurrentText(options['output_format'])
        self.creative_text=QPlainTextEdit(options['creative_direction']);self.creative_text.setPlaceholderText('Keep the awkward conversation. Fewer effects. Let the punchline land.');self.creative_text.setMaximumHeight(70)
        form.addRow('Creative mode',self.creative_mode);form.addRow('Output formats',self.output_format);form.addRow('Creative direction',self.creative_text);sl.addLayout(form)
        actions=QHBoxLayout();actions.addWidget(button('Auto Produce selected',self.produce_selected,True));actions.addWidget(button('Auto Edit selected',self.edit_selected));actions.addWidget(button('Retain direction as preference',self.retain_direction));actions.addWidget(button('Add references',lambda:self.navigate(3)));sl.addLayout(actions);layout.addWidget(setup)
        self.studio_tabs=QTabWidget();jobs=self.jobs_page();self.jobs_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection);self.studio_tabs.addTab(jobs,'Production queue')
        review=QWidget();rl=QVBoxLayout(review);self.studio_viewer=None;self.review_layout=rl;rl.addWidget(label('Review the executed edit with its waveform and cut markers.','muted',True));rl.addWidget(button('Load selected production',self.load_studio_review,True));self.studio_tabs.addTab(review,'Player and timeline');layout.addWidget(self.studio_tabs,1)
        controls=QHBoxLayout();controls.addWidget(button('Reconfigure selected job',self.reconfigure_job));controls.addWidget(button('Remove selected queue entries',self.remove_selected_jobs));controls.addWidget(button('Clear finished queue entries',self.clear_jobs));controls.addWidget(button("Editor's summary",self.job_summary));layout.addLayout(controls);return page

    def load_studio_review(self):
        row=self.jobs_table.currentRow()
        if not 0<=row<len(self.job_ids):self.set_notice('Select a completed production in the queue first.');return
        clips=self.store.rows('SELECT * FROM clips WHERE job_id=? ORDER BY id DESC',(self.job_ids[row],))
        if not clips:self.set_notice('This production has no completed export. Open Details for its status.');return
        from .playback import MediaViewer
        if self.studio_viewer is None:self.studio_viewer=MediaViewer(self.store,self);self.review_layout.addWidget(self.studio_viewer,1)
        path=Path(clips[0]['path']);plan=path.parent/'edit-plan.json';spans=json.loads(plan.read_text(encoding='utf-8'))['spans'] if plan.exists() else [];cursor=0;marks=[]
        for span in spans:marks.append({'time':cursor});cursor+=(span['end']-span['start'])/span['speed']+span.get('freeze',0)
        self.studio_viewer.load(path,marks);self.studio_tabs.setCurrentIndex(1)

    def learning_page(self):
        page,layout=self.page('Learning Studio','Reference techniques, reviewed by you. Approved preferences guide later productions without retraining a model.')
        actions=QHBoxLayout();actions.addWidget(button('Add local references',self.add_references,True));actions.addWidget(button('Save reference URL',self.add_reference_url));actions.addWidget(button('Review / annotate',self.review_reference));actions.addWidget(button('Export creative knowledge',self.export_learning));layout.addLayout(actions)
        self.learning_table=table(['Reference','Creative mode','Analysis','Review']);self.learning_table.doubleClicked.connect(lambda _:self.review_reference());layout.addWidget(self.learning_table,1)
        layout.addWidget(label('URLs retain your notes and metadata only. SIGNAL downloads no protected reference footage. Local references run in the same bounded queue as production.','muted',True));return page

    def publishing(self):
        page,layout=self.page('Ready to publish','Assisted publishing · SIGNAL prepares the exact video and metadata; you confirm the upload on the platform.')
        self.publish_table=table(['Clip','Title','Review status','File']);layout.addWidget(self.publish_table,1)
        row=QHBoxLayout();self.platform=QComboBox();self.platform.addItems(['YouTube','YouTube Shorts','TikTok','Instagram Reels']);row.addWidget(self.platform)
        row.addWidget(button('Prepare assisted upload',self.prepare_publish,True));row.addWidget(button('Copy metadata',self.copy_publish));row.addWidget(button('Open video folder',lambda:self.open_clip_folder(True)));layout.addLayout(row)
        self.publication_table=table(['Publication','Platform','State','Published link']);layout.addWidget(self.publication_table,1)
        row=QHBoxLayout();row.addWidget(button('Continue / retry',self.continue_publish));row.addWidget(button('Cancel',lambda:self.publication_state('cancelled')));row.addWidget(button('Confirm published link',self.confirm_publication));layout.addLayout(row)
        layout.addWidget(label('Direct OAuth uploads and platform scheduling require registered platform applications. No account password or token is requested for assisted publishing.','muted',True));return page

    def settings(self):
        from .settings_ui import build
        return build(self)

    def capture_settings(self):
        body=QWidget();form=QFormLayout(body);form.setSpacing(13);values=self.store.settings()
        for key,title,lo,hi in [('replay_seconds','Replay duration (seconds)',10,300),('capture_fps','Capture FPS',15,60),('capture_height','Maximum capture height',480,2160),('capture_bitrate','Capture bitrate (kb/s)',2000,80000),('scratch_days','Keep completed scratch (days)',1,90)]:
            field=QSpinBox();field.setRange(lo,hi);field.setValue(values[key]);self.fields[key]=field;form.addRow(title,field)
        for key,title in [('capture_audio','Capture system / game audio'),('capture_microphone','Capture microphone (separate tracks when enabled)'),('auto_record','Automatically record detected supported games'),('auto_process_capture','Automatically produce saved captures'),('overlay_indicator','Show compact recording indicator'),('pause_on_game','Defer AI while a supported game is running'),('tray_enabled','Keep SIGNAL running in the system tray'),('startup','Start SIGNAL with Windows'),('auto_cleanup','Automatically clean expired scratch and bounded caches'),('online_assets','Allow optional licensed online audio discovery'),('noise_reduction','Optional audio noise reduction'),('discord_enabled','Enable optional Discord Rich Presence'),('discord_humorous','Use humorous Discord status text'),('discord_game','Show game names / allow SIGNAL presence during games'),('discord_elapsed','Show elapsed time in Discord')]:
            field=QCheckBox(title);field.setChecked(values[key]);self.fields[key]=field;form.addRow(field)
        for key,title in [('capture_dir','Recording location (blank = app data)'),('model_dir','Central AI model location (blank = app data)'),('hotkey_record','Record shortcut'),('hotkey_replay','Save replay shortcut'),('hotkey_bookmark','Bookmark shortcut'),('hotkey_overlay','Overlay shortcut'),('discord_app_id','Discord application ID')]:
            field=QLineEdit(str(values[key]));self.fields[key]=field;form.addRow(title,field)
        from .desktop import shortcut
        for key,title,lo,hi in [('overlay_opacity','Overlay opacity',0.35,1.0),('overlay_scale','Overlay scale',0.7,1.5),('cache_limit_gb','Speech / processing cache limit (GiB)',0.1,100),('music_volume','Background music volume',0,0.5),('sfx_volume','Sound effect volume',0,0.8)]:
            field=QDoubleSpinBox();field.setRange(lo,hi);field.setSingleStep(0.05);field.setValue(values[key]);self.fields[key]=field;form.addRow(title,field)
        for key,title,choices in [('overlay_position','Overlay position',['Top right','Top left','Bottom right','Bottom left']),('creative_mode','Default creative mode',['Shitpost','Montage','AI decides']),('output_format','Default output formats',['Short-form','Long-form','Both','Custom aspect']),('short_duration','Short-form target',['Custom duration','15–30 seconds','30–60 seconds','60–180 seconds']),('long_duration','Long-form target',['AI duration','5–10 minutes','10–20 minutes','20–30 minutes'])]:
            field=QComboBox();field.addItems(choices);field.setCurrentText(values[key]);self.fields[key]=field;form.addRow(title,field)
        self.device_fields={}
        for key,title in [('capture_audio_device','System audio device'),('capture_mic_device','Microphone device')]:
            field=QComboBox();field.addItem('Windows default',-1);field.setToolTip('Refresh to list current WASAPI input and loopback endpoints. Application-only audio isolation is unavailable.')
            if values[key]>=0:field.addItem(f"Selected endpoint #{values[key]} (refresh devices to inspect)",values[key]);field.setCurrentIndex(1)
            self.device_fields[key]=field;form.addRow(title,field)
        form.addRow(button('Refresh audio devices',self.refresh_audio_devices))
        form.addRow(label('Desktop capture is external. Protected or exclusive-fullscreen content may be unavailable. Overlay falls back to global shortcuts and tray notifications. Capture includes the desktop; close private windows before recording.','muted',True))
        form.addRow(button('Recover interrupted recordings',self.recover_capture))
        form.addRow(button('Save settings',self.save_settings,True));form.addRow(button('Storage management',self.storage_dialog))
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(body);return scroll

    def selected_recording(self):
        item=self.recording_list.currentItem()
        if item is None:
            self.navigate(1);self.library_tabs.setCurrentIndex(0);self.set_notice('Select footage in the recording library.');return None
        rows=self.store.rows('SELECT * FROM recordings WHERE id=?',(item.data(Qt.ItemDataRole.UserRole),));return rows[0] if rows else None

    def selected_clip(self,publishing=False):
        if publishing:return super().selected_clip(True)
        item=self.clip_list.currentItem()
        if item:
            rows=self.store.rows('SELECT * FROM clips WHERE id=?',(item.data(Qt.ItemDataRole.UserRole),));return rows[0] if rows else None
        self.set_notice('Select a creation to review.');return None

    def queue_recording(self,recording_id,workflow=None):
        return self.configure_production([recording_id],workflow or 'Auto Produce')

    def configure_production(self,ids,workflow,options=None):
        from .production_ui import ProductionDialog
        from .preferences import merged
        recordings=[r for identity in sorted(set(ids)) for r in self.store.rows('SELECT * FROM recordings WHERE id=?',(identity,))]
        if not recordings:return []
        if options is None:
            profile=self.store.rows('SELECT options FROM profiles WHERE name=? COLLATE NOCASE',(recordings[0]['game'],))
            options=merged(self.store.settings(),json.loads(profile[0]['options']) if profile else {},self.session_overrides)
            options.update(creative_mode=self.creative_mode.currentText(),creative_direction=self.creative_text.toPlainText(),output_format=self.output_format.currentText())
        dialog=ProductionDialog(self.store,recordings,options,workflow,self)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return []
        options=dialog.result_options
        self.store.save_settings(options)
        self.creative_mode.setCurrentText(options['creative_mode']);self.output_format.setCurrentText(options['output_format']);self.creative_text.setPlainText(options['creative_direction'])
        jobs=[self.store.enqueue(r['id'],options) for r in recordings]
        self.last_signature=None;self.refresh();self.navigate(2);self.set_notice(f'{len(recordings)} source recording(s) started. Configuration saved with each job.')
        return jobs

    def produce_selected(self):self.queue_selected('Auto Produce')
    def edit_selected(self):self.queue_selected('Auto Edit')
    def queue_selected(self,workflow):
        # A selection survives page navigation, so Studio's one-action controls work.
        if self.library_tabs.currentIndex()==1:
            ids={self.store.rows('SELECT recording_id FROM clips WHERE id=?',(i.data(Qt.ItemDataRole.UserRole),))[0]['recording_id'] for i in self.clip_list.selectedItems()}
            ids.discard(None)
        else:ids={i.data(Qt.ItemDataRole.UserRole) for i in self.recording_list.selectedItems()}
        if not ids:self.selected_recording();return
        self.configure_production(ids,workflow)

    def produce_all(self):
        rows=self.store.rows("SELECT id FROM recordings WHERE hidden=0 AND id NOT IN (SELECT recording_id FROM jobs WHERE recording_id IS NOT NULL AND state IN ('queued','running','paused','done'))")
        if rows:self.configure_production([r['id'] for r in rows],'Auto Produce')
        else:self.navigate(1);self.set_notice('Select footage in Library to configure a new production.')

    def begin_edit(self):self.navigate(1);self.library_tabs.setCurrentIndex(0);self.set_notice('Select footage, then Auto Edit. Your Studio creative direction applies.')

    def media_selection(self):
        clips=self.library_tabs.currentIndex()==1
        widget=self.clip_list if clips else self.recording_list
        return ('clips' if clips else 'recordings'),[i.data(Qt.ItemDataRole.UserRole) for i in widget.selectedItems()]

    def flag_media(self,flag):
        table,ids=self.media_selection()
        if flag not in {'favorite','protected'}:return
        with self.store.connection() as db:
            for identity in ids:db.execute('UPDATE '+table+' SET '+flag+'=1-'+flag+' WHERE id=?',(identity,))
        self.last_signature=None;self.refresh()

    def assign_game(self):
        table,ids=self.media_selection()
        if table!='recordings' or not ids:
            self.navigate(1);self.library_tabs.setCurrentIndex(0)
            self.set_notice('Select one or more recordings to assign a game.');return
        from .game_recognition import IdentityStore
        identities=IdentityStore(self.store)
        names=[row['name'] for row in self.store.rows(
            'SELECT name FROM game_identities ORDER BY resolved DESC, name COLLATE NOCASE')]
        name,ok=QInputDialog.getItem(self,'Assign game',
            f'Game for {len(ids)} recording(s) (type a new name or pick one):',names,0,True)
        if not ok:return
        name=name.strip()
        if not name:self.set_notice('Enter a game name to assign.');return
        identity=identities.ensure_named(name)
        identities.assign_recordings(ids,identity)
        self.last_signature=None;self.refresh()
        self.set_notice(f'Assigned {identity["name"]} to {len(ids)} recording(s).')

    def media_menu(self,widget,position):
        item=widget.itemAt(position)
        if item and not item.isSelected():widget.clearSelection();item.setSelected(True)
        menu=QMenu(self)
        for name,callback in [('Review / play',self.review_selected),('Favorite / unfavorite',lambda:self.flag_media('favorite')),('Protect / unprotect',lambda:self.flag_media('protected')),('Open file location',self.open_media_folder),('Assign game…',self.assign_game),('Auto Produce',self.produce_selected),('Auto Edit',self.edit_selected),('Remove…',self.delete_media)]:menu.addAction(name,callback)
        menu.addAction('Locate missing file…',self.locate_media)
        menu.addAction("Editor's summary",self.creation_summary)
        menu.exec(widget.mapToGlobal(position))

    def locate_media(self):
        table,ids=self.media_selection()
        if len(ids)!=1:self.set_notice('Select one missing item to locate.');return
        path,_=QFileDialog.getOpenFileName(self,'Locate the original media file','','Video (*.mp4 *.mkv *.mov *.webm *.avi)')
        if not path:return
        def work():
            from .media_recovery import relocate
            result=relocate(self.store,table,ids[0],path)
            return 'Media reference repaired. '+result['verification']
        self.task(work)

    def creation_summary(self):
        row=self.selected_clip()
        if row:
            from .summary_ui import SummaryDialog
            SummaryDialog(row,self.store,self).exec()

    def open_media_folder(self):
        table,ids=self.media_selection()
        if ids:
            row=self.store.rows('SELECT path FROM '+table+' WHERE id=?',(ids[0],))[0];QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(row['path']).parent)))

    def review_selected(self):
        if self.library_tabs.currentIndex()==1:self.review_clip()
        else:
            row=self.selected_recording()
            if row:self.open_recording(row['id'])

    def open_recording(self,identity):
        row=self.store.rows('SELECT * FROM recordings WHERE id=?',(identity,))[0]
        if not Path(row['path']).is_file():self.set_notice('Original recording is unavailable. Re-import it to locate the source.');return
        from .player import SourcePlayer
        dialog=SourcePlayer(row,self.store,self);dialog.exec();self.last_signature=None;self.refresh()

    def open_source_context(self,identity):
        self.search.clear();self.media_filter.setCurrentText('All media');self.refresh_media()
        for index in range(self.recording_list.count()):
            if self.recording_list.item(index).data(Qt.ItemDataRole.UserRole)==identity:
                self.recording_list.setCurrentRow(index);break
        self.edit_recording()

    def open_creation(self,identity):
        row=self.store.rows('SELECT * FROM clips WHERE id=?',(identity,))[0]
        if not Path(row['path']).is_file():self.set_notice('This export is unavailable. Reprocess its source to create a new version.');return
        from .player import Review
        Review(row,self.store,self).exec();self.last_signature=None;self.refresh()

    def review_clip(self):
        row=self.selected_clip()
        if row:self.open_creation(row['id'])

    def review_latest(self):
        rows=self.store.rows("SELECT id,path FROM clips WHERE hidden=0 AND state!='Rejected' ORDER BY id DESC")
        existing=next((r for r in rows if Path(r['path']).is_file()),None)
        if existing:self.open_creation(existing['id'])

    def delete_media(self):
        table,ids=self.media_selection()
        if not ids:self.set_notice('Select media to remove.');return
        dialog=QDialog(self);dialog.setWindowTitle('Remove selected media');layout=QVBoxLayout(dialog)
        protected=self.store.rows('SELECT protected FROM '+table+' WHERE id IN ('+','.join('?'*len(ids))+')',ids)
        layout.addWidget(label(f"{len(ids)} selected item(s), including {sum(r['protected'] for r in protected)} protected. You may intentionally remove them here.",'muted',True))
        choice=QComboBox();choice.addItems(['Remove from SIGNAL; retain files','Move associated selected files to Recycle Bin','Permanently delete associated selected files']);layout.addWidget(choice)
        layout.addWidget(label('Generated clip removal preserves original recordings. Removing a recording preserves its creations and creative knowledge.','muted',True))
        confirmation=QCheckBox('I understand these selected files will be permanently deleted.');confirmation.setVisible(False);layout.addWidget(confirmation)
        choice.currentIndexChanged.connect(lambda i:confirmation.setVisible(i==2));error=label('','muted',True);layout.addWidget(error)
        def perform():
            mode=('library','recycle','permanent')[choice.currentIndex()]
            confirmed=mode!='permanent' or confirmation.isChecked()
            if not confirmed:error.setText('Check the permanent deletion confirmation, or choose another removal option.');return
            try:
                from .storage import remove_items
                removed=remove_items(self.store,table,ids,mode,confirmed);dialog.accept();self.last_signature=None;self.refresh();self.set_notice(f'{removed} items removed.')
            except Exception as exc:error.setText(str(exc))
        layout.addWidget(button('Apply removal',perform));layout.addWidget(button('Cancel',dialog.reject));dialog.exec()

    def refresh_media(self,*args):
        if not hasattr(self,'recording_list'):return
        search=self.search.text().casefold();filter=self.media_filter.currentText();sort=self.media_sort.currentText()
        def visible(row):
            return search in (' '.join(str(row.get(k,'')) for k in ('name','title','game'))).casefold() and (filter=='All media' or filter=='Favorites' and row['favorite'] or filter=='Protected' and row['protected'] or filter=='Missing files' and not Path(row['path']).is_file() or row.get('state')==filter)
        key=(lambda r:(r.get('title') or r.get('name','')).casefold()) if sort=='Name' else lambda r:r['id']
        recordings=sorted([r for r in self.store.rows('SELECT * FROM recordings WHERE hidden=0') if visible(r)],key=key,reverse=sort=='Newest first')
        clips=sorted([r for r in self.store.rows('SELECT * FROM clips WHERE hidden=0') if visible(r)],key=key,reverse=sort=='Newest first')
        fill_media(self.recording_list,recordings,self.store);fill_media(self.clip_list,clips,self.store,True)

    def save_quick(self,key,value):
        self.store.save_settings({key:value})
        if key in self.fields:
            field=self.fields[key];field.setChecked(value) if isinstance(field,QCheckBox) else field.setValue(value) if isinstance(field,(QSpinBox,QDoubleSpinBox)) else field.setCurrentText(str(value)) if isinstance(field,QComboBox) else field.setText(str(value))
        if key=='replay_seconds':self.sync_replay_duration(value)

    def sync_replay_duration(self,value):
        overlay=getattr(self,'overlay',None)
        for widget in (self.quick_duration,overlay.duration if overlay else None):
            if widget is not None:
                blocked=widget.blockSignals(True)
                widget.setValue(value)
                widget.blockSignals(blocked)

    def set_quality(self,value):
        height=int(value.split('p')[0]);fps=int(value.split('·')[1].split()[0]);self.save_quick('capture_height',height);self.save_quick('capture_fps',fps)

    def read_preferences(self):
        values=super().read_preferences()
        for key,field in getattr(self,'device_fields',{}).items():values[key]=field.currentData()
        return values

    def save_settings(self):
        try:
            from .desktop import startup,shortcut
            values=self.read_preferences()
            for key in ('record','replay','bookmark','overlay'):shortcut(values['hotkey_'+key])
            old=self.store.settings();self.store.save_settings(values)
            self.sync_replay_duration(values['replay_seconds'])
            if values['startup']!=old['startup']:startup(values['startup'])
            self.creative_mode.setCurrentText(values['creative_mode']);self.output_format.setCurrentText(values['output_format'])
            if self.hotkeys:self.hotkeys.register()
            if self.overlay:self.overlay.close();self.overlay=None
            self.setup_tray();self.set_notice('Settings saved. Capture quality and audio apply to the next capture.'+(' Shortcut conflicts: '+'; '.join(self.hotkeys.errors) if self.hotkeys and self.hotkeys.errors else ''))
        except Exception as exc:self.show_error(str(exc))

    def retain_direction(self):
        from .learning import add,review
        text=self.creative_text.toPlainText().strip()
        if not text:self.set_notice('Enter creative direction first.');return
        identity=add(self.store,'https://signal.invalid/user-direction',self.creative_mode.currentText(),text)
        review(self.store,identity,'approved',text);self.last_signature=None;self.refresh();self.set_notice('Direction saved as a reviewed preference for this creative mode.')

    def add_references(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Select references you are authorized to analyze','','Videos (*.mp4 *.mkv *.mov *.webm)')
        if paths:
            dialog=QDialog(self);dialog.setWindowTitle('Set up Reference Learning');dialog.resize(550,350)
            layout=QVBoxLayout(dialog);layout.addWidget(label(f'Learn from {len(paths)} selected video(s)','heading'))
            form=QFormLayout();layout.addLayout(form)
            mode=QComboBox();mode.addItems(['Shitpost','Montage','AI decides']);mode.setCurrentText(self.creative_mode.currentText());form.addRow('Creative mode',mode)
            focus=QComboBox();focus.addItems(['Overall editing','Dialogue and humor','Action and pacing','Composition and sound']);form.addRow('Learning focus',focus)
            depth=QComboBox();depth.addItems(['Overview','Standard','Detailed']);depth.setCurrentText('Standard');form.addRow('Analysis depth',depth)
            notes=QPlainTextEdit();notes.setPlaceholderText('Optional: explain what to look for or avoid.');layout.addWidget(notes)
            error=label('','muted',True);layout.addWidget(error)
            def save(start):
                from .learning import add
                try:
                    for path in paths:
                        add(self.store,path,mode.currentText(),f'Learning focus: {focus.currentText()}\n{notes.toPlainText()}'.strip(),authorized=True,depth=depth.currentText(),start=start)
                except (OSError,ValueError) as exc:error.setText(str(exc));return
                dialog.accept();self.last_signature=None;self.refresh()
            actions=QHBoxLayout();layout.addLayout(actions);actions.addWidget(button('Cancel',dialog.reject));actions.addStretch()
            actions.addWidget(button('Import for later',lambda:save(False)));actions.addWidget(button('Start Learning',lambda:save(True),True));dialog.exec()

    def add_reference_url(self):
        dialog=QDialog(self);dialog.setWindowTitle('Learn from a reference');dialog.resize(650,460);layout=QVBoxLayout(dialog)
        layout.addWidget(label('Show SIGNAL what works','heading'));layout.addWidget(label('Describe the timing or technique to learn. Ordinary links retain notes only; authorized direct HTTPS video files can be analyzed temporarily.','muted',True))
        url=QLineEdit();url.setPlaceholderText('Reference URL');layout.addWidget(url)
        notes=QPlainTextEdit();notes.setPlaceholderText('What should SIGNAL learn? What should it avoid?');layout.addWidget(notes)
        authorized=QCheckBox('I authorize temporary retrieval and analysis of this direct video file');layout.addWidget(authorized)
        error=label('','muted',True);layout.addWidget(error)
        def save():
            try:
                from .learning import add
                from urllib.parse import urlparse
                if urlparse(url.text()).scheme not in {'https','http'}:raise ValueError('Enter a valid HTTP(S) reference URL.')
                add(self.store,url.text(),self.creative_mode.currentText(),notes.toPlainText(),authorized=authorized.isChecked());dialog.accept();self.last_signature=None;self.refresh()
            except Exception as exc:error.setText(str(exc))
        row=QHBoxLayout();row.addWidget(button('Cancel',dialog.reject));row.addStretch();row.addWidget(button('Save reference',save,True));layout.addLayout(row);dialog.exec()

    def review_reference(self):
        index=self.learning_table.currentRow()
        if not 0<=index<len(self.learning_rows):self.set_notice('Select a reference.');return
        from .player import ReferenceReview
        ReferenceReview(self.learning_rows[index],self.store,self).exec();self.last_signature=None;self.refresh()

    def export_learning(self):
        path,_=QFileDialog.getSaveFileName(self,'Export creative knowledge','SIGNAL-creative-knowledge.json','JSON (*.json)')
        if path:
            from .learning import export
            export(self.store,path);self.set_notice('Reviewed knowledge exported.')

    def refresh_audio_devices(self):
        try:
            from .capture import audio_devices
            devices=audio_devices();options=self.store.settings()
            for key,field in self.device_fields.items():
                field.clear();field.addItem('Windows default',-1)
                for device in devices:
                    if bool(device.get('isLoopbackDevice'))==(key=='capture_audio_device'):
                        field.addItem(device['name'],int(device['index']))
                field.setCurrentIndex(max(0,field.findData(options[key])))
        except Exception as exc:self.show_error(str(exc))

    def recover_capture(self):
        if self.capture.buffering:self.set_notice('Stop the active capture before recovering an interrupted session.');return
        rows=self.store.rows("SELECT * FROM capture_sessions WHERE state IN ('capturing','interrupted')")
        if not rows:self.set_notice('No interrupted capture sessions.');return
        from .capture import recover
        from .native_capture import recover_native
        def work():
            recovered=[]
            for row in rows:
                native=json.loads(row['options']).get('_native_capture')
                recovered.append(str(recover_native(self.store,row) if native else recover(self.store,row['id'])))
            return 'Recovered '+str(len(recovered))+' recording(s).'
        self.task(work)

    def storage_dialog(self):
        from .storage import usage,cleanup
        dialog=QDialog(self);dialog.setWindowTitle('Storage management');dialog.resize(650,520);layout=QVBoxLayout(dialog)
        layout.addWidget(label('Keep what matters.','heading'));status=QPlainTextEdit();status.setReadOnly(True);layout.addWidget(status)
        def update():status.setPlainText('\n'.join(f'{name}: {value/1024**3:.3f} GiB' for name,value in usage(self.store).items())+'\n\nReferenced recordings may live outside app data. Hard-linked model files are counted once per category.')
        update()
        def clean():
            removed=cleanup(self.store,True);update();self.set_notice(f'{removed/1024**2:.1f} MiB of disposable scratch removed; physical free space may differ for hard links.')
        layout.addWidget(button('Clear terminal-job scratch and idle caches',clean));layout.addWidget(button('Close',dialog.accept));dialog.exec()

    def prepare_publish(self):
        clip=self.selected_clip(True)
        if not clip:return
        try:
            from .publishing import enqueue
            identity=enqueue(self.store,clip['id'],self.platform.currentText());self.last_signature=None;self.refresh();self.assist_publish(identity)
        except Exception as exc:self.show_error(str(exc))

    def assist_publish(self,identity):
        from .publishing import UPLOADS,set_state
        row=self.store.rows('SELECT * FROM publications WHERE id=?',(identity,))[0]
        if row['state']=='published':self.set_notice('Already marked published. Open the saved video link; a duplicate upload was prevented.');return
        metadata=json.loads(row['metadata'])
        if not Path(metadata['path']).is_file():self.set_notice('Publication video is unavailable. Restore the finished file first.');return
        dialog=QDialog(self);dialog.setWindowTitle('Assisted upload · '+row['platform']);dialog.resize(680,400);layout=QVBoxLayout(dialog)
        layout.addWidget(label('Your video, ready for the platform.','heading'));layout.addWidget(label(metadata['path'],None,True))
        text=QPlainTextEdit('\n\n'.join(metadata.get(k,'') for k in ('title','caption','hashtags')));layout.addWidget(text)
        layout.addWidget(button('Copy file path',lambda:QApplication.clipboard().setText(metadata['path'])))
        layout.addWidget(button('Copy prepared metadata',lambda:QApplication.clipboard().setText(text.toPlainText())))
        layout.addWidget(button('Reveal finished video',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(metadata['path']).parent)))))
        def open_upload():
            QDesktopServices.openUrl(QUrl(UPLOADS[row['platform']]));set_state(self.store,identity,'awaiting platform confirmation');self.last_signature=None
        layout.addWidget(button('Open official upload interface',open_upload,True));layout.addWidget(label('Select this exact video in the platform file picker. Finish the platform confirmation, then save its published link in SIGNAL.','muted',True));layout.addWidget(button('Close',dialog.accept));dialog.exec()

    def selected_publication(self):
        index=self.publication_table.currentRow();return self.publications[index]['id'] if 0<=index<len(self.publications) else None

    def continue_publish(self):
        identity=self.selected_publication()
        if identity:self.assist_publish(identity)

    def publication_state(self,state):
        identity=self.selected_publication()
        if identity:
            from .publishing import set_state
            set_state(self.store,identity,state);self.last_signature=None;self.refresh()

    def confirm_publication(self):
        identity=self.selected_publication()
        if not identity:return
        from PySide6.QtWidgets import QInputDialog
        url,ok=QInputDialog.getText(self,'Confirm publication','Paste the actual published video HTTPS link:')
        if ok:
            try:
                from .publishing import set_state
                set_state(self.store,identity,'published',url);self.last_signature=None;self.refresh()
            except Exception as exc:self.show_error(str(exc))

    def clear_jobs(self):
        self.store.execute("UPDATE jobs SET archived=1 WHERE state IN ('done','cancelled','failed')");self.last_signature=None;self.refresh()

    def fill_jobs(self,jobs):
        selected={self.job_ids[i.row()] for i in self.jobs_table.selectionModel().selectedRows() if i.row()<len(self.job_ids)}
        row=self.jobs_table.currentRow();current=self.job_ids[row] if 0<=row<len(self.job_ids) else None
        self.job_ids=[j['id'] for j in jobs];populate(self.jobs_table,[[f"#{j['id']} · {j['name'] or 'Source removed'}",j['state'].title(),j['stage'],f"{j['progress']:.0%}"] for j in jobs])
        for row,identity in enumerate(self.job_ids):
            index=self.jobs_table.model().index(row,0)
            if identity in selected:self.jobs_table.selectionModel().select(index,QItemSelectionModel.SelectionFlag.Select|QItemSelectionModel.SelectionFlag.Rows)
            if identity==current:self.jobs_table.selectionModel().setCurrentIndex(index,QItemSelectionModel.SelectionFlag.NoUpdate)

    def remove_selected_jobs(self):
        ids=[self.job_ids[i.row()] for i in self.jobs_table.selectionModel().selectedRows() if i.row()<len(self.job_ids)]
        for identity in ids:self.store.execute("UPDATE jobs SET archived=1 WHERE id=? AND state IN ('done','cancelled','failed')",(identity,))
        self.last_signature=None;self.refresh();self.set_notice('Finished queue entries removed from view. Source files and exports are retained.')

    def reconfigure_job(self):
        row=self.jobs_table.currentRow()
        if not 0<=row<len(self.job_ids):self.set_notice('Select a job to reconfigure.');return
        job=self.store.rows('SELECT * FROM jobs WHERE id=?',(self.job_ids[row],))[0]
        if job['state'] in {'running','queued','paused'}:self.set_notice('Cancel the active job before reconfiguring.');return
        self.configure_production([job['recording_id']],json.loads(job['options']).get('workflow','Auto Edit'),json.loads(job['options']))

    def job_action(self,action):
        row=self.jobs_table.currentRow()
        if action=='resume' and 0<=row<len(self.job_ids):
            state=self.store.rows('SELECT state FROM jobs WHERE id=?',(self.job_ids[row],))[0]['state']
            if state in {'failed','cancelled'}:self.reconfigure_job();return
        super().job_action(action)

    def job_summary(self):
        row=self.jobs_table.currentRow()
        if not 0<=row<len(self.job_ids):self.set_notice('Select a completed production.');return
        clips=self.store.rows('SELECT * FROM clips WHERE job_id=? ORDER BY id DESC',(self.job_ids[row],))
        if not clips:self.job_details();return
        from .summary_ui import SummaryDialog
        SummaryDialog(clips[0],self.store,self).exec()

    def setup_tray(self):
        if not self.started_service:return
        if self.tray:self.tray.hide();self.tray.deleteLater();self.tray=None
        if not self.store.settings()['tray_enabled'] or not QSystemTrayIcon.isSystemTrayAvailable():return
        self.tray=QSystemTrayIcon(QIcon(str(Path(__file__).parent/'assets/signal-tray.svg')),self);self.tray.setToolTip('SIGNAL');menu=QMenu(self)
        menu.addAction('Open SIGNAL',self.restore_window);menu.addAction('Recording overlay',self.toggle_overlay)
        for text,action in [('Start / stop recording','record'),('Save replay','replay'),('Bookmark','bookmark')]:menu.addAction(text,lambda checked=False,a=action:self.capture.request(a))
        menu.addSeparator();menu.addAction('Quit SIGNAL',self.quit_app);self.tray.setContextMenu(menu);self.tray.activated.connect(lambda reason:self.restore_window() if reason==QSystemTrayIcon.ActivationReason.DoubleClick else None);self.tray.show()

    def restore_window(self):self.showNormal();self.raise_();self.activateWindow()
    def toggle_overlay(self):
        if self.shutdown_timer is not None:return
        if self.overlay and self.overlay.isVisible():self.overlay.dismiss();return
        from .game_recognition import resolve_foreground, IdentityStore
        game=resolve_foreground(self.store, self.store.settings().get('game_processes',''))
        if not game:self.set_notice('Overlay stays hidden on the desktop. Focus a game window and use the overlay shortcut.');return
        identity=game.get('identity')
        if identity is not None and not identity.get('resolved'):
            name,ok=QInputDialog.getItem(self,'Confirm game',
                'Name this game so SIGNAL recognizes it next time:',[identity['name']],0,True)
            if ok and name.strip():
                identity=IdentityStore(self.store).resolve(identity['id'],name.strip())
                game['name']=identity['name'];game['identity']=identity
        if self.overlay is None:self.overlay=Overlay(self)
        self.overlay.game=game;self.overlay.show();self.overlay.raise_();self.overlay.activateWindow()
    def set_notice(self,message):
        self.notice.setText(str(message))
        if self.tray and str(message).startswith(('Saved ','Recording started','Moment bookmarked','Replay enabled','Replay disabled','Replay unavailable','Capture failed')):self.tray.showMessage('SIGNAL',str(message),QSystemTrayIcon.MessageIcon.Information,3000)

    def task_done(self,result):
        if self.shutdown_timer is None:super().task_done(result)

    def show_error(self,message):
        if self.shutdown_timer is None:super().show_error(message)

    def update_indicator(self):
        options=self.store.settings()
        if self.started_service and self.capture.recording and options['overlay_indicator'] and not (self.overlay and self.overlay.isVisible()):
            if self.indicator is None:
                self.indicator=QLabel(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus)
                self.indicator.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating);self.indicator.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                self.indicator.setStyleSheet('background:#21172d;color:#e4bfff;border:1px solid #8053a1;border-radius:8px;padding:9px 14px;font-family:Inter;font-weight:600;')
            state='PAUSED' if self.capture.paused else 'REC'
            self.indicator.setText(state+'  '+duration(self.capture.elapsed));self.indicator.adjustSize()
            screen=QApplication.primaryScreen().availableGeometry();position=options['overlay_position'];self.indicator.move(screen.left()+20 if 'left' in position else screen.right()-self.indicator.width()-20,screen.top()+20 if 'Top' in position else screen.bottom()-self.indicator.height()-20)
            self.indicator.setWindowOpacity(options['overlay_opacity']);self.indicator.show()
            from .desktop import exclude_capture
            exclude_capture(self.indicator)
        elif self.indicator:self.indicator.hide()

    def refresh(self):
        if self.shutdown_timer is not None:return
        import psutil
        options=self.store.settings();recordings=self.store.rows('SELECT * FROM recordings WHERE hidden=0 ORDER BY id DESC');clips=self.store.rows('SELECT * FROM clips WHERE hidden=0 ORDER BY id DESC')
        jobs=self.store.rows('SELECT j.*,r.name FROM jobs j LEFT JOIN recordings r ON r.id=j.recording_id WHERE j.archived=0 ORDER BY j.id DESC')
        self.learning_rows=self.store.rows('SELECT * FROM learning ORDER BY id DESC');self.publications=self.store.rows('SELECT * FROM publications ORDER BY id DESC')
        active=[j for j in jobs if j['state'] in {'queued','running','paused'}]
        self.resource_label.setText(('Processing' if self.service.active_job else 'Ready')+f" · {options['mode']}\n{options['threads']} CPU threads\nModels unload after use")
        self.queue_count.setText(f'{len(active)} production job(s)');self.memory.setText(f'{psutil.Process().memory_info().rss/1024**2:.0f} MB app memory')
        tracker=getattr(self.capture,'tracker',None)
        identity=tracker.current_identity() if tracker else None
        suffix=(' · '+identity['name']) if identity and (options['auto_capture'] or options['auto_record']) else ''
        self.capture_status.setText(self.capture.status+suffix);self.record_button.setText('Stop recording' if self.capture.recording else 'Record gameplay');self.buffer_button.setText('Disable replay buffer' if self.capture.replay else 'Enable replay buffer')
        self.update_indicator()
        self.continue_project.setText((jobs[0]['name'] or 'Source unavailable')+' · '+jobs[0]['state'].title() if jobs else 'Import or capture your next session.')
        available=[c for c in clips if Path(c['path']).is_file() and c['state']!='Rejected'];ready=sum(c['state']=='Approved' for c in available)
        self.publish_summary.setText(f'{ready} approved · {len(available)-ready} awaiting review' if available else 'Your approved creations appear here.');self.review_ready.setEnabled(bool(available))
        if self.started_service and time.monotonic()-self.last_discord>20 and (self.discord_worker is None or not self.discord_worker.is_alive()):
            self.last_discord=time.monotonic()
            if options['discord_enabled'] or self.discord:
                from .desktop import DiscordPresence
                from .capture import active_game
                if self.discord is None:self.discord=DiscordPresence()
                state=('Capturing gameplay' if self.capture.recording else ('Cooking a shitpost' if self.creative_mode.currentText()=='Shitpost' else 'Creating a montage') if self.service.active_job else 'Waiting for chaos') if options['discord_humorous'] else ('Recording' if self.capture.recording else 'Producing video' if self.service.active_job else 'Ready')
                def update_presence():
                    self.discord.update(options,state,active_game(options['game_processes']))
                self.discord_worker=threading.Thread(target=update_presence,daemon=True,name='signal-discord');self.discord_worker.start()
        for index,(frame,name,stage,progress,pause) in enumerate(self.home_jobs):
            frame.setVisible(index<len(active))
            if index>=len(active):continue
            job=active[index];name.setText((job['name'] or f"Job {job['id']}")[:40]);stage.setText(job['stage'][:95]);stage.setToolTip(job['stage']);progress.setValue(round(job['progress']*1000));pause.setText('▶' if job['state']=='paused' else 'Ⅱ')
            previous=getattr(pause,'_job_slot',None)
            if previous is not None:pause.clicked.disconnect(previous)
            pause._job_slot=lambda checked=False,j=job:self.service.state(j['id'],'resume' if j['state']=='paused' else 'pause')
            pause.clicked.connect(pause._job_slot)
        self.queue_empty.setVisible(not active)
        approved=sum(r['state'] in {'approved','partial'} for r in self.learning_rows);pending=sum(r['state'] in {'pending','analyzing','review'} for r in self.learning_rows)
        self.learning_summary.setText(f'{approved} reviewed preference(s)\n{pending} reference(s) awaiting analysis or review' if self.learning_rows else 'Add reference videos and explain what makes a moment work.')
        if self.overlay:
            self.overlay.status.setText(self.capture.status);self.overlay.record.setText('Stop recording' if self.capture.recording else 'Record');self.overlay.buffer.setText('Disable replay' if self.capture.replay else 'Enable replay')
            self.overlay.recent.setText('Recent: '+recordings[0]['name'][:45] if recordings else 'No recordings yet')
        signature=repr((recordings,clips,jobs,self.learning_rows,self.publications))
        if signature!=self.last_signature:
            self.last_signature=signature;self.refresh_media();fill_media(self.recent_recordings,[r for r in recordings if Path(r['path']).is_file()][:4],self.store);fill_media(self.recent_creations,[r for r in clips if Path(r['path']).is_file()][:4],self.store,True)
            self.fill_jobs(jobs)
            self.publish_ids=[c['id'] for c in clips if c['state']!='Rejected'];populate(self.publish_table,[[c['id'],c['title'],c['state'],'Available' if Path(c['path']).is_file() else 'File missing'] for c in clips if c['state']!='Rejected'])
            populate(self.learning_table,[[r['name'],r['style'],r['kind'],r['state']+(' · '+r['error'][:100] if r['error'] else '')] for r in self.learning_rows])
            populate(self.publication_table,[[r['id'],r['platform'],r['state'],r['url']] for r in self.publications])
            if recordings:
                self.hero.image=QPixmap(str(self.store.root/'thumbs'/f"{recordings[0]['id']}.jpg"));self.hero.update()
                if self.overlay:self.overlay.thumbnail.setPixmap(self.hero.image.scaled(136,77,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        self.produce.setEnabled(bool(recordings))
        for name,widget in self.model_status_labels.items():
            from . import intelligence,models
            ready=intelligence.installed(self.store.models,name) if name in intelligence.PACKS else models.installed(self.store.models,name)
            widget.setText('Installed · available offline' if ready else 'Optional · not installed')
            enabled=(name==options['model'] and options['speech']) or (name==options['vision_model'] and options['features']['semantic_vision']) or (name==options['reasoning_model'] and options['features']['context_evaluation'])
            self.model_enable_buttons[name].setText('Enabled' if ready and enabled else 'Enable' if ready else 'Install & enable');self.model_enable_buttons[name].setEnabled(not(ready and enabled))

    def quit_app(self):self.quitting=True;self.close()
    def closeEvent(self,event):
        if self.shutdown_timer is None and self.started_service and not self.quitting and self.tray and self.store.settings()['tray_enabled']:
            self.hide();event.ignore();return
        if self.shutdown_timer is None:
            self.shutdown_timer=QTimer(self)
            self.shutdown_timer.setInterval(100)
            self.shutdown_timer.timeout.connect(self.close)
            self.shutdown_started=time.monotonic()
            self.timer.stop()
            self.indicator_timer.stop()
            self.capture.close(timeout=0)
            self.service.stopping.set()
            self.setAcceptDrops(False);self.centralWidget().setEnabled(False)
            self.capture_status.setText('Finishing capture and shutting down…')
            if self.studio_viewer:self.studio_viewer.stop()
            if self.hotkeys:self.hotkeys.close();QApplication.instance().removeNativeEventFilter(self.hotkeys)
            if self.overlay:self.overlay.close()
            if self.indicator:self.indicator.close()
            if self.tray:self.tray.setToolTip('SIGNAL is shutting down')
            if self.discord:self.discord.close()
        elapsed=time.monotonic()-self.shutdown_started
        # Preserve the bounded waits for other jobs, but do not quit underneath
        # capture finalization. The event loop stays responsive while it saves.
        if (not self.capture.close(timeout=0)
                or (elapsed<8 and self.service.worker and self.service.worker.is_alive())
                or (elapsed<2 and any(task.is_alive() for task in self.tasks))):
            if not self.shutdown_timer.isActive():self.shutdown_timer.start()
            event.ignore();return
        self.shutdown_timer.stop()
        if self.tray:self.tray.hide()
        event.accept()
        # A tray-only launch may never have shown a top-level window.
        if self.quitting:QTimer.singleShot(0,QApplication.instance().quit)
