"""Append-only JSONL ledgers for the kidze-trend book (paper AND real use the same files;
every record carries its mode). Files live in live/state/ next to state.json:
  fills.jsonl  — one line per executed (or attempted, in REAL mode) order
  equity.jsonl — one line per completed engine run (daily equity snapshot)
The dashboard renders both. Append + flush + fsync per line: a crash can lose at most the
line being written, never corrupt prior history.
"""
import datetime as dt
import json
import os

import config as CFG

FILLS = os.path.join(CFG.STATE_DIR, "fills.jsonl")
EQUITY = os.path.join(CFG.STATE_DIR, "equity.jsonl")


def _append(path, rec):
    rec = dict(rec)
    rec.setdefault("ts", dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    return rec


def append_fill(rec):
    return _append(FILLS, rec)


def append_equity(rec):
    return _append(EQUITY, rec)


def read_jsonl(path, last_n=None):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    if last_n is not None:
        lines = lines[-last_n:]
    out = []
    for ln in lines:
        ln = ln.strip()
        if ln:
            try:
                out.append(json.loads(ln))
            except json.JSONDecodeError:
                continue   # torn final line after a crash — skip, never die
    return out
