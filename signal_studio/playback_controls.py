"""Shared native Qt playback policy and transport controls."""
import os


def configure_backend():
    if os.name == 'nt' and accelerated():
        # Qt owns device selection, texture presentation, and software decoder fallback.
        os.environ.setdefault('QT_MEDIA_BACKEND', 'ffmpeg')
        os.environ.setdefault('QT_FFMPEG_DECODING_HW_DEVICE_TYPES', 'd3d11va,dxva2')


def accelerated():
    return os.environ.get('SIGNAL_PLAYBACK_BACKEND') == 'accelerated'


def bind_seek(slider, player):
    if accelerated():
        from PySide6.QtWidgets import QAbstractSlider
        slider.sliderReleased.connect(lambda: player.setPosition(slider.sliderPosition()))
        slider.actionTriggered.connect(lambda action: player.setPosition(slider.sliderPosition())
                                       if not slider.isSliderDown() and action != QAbstractSlider.SliderAction.SliderMove.value else None)
    else:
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
