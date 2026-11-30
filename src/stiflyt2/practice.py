"""Practice: a copy of everything, where nothing done is real (the feature `practice`).

The copy is a database and a service of its own on this server, made from the real one (`deploy/practice.sh`).
People do not go to it: they stay in the pages they know and switch to practising, and what their pages ask is
then sent on to the copy by the real service (`api/practice.py`), which has seen who they are and says so to the
copy. The copy takes the real service's word for who is asking, and for nothing else: what that person may do in
the copy is the copy's own to say (an observer in the real one may be an editor there).

The two share a word, kept in a file both can read (`practice_dir`/key) and nobody else. A request that carries it
is the real service's; the copy listens on this machine only.
"""
from __future__ import annotations

import secrets

from stiflyt2 import features
from stiflyt2.config import settings

features.feature("practice", "practise in a copy of everything, where nothing done is real",
                 "ask to be given the feature `practice`")

VOUCHED, PERSON, CAME = "x-stiflyt-vouched", "x-stiflyt-person", "x-stiflyt-came"
WAYS = ("viewer", "mcp", "api")


def key() -> str | None:
    """The word the real service and its practice copy share. None where no copy is set up on this server."""
    try:
        return (settings.practice_dir / "key").read_text().strip() or None
    except OSError:
        return None


def offered() -> bool:
    """Whether there is a copy to practise in from here: not in the copy itself."""
    return not settings.practice and key() is not None


def vouched(headers) -> tuple[str, str] | None:
    """In a practice copy: who the real service says is asking (their e-mail address), and how they came to it.
    None for a request the real service has not vouched for, and always in the real service itself."""
    if not (settings.practice and settings.practice_key):
        return None
    if not secrets.compare_digest(headers.get(VOUCHED, "").encode(), settings.practice_key.encode()):
        return None
    came = headers.get(CAME, "")
    return headers.get(PERSON, "").strip().lower(), came if came in WAYS else "api"
