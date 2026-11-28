from unittest.mock import Mock

from signal_studio.playback_controls import bind_seek, Scrubber


def test_accelerated_scrubbing_throttles_during_drag(monkeypatch):
    monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')
    monkeypatch.setenv('SIGNAL_PLAYBACK_BACKEND', 'accelerated')
    from PySide6.QtWidgets import QApplication, QSlider

    app = QApplication.instance() or QApplication([])
    slider = QSlider()
    slider.setRange(0, 10000)
    player = Mock()
    player.playbackState.return_value = Mock()  # Not PlayingState
    player.videoSink.return_value = Mock()
    scrubber = bind_seek(slider, player)
    assert isinstance(scrubber, Scrubber)

    slider.setSliderDown(True)
    for position in (2000, 3000, 4000):
        slider.setSliderPosition(position)
    # During drag, setPosition should not be called immediately (throttled)
    player.setPosition.assert_not_called()
    # But target should track the latest position
    assert scrubber.target == 4000
    slider.setSliderDown(False)
    app.processEvents()


def test_legacy_seek_on_slider_moved(monkeypatch):
    monkeypatch.setenv('SIGNAL_PLAYBACK_BACKEND', 'legacy')
    from PySide6.QtWidgets import QApplication, QSlider

    app = QApplication.instance() or QApplication([])
    slider = QSlider()
    slider.setRange(0, 10000)
    player = Mock()
    bind_seek(slider, player)
    # sliderMoved is emitted during user drag; emit manually to verify connection
    slider.sliderMoved.emit(5000)
    player.setPosition.assert_called_once_with(5000)
    app.processEvents()


def test_scrubber_cancel_on_source_change(monkeypatch):
    monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')
    monkeypatch.setenv('SIGNAL_PLAYBACK_BACKEND', 'accelerated')
    from PySide6.QtWidgets import QApplication, QSlider

    app = QApplication.instance() or QApplication([])
    slider = QSlider()
    slider.setRange(0, 10000)
    player = Mock()
    player.playbackState.return_value = Mock()
    player.videoSink.return_value = Mock()
    scrubber = bind_seek(slider, player)

    slider.setSliderDown(True)
    slider.setSliderPosition(3000)
    assert scrubber.dragging

    # Simulate source change
    scrubber.cancel()
    assert not scrubber.dragging
    app.processEvents()