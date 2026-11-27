from unittest.mock import Mock

from signal_studio.playback_controls import bind_seek


def test_accelerated_scrubbing_seeks_only_after_release(monkeypatch):
    monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')
    monkeypatch.setenv('SIGNAL_PLAYBACK_BACKEND', 'accelerated')
    from PySide6.QtWidgets import QApplication, QSlider

    app = QApplication.instance() or QApplication([])
    slider = QSlider()
    slider.setRange(0, 10000)
    player = Mock()
    bind_seek(slider, player)
    slider.setSliderDown(True)
    for position in (2000, 3000, 4000):
        slider.setSliderPosition(position)
    player.setPosition.assert_not_called()
    slider.setSliderDown(False)
    player.setPosition.assert_called_once_with(4000)
    slider.triggerAction(QSlider.SliderAction.SliderSingleStepAdd)
    assert player.setPosition.call_args.args == (4001,)
    app.processEvents()
