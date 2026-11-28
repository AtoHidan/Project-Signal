"""Focused, opt-in diagnostics for the capture lifecycle.

Enabled by setting SIGNAL_CAPTURE_DIAG to a log file path. When unset, every
call is a cheap no-op so production runs stay clean. Each record is one JSON
line with wall-clock and monotonic timestamps for correlation.
"""
import json
import os
import time

_PATH = os.environ.get('SIGNAL_CAPTURE_DIAG')


def enabled():
    return bool(_PATH)


def log(event, **fields):
    if not _PATH:
        return
    record = {'t': round(time.time(), 3), 'mono': round(time.monotonic(), 3), 'kind': event}
    record.update(fields)
    try:
        with open(_PATH, 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(record, default=str) + '\n')
    except OSError:
        pass