import os,json
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import pytest
from PySide6.QtWidgets import QApplication,QDialog
from signal_studio.production_ui import ProductionDialog
from signal_studio.studio_ui import StudioWindow,STYLE
from test_pipeline import add


@pytest.fixture(scope='module')
def app():
    a=QApplication.instance() or QApplication([]);a.setStyleSheet(STYLE);return a


def test_configuration_open_and_cancel_create_no_jobs(app,store,media):
    rid=add(store,media);record=store.rows('SELECT * FROM recordings')[0]
    dialog=ProductionDialog(store,[record],store.settings(),'Auto Edit')
    assert not store.rows('SELECT * FROM jobs');dialog.reject()
    assert not store.rows('SELECT * FROM jobs')


def test_start_is_the_only_configuration_action_that_enqueues(app,store,media,monkeypatch):
    rid=add(store,media);window=StudioWindow(store,start_service=False)
    monkeypatch.setattr(ProductionDialog,'exec',lambda d:QDialog.DialogCode.Rejected)
    assert window.configure_production([rid],'Auto Edit')==[]
    assert not store.rows('SELECT * FROM jobs')
    def start(dialog):
        assert not store.rows('SELECT * FROM jobs')
        dialog.basic.setChecked(True);dialog.captions.setChecked(False);dialog.start_production()
        return QDialog.DialogCode(dialog.result())
    monkeypatch.setattr(ProductionDialog,'exec',start)
    assert window.configure_production([rid],'Auto Edit')
    jobs=store.rows('SELECT * FROM jobs');assert len(jobs)==1
    snapshot=json.loads(jobs[0]['options']);assert snapshot['basic_edit'] and snapshot['workflow']=='Auto Edit'
    assert window.settings_tabs.count()==10
    window.close()


def test_clearing_terminal_jobs_keeps_recording_and_export(app,store,media,tmp_path):
    rid=add(store,media);jid=store.enqueue(rid);output=tmp_path/'keep.mp4';output.write_bytes(b'kept')
    store.update_job(jid,state='failed');window=StudioWindow(store,start_service=False);window.clear_jobs()
    assert store.rows('SELECT archived FROM jobs')[0]['archived']==1
    assert output.exists() and media.exists();window.close()


def test_desktop_overlay_remains_hidden_without_game_context(app,store,monkeypatch):
    import signal_studio.game_context as context
    monkeypatch.setattr(context,'foreground_game',lambda extra:None)
    window=StudioWindow(store,start_service=False);window.toggle_overlay()
    assert window.overlay is None or not window.overlay.isVisible();window.close()
