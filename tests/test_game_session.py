import json

import pytest

from signal_studio import game_recognition as gr
from signal_studio.game_session import (
    SessionTracker, enforce_single_game, resolve_recording_game, validate_production,
)
from signal_studio.store import Store


def probe(name, exe='', title='Game', rect=(0, 0, 1920, 1080)):
    return {'hwnd': 1, 'pid': 2, 'name': name, 'exe': exe, 'title': title, 'class': '',
            'rect': rect, 'product': '', 'description': ''}


def make_tracker(store, **kwargs):
    return SessionTracker(store, poll_interval=0.0, grace_seconds=8.0, restart_grace=30.0,
                          new_session_gap=1800.0, running_scan_interval=1e9, **kwargs)


def test_alt_tab_within_grace_keeps_one_session(store):
    tracker = make_tracker(store)
    tracker.poll(now=0.0, probe=probe('cs2.exe'), running_names=set())
    first = tracker.current_session()
    assert first is not None
    tracker.poll(now=0.5, probe=None, running_names=set())
    tracker.poll(now=2.0, probe=None, running_names=set())
    assert tracker.current_session()['id'] == first['id']
    tracker.poll(now=10.0, probe=None, running_names=set())
    assert tracker.current_session() is None
    rows = store.rows('SELECT * FROM game_sessions ORDER BY id')
    assert len(rows) == 1 and rows[0]['state'] == 'ended'


def test_game_switch_closes_previous_and_opens_new(store):
    tracker = make_tracker(store)
    tracker.poll(now=0.0, probe=probe('cs2.exe'), running_names=set())
    first = tracker.current_session()
    tracker.poll(now=1.0, probe=probe('valorant-win64-shipping.exe'), running_names=set())
    second = tracker.current_session()
    assert second['id'] != first['id']
    states = {row['id']: row['state'] for row in store.rows('SELECT id, state FROM game_sessions')}
    assert states[first['id']] == 'switched' and states[second['id']] == 'active'


def test_same_game_return_within_grace_is_not_a_new_session(store):
    tracker = make_tracker(store)
    tracker.poll(now=0.0, probe=probe('cs2.exe'), running_names=set())
    first = tracker.current_session()
    tracker.poll(now=1.0, probe=None, running_names=set())
    tracker.poll(now=3.0, probe=probe('cs2.exe'), running_names=set())
    assert tracker.current_session()['id'] == first['id']
    assert len(store.rows('SELECT id FROM game_sessions')) == 1


def test_multi_day_gap_creates_new_session(store):
    tracker = make_tracker(store)
    tracker.poll(now=0.0, probe=probe('cs2.exe'), running_names=set())
    tracker.poll(now=100000.0, probe=None, running_names=set())
    tracker.poll(now=100010.0, probe=None, running_names=set())
    assert tracker.current_session() is None
    tracker.poll(now=100011.0, probe=probe('cs2.exe'), running_names=set())
    assert len(store.rows('SELECT id FROM game_sessions')) == 2


def test_tag_recording_links_identity_and_session(store):
    tracker = make_tracker(store)
    tracker.poll(now=0.0, probe=probe('cs2.exe'), running_names=set())
    session = tracker.current_session()
    rid = store.execute("INSERT INTO recordings(path,fingerprint,name,info,added) VALUES(?,?,?,?,?)",
                        ('/tmp/x.mkv', 'fp', 'x', '{}', 0.0))
    tracker.tag_recording(rid, capture_session_id=7)
    row = store.rows('SELECT game_id, session_id FROM recordings WHERE id=?', (rid,))[0]
    assert row['session_id'] == session['id'] and row['game_id'] == session['identity_id']
    stored = store.rows('SELECT recording_ids, capture_session_id FROM game_sessions WHERE id=?', (session['id'],))[0]
    assert json.loads(stored['recording_ids']) == [rid] and stored['capture_session_id'] == 7


def test_bookmark_is_persisted(store):
    tracker = make_tracker(store)
    tracker.poll(now=0.0, probe=probe('cs2.exe'), running_names=set())
    session = tracker.current_session()
    tracker.add_bookmark('x', 12.5)
    stored = store.rows('SELECT bookmarks FROM game_sessions WHERE id=?', (session['id'],))[0]
    assert json.loads(stored['bookmarks']) == [{'time': 12.5, 'label': 'x'}]


def test_should_auto_capture_uses_per_game_override(store):
    tracker = make_tracker(store)
    tracker.poll(now=0.0, probe=probe('cs2.exe'), running_names=set())
    assert tracker.should_auto_capture({'auto_capture': True, 'auto_replay': False}) is True
    identity = tracker.current_identity()
    tracker.recognizer.set_prefs(identity['id'], auto_capture=False, auto_replay=False)
    assert tracker.should_auto_capture({'auto_capture': True}) is False
    assert tracker.should_auto_replay({'auto_replay': True}) is False


def test_uncertain_identity_does_not_auto_capture(store):
    tracker = make_tracker(store)
    tracker.poll(now=0.0, probe=probe('mygame.exe', 'c:/games/mygame.exe'), running_names=set())
    assert tracker.current_session() is None
    assert tracker.should_auto_capture({'auto_capture': True}) is False


def test_enforce_single_game_blocks_unresolved_identity(store):
    identity = gr.IdentityStore(store).upsert(gr.classify(probe('mygame.exe', 'c:/games/mygame.exe')))
    recording = {'id': 1, 'game': identity['name'], 'game_id': identity['id']}
    with pytest.raises(ValueError, match='unresolved game identity'):
        enforce_single_game(store, recording, {'strict_game_separation': True})
    name, status = enforce_single_game(store, recording, {'strict_game_separation': False})
    assert status == 'uncertain'
    gr.IdentityStore(store).resolve(identity['id'], 'Real Name')
    name, status = enforce_single_game(store, recording, {'strict_game_separation': True})
    assert status == 'resolved' and name == 'Real Name'


def test_enforce_single_game_allows_legacy_unassigned(store):
    recording = {'id': 2, 'game': '', 'game_id': None}
    name, status = enforce_single_game(store, recording, {'strict_game_separation': True})
    assert status == 'unassigned' and name == ''


def test_validate_production_rejects_mixed_recordings(store):
    recording = {'id': 1, 'game': 'CS2', 'game_id': None}
    validate_production(store, recording, [{'recording_id': 1}])
    with pytest.raises(ValueError, match='multiple recordings'):
        validate_production(store, recording, [{'recording_id': 1}, {'recording_id': 2}])