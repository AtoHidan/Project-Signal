"""Shared native Qt playback policy and transport controls."""
import os
import time

from PySide6.QtCore import QEvent, QObject, QTimer, Qt


def configure_backend():
    if os.name == 'nt' and accelerated():
        # Qt owns device selection, texture presentation, and software decoder fallback.
        os.environ.setdefault('QT_MEDIA_BACKEND', 'ffmpeg')
        os.environ.setdefault('QT_FFMPEG_DECODING_HW_DEVICE_TYPES', 'd3d11va,dxva2')


def accelerated():
    return os.environ.get('SIGNAL_PLAYBACK_BACKEND') == 'accelerated'


class Scrubber(QObject):
    def __init__(self, slider, player):
        super().__init__(slider)
        self.slider, self.player = slider, player
        self.dragging = self.finishing = self.resume = False
        self.audio = None
        self.target = self.requested = None
        self.deadline = 0.
        self.timer = QTimer(self, interval=65)
        self.timer.timeout.connect(self.preview)
        slider.sliderPressed.connect(self.begin)
        slider.sliderMoved.connect(self.remember)
        slider.sliderReleased.connect(self.release)
        slider.actionTriggered.connect(self.action)
        slider.installEventFilter(self)
        sink = player.videoSink()
        if sink is not None:
            sink.videoFrameChanged.connect(self.frame)
        else:
            player.mediaStatusChanged.connect(self._maybe_connect_video_sink)
        player.sourceChanged.connect(self.cancel)
        player.errorOccurred.connect(self.cancel)
        player.playbackStateChanged.connect(self.state_changed)

    def begin(self):
        from PySide6.QtMultimedia import QMediaPlayer
        if self.dragging:
            return
        resume = self.resume or self.player.playbackState() == QMediaPlayer.PlayingState
        self.cancel()
        self.dragging, self.resume = True, resume
        self.audio = self.player.audioOutput()
        if self.audio is not None:
            self.was_muted = self.audio.isMuted()
            self.audio.setMuted(True)
        self.player.pause()
        self.timer.start()

    def remember(self, position):
        if self.dragging:
            self.target = position

    def seek(self, position, timeout):
        self.requested = position
        self.deadline = time.monotonic() + timeout
        self.player.setPosition(position)

    def preview(self):
        expired = time.monotonic() >= self.deadline
        if self.finishing and expired:
            self.finish()
        elif self.dragging and self.target is not None and self.target != self.requested and expired:
            self.seek(self.target, .18)

    def frame(self, frame):
        if not (self.dragging or self.finishing) or not frame.isValid() or self.requested is None:
            return
        stamp = frame.startTime() / 1000
        end = frame.endTime() / 1000
        # Only frames covering the requested time (or very close to it) acknowledge the seek.
        if stamp >= 0 and stamp - 25 <= self.requested <= max(stamp, end) + 25:
            self.deadline = 0.
            if self.finishing:
                self.finish()

    def release(self):
        if not self.dragging:
            return
        self.dragging = False
        final = self.slider.sliderPosition()
        if final == self.requested and self.deadline == 0.:
            self.finish()
        else:
            self.finishing = True
            self.seek(final, .45)

    def finish(self):
        resume = self.resume
        self.cancel()
        if resume:
            self.player.play()

    def cancel(self, *_):
        self.dragging = self.finishing = self.resume = False
        self.target = self.requested = None
        self.deadline = 0.
        self.timer.stop()
        if self.audio is not None:
            self.audio.setMuted(self.was_muted)
            self.audio = None

    def state_changed(self, state):
        from PySide6.QtMultimedia import QMediaPlayer
        if state == QMediaPlayer.StoppedState:
            self.cancel()

    def _maybe_connect_video_sink(self, status):
        from PySide6.QtMultimedia import QMediaPlayer
        if status == QMediaPlayer.MediaStatus.LoadedMedia:
            sink = self.player.videoSink()
            if sink is not None:
                try:
                    sink.videoFrameChanged.disconnect(self.frame)
                except Exception:
                    pass
                sink.videoFrameChanged.connect(self.frame)

    def action(self, action):
        from PySide6.QtWidgets import QAbstractSlider
        if not self.slider.isSliderDown() and action != QAbstractSlider.SliderAction.SliderMove.value:
            self.player.setPosition(self.slider.sliderPosition())

    def eventFilter(self, watched, event):
        from PySide6.QtWidgets import QStyle, QStyleOptionSlider
        slider = self.slider
        kind = event.type()
        if kind in (QEvent.Type.Hide, QEvent.Type.UngrabMouse):
            if self.dragging:
                self.cancel()
                slider.setSliderDown(False)
            elif kind == QEvent.Type.Hide:
                self.cancel()
            return False
        if kind not in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease):
            return False
        if kind == QEvent.Type.MouseMove:
            if not self.dragging:
                return False
        elif event.button() != Qt.MouseButton.LeftButton:
            return False
        elif kind == QEvent.Type.MouseButtonPress:
            if not self.player.isSeekable() or slider.maximum() <= slider.minimum():
                return False
            slider.setFocus(Qt.FocusReason.MouseFocusReason)
            slider.setSliderDown(True)
        elif not self.dragging:
            return False
        option = QStyleOptionSlider()
        slider.initStyleOption(option)
        style = slider.style()
        groove = style.subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderGroove, slider)
        handle = style.subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderHandle, slider)
        x = round(event.position().x()) - groove.left() - handle.width() // 2
        slider.setSliderPosition(QStyle.sliderValueFromPosition(slider.minimum(), slider.maximum(), x,
                                                               max(1, groove.width()-handle.width()), option.upsideDown))
        if kind == QEvent.Type.MouseButtonRelease:
            slider.setSliderDown(False)
        return True


def bind_seek(slider, player):
    if accelerated():
        return Scrubber(slider, player)
    slider.sliderMoved.connect(player.setPosition)


def add_audio_controls(layout, audio, owner):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QCheckBox, QSlider
    mute = QCheckBox('Mute', owner)
    mute.setChecked(audio.isMuted())
    mute.toggled.connect(audio.setMuted)
    volume = QSlider(Qt.Orientation.Horizontal, owner)
    volume.setAccessibleName('Playback volume')
    volume.setRange(0, 100)
    volume.setFixedWidth(90)
    volume.setValue(round(audio.volume() * 100))
    volume.valueChanged.connect(lambda value: audio.setVolume(value / 100))
    layout.addWidget(mute)
    layout.addWidget(volume)
