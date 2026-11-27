import io
import os
import subprocess
import sys
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from signal_studio import capture, desktop, process_guard


def test_capture_quit_does_not_run_queued_actions_and_retains_failed_save():
    store=Mock()
    store.settings.return_value={'replay_enabled':False}
    worker=capture.Capture(store)
    worker.session=42
    worker.manual_since=1
    worker.request('record')
    worker.handle=Mock()
    worker.save=Mock(side_effect=OSError('finalize failed'))
    assert worker.close(timeout=0)
    worker.loop()
    worker.handle.assert_not_called()
    worker.save.assert_called_once_with()
    query,args=store.execute.call_args.args
    assert "state='interrupted'" in query
    assert args==('finalize failed',42)
    store.save_settings.assert_not_called()


def test_stop_during_replay_save_does_not_restart_capture():
    worker=capture.Capture(Mock())
    worker.store.settings.return_value={'replay_seconds':45}
    worker.replay=True
    worker.process=object()
    worker.options={'replay_seconds':30}
    worker.save=Mock(side_effect=lambda seconds:worker.close(timeout=0))
    worker.begin=Mock()
    worker.handle('replay')
    worker.save.assert_called_once_with(45)
    worker.begin.assert_not_called()


def test_restoring_replay_preference_does_not_write_settings():
    store=Mock()
    store.settings.return_value={'replay_enabled':True}
    worker=capture.Capture(store)
    worker.begin=Mock(side_effect=lambda:worker.close(timeout=0))
    worker.loop()
    assert worker.replay
    worker.begin.assert_called_once_with()
    store.save_settings.assert_not_called()


def test_audio_startup_failure_releases_portaudio_and_socket(monkeypatch):
    audio=Mock()
    audio.get_default_wasapi_loopback.return_value={'defaultSampleRate':48000,'maxInputChannels':2,'name':'mock','index':1}
    monkeypatch.setitem(sys.modules,'pyaudiowpatch',SimpleNamespace(PyAudio=lambda:audio))
    listener=Mock()
    listener.bind.side_effect=OSError('cannot bind')
    monkeypatch.setattr(capture.socket,'socket',lambda:listener)
    with pytest.raises(OSError,match='cannot bind'):capture.AudioPipe()
    listener.close.assert_called_once_with()
    audio.terminate.assert_called_once_with()


def test_capture_stop_timeout_kills_and_still_releases_resources():
    worker=capture.Capture(Mock())
    video=Mock(stdin=Mock(closed=False))
    video.poll.side_effect=[None,-1]
    video.wait.side_effect=[subprocess.TimeoutExpired('ffmpeg',12),-1]
    audio=Mock(stopping=threading.Event())
    audio.close.side_effect=lambda **kwargs:audio.stopping.is_set()
    worker.process=video
    worker.pipes=[audio]
    log=worker.log=io.BytesIO()
    with pytest.raises(OSError,match='segments retained'):
        worker.end_process()
    video.stdin.write.assert_called_once_with(b'q\n')
    video.kill.assert_called_once_with()
    video.stdin.close.assert_called_once_with()
    audio.close.assert_called_once()
    assert worker.process is None and worker.pipes==[] and log.closed


def test_replay_prune_only_parses_new_complete_rows(tmp_path,monkeypatch):
    worker=capture.Capture(Mock())
    worker.folder=tmp_path
    worker.options={'replay_seconds':10}
    index=tmp_path/'segments.csv'
    index.write_bytes(b'part-0.mkv,0,4\r\npart-1.mkv,20,')
    for name in ('part-0.mkv','part-1.mkv'):(tmp_path/name).touch()
    reader=Mock(wraps=capture.csv.reader)
    monkeypatch.setattr(capture.csv,'reader',reader)
    worker.prune()
    worker.prune()
    assert reader.call_count==1
    assert (tmp_path/'part-0.mkv').exists()
    with index.open('ab') as stream:stream.write(b'24\r\n')
    worker.prune()
    worker.prune()
    assert reader.call_count==2
    assert not (tmp_path/'part-0.mkv').exists()
    assert (tmp_path/'part-1.mkv').exists()
    assert [r[2] for r in worker.parts()]==[4,24]


def test_discord_close_does_not_race_inflight_rpc_or_reconnect(monkeypatch):
    presence=desktop.DiscordPresence()
    entered=threading.Event()
    release=threading.Event()
    pipe=Mock()
    wire_open=Mock(return_value=pipe)
    monkeypatch.setattr(desktop,'open',wire_open,raising=False)
    def send(opcode,payload):
        if opcode==1:
            entered.set()
            release.wait(3)
    presence.send=Mock(side_effect=send)
    options={'discord_enabled':True,'discord_app_id':'1234','discord_elapsed':True}
    worker=threading.Thread(target=presence.update,args=(options,'Ready'),daemon=True)
    worker.start()
    try:
        assert entered.wait(3)
        presence.close()
        pipe.close.assert_not_called()
    finally:
        release.set()
        worker.join(3)
    assert not worker.is_alive()
    pipe.close.assert_called_once_with()
    presence.update(options,'Ready')
    wire_open.assert_called_once()
    assert presence.send.call_args.args[1]['args']['activity']['timestamps']=={'start':presence.since}


def test_discord_reenable_republishes_unchanged_activity(monkeypatch):
    presence=desktop.DiscordPresence()
    monkeypatch.setattr(desktop,'open',Mock(side_effect=[Mock(),Mock()]),raising=False)
    presence.send=Mock()
    options={'discord_enabled':True,'discord_app_id':'1234'}
    presence.update(options,'Ready')
    presence.update(options,'Ready')
    presence.update({},'Ready')
    presence.update(options,'Ready')
    assert [call.args[0] for call in presence.send.call_args_list]==[0,1,0,1]
    presence.close()


@pytest.mark.skipif(os.name!='nt',reason='Windows ctypes API')
def test_job_handle_closed_on_failed_configuration_and_at_shutdown(monkeypatch):
    guard=process_guard
    monkeypatch.setattr(guard,'_job',None)
    monkeypatch.setattr(guard,'_closed',False)
    kernel=Mock()
    kernel.CreateJobObjectW.return_value=17
    kernel.SetInformationJobObject.side_effect=[False,True]
    monkeypatch.setattr(guard.ctypes,'WinDLL',Mock(return_value=kernel))
    process=SimpleNamespace(_handle=21)
    with pytest.raises(OSError):guard.attach(process)
    assert guard._job is None
    kernel.CloseHandle.assert_called_once_with(17)
    guard.attach(process)
    assert guard._job==17
    guard._close_job()
    guard._close_job()
    assert kernel.CloseHandle.call_count==2
    with pytest.raises(RuntimeError,match='shutting down'):guard.attach(process)


def test_window_close_waits_for_capture_without_blocking_qt(tmp_path,monkeypatch):
    monkeypatch.setenv('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    from signal_studio.store import Store
    from signal_studio.studio_ui import StudioWindow

    app=QApplication.instance() or QApplication([])
    store=Store(tmp_path)
    window=StudioWindow(store,start_service=False)
    capture_done=threading.Event()
    window.capture.close=Mock(side_effect=lambda timeout:capture_done.is_set())
    window.show()
    store.save_settings({'tray_enabled':True})
    options=store.settings()
    window.tray=Mock()
    window.started_service=True
    assert not window.close()
    assert not window.isVisible() and window.shutdown_timer is None
    window.capture.close.assert_not_called()
    window.started_service=False
    window.show()
    assert not window.close()
    assert window.isVisible() and window.shutdown_timer.isActive()
    assert window.service.stopping.is_set()
    assert not window.timer.isActive()
    assert all(call.kwargs=={'timeout':0} for call in window.capture.close.call_args_list)
    capture_done.set()
    window.shutdown_timer.timeout.emit()
    app.processEvents()
    assert not window.isVisible() and not window.shutdown_timer.isActive()
    assert store.settings()==options
