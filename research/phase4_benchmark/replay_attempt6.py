"""Engineering replay of the preserved Attempt 6 creative plan through the
corrected production renderer.

NO new AI inference. NO creative modification. The exact model-authored plan
stored in _export/run_attempt6 is translated (deterministic, no model) and
rendered as-is. This is an ENGINEERING REPLAY, not an autonomous benchmark.
"""
import json
from pathlib import Path

from research.phase4_benchmark import config, translator, render_wrapper
from research.phase4_benchmark.store import Store
from research.phase4_benchmark.logger import Logger
from signal_studio.media import probe


class _Control:
    def __init__(self):
        self.destination = None

    def status(self, msg, frac=None):
        print(f"[{frac}] {msg}" if frac is not None else msg, flush=True)

    def gate(self, proc=None):
        pass


def main():
    src = config.SOURCE_MEDIA
    attempt = Path("research/phase4_benchmark/_export/run_attempt6")
    store = Store(attempt / "store.sqlite")
    row = store.conn.execute(
        "SELECT raw_output FROM first_attempts WHERE stage='creative' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    model_json = json.loads(row["raw_output"])
    info = probe(src)
    out = config.export_dir("replay_attempt6")
    logger = Logger(out / "decisions.jsonl", echo=True)
    logger.log("replay_start", actor="engineering", source=str(src),
               note="ENGINEERING REPLAY of Attempt 6 plan; no inference, no creative change")

    cand, opts, ok, conflicts = translator.translate(model_json, 0.0, info["duration"], store, logger)
    if not ok or not cand:
        print("REPLAY_FAILED plan_not_renderable", json.dumps(conflicts, ensure_ascii=False))
        store.close()
        return

    ctrl = _Control(); ctrl.destination = str(out)
    res = render_wrapper.autonomous_render(src, info, cand, [], opts, out, ctrl, store, logger)
    (out / "REPLAY_LABEL.txt").write_text(
        "ENGINEERING REPLAY of the preserved Attempt 6 creative plan. "
        "No new AI inference. No creative modification. Not an autonomous benchmark.\n",
        encoding="utf-8")
    rendered = res.get("rendered")
    print("REPLAY_RESULT", json.dumps(
        {"ok": res["ok"], "video": str(rendered[0]) if rendered else None, "reason": res.get("reason")},
        ensure_ascii=False))
    store.close()


if __name__ == "__main__":
    main()