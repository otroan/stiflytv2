"""Heavy answers kept in memory until what they are made from changes.

The list of areas every page waits on first took 5 s, an area's report 6–20 s, an area's signs 2–5 s: worked out anew
for every request, though nothing had changed in between. Here such an answer is kept, with a mark of the data it was
made from, and given again as long as the mark is the same. The mark changes with anything that may change an answer:
a change to the routes, places or stretches (core's undo log, and the history, which says so when one is taken back),
to what operations keep (their undo log and events), a delivery of a source taken in, and heights fetched.

One process (uvicorn with one worker): a dict is enough, and what two requests make at once is made twice, which
does no harm. Answers are kept per language, as they say things in words.
"""
from __future__ import annotations

import threading
from collections import OrderedDict

import psycopg

from stiflyt2 import say

MOST = 64           # answers kept at once; the one used longest ago goes first

_kept: OrderedDict = OrderedDict()
_lock = threading.Lock()
_MARK = """
    SELECT (SELECT coalesce(max(seq), 0) FROM history.event),
           (SELECT coalesce(max(id), 0) FROM core.undo_log),
           (SELECT max(undone_at) FROM core.undo_log WHERE undone_at IS NOT NULL),
           (SELECT coalesce(max(id), 0) FROM ops.undo_log),
           (SELECT max(undone_at) FROM ops.undo_log WHERE undone_at IS NOT NULL),
           (SELECT coalesce(max(seq), 0) FROM ops.event),
           (SELECT coalesce(max(id), 0) FROM import_control.activation_log),
           (SELECT max(fetched_at) FROM height.profile),
           (SELECT max(built_at) FROM source_index.index_state)"""


def mark(conn) -> tuple | None:
    """What the data is now, as far as a kept answer is concerned; None where it cannot be said (then nothing is
    kept)."""
    try:
        with conn.transaction():
            return tuple(conn.execute(_MARK).fetchone())
    except psycopg.Error:
        return None


def answer(conn, name: str, args: tuple, make):
    """The answer `make()` gives, kept until the data changes."""
    now = mark(conn)
    if now is None:
        return make()
    key = (name, args, say.language())
    with _lock:
        found = _kept.get(key)
        if found and found[0] == now:
            _kept.move_to_end(key)
            return found[1]
    made = make()
    with _lock:
        _kept[key] = (now, made)
        _kept.move_to_end(key)
        while len(_kept) > MOST:
            _kept.popitem(last=False)
    return made


def forget() -> None:
    """Nothing kept: for the tests, and after something the mark does not see."""
    with _lock:
        _kept.clear()
