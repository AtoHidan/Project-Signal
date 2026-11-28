"""Production render SAR-normalization regression (narrow render.py fix).

Every span chain must carry setsar=1 before concat so zoomed (crop+scale) and
untouched spans share one sample aspect ratio; otherwise concat fails on
non-square-pixel sources.
"""
from signal_studio.render import span_video_filter

INFO = {"width": 1920, "height": 1080}


def _copt(transitions=False):
    return {"features": {"transitions": transitions}}


def _plan(spans, kind="general"):
    return {"kind": kind, "spans": spans}


def test_zoomed_span_normalizes_sar_and_crops():
    span = {"start": 10, "end": 20, "speed": 1.0, "replay": False, "zoom": 1.1,
            "freeze": 0, "output_duration": 10}
    f = span_video_filter(span, 0, INFO, 60, _plan([span]), _copt())
    assert "setsar=1" in f
    assert "crop=" in f and "scale=1920:1080" in f


def test_non_zoomed_span_normalizes_sar_without_crop():
    span = {"start": 10, "end": 20, "speed": 1.0, "replay": False, "output_duration": 10}
    f = span_video_filter(span, 0, INFO, 60, _plan([span]), _copt())
    assert "setsar=1" in f
    assert "crop=" not in f


def test_all_spans_share_sar_before_concat():
    spans = [
        {"start": 10, "end": 20, "speed": 1.0, "replay": False, "zoom": 1.05, "output_duration": 10},
        {"start": 30, "end": 40, "speed": 1.0, "replay": False, "zoom": 1.12, "output_duration": 10},
        {"start": 50, "end": 60, "speed": 1.0, "replay": False, "output_duration": 10},
    ]
    plan = _plan(spans, "cinematic")
    filters = [span_video_filter(s, i, INFO, 60, plan, _copt()) for i, s in enumerate(spans)]
    assert all("setsar=1" in f for f in filters)
    # setsar must appear before the fps/trim tail that precedes concat.
    for f in filters:
        assert f.index("setsar=1") < f.index("fps=")


def test_freeze_and_replay_preserved(tmp_path=None):
    span = {"start": 10, "end": 11, "speed": 0.8, "replay": True, "zoom": 1.1,
            "freeze": 1.0, "output_duration": 2.0}
    f = span_video_filter(span, 0, INFO, 60, _plan([span]), _copt())
    assert "setsar=1" in f and "drawtext=text=REPLAY" in f and "tpad=stop_mode=clone:stop_duration=1.0" in f