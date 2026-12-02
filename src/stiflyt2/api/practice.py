"""Practice over HTTP: what a practising person's pages or assistant ask is sent on to the practice copy.

`/practice/api/v1/…` and `/practice/mcp` are the copy's `/api/v1/…` and `/mcp`. The one who asks is known here as
for everything else (a session or a token), must have the feature `practice`, and is named to the copy, which
decides what that person may do there. Signing in and out are not sent on: that is done here, in the real one.
"""
from __future__ import annotations

from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, HTTPException, Request
from starlette.background import BackgroundTask
from starlette.responses import JSONResponse, StreamingResponse

from stiflyt2 import practice
from stiflyt2.api import auth
from stiflyt2.config import settings
from stiflyt2.say import tx

SENT_ON = ("content-type", "accept", "x-stiflyt-as", "x-stiflyt-lang", "if-none-match", "if-modified-since", "range",
           "mcp-session-id", "mcp-protocol-version", "last-event-id")
GIVEN_BACK = ("content-type", "cache-control", "content-disposition", "etag", "last-modified", "location",
              "mcp-session-id", "content-range", "accept-ranges")
NOT_THERE = ("api/v1/auth/login", "api/v1/auth/callback", "api/v1/auth/logout", "api/v1/auth/refused")

_client: httpx.AsyncClient | None = None


def upstream() -> httpx.AsyncClient:
    """The way to the copy: this machine only, with none of the proxies the environment may name."""
    global _client
    if _client is None:
        _client = httpx.AsyncClient(base_url=settings.practice_upstream, timeout=httpx.Timeout(120, connect=3),
                                    trust_env=False, follow_redirects=False)
    return _client


def register(app: FastAPI) -> None:
    @app.api_route("/practice/{path:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"], include_in_schema=False)
    async def sent_on(path: str, request: Request):
        who = auth.person_of(request)
        if not who.has("practice"):
            raise HTTPException(403, tx("that is not switched on for you: {0}", auth.FEATURES['practice'].ask))
        word = practice.key() if practice.offered() else None
        if word is None or not who.email:
            raise HTTPException(503, tx("there is no practice copy to go to from here"))
        if not (path == "mcp" or path.startswith("api/v1/")) or path.startswith(NOT_THERE):
            raise HTTPException(404, tx("not found"))
        # A page of another site must not ask as the one signed in in the browser. An assistant's own servers name
        # their own origin and carry a token of their own: at the assistant's door that is let through, as in the
        # real one.
        origin = request.headers.get("origin")
        if (origin and urlparse(origin).netloc != request.headers.get("host")
                and not (path == "mcp" and "authorization" in request.headers)):
            raise HTTPException(403, tx("changes are only accepted from this site's own page"))
        headers = {k: v for k, v in request.headers.items() if k in SENT_ON}
        headers.update({practice.VOUCHED: word, practice.PERSON: who.email, practice.CAME: who.through})
        client = upstream()
        try:
            got = await client.send(client.build_request(request.method, f"/{path}", params=request.url.query or None,
                                                         headers=headers, content=await request.body()), stream=True)
        except httpx.HTTPError as err:
            raise HTTPException(502, tx("the practice copy does not answer")) from err
        if got.status_code == 401:
            # Known here and not there: listed after the copy was made. Not a matter of signing in again.
            await got.aclose()
            return JSONResponse({"detail": "you are not in the practice copy: it was made before you were listed. "
                                           "It has to be made anew"}, status_code=403)
        return StreamingResponse(got.aiter_bytes(), status_code=got.status_code, background=BackgroundTask(got.aclose),
                                 headers={k: v for k, v in got.headers.items() if k in GIVEN_BACK})
