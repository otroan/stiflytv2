"""The pages, with each script and style they load addressed by what is in it.

A page asks for some twenty scripts and styles. Asked about every time (`no-cache`), each cost a question to the
server on every page shown, though they change only when the tool is put in anew. Here a page names each of them
with a mark of its content (`/static/common.js?v=3f9a…`): the browser keeps what it has under that address for good,
and a script that has changed has another address, which it fetches. The page itself is still asked about every
time, and answered "unchanged" (304) when it is.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from fastapi import Request, Response

STATIC = Path(__file__).parent / "static"
KEPT = "public, max-age=31536000, immutable"      # for an address with the mark of what is in it

_LOADED = re.compile(r'((?:src|href)=")/static/([^"?#]+)(")')
_marks: dict[Path, tuple[tuple[int, int], str]] = {}


def mark(path: Path) -> str | None:
    """A short mark of what is in a file, made anew only when the file has changed; None where there is none."""
    try:
        stat = path.stat()
    except OSError:
        return None
    stamp = (stat.st_mtime_ns, stat.st_size)
    had = _marks.get(path)
    if had and had[0] == stamp:
        return had[1]
    made = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    _marks[path] = (stamp, made)
    return made


def marked(html: str) -> str:
    """The page with each script and style of the tool's own it loads addressed by what is in it."""
    def address(found: re.Match) -> str:
        made = mark(STATIC / found.group(2))
        return f"{found.group(1)}/static/{found.group(2)}?v={made}{found.group(3)}" if made else found.group(0)
    return _LOADED.sub(address, html)


def page(request: Request, name: str) -> Response:
    """A page of static/, as `marked`; "unchanged" when the browser has it as it is."""
    body = marked((STATIC / name).read_text(encoding="utf-8")).encode()
    tag = f'"{hashlib.sha256(body).hexdigest()[:20]}"'
    headers = {"Cache-Control": "no-cache", "ETag": tag}
    if tag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="text/html; charset=utf-8", headers=headers)
