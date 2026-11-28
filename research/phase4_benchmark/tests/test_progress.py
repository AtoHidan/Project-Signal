"""Correction 6: visible, concise live progress reporting."""
from research.phase4_benchmark.logger import Logger


def test_echo_prints_concise_progress(tmp_path, capsys):
    lg = Logger(tmp_path / "d.jsonl", echo=True)
    lg.log("perception_batch", actor="model", batch=2, done_batches=3, total_batches=17, rows=15)
    out = capsys.readouterr().out
    assert "perception_batch" in out
    assert "done_batches=3" in out and "total_batches=17" in out


def test_non_echo_is_silent(tmp_path, capsys):
    lg = Logger(tmp_path / "d2.jsonl", echo=False)
    lg.log("setup", actor="engineering", source="x")
    assert capsys.readouterr().out == ""


def test_echo_only_for_whitelisted_events(tmp_path, capsys):
    lg = Logger(tmp_path / "d3.jsonl", echo=True)
    lg.log("some_internal_event", actor="engineering", foo=1)  # not whitelisted
    assert capsys.readouterr().out == ""
    lg.log("render_success", actor="engineering", destination="out.mp4")
    assert "render_success" in capsys.readouterr().out