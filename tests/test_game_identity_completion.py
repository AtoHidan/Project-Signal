import pytest

from signal_studio import game_recognition as gr
from signal_studio.game_session import (
    SessionTracker, enforce_single_game, resolve_recording_game, validate_production,
)
from signal_studio.store import Store


def probe(name, exe='', title='Game', rect=(0, 0, 1920, 1080)):
    return {'hwnd': 1, 'pid': 2, 'name': name, 'exe': exe, 'title': title, 'class': '',
            'rect': rect, 'product': '', 'description': ''}


def tracker(store):
    return SessionTracker(store, poll_interval=0.0, running_scan_interval=1e9)


def add_recording(store, name, game='', game_id=None):
    rid = store.execute("INSERT INTO recordings(path,fingerprint,name,info,added) VALUES(?,?,?,?,?)",
                        (f'/tmp/{name}.mkv', f'fp-{name}', name, '{}', 0.0))
    if game or game_id:
        store.execute('UPDATE recordings SET game=?, game_id=? WHERE id=?', (game, game_id, rid))
    return rid


def test_unknown_confirmation_persists_and_future_sessions_auto_recognize(store):
    t = tracker(store)
    unknown = {'hwnd': 1, 'pid': 3, 'name': 'mygame.exe', 'exe': 'c:/games/mygame.exe', 'title': 'MyGame',
               'class': '', 'rect': (0, 0, 1920, 1080), 'product': '', 'description': ''}
    t.poll(now=0.0, probe=unknown, running_names=set())
    assert t.current_session() is None
    identity = t.recognizer.get(gr.identity_key(unknown))
    assert identity['resolved'] == 0
    confirmed = t.recognizer.resolve(identity['id'], 'My Real Game')
    assert confirmed['resolved'] == 1 and confirmed['kind'] == 'game'
    # A later sighting of the same executable is recognized without re-confirmation.
    t.poll(now=5.0, probe=unknown, running_names=set())
    session = t.current_session()
    assert session is not None and session['game'] == 'My Real Game'
    # Re-upsert must not clobber the confirmed name, kind or confidence.
    again = t.recognizer.upsert(gr.classify(unknown))
    assert again['resolved'] == 1 and again['kind'] == 'game'
    assert again['name'] == 'My Real Game' and again['confidence'] == 1.0


def test_ensure_named_is_case_insensitive_and_reused(store):
    identities = gr.IdentityStore(store)
    first = identities.ensure_named('Hollow Knight')
    again = identities.ensure_named('hollow knight')
    assert first['id'] == again['id'] and first['resolved'] == 1
    with pytest.raises(ValueError):
        identities.ensure_named('   ')


def test_bulk_assignment_updates_all_selected_recordings(store):
    identities = gr.IdentityStore(store)
    identity = identities.ensure_named('Celeste')
    ids = [add_recording(store, f'r{i}') for i in range(3)]
    identities.assign_recordings(ids, identity)
    for rid in ids:
        row = store.rows('SELECT game, game_id FROM recordings WHERE id=?', (rid,))[0]
        assert row['game'] == 'Celeste' and row['game_id'] == identity['id']


def test_legacy_recording_assignment_resolves_production(store):
    identities = gr.IdentityStore(store)
    rid = add_recording(store, 'legacy', game='Old Game')
    recording = store.rows('SELECT * FROM recordings WHERE id=?', (rid,))[0]
    assert resolve_recording_game(store, recording)[2] == 'resolved'
    identities.assign_recordings([rid], identities.ensure_named('New Game'))
    recording = store.rows('SELECT * FROM recordings WHERE id=?', (rid,))[0]
    name, status = enforce_single_game(store, recording, {'strict_game_separation': True})
    assert status == 'resolved' and name == 'New Game'


def test_unassigned_legacy_recording_is_allowed_but_never_guessed(store):
    rid = add_recording(store, 'plain')
    recording = store.rows('SELECT * FROM recordings WHERE id=?', (rid,))[0]
    name, status = enforce_single_game(store, recording, {'strict_game_separation': True})
    assert status == 'unassigned' and name == '' and recording['game_id'] is None


def test_mixed_game_production_is_rejected(store):
    recording = {'id': 1, 'game': 'CS2', 'game_id': None}
    with pytest.raises(ValueError, match='multiple recordings'):
        validate_production(store, recording, [{'recording_id': 1}, {'recording_id': 2}])


def test_unresolved_identity_blocks_production_until_confirmed(store):
    identities = gr.IdentityStore(store)
    unknown = identities.upsert(gr.classify(probe('mygame.exe', 'c:/games/mygame.exe')))
    rid = add_recording(store, 'cap', game=unknown['name'], game_id=unknown['id'])
    recording = store.rows('SELECT * FROM recordings WHERE id=?', (rid,))[0]
    with pytest.raises(ValueError, match='unresolved game identity'):
        enforce_single_game(store, recording, {'strict_game_separation': True})
    identities.resolve(unknown['id'], 'Confirmed Game')
    name, status = enforce_single_game(store, recording, {'strict_game_separation': True})
    assert status == 'resolved' and name == 'Confirmed Game'


def test_resolve_foreground_offers_unknown_candidate_then_uses_confirmation(store, monkeypatch):
    unknown = {'hwnd': 9, 'pid': 4, 'name': 'rob run.exe', 'exe': 'c:/games/rob run.exe',
               'title': 'ROB RUN', 'class': 'UnityWndClass', 'rect': (0, 0, 2560, 1440),
               'product': '', 'description': ''}
    monkeypatch.setattr(gr, 'foreground', lambda: unknown)
    game = gr.resolve_foreground(store)
    assert game is not None and game['identity']['resolved'] == 0
    gr.IdentityStore(store).resolve(game['identity']['id'], 'Rob Run')
    confirmed = gr.resolve_foreground(store)
    assert confirmed['identity']['resolved'] == 1 and confirmed['name'] == 'Rob Run'
    # A confirmed identity is auto-recorded by the tracker without a new prompt.
    t = SessionTracker(store, poll_interval=0.0, running_scan_interval=1e9)
    t.poll(now=0.0, probe=unknown, running_names=set())
    assert t.current_session() is not None
    assert t.should_auto_capture({'auto_capture': True}) is True


def test_resolve_foreground_ignores_browsers_and_desktop(store, monkeypatch):
    monkeypatch.setattr(gr, 'foreground', lambda: {
        'hwnd': 1, 'pid': 2, 'name': 'chrome.exe', 'exe': 'c:/chrome.exe', 'title': 'Web',
        'class': 'Chrome_WidgetWin_1', 'rect': (0, 0, 1920, 1080), 'product': '', 'description': ''})
    assert gr.resolve_foreground(store) is None


def test_identity_key_fallback_distinguishes_unreadable_processes():
    base = {'exe': '', 'product': '', 'description': '', 'name': ''}
    a = gr.identity_key({**base, 'title': 'Game A', 'class': 'UnityWndClass'})
    b = gr.identity_key({**base, 'title': 'Game B', 'class': 'UnityWndClass'})
    assert a != b