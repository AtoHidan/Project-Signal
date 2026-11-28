import pytest

from signal_studio import game_recognition as gr
from signal_studio.store import Store


def probe(name, exe='', title='Game', rect=(0, 0, 1920, 1080), product='', description='', cls=''):
    return {'hwnd': 1, 'pid': 2, 'name': name, 'exe': exe, 'title': title, 'class': cls,
            'rect': rect, 'product': product, 'description': description}


def test_known_game_is_high_confidence():
    result = gr.classify(probe('cs2.exe', 'c:/games/cs2.exe'))
    assert result['kind'] == 'game'
    assert result['name'] == 'Counter-Strike 2'
    assert result['confidence'] == gr.HIGH


def test_extra_process_is_treated_as_game():
    result = gr.classify(probe('myemulator.exe'), extra='myemulator.exe')
    assert result['kind'] == 'game' and result['name'] == 'Myemulator'


def test_launcher_browser_streaming_and_desktop_are_not_games():
    assert gr.classify(probe('steam.exe'))['kind'] == 'launcher'
    assert gr.classify(probe('chrome.exe'))['kind'] == 'browser'
    streaming = gr.classify(probe('obs64.exe'), running_names={'obs64.exe'})
    assert streaming['kind'] == 'streaming' and streaming['streaming_context'] == 'obs'
    assert gr.classify(probe('explorer.exe'))['kind'] == 'desktop'


def test_unknown_game_like_foreground_stays_unassigned():
    result = gr.classify(probe('mygame.exe', 'c:/games/mygame.exe', title='MyGame'))
    assert result['kind'] == 'unknown'
    assert result['name'] == 'Unknown Game (mygame)'
    assert result['confidence'] == gr.UNCERTAIN
    assert result['confidence'] < gr.LIKELY


def test_small_unidentified_window_is_low_confidence_desktop():
    result = gr.classify(probe('randomapp.exe', rect=(0, 0, 200, 150)))
    assert result['kind'] == 'desktop' and result['confidence'] == gr.LOW


def test_streaming_context_reports_both():
    assert gr.streaming_context({'obs64.exe', 'tiktok live studio.exe'}) == 'obs+tiktok'
    assert gr.streaming_context({'obs32.exe'}) == 'obs'
    assert gr.streaming_context(set()) == ''


def test_identity_upsert_resolve_and_preferences(store):
    identities = gr.IdentityStore(store)
    known = identities.upsert(gr.classify(probe('cs2.exe')))
    assert known['resolved'] == 1 and known['kind'] == 'game'
    unknown = identities.upsert(gr.classify(probe('mygame.exe', 'c:/games/mygame.exe', title='MyGame')))
    assert unknown['resolved'] == 0 and unknown['kind'] == 'unknown'
    resolved = identities.resolve(unknown['id'], 'My Real Game')
    assert resolved['name'] == 'My Real Game' and resolved['resolved'] == 1
    identities.set_prefs(unknown['id'], auto_capture=False, auto_replay=True)
    refreshed = identities.get_by_id(unknown['id'])
    assert refreshed['auto_capture'] is False or refreshed['auto_capture'] == 0
    auto_capture, auto_replay = identities.effective_prefs(refreshed, {'auto_capture': True, 'auto_replay': False})
    assert auto_capture is False and auto_replay is True
    with pytest.raises(ValueError):
        identities.resolve(unknown['id'], '   ')


def test_identity_key_is_stable_for_same_executable():
    a = gr.identity_key(probe('cs2.exe', 'c:/games/cs2.exe', product='CS2'))
    b = gr.identity_key(probe('cs2.exe', 'c:/games/cs2.exe', product='CS2'))
    c = gr.identity_key(probe('cs2.exe', 'd:/other/cs2.exe', product='CS2'))
    assert a == b
    assert a != c


def test_overlay_stays_hidden_without_game_context(monkeypatch):
    """Overlay remains hidden when no game is in foreground. Deterministic, bounded, proper Qt cleanup."""
    monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')
    import signal_studio.game_context as context
    monkeypatch.setattr(context, 'foreground_game', lambda extra: None)
    from PySide6.QtWidgets import QApplication
    from signal_studio.studio_ui import StudioWindow
    from signal_studio.store import Store

    store = Store()
    app = QApplication.instance() or QApplication([])
    window = StudioWindow(store, start_service=False)
    try:
        window.toggle_overlay()
        assert window.overlay is None or not window.overlay.isVisible()
    finally:
        window.close()
        app.processEvents()