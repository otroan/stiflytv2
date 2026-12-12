"""Sign-in for an assistant, as a client and a person meet it (`stiflyt2.oauth`).

For the client: where it reads how signing in is done, and where it exchanges
what the person's yes gave it for tokens. For the person: the page that asks
whether the client may work as them, and the page that lists what is
connected as them, to withdraw it. None of it is under `/api`: these are the
addresses the protocol names, or pages.
"""
from __future__ import annotations

import html
import secrets
from urllib.parse import parse_qsl, urlencode, urlparse

from anyio import to_thread
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from psycopg_pool import ConnectionPool

from stiflyt2 import access, oauth, practice
from stiflyt2.api import auth
from stiflyt2.say import day, language, tx

NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}
A_WHILE = {"Cache-Control": "public, max-age=300"}
ALONE = {"Cache-Control": "no-store", "X-Frame-Options": "DENY", "Content-Security-Policy": "frame-ancestors 'none'",
         "Referrer-Policy": "same-origin"}       # nothing of these pages' addresses to the client's site; and a browser
                                                 # then says where a form was sent from (with no-referrer it says "null")
ASKED = ("response_type", "client_id", "redirect_uri", "state", "scope", "resource", "code_challenge",
         "code_challenge_method")
PAGE = ("<!doctype html><html lang={lang}><meta charset=utf-8><meta name=viewport content='width=device-width'>"
        "<title>Stiflyt v2: {title}</title>"
        "<body style='font:16px/1.5 system-ui,sans-serif;max-width:34em;margin:10vh auto;padding:0 20px;color:#1c2329'>"
        "<h1 style='font-size:22px'>{title}</h1>{body}</body></html>")
BUTTON = "font:inherit;padding:8px 18px;border-radius:6px;border:1px solid #7a1e2c;cursor:pointer;"


def _page(title: str, body: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(PAGE.format(title=html.escape(title), body=body, lang=language()), status_code=status, headers=ALONE)


def _said(text: str, status: int) -> HTMLResponse:
    return _page(tx("An assistant cannot be connected"), f"<p>{html.escape(text)}</p>", status)


def _form(body: bytes) -> dict[str, str]:
    """What a form sent, as the protocol sends it (application/x-www-form-urlencoded)."""
    try:
        return dict(parse_qsl(body.decode(), keep_blank_values=True, max_num_fields=40))
    except (UnicodeDecodeError, ValueError):
        return {}


def _back(ask: dict, status: int, **said: str) -> RedirectResponse:
    """Send the person back to the client, with what the client is to know: the code, or what went wrong."""
    answer = {**said, **({"state": ask["state"]} if ask["state"] else {}), "iss": oauth.issuer()}
    to = ask["redirect_uri"]
    return RedirectResponse(f"{to}{'&' if '?' in to else '?'}{urlencode(answer)}", status_code=status, headers=NO_STORE)


def _person(request: Request) -> access.Person | None:
    """The one who is signed in in this browser. A program with a token is not a person saying yes."""
    who = auth.person_of(request)
    return who if who.email and who.through == "viewer" and "authorization" not in request.headers else None


def _key(request: Request) -> str:
    """What a form of these pages carries, so that only a form this browser was shown is taken."""
    return request.session.setdefault("oauth_key", secrets.token_urlsafe(24))


def _own_form(request: Request, form: dict) -> bool:
    """A form this browser was shown: it carries the key kept in this browser's session, and comes from no other site.
    A browser that will not say where it comes from says "null" (a page that sends no referrer, as these did until
    2026-12-12): that is no other site, and the key decides."""
    origin = request.headers.get("origin")
    return (secrets.compare_digest(form.get("key") or "", request.session.get("oauth_key") or "-")
            and not (origin and origin != "null" and urlparse(origin).netloc != request.headers.get("host")))


def _may_do(who: access.Person) -> str:
    if who.edits:
        return tx("change the routes, the places and the signs, as you may")
    if who.operates:
        return tx("decide about signs and report on the routes, as you may. It cannot change the routes, as you cannot")
    return tx("look at the routes, the signs and what is reported. It cannot change anything, as you cannot")


def _consent(request: Request, who: access.Person, ask: dict, said: dict) -> HTMLResponse:
    client, where = html.escape(ask["client"]["name"]), html.escape(oauth.host_of(ask["redirect_uri"]))
    of = html.escape(urlparse(ask["client"]["id"]).hostname or "")
    practising = ask["resource"] == oauth.RESOURCES[1]
    hidden = "".join(f"<input type=hidden name='{k}' value='{html.escape(said[k], quote=True)}'>" for k in ASKED if k in said)
    hidden += f"<input type=hidden name=key value='{html.escape(_key(request), quote=True)}'>"
    name = html.escape(who.name or "")
    asks = (tx("<strong>{0}</strong> (of {1}) asks to work in Stiflyt as <strong>{2}</strong>, in the <strong>practice "
               "copy</strong>, where nothing done is real.", client, of, name) if practising else
            tx("<strong>{0}</strong> (of {1}) asks to work in Stiflyt as <strong>{2}</strong>.", client, of, name))
    may = tx("It will be able to {0}. What it does is recorded under your name, as having come through an assistant.", _may_do(who))
    back = tx("When you answer, you are sent back to <strong>{0}</strong>. Say yes only if it was you who asked to connect "
              "it, just now.", where)
    withdraw = tx("You can withdraw it at any time under <a href='{0}'>assistants connected as you</a>.", oauth.CONNECTIONS)
    body = (
        f"<p>{asks}</p><p>{may}</p><p>{back}</p>"
        f"<form method=post action='{oauth.AUTHORIZE}'>{hidden}"
        f"<button name=answer value=allow style='{BUTTON}background:#7a1e2c;color:#fff'>{tx('Allow')}</button> "
        f"<button name=answer value=deny style='{BUTTON}background:#fff;color:#7a1e2c'>{tx('Cancel')}</button></form>"
        f"<p style='color:#5b6770;font-size:14px'>{withdraw}</p>")
    return _page(tx("Let {0} work as you?", ask["client"]["name"]), body)


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    def metadata(path: str):
        def told() -> Response:
            if not oauth.on():
                return JSONResponse({"detail": "not found"}, status_code=404)
            return JSONResponse(oauth.resource_metadata(path), headers=A_WHILE)
        return told

    # At the endpoint's own path first, as a client looks there first; the root says the same as the routes' own.
    for path in oauth.RESOURCES:
        app.add_api_route(oauth.PRM + path, metadata(path), methods=["GET"], include_in_schema=False)
    app.add_api_route(oauth.PRM, metadata(oauth.RESOURCES[0]), methods=["GET"], include_in_schema=False)

    @app.get(oauth.ASM, include_in_schema=False)
    def how() -> Response:
        if not oauth.on():
            return JSONResponse({"detail": "not found"}, status_code=404)
        return JSONResponse(oauth.server_metadata(), headers=A_WHILE)

    def checked(request: Request, said: dict) -> tuple[access.Person | None, dict | None, Response | None]:
        """The person and what is asked of them, or what to answer instead."""
        if not oauth.on():
            return None, None, _said(tx("Signing in is not set up on this server."), 404)
        who = _person(request)
        if not who:
            return None, None, _said(tx("Open this in the browser where you are signed in to Stiflyt."), 401)
        try:
            with write.connection() as conn:
                ask = oauth.asked(conn, said)
        except oauth.Problem as e:
            return who, None, _said(e.description[0].upper() + e.description[1:] + ".", 400)
        if ask["wrong"]:
            return who, ask, _back(ask, 302, error=ask["wrong"][0], error_description=ask["wrong"][1])
        if not who.has("assistant"):
            return who, ask, _said(tx("Connecting an assistant is not switched on for you: {0}.", auth.FEATURES["assistant"].ask), 403)
        if ask["resource"] == oauth.RESOURCES[1] and not (who.has("practice") and practice.offered()):
            return who, ask, _said(tx("There is no practice copy for you to connect an assistant to."), 403)
        return who, ask, None

    @app.get(oauth.AUTHORIZE, include_in_schema=False)
    def ask_the_person(request: Request) -> Response:
        """A client has sent its person here: who asks, what it would be let do, and where the answer goes."""
        said = dict(request.query_params)
        who, ask, instead = checked(request, said)
        return instead or _consent(request, who, ask, said)

    @app.post(oauth.AUTHORIZE, include_in_schema=False)
    async def the_person_answers(request: Request) -> Response:
        form = _form(await request.body())

        def work() -> Response:
            who, ask, instead = checked(request, form)
            if instead:
                return instead
            if not _own_form(request, form):
                return _said(tx("That answer did not come from the page you were shown. Go back to the assistant and connect again."), 400)
            if form.get("answer") != "allow":
                return _back(ask, 303, error="access_denied", error_description="the person said no")
            with write.connection() as conn:
                return _back(ask, 303, code=oauth.allow(conn, who, ask))

        return await to_thread.run_sync(work)

    @app.post(oauth.TOKEN, include_in_schema=False)
    async def tokens(request: Request) -> Response:
        """A client exchanges what the person's yes gave it for tokens, or its renewing token for the next."""
        if not oauth.on():
            return JSONResponse({"detail": "not found"}, status_code=404)
        form = _form(await request.body())

        def work() -> dict:
            with write.connection() as conn:
                return oauth.tokens(conn, form)

        try:
            return JSONResponse(await to_thread.run_sync(work), headers=NO_STORE)
        except oauth.Problem as e:
            return JSONResponse({"error": e.error, "error_description": e.description},
                                status_code=401 if e.error == "invalid_client" else 400, headers=NO_STORE)

    @app.get(oauth.CONNECTIONS, include_in_schema=False)
    def connected(request: Request) -> Response:
        """The assistants that work as the one who is signed in, each to be withdrawn."""
        who = _person(request)
        if not oauth.on() or not who:
            return _said(tx("Open this in the browser where you are signed in to Stiflyt."), 401)
        with read.connection() as conn:
            mine = oauth.connections(conn, who.email)
        key = html.escape(_key(request), quote=True)

        def row(c: dict) -> str:
            named = f"<strong>{html.escape(c['client_name'])}</strong>"
            used = tx("last used {0}", day(c["last_used_at"])) if c["last_used_at"] else tx("not used yet")
            said = tx("{0}, connected {1}, {2}", tx("{0} in the practice copy", named) if c["resource"] == oauth.RESOURCES[1] else named,
                      day(c["created_at"]), used)
            return (f"<li style='margin:10px 0'>{said} "
                    f"<form method=post action='{oauth.CONNECTIONS}/{c['id']}' style='display:inline'>"
                    f"<input type=hidden name=key value='{key}'>"
                    f"<button style='{BUTTON}padding:2px 10px;background:#fff;color:#7a1e2c'>{tx('Disconnect')}</button></form></li>")

        rows = "".join(row(c) for c in mine)
        how = tx("An assistant is connected from the assistant itself: add this service's address ending in <code>/mcp</code> "
                 "there, and it sends you here to say yes.")
        body = (f"<p>{tx('Signed in as {0}.', html.escape(who.name or ''))}</p>"
                + (f"<ul style='padding-left:18px'>{rows}</ul>" if mine else f"<p>{tx('No assistant is connected as you.')}</p>")
                + f"<p style='color:#5b6770;font-size:14px'>{how}</p><p><a href='/'>{tx('Back to the routes')}</a></p>")
        return _page(tx("Assistants connected as you"), body)

    @app.post(oauth.CONNECTIONS + "/{grant}", include_in_schema=False)
    async def withdraw(grant: int, request: Request) -> Response:
        form = _form(await request.body())

        def work() -> Response:
            who = _person(request)
            if not oauth.on() or not who:
                return _said(tx("Open this in the browser where you are signed in to Stiflyt."), 401)
            if not _own_form(request, form):
                return _said(tx("That did not come from the page you were shown."), 400)
            try:
                with write.connection() as conn:
                    oauth.disconnect(conn, grant, who.email)
            except access.Refused:
                pass                    # withdrawn already, or not this person's: the list says what there is
            return RedirectResponse(oauth.CONNECTIONS, status_code=303, headers=NO_STORE)

        return await to_thread.run_sync(work)
