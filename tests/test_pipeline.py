import json
from pathlib import Path
import shutil
import threading
import time
import sys

import pytest

from signal_studio.analysis import select_candidates, visual_features
from signal_studio.engine import Cancelled, Control, Interrupted, Service, import_analytics
from signal_studio.media import MediaError, ensure_space, ffmpeg, ingest, probe, run, spawn
from signal_studio.render import captions, render
from signal_studio.store import fingerprint


class FreeControl:
    def gate(self, process=None):
        pass
    def status(self, message, progress=None):
        pass


def add(store, media, manual=True):
    rid, fresh = ingest(store, media, stable_seconds=0)
    if manual:
        store.execute("UPDATE recordings SET manual=? WHERE id=?", (json.dumps([{"time": 5, "label": "Test marker"}]), rid))
    return rid


def test_real_export_preserves_source_and_audio_track(store, media):
    before = fingerprint(media)
    rid = add(store, media)
    options = store.settings()
    options["audio_track"] = 1
    jid = store.enqueue(rid, options)
    service = Service(store)
    service.produce(store.claim())
    clip = store.rows("SELECT * FROM clips")[0]
    info = probe(clip["path"])
    assert (info["width"], info["height"]) == (720, 1280)
    assert info["codec"] == "h264" and len(info["audio"]) == 1
    assert abs(info["duration"] - 6) < 0.1
    assert fingerprint(media) == before
    # The exported audio must really be the selected 880 Hz track.
    import av
    import numpy as np
    with av.open(clip["path"]) as container:
        values = np.concatenate([frame.to_ndarray().ravel() for frame in container.decode(audio=0)])
        rate = container.streams.audio[0].codec_context.sample_rate
    spectrum = np.abs(np.fft.rfft(values[:rate]))
    assert abs(int(np.argmax(spectrum)) - 880) < 4
    assert store.rows("SELECT state FROM jobs WHERE id=?", (jid,))[0]["state"] == "done"


def test_full_hash_duplicate_detection(store, media, tmp_path):
    first, fresh = ingest(store, media, stable_seconds=0)
    copy = tmp_path / "renamed.mkv"
    shutil.copyfile(media, copy)
    second, fresh2 = ingest(store, copy, stable_seconds=0)
    assert first == second and fresh and not fresh2


def test_corrupt_input_does_not_enter_library(store, tmp_path):
    source = tmp_path / "broken.mp4"
    source.write_bytes(b"not a video")
    with pytest.raises(MediaError):
        ingest(store, source, stable_seconds=0)
    assert not store.rows("SELECT * FROM recordings")


def test_recording_that_changes_is_rejected(store, media, tmp_path, monkeypatch):
    import signal_studio.store as module
    source = tmp_path / "changing.mkv"
    shutil.copyfile(media, source)
    original = module.fingerprint
    def changing(path, gate):
        value = original(path, gate)
        with open(path, "ab") as stream:
            stream.write(b"changed")
        return value
    monkeypatch.setattr(module, "fingerprint", changing)
    with pytest.raises(MediaError, match="changed"):
        ingest(store, source, stable_seconds=0)


def test_loud_static_video_does_not_become_filler(store):
    features = [{"time": i*2, "motion": 0, "scene": 0, "detail": 0.5, "hash": "aabb"} for i in range(20)]
    audio = [0.01]*20 + [0.9]*20
    assert select_candidates(features, audio, [], 40, store.settings()) == []


def test_temporal_and_visual_dedup(store):
    features = [{"time": i*2, "motion": 0.2, "scene": 0.5, "detail": 0.5, "hash": "abcd1234"} for i in range(50)]
    options = {**store.settings(), "target_count": 5}
    result = select_candidates(features, [], [], 100, options)
    assert len(result) == 1
    prior = [{**result[0], "start": 0, "end": 100}]
    assert select_candidates(features, [], [], 100, options, prior=prior) == []


def test_low_disk_space_blocks_before_render(tmp_path, monkeypatch):
    usage = shutil._ntuple_diskusage(total=1000, used=999, free=1)
    monkeypatch.setattr(shutil, "disk_usage", lambda p: usage)
    with pytest.raises(MediaError, match="Not enough free space"):
        ensure_space(tmp_path, required=20, reserve_gb=0)


def test_queue_recovery_and_duplicate_enqueue(store, media):
    rid = add(store, media)
    jid = store.enqueue(rid)
    assert store.enqueue(rid) == jid
    assert store.claim()["id"] == jid
    assert store.claim() is None
    store.recover()
    assert store.claim()["id"] == jid


def test_interrupted_render_reuses_analysis_checkpoint(store, media, monkeypatch):
    import signal_studio.engine as engine
    rid = add(store, media)
    jid = store.enqueue(rid)
    service = Service(store)
    real_render = engine.render
    def interrupt(*args, **kwargs):
        raise Interrupted()
    monkeypatch.setattr(engine, "render", interrupt)
    with pytest.raises(Interrupted):
        service.produce(store.claim())
    assert (store.root / "work" / str(jid) / "analysis.json").exists()
    store.recover()
    monkeypatch.setattr(engine, "render", real_render)
    def unexpected(*args, **kwargs):
        raise AssertionError("Completed visual analysis should not repeat")
    monkeypatch.setattr(engine.analysis, "visual_features", unexpected)
    service.produce(store.claim())
    assert len(store.rows("SELECT * FROM clips")) == 1


def test_pause_and_cancel_terminate_subprocess(store, media, tmp_path):
    import psutil
    rid = add(store, media)
    jid = store.enqueue(rid)
    job = store.claim()
    service = Service(store)
    control = Control(service, job, store.settings())
    store.update_job(jid, state="paused")
    heartbeat = tmp_path / "heartbeat.txt"
    code = "import time,pathlib,sys\np=pathlib.Path(sys.argv[1])\nfor i in range(300):\n p.write_text(str(i)); time.sleep(0.05)"
    child = spawn([sys.executable, "-c", code, str(heartbeat)])
    deadline = time.monotonic()+5
    while not heartbeat.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    errors = []
    def gated():
        try:
            control.gate(child)
        except Cancelled:
            errors.append("cancelled")
    thread = threading.Thread(target=gated)
    thread.start()
    try:
        time.sleep(0.6)
        paused_value = heartbeat.read_text()
        time.sleep(0.3)
        assert heartbeat.read_text() == paused_value
        store.update_job(jid, state="cancelled")
        thread.join(3)
        assert errors == ["cancelled"] and not thread.is_alive()
    finally:
        from signal_studio.media import kill_tree
        store.update_job(jid, state="cancelled")
        thread.join(3)
        kill_tree(child)


def test_configured_game_pauses_and_resumes(store, media, monkeypatch):
    import signal_studio.engine as module
    rid = add(store, media)
    store.enqueue(rid)
    job = store.claim()
    service = Service(store)
    state = {"active": "pcsx2-qt.exe"}
    monkeypatch.setattr(module, "active_workload", lambda options: state["active"])
    control = Control(service, job, store.settings())
    done = []
    thread = threading.Thread(target=lambda: (control.gate(), done.append(True)))
    thread.start()
    time.sleep(0.5)
    assert not done
    state["active"] = None
    control.last_check = 0
    thread.join(3)
    assert done


def test_greek_caption_render_and_safe_escaping(store, media, tmp_path):
    folder = tmp_path / "caption-export"
    segments = [{"start": 1, "end": 4, "text": "Καλημέρα! Δοκιμή υποτίτλων {\\pos(0,0)}", "words": []}]
    output, thumb, _, _ = render(media, probe(media), {"start": 0, "end": 6}, segments, store.settings(), folder, FreeControl())
    content = (folder / "captions.ass").read_text(encoding="utf-8-sig")
    assert "Καλημέρα" in content and "{\\pos(0,0)}" not in content
    assert Path(output).is_file() and Path(thumb).is_file()
    assert "00:00:01,000 --> 00:00:04,000" in (folder / "captions.srt").read_text(encoding="utf-8-sig")


def test_analytics_missing_metrics_remain_unknown_and_invalid_is_atomic(store, media, tmp_path):
    rid = add(store, media)
    store.enqueue(rid)
    Service(store).produce(store.claim())
    cid = store.rows("SELECT id FROM clips")[0]["id"]
    csv = tmp_path / "analytics.csv"
    csv.write_text(f"clip_id,platform,published,views,completion\n{cid},TikTok,2026-11-26,12,\n", encoding="utf-8")
    assert import_analytics(store, csv) == 1
    row = store.rows("SELECT * FROM analytics")[0]
    assert row["views"] == 12 and row["completion"] is None and row["likes"] is None
    csv.write_text(f"clip_id,platform,published,views,completion\n{cid},TikTok,2026-11-26,20,0.5\n{cid},TikTok,2026-11-27,4,2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        import_analytics(store, csv)
    assert store.rows("SELECT views FROM analytics")[0]["views"] == 12


def test_two_hour_silent_recording_bounded_sampling(store, tmp_path):
    source = tmp_path / "two-hours-synthetic.mp4"
    run([ffmpeg(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=navy:s=160x96:r=1:d=7200",
         "-c:v", "libx264", "-preset", "ultrafast", "-threads", "2", source])
    info = probe(source)
    assert abs(info["duration"] - 7200) < 1 and info["audio"] == []
    features = visual_features(source, 7200, "Light", 2, FreeControl(), lambda _: None)
    assert len(features) == 3600
    assert select_candidates(features, [], [], 7200, store.settings()) == []


def test_caption_revision_retains_previous_export(store, media):
    rid = add(store, media)
    store.enqueue(rid)
    service = Service(store)
    service.produce(store.claim())
    clip = store.rows("SELECT * FROM clips")[0]
    old = clip["path"]
    transcript = [{"start": clip["start"], "end": clip["start"]+2, "text": "Edited accurate caption.", "words": []}]
    store.execute("UPDATE clips SET transcript=? WHERE id=?", (json.dumps(transcript), clip["id"]))
    options = {**store.settings(), "_revision_clip_id": clip["id"]}
    store.enqueue(rid, options)
    service.produce(store.claim())
    revised = store.rows("SELECT * FROM clips")[0]
    assert revised["path"] != old and Path(old).is_file()
    assert "Edited accurate caption" in (Path(revised["path"]).parent / "captions.srt").read_text(encoding="utf-8-sig")


def test_variable_frame_rate_ingest_and_compatible_export(store,tmp_path):
    source=tmp_path/"variable-rate.mp4"
    run([ffmpeg(),"-y","-loglevel","error","-f","lavfi","-i","testsrc2=s=320x180:r=30:d=8",
         "-vf","select='if(lt(t,4),not(mod(n,2)),not(mod(n,3)))'","-fps_mode","vfr",
         "-c:v","libx264","-preset","ultrafast","-threads","2",source])
    info=probe(source)
    assert 8<info["fps"]<20
    rid=add(store,source)
    store.enqueue(rid)
    Service(store).produce(store.claim())
    clip=store.rows("SELECT * FROM clips")[0]
    output=probe(clip["path"])
    assert output["codec"]=="h264" and abs(output["duration"]-6)<0.35
