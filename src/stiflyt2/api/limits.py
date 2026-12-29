"""How large a request may be, before anything else reads it.

Nothing in front of the service limited a request's body, and the endpoints that take a file read it whole before
they look at its size: one large or endless request could fill the memory, and an endpoint that answers anybody
(signing an assistant in) is one of them. Here each request is held to a limit by where it goes: a file (a photo, a
track, a report's file) up to UPLOAD_BYTES, signing in up to SIGN_IN_BYTES, anything else up to OTHER_BYTES. A request
that says it is larger is refused before it is read (413); one that does not say, and turns out larger, is cut off
when it passes the limit.
"""
from __future__ import annotations

import json
import re
from urllib.parse import urlparse

from stiflyt2.config import settings

UPLOAD_BYTES = 50_000_000       # a photo is at most 40 MB, a track 30, a report's file 25
SIGN_IN_BYTES = 64_000
OTHER_BYTES = 10_000_000        # the largest other bodies are lines drawn by hand and assistants' calls: far less
_UPLOADS = re.compile(r"/api/v1/(photos|tracks|reports/[^/]+/files)/?$")
_SIGN_IN = re.compile(r"^/(oauth|api/v1/auth)/")


def limit_for(path: str) -> int:
    path = path.removeprefix("/practice")
    if _UPLOADS.search(path):
        return UPLOAD_BYTES
    if _SIGN_IN.match(path):
        return SIGN_IN_BYTES
    return OTHER_BYTES


class _TooLarge(BaseException):
    """Not an Exception: what is between here and the endpoint lets it pass, as nothing failed there."""


class BodyLimit:
    """ASGI middleware: every request's body held to its limit."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = limit_for(scope["path"])
        declared = dict(scope.get("headers") or []).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await _refuse(send, limit)
            return
        seen, started = 0, False

        async def counted():
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    raise _TooLarge
            return message

        async def sending(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, counted, sending)
        except _TooLarge:
            if not started:
                await _refuse(send, limit)


async def _refuse(send, limit: int) -> None:
    body = json.dumps({"detail": f"the request is larger than the {limit // 1_000_000 or limit // 1000} "
                                 f"{'MB' if limit >= 1_000_000 else 'kB'} it may be"}).encode()
    await send({"type": "http.response.start", "status": 413,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


# What the pages load from elsewhere: the base maps' tiles (`basemap.js`), which MapLibre fetches and draws.
TILES = ("https://cache.kartverket.no", "https://tile.openstreetmap.org")


def bucket_origin() -> str | None:
    """Where the bucket's links to files lead (`filestore.link_to`): a photo shown in full is fetched from there."""
    if not (settings.s3_endpoint and settings.s3_bucket):
        return None
    at = urlparse(settings.s3_endpoint)
    host = f"{settings.s3_bucket}.{at.hostname}" if settings.s3_addressing == "virtual" else at.hostname
    return f"{at.scheme}://{host}" + (f":{at.port}" if at.port else "")


def policy() -> str:
    """The content security policy (F12 made it possible: no page has a script written into it). A page runs the
    tool's own scripts and nothing else, and loads from the tool, the base maps and the bucket. MapLibre draws in
    workers it makes from `blob:` addresses; the styles a script sets on an element are its own (`unsafe-inline` for
    styles only). No form is held to the tool: signing an assistant in goes on from a form here to the assistant's
    own address."""
    outside = " ".join([*TILES, *filter(None, [bucket_origin()])])
    return "; ".join((
        "default-src 'self'", "script-src 'self'", "style-src 'self' 'unsafe-inline'",
        f"img-src 'self' data: blob: {outside}", f"connect-src 'self' {outside}", "font-src 'self'",
        "worker-src 'self' blob:", "child-src 'self' blob:", "object-src 'none'", "base-uri 'self'",
        "frame-ancestors 'none'"))


class Hardened:
    """Headers every answer has, unless it says otherwise (the security review of 2026-12-26): no page of the tool is
    to be shown inside another site's (a click there could be one here); a file is what its type says, not what the
    browser guesses from its first bytes (an uploaded text that looks like a page); the address a link was followed
    from is told whole to the tool's own pages only; and a page loads and runs only what `policy` lets it (`settings.csp`:
    held to it, or only telling what it would have stopped)."""

    # To others only this service's address is said, never the page: OpenStreetMap gives no tiles to one who says nothing.
    HEADERS = ((b"x-frame-options", b"DENY"), (b"x-content-type-options", b"nosniff"),
               (b"referrer-policy", b"strict-origin-when-cross-origin"))
    CSP = (("enforce", b"content-security-policy"), ("report", b"content-security-policy-report-only"))

    def __init__(self, app):
        self.app = app
        csp = dict(self.CSP).get(settings.csp)
        self.headers = (*self.HEADERS, *([(csp, policy().encode())] if csp else []))

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def sending(message):
            if message["type"] == "http.response.start":
                have = {k.lower() for k, _ in message.get("headers", [])}
                message["headers"] = [*message.get("headers", []), *((k, v) for k, v in self.headers if k not in have)]
            await send(message)
        return await self.app(scope, receive, sending)
