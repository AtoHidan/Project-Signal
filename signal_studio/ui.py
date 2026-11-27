"""Native Qt UI. No web engine, local server, telemetry, or resident AI model."""
import json
import os
from pathlib import Path
import threading
import time

from PySide6.QtCore import Qt, QTimer, Signal, QObject, QUrl, QSize
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog,
    QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy,
    QSlider, QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from . import __version__, models, intelligence
from .config import STYLES
from .engine import Service, import_analytics
from .media import capabilities, ffmpeg, ingest, run, test_amf


STYLE = """
QWidget { color: #eaf0f4; font-family: 'Segoe UI'; font-size: 13px; }
QMainWindow, QDialog { background: #0e1116; }
QFrame#sidebar { background: #11151b; border-right: 1px solid #242a32; }
QFrame#card { background: #171d24; border: 1px solid #2b333d; border-radius: 14px; }
QFrame#hero { background: #1a2427; border: 1px solid #36433d; border-radius: 18px; }
QLabel#muted { color: #919eac; }
QLabel#eyebrow { color: #b5c3cf; font-family: 'Consolas'; font-size: 11px; letter-spacing: 2px; }
QLabel#heading { font-size: 32px; font-weight: 650; letter-spacing: -1px; }
QLabel#heroTitle { font-size: 37px; font-weight: 650; letter-spacing: -1px; }
QLabel#number { font-size: 28px; font-weight: 600; }
QLabel#pill { color: #baf4d0; background: #293d33; padding: 5px 10px; border-radius: 10px; font-size: 11px; }
QPushButton { background: #242d37; border: 1px solid #3a4552; border-radius: 7px; padding: 9px 16px; font-weight: 600; }
QPushButton:hover { background: #303e49; border-color: #899eac; }
QPushButton:pressed { background: #141a20; }
QPushButton:disabled { color: #687583; background: #1a2128; border-color: #2b333b; }
QPushButton#primary { background: #c1f7ce; border-color: #c1f7ce; color: #15271c; }
QPushButton#primary:hover { background: #d6ffdf; }
QPushButton#primary:disabled { background: #293d33; color: #708779; border-color: #293d33; }
QPushButton#nav { text-align: left; padding: 12px 14px; background: transparent; border: 0; color: #a0adbb; font-weight: 500; }
QPushButton#nav:checked { background: #27362f; color: #caf8d5; border-left: 3px solid #baf4d0; }
QPushButton#nav:hover { background: #202a31; color: white; }
QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox { background: #11171e; border: 1px solid #3b4754; border-radius: 6px; padding: 7px; selection-background-color: #3d6750; }
QLineEdit:focus, QPlainTextEdit:focus { border-color: #baf4d0; }
QComboBox QAbstractItemView { background: #1b242e; selection-background-color: #375343; }
QTableWidget { background: #131920; alternate-background-color: #182029; border: 1px solid #2a343f; border-radius: 8px; gridline-color: #28323c; selection-background-color: #304c3e; }
QHeaderView::section { background: #1c252f; color: #9cabb8; padding: 10px; border: 0; font-size: 11px; font-weight: 600; }
QTableWidget::item { padding: 8px; }
QScrollArea { border: 0; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: #11171d; width: 8px; }
QScrollBar::handle:vertical { background: #3a4856; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QProgressBar { border: 0; border-radius: 3px; background: #29333f; height: 5px; text-align: center; color: transparent; }
QProgressBar::chunk { background: #baf4d0; border-radius: 3px; }
QCheckBox { spacing: 10px; }
QCheckBox::indicator { width: 17px; height: 17px; border: 1px solid #718091; border-radius: 3px; background: #171f28; }
QCheckBox::indicator:checked { background: #baf4d0; border-color: #baf4d0; }
QToolTip { background: #24332c; color: #e8f5ec; border: 1px solid #60796a; padding: 5px; }
"""


def label(text, kind=None, wrap=False):
    widget = QLabel(text)
    widget.setWordWrap(wrap)
    if kind:
        widget.setObjectName(kind)
    return widget


def button(text, callback=None, primary=False):
    widget = QPushButton(text.replace("&&","&").replace("&","&&"))
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        widget.setObjectName("primary")
    if callback:
        widget.clicked.connect(callback)
    return widget


def card():
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(12)
    return frame, layout


def duration(seconds):
    seconds = int(seconds)
    return f"{seconds//3600:d}:{seconds//60%60:02}:{seconds%60:02}" if seconds >= 3600 else f"{seconds//60:02}:{seconds%60:02}"


def table(headers):
    widget = QTableWidget(0, len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    widget.verticalHeader().hide()
    widget.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    widget.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    widget.setAlternatingRowColors(True)
    widget.setShowGrid(False)
    widget.verticalHeader().setDefaultSectionSize(48)
    return widget


def populate(widget, rows):
    selected = widget.currentRow()
    widget.setRowCount(len(rows))
    for row, values in enumerate(rows):
        for column, value in enumerate(values):
            item = QTableWidgetItem(str(value))
            item.setToolTip(str(value))
            widget.setItem(row, column, item)
    if 0 <= selected < len(rows):
        widget.selectRow(selected)


class Bus(QObject):
    done = Signal(object)
    error = Signal(str)
    message = Signal(str)


class Poster(QWidget):
    def __init__(self):
        super().__init__()
        self.image = QPixmap()
        self.setMinimumSize(260, 210)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(self.rect().adjusted(0, 0, -1, -1), 12, 12)
        painter.setClipPath(path)
        painter.fillRect(self.rect(), QColor("#10171d"))
        if not self.image.isNull():
            scaled = self.image.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap((self.width()-scaled.width())//2, (self.height()-scaled.height())//2, scaled)
        else:
            # Empty-state artwork, never presented as footage or analysis.
            painter.setPen(QColor("#243a37"))
            for x in range(0, self.width(), 32):
                painter.drawLine(x, 0, x, self.height())
            for y in range(0, self.height(), 32):
                painter.drawLine(0, y, self.width(), y)
            painter.setPen(QColor("#c1f7ce"))
            painter.setFont(QFont("Segoe UI", 35, QFont.Weight.Light))
            painter.drawText(self.rect().adjusted(0, -20, 0, 0), Qt.AlignmentFlag.AlignCenter, "▷")
            painter.setFont(QFont("Segoe UI", 11))
            painter.setPen(QColor("#a0b3b3"))
            painter.drawText(self.rect().adjusted(0, 72, 0, 0), Qt.AlignmentFlag.AlignCenter, "Your next moment starts here")


class SignalMark(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(24, 32)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#c1f7ce"))
        for x, h in ((0, 9), (5, 18), (10, 27), (15, 18), (20, 9)):
            painter.drawRoundedRect(x, (32-h)//2, 3, h, 1, 1)


class Preview(QDialog):
    def __init__(self, clip, store, parent=None):
        super().__init__(parent)
        # QtMultimedia is loaded only when a preview is opened.
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        from PySide6.QtMultimediaWidgets import QVideoWidget
        self.clip, self.store = clip, store
        self.setWindowTitle("Review clip · SIGNAL")
        self.resize(1060, 780)
        root = QHBoxLayout(self)
        left = QVBoxLayout()
        video = QVideoWidget()
        video.setMinimumWidth(400)
        left.addWidget(video, 1)
        controls = QHBoxLayout()
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.6)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(video)
        self.play = button("Play / Pause", self.toggle)
        controls.addWidget(self.play)
        self.seek = QSlider(Qt.Orientation.Horizontal)
        from .playback_controls import add_audio_controls, bind_seek
        bind_seek(self.seek,self.player)
        self.player.positionChanged.connect(lambda p: self.seek.setValue(p) if not self.seek.isSliderDown() else None)
        self.player.durationChanged.connect(lambda d: self.seek.setRange(0, d))
        controls.addWidget(self.seek, 1)
        controls.addWidget(button('Stop',self.player.stop))
        add_audio_controls(controls,self.audio,self)
        left.addLayout(controls)
        self.video_error = label("", "muted", True)
        self.player.errorOccurred.connect(lambda *args: self.video_error.setText(self.player.errorString() + " · Use Open in player if this codec is unsupported."))
        left.addWidget(self.video_error)
        controls2 = QHBoxLayout()
        controls2.addWidget(button("Open in player", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(clip["path"]))))
        controls2.addWidget(button("Open export folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(clip["path"]).parent)))))
        left.addLayout(controls2)
        root.addLayout(left, 3)
        right = QVBoxLayout()
        right.addWidget(label("REVIEW & PREPARE", "eyebrow"))
        right.addWidget(label("Make it yours.", "heading"))
        self.title = QLineEdit(clip["title"])
        self.caption = QPlainTextEdit(clip["caption"])
        self.caption.setMaximumHeight(110)
        self.tags = QLineEdit(clip["hashtags"])
        for name, widget in (("Title", self.title), ("Caption", self.caption), ("Hashtags", self.tags)):
            right.addWidget(label(name, "muted"))
            right.addWidget(widget)
        right.addWidget(label("Selection evidence", "muted"))
        evidence = json.loads(clip["evidence"])
        right.addWidget(label(" · ".join(evidence["signals"]), None, True))
        right.addWidget(label("Transcript · source timestamps in seconds", "muted"))
        self.transcript = QPlainTextEdit()
        self.transcript.setPlaceholderText("No speech was transcribed. You can add accurate captions as start | end | text.")
        self.transcript.setPlainText("\n".join(f"{s['start']:.2f} | {s['end']:.2f} | {s['text']}" for s in json.loads(clip["transcript"])))
        right.addWidget(self.transcript, 1)
        uncertain=sum(bool(s.get("uncertain")) for s in json.loads(clip["transcript"]))
        if uncertain:
            warning=label(f"{uncertain} uncertain speech segments were omitted from automatic captions. Verify them against the original audio before adding captions.",None,True)
            warning.setStyleSheet("color: #f5c687;")
            right.addWidget(warning)
        right.addWidget(label("Saving creates caption sidecars. Use Re-render captions to update the video.", "muted", True))
        self.feedback = QComboBox()
        self.feedback.addItems(["No feedback", "Excellent", "Funny", "Boring", "Poor crop", "Bad subtitles", "Incorrect title", "Wrong boundaries"])
        if clip["feedback"]:
            self.feedback.setCurrentText(clip["feedback"])
        right.addWidget(self.feedback)
        actions = QHBoxLayout()
        actions.addWidget(button("Save edits", self.save))
        actions.addWidget(button("Approve", lambda: self.approve("Approved"), True))
        actions.addWidget(button("Reject", lambda: self.approve("Rejected")))
        right.addLayout(actions)
        right.addWidget(button("Copy publishing text", self.copy))
        right.addWidget(button("Re-render captions", self.rerender))
        self.notice = label("", "muted", True)
        right.addWidget(self.notice)
        root.addLayout(right, 3)
        self.player.setSource(QUrl.fromLocalFile(clip["path"]))

    def toggle(self):
        from PySide6.QtMultimedia import QMediaPlayer
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def parsed_transcript(self):
        result = []
        for line in self.transcript.toPlainText().splitlines():
            if not line.strip():
                continue
            parts = line.split("|", 2)
            if len(parts) != 3:
                raise ValueError("Each caption needs: start | end | text")
            start, end = float(parts[0]), float(parts[1])
            if not (self.clip["start"] <= start < end <= self.clip["end"]):
                raise ValueError("Caption times must fall within this clip’s source boundaries.")
            result.append({"start": start, "end": end, "text": parts[2].strip(), "confidence": 1, "words": []})
        return result

    def save(self):
        try:
            transcript = self.parsed_transcript()
            from .render import captions
            folder = Path(self.clip["path"]).parent
            # Edits are separate from the previously rendered ASS until re-render succeeds.
            edits = folder / "edits"
            edits.mkdir(exist_ok=True)
            captions(transcript, self.clip["start"], self.clip["end"], edits, self.clip["style"])
            text = self.title.text() + "\n\n" + self.caption.toPlainText() + "\n\n" + self.tags.text()
            (folder / "metadata.txt").write_text(text, encoding="utf-8")
            from .publishing import packages
            packages(folder,{"title":self.title.text(),"caption":self.caption.toPlainText(),"hashtags":self.tags.text()})
            (edits / "transcript.json").write_text(json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8")
            manifest_path = folder / "manifest.json"
            if manifest_path.exists():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest.update(title=self.title.text(), caption=self.caption.toPlainText(), hashtags=self.tags.text(),
                                edited_transcript=transcript, captions_need_render=True)
                manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            self.store.execute("UPDATE clips SET title=?,caption=?,hashtags=?,transcript=?,feedback=? WHERE id=?",
                               (self.title.text(), self.caption.toPlainText(), self.tags.text(), json.dumps(transcript, ensure_ascii=False),
                                "" if self.feedback.currentIndex() == 0 else self.feedback.currentText(), self.clip["id"]))
            self.notice.setText("Saved. Caption sidecars updated; video changes require re-render.")
            return True
        except Exception as exc:
            QMessageBox.warning(self, "Cannot save edits", str(exc))
            return False

    def approve(self, state):
        if self.save():
            self.store.execute("UPDATE clips SET state=? WHERE id=?", (state, self.clip["id"]))
            self.notice.setText(f"{state}. Nothing has been uploaded.")

    def copy(self):
        QApplication.clipboard().setText(self.title.text() + "\n\n" + self.caption.toPlainText() + "\n\n" + self.tags.text())
        self.notice.setText("Publishing text copied.")

    def rerender(self):
        if self.save():
            self.player.stop()
            self.parent().rerender_clip(self.clip["id"])
            self.accept()

    def closeEvent(self, event):
        self.player.stop()
        super().closeEvent(event)


class Window(QMainWindow):
    def __init__(self, store, start_service=True):
        super().__init__()
        self.store = store
        self.service = Service(store)
        self.tasks = []
        self.bus = Bus(self)
        self.bus.error.connect(self.show_error)
        self.bus.message.connect(self.set_notice)
        self.bus.done.connect(self.task_done)
        self.busy = False
        self.library_ids, self.job_ids, self.clip_ids = [], [], []
        self.last_signature = None
        self.session_overrides = {}
        from . import __version__
        self.setWindowTitle(f"SIGNAL {__version__} · Local Production Studio")
        self.setMinimumSize(1050, 720)
        self.resize(1440, 930)
        self.setAcceptDrops(True)
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(215)
        nav = QVBoxLayout(side)
        nav.setContentsMargins(18, 28, 18, 20)
        brand = QHBoxLayout()
        brand.addWidget(SignalMark())
        wordmark = label("SIGNAL")
        wordmark.setStyleSheet("font-size: 25px; font-weight: 750; letter-spacing: 3px; color: #d7f8de;")
        brand.addWidget(wordmark)
        brand.addStretch()
        nav.addLayout(brand)
        subtitle = label("LOCAL PRODUCTION STUDIO", "eyebrow")
        subtitle.setStyleSheet("font-size: 9px; letter-spacing: 1px; color: #aabac5;")
        nav.addWidget(subtitle)
        nav.addSpacing(38)
        nav.addWidget(label("WORKSPACE", "eyebrow"))
        self.nav_buttons = []
        for index, text in enumerate(["01    Command center", "02    Recording library", "03    Production queue", "04    Clip gallery", "05    Publishing", "06    Growth && feedback", "07    Models && engines", "08    Settings"]):
            b = button(text, lambda checked=False, n=index: self.navigate(n))
            b.setObjectName("nav")
            b.setCheckable(True)
            nav.addWidget(b)
            self.nav_buttons.append(b)
        nav.addStretch()
        footprint, fl = card()
        fl.setContentsMargins(12, 14, 12, 14)
        fl.addWidget(label("●  LIGHT ON YOUR PC", "eyebrow"))
        self.resource_label = label("2 CPU threads\nAI unloads after use", "muted", True)
        fl.addWidget(self.resource_label)
        nav.addWidget(footprint)
        nav.addWidget(label(f"v{__version__}  ·  Offline by design", "muted"))
        root.addWidget(side)
        main = QVBoxLayout()
        main.setContentsMargins(30, 22, 30, 20)
        top = QHBoxLayout()
        self.breadcrumb = label("WORKSPACE   /   COMMAND CENTER", "eyebrow")
        top.addWidget(self.breadcrumb)
        top.addStretch()
        top.addWidget(label("●  LOCAL FIRST", "pill"))
        top.addWidget(button("Import recording  +", self.import_files))
        main.addLayout(top)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.dashboard())
        self.pages.addWidget(self.library())
        self.pages.addWidget(self.jobs_page())
        self.pages.addWidget(self.gallery())
        self.pages.addWidget(self.publishing())
        self.pages.addWidget(self.analytics_page())
        self.pages.addWidget(self.models_page())
        self.pages.addWidget(self.settings_page())
        main.addWidget(self.pages, 1)
        self.notice = label("Ready. Drop a recording anywhere to begin.", "muted")
        self.notice.setWordWrap(True)
        main.addWidget(self.notice)
        root.addLayout(main, 1)
        self.navigate(0)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1800)
        self.refresh()
        if start_service:
            self.service.start()

    def task(self, function):
        if self.busy:
            self.set_notice("Please wait for the current import or setup task to finish.")
            return
        self.busy = True
        def work():
            try:
                result = function()
                self.bus.done.emit(result)
            except Exception as exc:
                self.bus.error.emit(str(exc))
        thread = threading.Thread(target=work, daemon=True)
        self.tasks.append(thread)
        thread.start()

    def task_done(self, result):
        self.busy = False
        self.tasks = [task for task in self.tasks if task.is_alive()]
        self.last_signature = None
        self.refresh()
        if isinstance(result,dict) and "preferences" in result:
            preferences=result["preferences"]
            for key,value in preferences.items():
                if key not in self.fields: continue
                widget=self.fields[key]
                if isinstance(widget,QComboBox): widget.setCurrentText(value)
                elif isinstance(widget,QCheckBox): widget.setChecked(value)
            for key,value in preferences.get("features",{}).items():
                self.feature_fields[key].setChecked(value)
            self.set_notice(result["message"])
        else:
            self.set_notice(str(result) if result else "Done.")

    def show_error(self, message):
        self.busy = False
        self.set_notice(message)
        QMessageBox.warning(self, "SIGNAL · Needs attention", message)

    def set_notice(self, message):
        self.notice.setText(message)

    def navigate(self, index):
        self.pages.setCurrentIndex(index)
        for n, b in enumerate(self.nav_buttons):
            b.setChecked(n == index)
        self.breadcrumb.setText("WORKSPACE   /   " + ["COMMAND CENTER", "RECORDING LIBRARY", "PRODUCTION QUEUE", "CLIP GALLERY", "PUBLISHING", "GROWTH & FEEDBACK", "MODELS & ENGINES", "SETTINGS"][index])
        if index == 5:
            self.refresh_analytics()

    def dashboard(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 22, 0, 0)
        layout.setSpacing(18)
        hero = QFrame()
        hero.setObjectName("hero")
        row = QHBoxLayout(hero)
        row.setContentsMargins(28, 26, 24, 26)
        row.setSpacing(24)
        copy = QVBoxLayout()
        copy.addWidget(label("PLAY MORE. MAKE SOMETHING WORTH WATCHING.", "eyebrow"))
        copy.addSpacing(6)
        copy.addWidget(label("Find the moments.\nKeep the feeling.", "heroTitle"))
        copy.addWidget(label("Your recordings, turned into vertical clips.\nMade locally. Ready for your final say.", "muted", True))
        copy.addSpacing(14)
        actions = QHBoxLayout()
        self.produce = button("Auto Produce   ↗", self.produce_all, True)
        self.produce.setToolTip("Queue unprocessed recordings with your current production settings.")
        actions.addWidget(self.produce)
        actions.addWidget(button("Open library", lambda: self.navigate(1)))
        actions.addStretch()
        copy.addLayout(actions)
        copy.addWidget(label("No account needed  ·  Originals always preserved", "muted"))
        row.addLayout(copy, 3)
        preview = QVBoxLayout()
        self.poster = Poster()
        preview.addWidget(self.poster, 1)
        self.poster_caption = label("YOUR FOOTAGE, YOUR STORY", "eyebrow")
        preview.addWidget(self.poster_caption)
        row.addLayout(preview, 2)
        layout.addWidget(hero, 4)
        metrics_frame,metrics_content = card()
        metrics_content.setContentsMargins(20,12,20,12)
        metrics = QHBoxLayout()
        self.metric_labels = []
        for title, detail in [("RECORDINGS", "Source files in your library"), ("IN PRODUCTION", "Persistent jobs · one at a time"), ("CLIPS READY", "Real exports, ready for review"), ("APP MEMORY", "Live idle / active footprint")]:
            content = QHBoxLayout()
            value = label("—")
            value.setStyleSheet("font-size: 20px; font-weight: 600;")
            self.metric_labels.append(value)
            content.addWidget(value)
            content.addWidget(label(title.replace("APP MEMORY","MEMORY").title(),"muted"))
            content.addStretch()
            metrics.addLayout(content)
        metrics_content.addLayout(metrics)
        layout.addWidget(metrics_frame)
        bottom = QHBoxLayout()
        activity, al = card()
        heading = QHBoxLayout()
        heading.addWidget(label("Production activity"))
        heading.addStretch()
        heading.addWidget(button("View queue  →", lambda: self.navigate(2)))
        al.addLayout(heading)
        self.activity_title = label("A little setup. A lot less editing.")
        self.activity_title.setStyleSheet("font-size: 19px; font-weight: 600;")
        al.addWidget(self.activity_title)
        self.activity_detail = label("Import a completed recording, choose your settings, and press Auto Produce.", "muted", True)
        al.addWidget(self.activity_detail)
        self.activity_progress = QProgressBar()
        self.activity_progress.setRange(0, 1000)
        self.activity_progress.setValue(0)
        al.addWidget(self.activity_progress)
        self.watch_label = label("Folder watch is off", "muted", True)
        al.addWidget(self.watch_label)
        bottom.addWidget(activity, 3)
        approach, ap = card()
        ap.addWidget(label("BUILT FOR YOUR GAME TIME", "eyebrow"))
        ap.addWidget(label("Quiet by default.", "heading"))
        ap.addWidget(label("Small frame samples. Two CPU threads. Models unload after use. Pauses for OBS and the games you choose.", "muted", True))
        ap.addWidget(button("Tune processing  →", lambda: self.navigate(7)))
        bottom.addWidget(approach, 2)
        layout.addLayout(bottom, 2)
        return page

    def page(self, title, subtitle):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 24, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(label(title, "heading"))
        layout.addWidget(label(subtitle, "muted", True))
        return page, layout

    def library(self):
        page, layout = self.page("Your recording library.", "MP4, MKV, OBS and LIVE Studio files. Imported by reference; original files remain untouched.")
        self.library_table = table(["Recording", "Duration", "Format", "Audio tracks", "Added"])
        self.library_table.doubleClicked.connect(lambda _: self.edit_recording())
        layout.addWidget(self.library_table, 1)
        actions = QHBoxLayout()
        actions.addWidget(button("Import recording", self.import_files, True))
        actions.addWidget(button("Produce selected", self.produce_selected))
        actions.addWidget(button("Auto Edit selected", self.edit_selected))
        actions.addWidget(button("Game & manual highlights", self.edit_recording))
        actions.addWidget(button("Play source", self.play_source))
        actions.addStretch()
        layout.addLayout(actions)
        layout.addWidget(label("Auto Produce uses your saved Settings. A manual timestamp helps preserve moments that heuristics miss.", "muted", True))
        return page

    def jobs_page(self):
        page, layout = self.page("The production line.", "One job at a time. Pause, cancel, or resume from saved analysis and completed clips.")
        self.jobs_table = table(["Job / recording", "State", "Stage", "Progress"])
        layout.addWidget(self.jobs_table, 1)
        actions = QHBoxLayout()
        for text, action in [("Pause", "pause"), ("Resume / Retry", "resume"), ("Cancel", "cancel")]:
            actions.addWidget(button(text, lambda checked=False, a=action: self.job_action(a)))
        actions.addWidget(button("Details & measurements", self.job_details))
        actions.addStretch()
        layout.addLayout(actions)
        return page

    def gallery(self):
        page, layout = self.page("Made from your moments.", "Review the actual video, inspect the evidence, and fine-tune captions and metadata.")
        self.gallery_empty=label("No clips yet. Import footage, then use Auto Produce to discover highlights or Auto Edit for a selected short clip.","muted",True)
        layout.addWidget(self.gallery_empty)
        self.clip_list = QListWidget()
        self.clip_list.setIconSize(QSize(90, 135))
        self.clip_list.setSpacing(8)
        self.clip_list.setStyleSheet("QListWidget { background: transparent; border: 0; } QListWidget::item { background: #171f28; border: 1px solid #2e3b47; border-radius: 10px; padding: 12px; } QListWidget::item:selected { background: #2b4235; border-color: #96c9a2; }")
        self.clip_list.itemDoubleClicked.connect(lambda _: self.review_clip())
        layout.addWidget(self.clip_list, 1)
        actions = QHBoxLayout()
        actions.addWidget(button("Preview & edit", self.review_clip, True))
        actions.addWidget(button("Open export folder", self.open_clip_folder))
        actions.addStretch()
        layout.addLayout(actions)
        return page

    def publishing(self):
        page, layout = self.page("Ready when you are.", "Approve clips in the gallery, copy their metadata, then upload through the official platform page. SIGNAL never uploads automatically.")
        self.publish_table = table(["Clip", "Title", "Review status", "File"])
        layout.addWidget(self.publish_table, 1)
        actions = QHBoxLayout()
        actions.addWidget(button("Copy metadata", self.copy_publish, True))
        actions.addWidget(button("Open clip folder", lambda: self.open_clip_folder(publishing=True)))
        for name, url in [("TikTok upload ↗", "https://www.tiktok.com/tiktokstudio/upload"), ("YouTube Studio ↗", "https://studio.youtube.com"), ("Instagram ↗", "https://www.instagram.com")]:
            actions.addWidget(button(name, lambda checked=False, u=url: QDesktopServices.openUrl(QUrl(u))))
        layout.addLayout(actions)
        return page

    def analytics_page(self):
        page, layout = self.page("Learn from real results.", "Import genuine metrics. Blank values stay unknown; comparisons describe observations, not causes.")
        self.analytics_summary = label("No analytics imported yet.", "muted", True)
        layout.addWidget(self.analytics_summary)
        self.analytics_table = table(["Clip", "Platform", "Views", "Completion", "Style", "Feedback"])
        layout.addWidget(self.analytics_table, 1)
        actions = QHBoxLayout()
        actions.addWidget(button("Import analytics CSV", self.load_analytics, True))
        actions.addWidget(button("Save CSV template", self.analytics_template))
        actions.addStretch()
        layout.addLayout(actions)
        layout.addWidget(label("Excellent / Funny / Boring feedback adjusts the matching style’s future ranking by at most 5 percentage points. Crop, caption, title and boundary reports stay visible for review.", "muted", True))
        return page

    def models_page(self):
        page, layout = self.page("Local intelligence. On your terms.", "Optional local models run sequentially and unload after use. Auto selects Vulkan only after an inference test passes on this PC.")
        self.model_status_labels = {}
        self.model_enable_buttons = {}
        for name, info in models.CATALOG.items():
            item, content = card()
            row = QHBoxLayout()
            col = QVBoxLayout()
            col.addWidget(label(f"Whisper {name.title()}   ·   Greek + English + multilingual"))
            col.addWidget(label(f"~{info['mb']} MB download · reserve ~{info['mb']*2} MB disk · {info['ram']} working RAM · {info['license']} license", "muted", True))
            state = label("", "muted")
            self.model_status_labels[name] = state
            col.addWidget(state)
            row.addLayout(col, 1)
            row.addWidget(button("License ↗", lambda checked=False, repo=info['repo']: QDesktopServices.openUrl(QUrl(f"https://huggingface.co/{repo}"))))
            row.addWidget(button("Verify", lambda checked=False, n=name: self.verify_model(n)))
            action=button("Install & enable", lambda checked=False, n=name: self.download_model(n), True)
            self.model_enable_buttons[name]=action
            row.addWidget(action)
            content.addLayout(row)
            layout.addWidget(item)
        for name,info in intelligence.PACKS.items():
            item,content = card()
            row = QHBoxLayout()
            col = QVBoxLayout()
            titles={"vision":"Selective visual evidence · SmolVLM 500M","writer":"Context & copy drafts · Qwen 0.5B",
                    "qwen3vl":"Gameplay and language · Qwen3-VL 4B","qwen3vl8":"Gameplay and language · Qwen3-VL 8B"}
            col.addWidget(label(titles[name]))
            col.addWidget(label(f"~{info['mb']} MB plus runtime if needed · {info['ram']} working memory · {info['license']} · optional", "muted",True))
            status = label("", "muted")
            self.model_status_labels[name] = status
            col.addWidget(status)
            row.addLayout(col,1)
            row.addWidget(button("License ↗",lambda checked=False,p=info['repo']:QDesktopServices.openUrl(QUrl(f"https://huggingface.co/{p}"))))
            action=button("Install & enable",lambda checked=False,n=name:self.download_semantic(n),True)
            self.model_enable_buttons[name]=action
            row.addWidget(action)
            content.addLayout(row)
            layout.addWidget(item)
        self.engine_status = label("CPU fallback is ready. Encoder and Vulkan capability checks run only on request.", "muted", True)
        layout.addWidget(self.engine_status)
        actions = QHBoxLayout()
        actions.addWidget(button("Discover engines", self.discover))
        actions.addWidget(button("Validate local GPU inference", self.validate_gpu))
        actions.addWidget(button("Test AMD encoder", self.check_amf))
        actions.addStretch()
        layout.addLayout(actions)
        layout.addWidget(label("Tiny is lightest. Greek/mixed-language accuracy needs review. Small vision and text models can misread gameplay and invent descriptions; their observations remain unverified. Only shortlisted candidates are evaluated. Models are optional, sequential, and unloaded after use.", "muted", True))
        layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        return scroll

    def settings_page(self):
        page, layout = self.page("Set it once. Keep playing.", "Light is the default. Limits apply to SIGNAL’s processing; they do not modify your games or system settings.")
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        form = QFormLayout(body)
        form.setVerticalSpacing(14)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        search=QLineEdit()
        search.setPlaceholderText('Search production settings…')
        layout.insertWidget(2,search)
        values = self.store.settings()
        self.fields = {}
        combos = {
            "workflow": ("Workflow", ["Auto Produce", "Auto Edit"]),
            "mode": ("Processing mode", ["Light", "Balanced", "Unleashed"]),
            "backend": ("Local AI processor", ["Auto", "CPU", "Vulkan"]),
            "vision_model": ("Gameplay understanding model", ["vision", "qwen3vl", "qwen3vl8"]),
            "reasoning_model": ("Context and translation model", ["writer", "qwen3vl", "qwen3vl8"]),
            "style": ("Caption style", list(STYLES)),
            "layout": ("Video layout", ["Preserve gameplay", "Fill frame (crop)", "Adaptive studio"]),
            "resolution": ("Output resolution", ["1080 × 1920", "720 × 1280"]),
            "encoder": ("Encoding", ["CPU", "AMD AMF"]),
            "model": ("Whisper model", list(models.CATALOG)),
            "language": ("Spoken language", ["auto", "el", "en", "mixed"]),
            "subtitle_mode": ("Subtitle display", ["Original", "Translated", "Bilingual"]),
            "translation_target": ("Translation target (en = English)", ["en", "el", "de", "fr", "es"]),
            "translation_method": ("Translation method", ["Separate transcription + translation", "Native Whisper translation"]),
            "metadata_language": ("Metadata language", ["English", "Ελληνικά", "Bilingual"]),
            "direction": ("Pacing bias",["Adaptive AI","Natural / minimal","Cinematic","High energy"]),
            "output_aspect": ("Custom aspect ratio",["9:16","16:9","Original","1:1","4:5"]),
        }
        for key, (title, choices) in combos.items():
            widget = QComboBox()
            widget.addItems(choices)
            widget.setCurrentText(values[key])
            self.fields[key] = widget
            form.addRow(title, widget)
        self.fields["workflow"].setToolTip("Auto Produce discovers highlights. Auto Edit edits the selected recording without rejecting it for entertainment value; select a short clip first. Technical checks still apply.")
        self.fields["translation_method"].setToolTip("All translation is locked pending real-world validation. Native Whisper supports English targets only; Turbo does not support translation.")
        self.fields["subtitle_mode"].setToolTip("Display preference is saved. While translation is locked or disabled, original reliable captions are used.")
        self.fields["backend"].setToolTip("Vulkan requires recorded inference validation for the installed runtime and GPU, with free VRAM reserved for the desktop. Failures retry on CPU.")
        form.addRow("Hardware presets",button("Apply recommended limits for selected mode",self.apply_hardware_preset))
        languages=QLineEdit(values["language_preferences"])
        languages.setToolTip("Comma-separated likely languages, for example el,en. A language preference is context, not proof of a spoken language.")
        self.fields["language_preferences"]=languages
        form.addRow("Likely spoken languages",languages)
        vocabulary=QLineEdit(values["vocabulary"])
        vocabulary.setPlaceholderText("Optional names and gaming terms; never a guessed sentence")
        self.fields["vocabulary"]=vocabulary
        form.addRow("Speech vocabulary",vocabulary)
        for key, title, lo, hi in [("threads", "CPU threads (Light default: 2)", 1, 8), ("cpu_percent","Approximate whole-PC CPU budget (%)",5,100), ("memory_limit_mb","Processing memory budget (MB)",256,32768), ("semantic_budget","Maximum candidates sent to optional AI",1,8), ("target_count", "Maximum clips per recording", 1, 20), ("clip_seconds", "Target duration in seconds", 6, 90), ("audio_track", "Audio track (0 = first; used for speech & export)", 0, 15)]:
            widget = QSpinBox()
            widget.setRange(lo, hi)
            widget.setValue(values[key])
            self.fields[key] = widget
            form.addRow(title, widget)
        for key, title, lo, hi, step in [("threshold", "Minimum evidence score (estimate)", 0.1, 0.95, 0.05), ("editing_intensity","Editing intensity (permission, not a quota)",0,1,0.1), ("reserve_gb", "Keep this much disk free (GB)", 0.5, 100, 0.5)]:
            widget = QDoubleSpinBox()
            widget.setRange(lo, hi)
            widget.setSingleStep(step)
            widget.setValue(values[key])
            self.fields[key] = widget
            form.addRow(title, widget)
        for key, title in [("speech", "Transcribe speech (download a model first)"), ("translation", "Add English translation below original captions"), ("pause_on_stream", "Pause while OBS or TikTok LIVE Studio is running"), ("auto_watch", "Automatically import & produce completed watched files")]:
            widget = QCheckBox(title)
            widget.setChecked(values[key])
            self.fields[key] = widget
            if key=="translation":
                widget.setChecked(False)
                widget.setEnabled(False)
                widget.setText("Automatic subtitle translation · awaiting quality validation")
                widget.setToolTip("Independent of transcription. Disabled until real Greek, mixed-language, slang and unclear-speech tests pass. No paid APIs; original audio remains.")
            form.addRow("", widget)
        games = QLineEdit(values["game_processes"])
        games.setPlaceholderText("e.g. pcsx2-qt.exe, rpcs3.exe, Game.exe")
        self.fields["game_processes"] = games
        form.addRow("Also pause for these processes", games)
        self.export_field = QLineEdit(values["export_dir"])
        self.export_field.setReadOnly(True)
        export_row = QHBoxLayout()
        export_row.addWidget(self.export_field, 1)
        export_row.addWidget(button("Choose…", self.choose_export))
        form.addRow("Export location", export_row)
        self.watch_field = QPlainTextEdit("\n".join(values["watch_dirs"]))
        self.watch_field.setReadOnly(True)
        self.watch_field.setMaximumHeight(80)
        watch_row = QHBoxLayout()
        watch_row.addWidget(self.watch_field, 1)
        watch_buttons = QVBoxLayout()
        watch_buttons.addWidget(button("Add…", self.choose_watch))
        watch_buttons.addWidget(button("Clear", self.watch_field.clear))
        watch_row.addLayout(watch_buttons)
        form.addRow("Watch these recording folders", watch_row)
        from .preferences import FEATURES,UNAVAILABLE
        from PySide6.QtWidgets import QGroupBox
        advanced=QGroupBox('Advanced feature permissions');advanced.setCheckable(True);advanced.setChecked(False)
        advanced_layout=QVBoxLayout(advanced);advanced_body=QWidget();advanced_form=QFormLayout(advanced_body);advanced_layout.addWidget(advanced_body)
        advanced_body.setVisible(False);advanced.toggled.connect(advanced_body.setVisible);form.addRow(advanced)
        self.feature_fields = {}
        for feature in FEATURES:
            widget = QCheckBox(feature.replace("_"," ").capitalize())
            widget.setChecked(values["features"][feature])
            if feature=="motion_tracking":
                widget.setToolTip("Crop follows the estimated action center. Preserve gameplay and Adaptive studio retain the full frame and HUD in a single gameplay panel.")
            if feature in UNAVAILABLE:
                widget.setEnabled(False)
                widget.setText(widget.text()+" · unavailable in this build")
                widget.setToolTip("Not implemented; the pipeline always rejects this operation.")
            self.feature_fields[feature] = widget
            advanced_form.addRow("",widget)
        form.addRow(label("SAVED PROFILES", "eyebrow"))
        self.profile_name = QLineEdit()
        self.profile_name.setPlaceholderText("Exact game name used in the recording library")
        form.addRow("Game profile name",self.profile_name)
        profile_actions = QHBoxLayout()
        profile_actions.addWidget(button("Save game profile",self.save_profile))
        profile_actions.addWidget(button("Load game profile",self.load_profile))
        form.addRow("",profile_actions)
        config_actions = QHBoxLayout()
        config_actions.addWidget(button("Import config",self.import_preferences))
        config_actions.addWidget(button("Export config",self.export_preferences))
        config_actions.addWidget(button("Recommended defaults",self.reset_preferences))
        form.addRow("",config_actions)
        session_actions = QHBoxLayout()
        session_actions.addWidget(button("Use as session override",self.use_session_preferences))
        session_actions.addWidget(button("Clear session override",self.clear_session_preferences))
        form.addRow("",session_actions)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        actions = QHBoxLayout()
        actions.addWidget(button("Save settings", self.save_settings, True))
        actions.addWidget(button("Open app data", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.root)))))
        actions.addWidget(button("Storage & cleanup", self.storage_dialog))
        actions.addStretch()
        layout.addLayout(actions)
        def filter_settings(query):
            query=query.casefold()
            from PySide6.QtWidgets import QWidget
            for row in range(form.rowCount()):
                fields=[form.itemAt(row,role) for role in (QFormLayout.ItemRole.LabelRole,QFormLayout.ItemRole.FieldRole,QFormLayout.ItemRole.SpanningRole)]
                widgets=[item.widget() for item in fields if item and item.widget()]
                text=' '.join((w.text() if hasattr(w,'text') else '')+' '+w.toolTip()+' '+ ' '.join(c.text() for c in w.findChildren(QCheckBox)) for w in widgets)
                form.setRowVisible(row,not query or query in text.casefold())
            if query:advanced.setChecked(True)
        search.textChanged.connect(filter_settings)
        layout.addWidget(label("Heavy work waits for the named processes to close. Light / Balanced / Unleashed sample at 0.5 / 1 / 2 fps. Source decoding and 1080p rendering still require CPU time; choose 720p for faster exports.", "muted", True))
        return page

    def import_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Import completed recordings", "", "Recordings (*.mp4 *.mkv *.mov *.webm *.avi)")
        if paths:
            self.import_paths(paths)

    def import_paths(self, paths):
        self.set_notice("Checking recording stability and importing. Originals stay in place…")
        def work():
            added = duplicates = 0
            errors = []
            for path in paths:
                try:
                    rid, fresh = ingest(self.store, path)
                    added += int(fresh)
                    duplicates += int(not fresh)
                    thumbnail = self.store.root / "thumbs" / f"{rid}.jpg"
                    if not thumbnail.exists():
                        run([ffmpeg(), "-y", "-loglevel", "error", "-ss", "0", "-i", path, "-frames:v", "1", "-vf", "scale=560:-2", "-update", "1", thumbnail])
                except Exception as exc:
                    errors.append(Path(path).name + ": " + str(exc))
            return f"{added} imported · {duplicates} duplicates skipped." + ("\n" + "\n".join(errors) if errors else "")
        self.task(work)

    def produce_all(self):
        ids = self.store.rows("SELECT id FROM recordings WHERE id NOT IN (SELECT recording_id FROM jobs WHERE state IN ('queued','running','paused','done'))")
        for row in ids:
            self.queue_recording(row["id"])
        self.set_notice(f"{len(ids)} recordings queued." if ids else "All recordings already have jobs. Select one in the library to analyze it again with new settings or manual timestamps.")
        self.last_signature = None
        self.refresh()
        if ids:
            self.navigate(2)

    def selected_recording(self):
        row = self.library_table.currentRow()
        if not 0 <= row < len(self.library_ids):
            self.set_notice("Select a recording first.")
            return None
        return self.store.rows("SELECT * FROM recordings WHERE id=?", (self.library_ids[row],))[0]

    def produce_selected(self):
        recording = self.selected_recording()
        if recording:
            self.queue_recording(recording["id"])
            self.last_signature = None
            self.refresh()
            self.navigate(2)

    def edit_selected(self):
        recording=self.selected_recording()
        if recording:
            self.queue_recording(recording["id"],workflow="Auto Edit")
            self.last_signature=None
            self.refresh()
            self.navigate(2)

    def queue_recording(self,recording_id,workflow=None):
        if not self.session_overrides and workflow is None:
            return self.store.enqueue(recording_id)
        from .preferences import merged
        record = self.store.rows("SELECT game FROM recordings WHERE id=?",(recording_id,))[0]
        profile = self.store.rows("SELECT options FROM profiles WHERE name=? COLLATE NOCASE",(record["game"],))
        settings = merged(self.store.settings(),json.loads(profile[0]["options"]) if profile else {},self.session_overrides)
        if workflow: settings["workflow"]=workflow
        return self.store.enqueue(recording_id,settings)

    def play_source(self):
        recording = self.selected_recording()
        if recording:
            QDesktopServices.openUrl(QUrl.fromLocalFile(recording["path"]))

    def edit_recording(self):
        recording = self.selected_recording()
        if not recording:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Recording context & manual highlights")
        dialog.resize(600, 420)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label(recording["name"], "heading"))
        game = QLineEdit(recording["game"])
        game.setPlaceholderText("Game name (optional, used in factual metadata)")
        layout.addWidget(game)
        layout.addWidget(label("Manual highlights: one timestamp per line, with an optional | label. Use seconds or HH:MM:SS.", "muted", True))
        marks = QPlainTextEdit("\n".join(f"{m['time']} | {m.get('label', '')}" for m in json.loads(recording["manual"])))
        marks.setPlaceholderText("01:24 | Boss fight\n125 | Funny moment")
        layout.addWidget(marks)
        info = json.loads(recording["info"])
        layout.addWidget(label("Audio: " + (", ".join(f"{a['ordinal']}: {a['title']} ({a['channels']} ch)" for a in info["audio"]) or "No audio"), "muted", True))
        def save():
            try:
                parsed = []
                for line in marks.toPlainText().splitlines():
                    if not line.strip():
                        continue
                    parts = line.split("|", 1)
                    stamp = 0
                    for component in parts[0].strip().split(":"):
                        stamp = stamp * 60 + float(component)
                    if not 0 <= stamp < info["duration"]:
                        raise ValueError("Timestamp must be inside the recording.")
                    parsed.append({"time": stamp, "label": parts[1].strip() if len(parts) > 1 else "User selected"})
                self.store.execute("UPDATE recordings SET game=?,manual=? WHERE id=?", (game.text().strip(), json.dumps(parsed, ensure_ascii=False), recording["id"]))
                self.last_signature = None
                self.refresh()
                dialog.accept()
            except Exception as exc:
                QMessageBox.warning(dialog, "Check timestamps", str(exc))
        layout.addWidget(button("Save context", save, True))
        dialog.exec()

    def job_action(self, action):
        row = self.jobs_table.currentRow()
        if 0 <= row < len(self.job_ids):
            job = self.store.rows("SELECT state FROM jobs WHERE id=?", (self.job_ids[row],))[0]
            if job["state"] == "done":
                self.set_notice("This job is complete. Start another from the recording library.")
                return
            self.service.state(self.job_ids[row], action)
            self.last_signature = None
            self.refresh()
        else:
            self.set_notice("Select a job first.")

    def job_details(self):
        row = self.jobs_table.currentRow()
        if 0 <= row < len(self.job_ids):
            job = self.store.rows("SELECT * FROM jobs WHERE id=?", (self.job_ids[row],))[0]
            dialog = QDialog(self)
            dialog.setWindowTitle("Job evidence & measured performance")
            dialog.resize(720, 600)
            layout = QVBoxLayout(dialog)
            text = QPlainTextEdit(json.dumps({**job, "options": json.loads(job["options"]), "metrics": json.loads(job["metrics"]), "checkpoint": json.loads(job["checkpoint"])}, ensure_ascii=False, indent=2))
            text.setReadOnly(True)
            layout.addWidget(text)
            layout.addWidget(button("Close", dialog.accept))
            dialog.exec()

    def selected_clip(self, publishing=False):
        row = self.publish_table.currentRow() if publishing else self.clip_list.currentRow()
        ids = self.publish_ids if publishing else self.clip_ids
        if 0 <= row < len(ids):
            return self.store.rows("SELECT * FROM clips WHERE id=?", (ids[row],))[0]
        self.set_notice("Select a clip first.")
        return None

    def review_clip(self):
        clip = self.selected_clip()
        if clip:
            if not Path(clip["path"]).is_file():
                self.set_notice("Export is missing. Restore it or render another clip from the source.")
                return
            dialog = Preview(clip, self.store, self)
            dialog.exec()
            self.last_signature = None
            self.refresh()

    def open_clip_folder(self, publishing=False):
        clip = self.selected_clip(publishing)
        if clip:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(clip["path"]).parent)))

    def copy_publish(self):
        clip = self.selected_clip(True)
        if clip:
            QApplication.clipboard().setText(clip["title"] + "\n\n" + clip["caption"] + "\n\n" + clip["hashtags"])
            self.set_notice("Metadata copied. Open the official upload page when you are ready.")

    def rerender_clip(self, clip_id):
        clip = self.store.rows("SELECT * FROM clips WHERE id=?", (clip_id,))[0]
        options = json.loads(self.store.rows("SELECT options FROM jobs WHERE id=?", (clip["job_id"],))[0]["options"])
        options["_revision_clip_id"] = clip_id
        with self.store.connection() as db:
            stamp = time.time()
            db.execute("INSERT INTO jobs(recording_id,state,options,created,updated) VALUES(?,'queued',?,?,?)",
                       (clip["recording_id"], json.dumps(options), stamp, stamp))
        self.last_signature = None
        self.refresh()
        self.set_notice("Caption revision queued with your resource limits. Previous export is retained.")

    def refresh_analytics(self):
        rows = self.store.rows("SELECT a.*,c.style,c.feedback FROM analytics a JOIN clips c ON c.id=a.clip_id ORDER BY imported DESC")
        populate(self.analytics_table, [[r["clip_id"], r["platform"], r["views"] if r["views"] is not None else "Unknown", f"{r['completion']:.1%}" if r["completion"] is not None else "Unknown", r["style"], r["feedback"] or "—"] for r in rows])
        known = [r["views"] for r in rows if r["views"] is not None]
        self.analytics_summary.setText(f"{len(rows)} imported observations · {sum(known):,} reported views across {len(known)} rows. Repeated clip / platform / published rows replace prior values." if rows else "No analytics imported. Your first real observations will appear here.")

    def load_analytics(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import genuine analytics", "", "CSV (*.csv)")
        if path:
            try:
                count = import_analytics(self.store, path)
                self.refresh_analytics()
                self.set_notice(f"Imported {count} genuine observations.")
            except Exception as exc:
                self.show_error(str(exc))

    def analytics_template(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save blank analytics template", "signal-analytics.csv", "CSV (*.csv)")
        if path:
            Path(path).write_text("clip_id,platform,published,views,likes,comments,shares,watch_seconds,completion,followers\n", encoding="utf-8")
            self.set_notice("Blank template saved. Completion uses a fraction from 0 to 1; leave missing metrics blank.")

    def download_model(self, name):
        self.set_notice(f"Downloading Whisper {name}; files are pinned to a repository revision and SHA-256 checked where provided.")
        def work():
            if not models.installed(self.store.models,name):
                models.download(self.store.models, name, self.bus.message.emit, self.service.stopping.is_set)
            models.verify(self.store.models,name)
            self.store.save_settings({"speech":True,"model":name})
            return {"message":f"Whisper {name} installed and enabled for new jobs.","preferences":{"speech":True,"model":name}}
        self.task(work)

    def download_semantic(self,name):
        def work():
            if not intelligence.installed(self.store.models,name):
                intelligence.download(self.store.models,name,self.bus.message.emit,self.service.stopping.is_set)
            models.verify(self.store.models,name)
            features = self.store.settings()["features"]
            changes={}
            if name!="writer":
                features["semantic_vision"] = True
                changes["vision_model"]=name
            if name!="vision":
                features.update(context_evaluation=True,ai_titles=True,ai_descriptions=True)
                changes["reasoning_model"]=name
            changes["features"]=features
            self.store.save_settings(changes)
            return {"message":f"{name.title()} installed and enabled. Apply a recommended mode to size its memory budget.","preferences":changes}
        self.set_notice(f"Downloading optional {name} pack; ~{intelligence.PACKS[name]['mb']} MB plus CPU runtime. No model remains resident afterward.")
        self.task(work)

    def verify_model(self, name):
        def work():
            models.verify(self.store.models, name)
            return f"Whisper {name}: all downloaded file hashes match."
        self.task(work)

    def discover(self):
        def work():
            from .hardware import discover,choose_backend
            caps = capabilities()
            device=discover()
            visual,vr=choose_backend(self.store.models,"Auto","llama-vulkan",10000)
            speech,sr=choose_backend(self.store.models,"Auto","whisper-vulkan",3000)
            return (f"{device['cpu_physical']} CPU cores · {device['ram_total_mb']//1024} GB RAM · "
                    +", ".join(a['name'] for a in device['adapters'] if not a['software'])
                    +f"\nGameplay AI: {visual} ({vr})\nSpeech AI: {speech} ({sr})\nAMF compiled: {caps['amf_compiled']}; test encoder before selecting it.")
        self.task(work)

    def apply_hardware_preset(self):
        from .hardware import recommendations
        values=self.read_preferences()
        values.update(recommendations(values["mode"],self.store.models))
        self.apply_preferences(values)
        self.set_notice("Recommended model and resource limits applied. Save settings to use them for new jobs.")

    def validate_gpu(self):
        def work():
            from .hardware import probe_inference
            from .engine import active_workload
            options=self.store.settings()
            if self.service.active_job or active_workload(options):
                raise RuntimeError("GPU validation waits until production, configured games and streaming applications are stopped.")
            results=probe_inference(self.store.models,self.store.root/"validation",options,self.service.stopping.is_set)
            return "Actual GPU inference passed: "+", ".join(results)+". Auto can now use these runtimes while memory headroom permits."
        self.set_notice("Validating GPU with short local model workloads; models unload when finished.")
        self.task(work)

    def check_amf(self):
        def work():
            ok, details = test_amf()
            self.store.save_settings({"amf_tested": ok})
            return details if ok else "AMF test failed; CPU fallback remains available. " + details
        self.task(work)

    def choose_export(self):
        path = QFileDialog.getExistingDirectory(self, "Choose export storage (original recordings are never deleted)")
        if path:
            try:
                import shutil
                free = shutil.disk_usage(path).free / 1024**3
                self.export_field.setText(path)
                self.set_notice(f"Selected storage has {free:.1f} GB free. Disk health is not verified; SIGNAL does not choose another drive automatically.")
            except OSError as exc:
                self.show_error(str(exc))

    def choose_watch(self):
        path = QFileDialog.getExistingDirectory(self, "Choose a recordings folder to watch")
        if path:
            paths = self.watch_field.toPlainText().splitlines()
            if path not in paths:
                self.watch_field.setPlainText("\n".join([*paths, path]).strip())

    def read_preferences(self):
        values = self.store.settings()
        for key, widget in self.fields.items():
            if isinstance(widget, QCheckBox):
                values[key] = widget.isChecked()
            elif isinstance(widget, QComboBox):
                values[key] = widget.currentText()
            elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
                values[key] = widget.value()
            else:
                values[key] = widget.text()
        values["export_dir"] = self.export_field.text()
        values["watch_dirs"] = self.watch_field.toPlainText().splitlines()
        values["features"] = {key:widget.isChecked() for key,widget in self.feature_fields.items()}
        from .preferences import normalize
        return normalize(values,strict=True)

    def save_settings(self):
        values = self.read_preferences()
        if values["translation"] and not values["speech"]:
            self.set_notice("Enable speech transcription to add English translation.")
            return
        self.store.save_settings(values)
        self.last_signature = None
        self.refresh()
        self.set_notice("Settings saved for new jobs. Pause-on-process preferences also apply to the current job.")

    def apply_preferences(self,values):
        for key,widget in self.fields.items():
            value = values.get(key)
            if value is None:
                continue
            if isinstance(widget,QCheckBox):
                widget.setChecked(value)
            elif isinstance(widget,QComboBox):
                widget.setCurrentText(value)
            elif isinstance(widget,(QSpinBox,QDoubleSpinBox)):
                widget.setValue(value)
            else:
                widget.setText(value)
        for key,widget in self.feature_fields.items():
            widget.setChecked(values["features"][key])
        self.export_field.setText(values["export_dir"] or self.store.settings()["export_dir"])
        self.watch_field.setPlainText("\n".join(values["watch_dirs"]))

    def save_profile(self):
        name = self.profile_name.text().strip()
        if not name:
            self.set_notice("Enter a game name for this profile.")
            return
        self.store.execute("INSERT OR REPLACE INTO profiles VALUES(?,?)",(name,json.dumps(self.read_preferences())))
        self.set_notice(f"Saved game profile: {name}. Global preferences are unchanged.")

    def load_profile(self):
        rows = self.store.rows("SELECT options FROM profiles WHERE name=? COLLATE NOCASE",(self.profile_name.text().strip(),))
        if rows:
            self.apply_preferences(json.loads(rows[0]["options"]))
            self.set_notice("Profile loaded into the editor. Global preferences have not changed.")
        else:
            self.set_notice("No matching game profile.")

    def import_preferences(self):
        path,_ = QFileDialog.getOpenFileName(self,"Import SIGNAL configuration","","JSON (*.json)")
        if path:
            try:
                from .preferences import import_config
                self.apply_preferences(import_config(path))
                self.set_notice("Configuration validated and loaded. Save globally, to a profile, or for this session.")
            except Exception as exc:
                self.show_error(str(exc))

    def export_preferences(self):
        path,_ = QFileDialog.getSaveFileName(self,"Export SIGNAL configuration","signal-config.json","JSON (*.json)")
        if path:
            from .preferences import export_config
            export_config(path,self.read_preferences())
            self.set_notice("Versioned configuration exported.")

    def reset_preferences(self):
        from .preferences import normalize
        self.apply_preferences(normalize({}))
        self.set_notice("Recommended defaults loaded. Save to apply them.")

    def use_session_preferences(self):
        self.session_overrides = self.read_preferences()
        self.set_notice("Session override active for jobs queued from this window. Saved profiles and global settings are unchanged.")

    def clear_session_preferences(self):
        self.session_overrides = {}
        self.set_notice("Session override cleared. New jobs use global settings and their game profile.")

    def storage_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("SIGNAL storage")
        dialog.resize(600, 320)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label("Keep the originals. Clear the scratch.", "heading"))
        import shutil
        layout.addWidget(label(f"App data: {self.store.root}\n{shutil.disk_usage(self.store.root).free/1024**3:.1f} GB free on this drive.", "muted", True))
        layout.addWidget(label("Cleanup removes SIGNAL temporary audio and analysis for completed or cancelled jobs. Exported videos, models, metadata, source files and active-job checkpoints remain.", "muted", True))
        status = label("", "muted", True)
        layout.addWidget(status)
        def cleanup():
            removed = 0
            base = (self.store.root / "work").resolve()
            for job in self.store.rows("SELECT id FROM jobs WHERE state IN ('done','cancelled')"):
                if self.service.active_job == job["id"]:
                    continue
                target = (base / str(job["id"])).resolve()
                if target.parent != base:
                    raise ValueError("Invalid cleanup directory")
                if target.exists():
                    shutil.rmtree(target)
                    removed += 1
            status.setText(f"Cleaned temporary data for {removed} jobs. Source files and exports were preserved.")
        layout.addWidget(button("Clear completed temporary data", cleanup))
        layout.addWidget(button("Close", dialog.accept))
        dialog.exec()

    def refresh(self):
        import psutil
        self.metric_labels[3].setText(f"{psutil.Process().memory_info().rss / 1024**2:.0f} MB")
        settings = self.store.settings()
        self.resource_label.setText(f"{settings['threads']} CPU threads · {settings['mode']}\nAI unloads after use")
        self.watch_label.setText(self.service.watch_status)
        recordings = self.store.rows("SELECT * FROM recordings ORDER BY id DESC")
        jobs = self.store.rows("SELECT j.*,r.name FROM jobs j JOIN recordings r ON r.id=j.recording_id ORDER BY j.id DESC")
        clips = self.store.rows("SELECT * FROM clips ORDER BY id DESC")
        self.gallery_empty.setVisible(not clips)
        self.metric_labels[0].setText(str(len(recordings)))
        self.metric_labels[1].setText(str(sum(j["state"] in {"queued", "running", "paused"} for j in jobs)))
        self.metric_labels[2].setText(str(sum(c["state"] != "Rejected" for c in clips)))
        self.produce.setEnabled(bool(recordings))
        if jobs:
            active = next((j for j in jobs if j["state"] == "running"), jobs[0])
            self.activity_title.setText(active["name"])
            self.activity_detail.setText(active["stage"] + (" · " + active["error"][:150] if active["error"] else ""))
            self.activity_detail.setToolTip(active["stage"]+"\n"+active["error"])
            self.activity_progress.setValue(round(active["progress"] * 1000))
        signature = repr((recordings, jobs, clips))
        if signature != self.last_signature:
            self.last_signature = signature
            self.library_ids = [r["id"] for r in recordings]
            populate(self.library_table, [[r["name"], duration(json.loads(r["info"])["duration"]), f"{json.loads(r['info'])['width']} × {json.loads(r['info'])['height']} · {json.loads(r['info'])['codec']}", len(json.loads(r["info"])["audio"]), time.strftime("%d %b %H:%M", time.localtime(r["added"]))] for r in recordings])
            self.job_ids = [j["id"] for j in jobs]
            populate(self.jobs_table, [[f"#{j['id']} · {j['name']}", j["state"].title(), j["stage"], f"{j['progress']:.0%}"] for j in jobs])
            selected = self.clip_list.currentRow()
            self.clip_ids = [c["id"] for c in clips]
            self.clip_list.clear()
            from PySide6.QtGui import QIcon
            for clip in clips:
                text = f"#{clip['id']}   {clip['title']}\n\n{duration(clip['end']-clip['start'])}  ·  {clip['style']}  ·  {clip['state']}\n{clip['caption'][:130]}"
                item = QListWidgetItem(QIcon(clip["thumbnail"]), text)
                item.setSizeHint(QSize(600, 160))
                self.clip_list.addItem(item)
            if 0 <= selected < len(clips):
                self.clip_list.setCurrentRow(selected)
            publishing = [c for c in clips if c["state"] != "Rejected"]
            self.publish_ids = [c["id"] for c in publishing]
            populate(self.publish_table, [[c["id"], c["title"], c["state"], "MP4 · available" if Path(c["path"]).is_file() else "File missing"] for c in publishing])
            if recordings:
                latest = recordings[0]
                image = self.store.root / "thumbs" / f"{latest['id']}.jpg"
                if image.exists():
                    self.poster.image = QPixmap(str(image))
                    self.poster.update()
                self.poster_caption.setText(latest["name"][:45].upper())
        for name, widget in self.model_status_labels.items():
            ready = intelligence.installed(self.store.models,name) if name in intelligence.PACKS else models.installed(self.store.models,name)
            widget.setText("Installed · offline ready" if ready else "Optional · not installed")
            enabled=((settings["vision_model"]==name and settings["features"]["semantic_vision"]) or
                     (settings["reasoning_model"]==name and settings["features"]["context_evaluation"])) if name in intelligence.PACKS else (
                     settings["speech"] and settings["model"]==name)
            action=self.model_enable_buttons[name]
            action.setText("Enabled" if ready and enabled else "Enable" if ready else "Install && enable")
            action.setEnabled(not (ready and enabled))

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self.import_paths(paths)
        event.acceptProposedAction()

    def closeEvent(self, event):
        self.timer.stop()
        self.service.close()
        for task in self.tasks:
            task.join(timeout=2)
        super().closeEvent(event)
