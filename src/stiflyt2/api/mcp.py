"""An MCP server: the routes, for an assistant that a person talks to.

`POST /mcp` speaks the Model Context Protocol over HTTP (the streamable HTTP
transport, answering each request with one JSON object; there is no stream to
listen on, so `GET /mcp` is refused). It is part of the same service as the
map, behind the same gate: an assistant comes in with a token that acts as a
person (`stiflyt2 access token`), and what it changes is recorded as that
person's, come in through an assistant. The tools call the same domain
functions as the map does. Nothing is installed on the person's machine.

Written by hand rather than on an SDK: the protocol needed here is four
methods, the tools are plain functions over a database connection, and who is
asking is already known when a request gets this far.

What a tool refuses, and what fails, is kept with the feedback
(`feedback.entry`, through `mcp`), like what the map's requests are refused.

Here: how a tool is declared (`tool`, `Args` and the kinds of argument), and the protocol. The tools are
in the modules they belong to: the routes' in `route_tools`, the signs' in `sign_tools` (both loaded at the end
of this one, so that the list is whole once it is loaded), and each feature's in its own.
"""
from __future__ import annotations

import json
import logging
import re
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, get_type_hints
from urllib.parse import urlparse

from anyio import to_thread
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from stiflyt2 import access, feedback, refusals, seasons
from stiflyt2 import scope as limits
from stiflyt2.api import auth
from stiflyt2.config import settings
from stiflyt2.domain import identity
from stiflyt2.features import FEATURES

log = logging.getLogger("stiflyt2.mcp")

PATH = "/mcp"
SERVER = {"name": "stiflyt2", "title": "Stiflyt v2: hiking routes", "version": "0.1.0"}
VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")       # newest first; what a client asks for, if it is here
UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
REFUSALS = (refusals.Invalid, refusals.Conflict, refusals.NotFound, refusals.Unavailable, limits.OutOfScope)

PRACTICE = """\
THIS IS A PRACTICE COPY, made from the real routes on {day}: a place to try things in. Nothing changed here \
changes the real routes, and nothing here is sent to Kartverket or UT.no. Say so to the person where it matters: \
what they do here is not done for real, and is gone when the copy is made anew.

"""

INSTRUCTIONS = """\
Stiflyt v2 holds DNT's own, corrected copy of Norway's hiking routes, laid over Kartverket's Turrutebasen and \
the mapped paths and roads (FKB, NVDB). You work on it for the person you are talking to; what you change is \
recorded under their name as having come through an assistant.

How it is put together: a route (code like jot48) is an ordered list of stretches between junctions. A stretch \
may be shared by several routes, so moving its line moves them all; changing which stretches a route uses \
changes only that route. An area is the three letters a code starts with (jot Jotunheimen, bre Breheimen). \
Coordinates are longitude then latitude, WGS84. Lengths are metres.

How to work:
- Look before you change: `find`, `route`, `turrutebasen`, `what_is_here`, `mapped_way`, `checks`. The data shows \
that something is odd, not what is right: where a route goes is for the person to say.
- Tools that change take `dry_run`, and it is true unless you say otherwise. Run a change dry first, tell the \
person what it would do (lengths, what is added and left out), then run it for real when that is what they want.
- A refusal is a sentence. Tell the person what it says. Do not look for a way round it without asking.
- `set_state` to done, withdrawn, discontinued or not published only when the person has said so in this \
conversation. A route that has been mended is not thereby done.
- You do not see the terrain. A line laid where nothing is mapped (a glacier, bare ground) is a sketch: say so \
plainly, and say what it rests on.
- OpenStreetMap is not a source here and must not be traced.
- A description of a route is written from `route_facts` and nothing else: what the data does not say (what the \
path is like underfoot, exposure, fords, most bridges) is asked of the person, not made up. It is a draft until \
they have read it; `on_utno` gives what UT.no already has.
- `undo_last` takes back your own latest change, not the person's, and `redo_last` brings back what you took \
back last. `put_back` takes a route back to before one of its changes.
- When you cannot do what was asked, had to go round, or the person says something is wrong or missing in the \
tool, call `report_gap` with their words. That is how the tool gets better.

Signs are the other half: what happens to the routes, not what they are. Sign sites, their posts and what each \
sign says (destination, kilometres, arrow) are worked out from the routes each time; `signs` shows them. A sign \
points to the next hut or parking place on its route, or to where the route ends; where that is under 5 km \
off, also on to where the signs there point, up to 25 km in all (`onward` says past which place). What a person decides is laid \
over that and kept: `sign_site` (no signs here, name, back text), `sign_post` (where the post stands, which \
turns the arrows; a further post), `sign` (another arrow, text, distance, colour; taken out), `new_sign_site` (a \
site at a spot on a route), `add_sign_destination` (a destination the routes do not give a post). Most signs hang \
already: a sign that is to be replaced is marked with `sign` and `to_order`. None of them changes a route: a sign that is wrong because a route is wrong is put \
right in the route. `order_signs` takes out an order and keeps what each sign said: only when the person says so. What is decided about a sign follows the sign when the routes are mended; what no longer finds its sign is in `signs_adrift`, for the person to settle (`settle_adrift`). `undo_signs` takes back your latest decision about signs.
"""


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


Lon = Annotated[float, Field(ge=-180, le=180)]
Lat = Annotated[float, Field(ge=-90, le=90)]
Point = tuple[Lon, Lat]
RouteRef = Annotated[str, Field(min_length=1, max_length=40, description="A route of ours: its code (jot48) or its id")]
Area = Annotated[str, Field(pattern="^[A-Za-z]{3}$", description="Area: the three letters codes start with, e.g. jot")]
Stretch = Annotated[str, Field(pattern=UUID.pattern, description="The id of a stretch, from `route`")]
DryRun = Annotated[bool, Field(description="True (the default): say what it would do and change nothing. "
                                           "False: do it.")]
Season = Annotated[seasons.Season, Field(description="summer (the default), or winter: DNT's winter routes, routes of "
                                                     "their own (jot11v goes with jot11)")]


@dataclass
class Call:
    conn: Any
    author: auth.Author
    person: access.Person


@dataclass
class Tool:
    name: str
    title: str
    description: str
    args: type[Args]
    run: Callable[[Call, Any], Any]
    changes: bool           # needs the editor role, and a connection that may write
    writes: bool            # needs a connection that may write, though it keeps nothing
    operations: bool = False    # about signs and work, not routes: the operations role is enough to change
    feature: str | None = None  # the feature it belongs to (ADR-005): only who has it sees the tool and may call it
    lines: bool = False         # changes where routes go (their lines, ends, junctions, which there are): needs `lines`


TOOLS: dict[str, Tool] = {}


def tool(title: str, *, changes: bool = False, writes: bool = False, operations: bool = False, feature: str | None = None,
         lines: bool = False):
    """Register a function as a tool. Its docstring is the description; its second argument's type, the input."""
    def register(fn):
        args = next(t for n, t in get_type_hints(fn).items() if n not in ("c", "return"))
        TOOLS[fn.__name__] = Tool(fn.__name__, title, " ".join((fn.__doc__ or "").split()), args, fn, changes,
                                  changes or writes, operations, feature, lines)
        return fn
    return register


def _route_id(conn, ref: str) -> str:
    """The id of a route of ours, given its code or its id."""
    ref = ref.strip()
    if UUID.match(ref):
        return ref
    known = [f for f in identity.lookup(conn, ref) if f["type"] == "route"]
    # By the code it has now; else by a code it had before, which still finds it.
    found = ([f for f in known if str(f["label"]).lower() == ref.lower()]
             or [f for f in known if f.get("kind") == "code" and str(f.get("matched") or "").lower() == ref.lower()])
    if not found:
        raise refusals.NotFound(f"no route of ours is called {ref}. `find` looks in Turrutebasen too, and "
                              "`make_yours` takes a route in from there")
    return str(found[0]["id"])


# ---- The protocol ----

def _listed(person: access.Person | None = None) -> list[dict]:
    """The tools, as an assistant is told of them: not those of a feature the person does not have."""
    listed = []
    for t in TOOLS.values():
        if t.feature and not (person and person.has(t.feature)):
            continue
        schema = t.args.model_json_schema()
        schema.pop("title", None)
        listed.append({"name": t.name, "title": t.title, "description": t.description, "inputSchema": schema,
                       "annotations": {"title": t.title, "readOnlyHint": not t.changes,
                                       "destructiveHint": t.name in ("set_state", "take_stretch_out", "put_back"),
                                       "openWorldHint": False}})
    return listed


def _text(value, error: bool = False) -> dict:
    said = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str, separators=(",", ":"))
    return {"content": [{"type": "text", "text": said}], "isError": error}


class Server:
    """Answers MCP requests for one person at a time. Each tool call gets a connection of its own."""

    def __init__(self, read: ConnectionPool, write: ConnectionPool) -> None:
        self.read, self.write = read, write

    def _keep(self, kind: str, name: str, arguments: dict, who: str | None, message: str, trace: str | None = None) -> None:
        """Note a refusal or a failure with the feedback. Never lets the note become a fault."""
        try:
            about = None
            ref = arguments.get("route") if isinstance(arguments, dict) else None
            with self.write.connection() as conn:
                if isinstance(ref, str) and ref:
                    try:
                        about = ("route", _route_id(conn, ref))
                    except REFUSALS:
                        about = None
                feedback.record(conn, kind, "mcp", f"tool {name}", message, who=who, arguments=arguments,
                                about=about, trace=trace)
        except Exception:
            log.exception("could not keep feedback about the tool %s", name)

    def call(self, person: access.Person, name: str, arguments: dict) -> dict:
        t = TOOLS[name]
        if t.feature and not person.has(t.feature):
            return _text(f"that is not switched on for you: {FEATURES[t.feature].ask}", error=True)
        # A tool of a part of operations (issues, reports) is for one who contributes, as its pages are (F4); another
        # tool of a feature is allowed by the feature; the others by the role's routes or signs.
        part = bool(t.feature and t.operations)
        if t.changes and not (person.contributes if part else person.has(t.feature) if t.feature
                              else person.operates if t.operations else person.edits):
            return _text("you are signed in to look, not to change: ask for the "
                         f"{'editor or operations' if part else 'operations' if t.operations else 'editor'} role", error=True)
        if t.lines and not person.lines:
            return _text(auth.LINES_REFUSED, error=True)
        try:
            args = t.args.model_validate(arguments or {})
        except ValidationError as e:
            said = "; ".join(f"{'.'.join(str(p) for p in d['loc']) or 'arguments'}: {d['msg']}" for d in e.errors())
            self._keep("refused", name, arguments, person.name, f"the arguments were not understood: {said}")
            return _text(f"the arguments were not understood: {said}", error=True)
        author = auth.Author(person.name or "", "mcp", person.email)
        try:
            with (self.write if t.writes else self.read).connection() as conn:
                result = t.run(Call(conn, author, person), args)
                if getattr(args, "dry_run", False) or not t.changes:
                    conn.rollback()         # looked at only: nothing of it is kept
            return _text(result)
        except REFUSALS as e:
            self._keep("refused", name, arguments, person.name, str(e))
            return _text(str(e), error=True)
        except Exception as e:
            self._keep("failed", name, arguments, person.name, f"{type(e).__name__}: {e}", traceback.format_exc())
            log.exception("the tool %s failed", name)
            return _text(f"it failed ({type(e).__name__}), and that has been noted for whoever looks after the tool. "
                         "Nothing was changed.", error=True)

    def answer(self, person: access.Person, message: dict) -> dict | None:
        """The answer to one JSON-RPC message, or None for a notification."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or "method" not in message:
            return {"jsonrpc": "2.0", "id": message.get("id") if isinstance(message, dict) else None,
                    "error": {"code": -32600, "message": "not a JSON-RPC 2.0 request"}}
        if "id" not in message:
            return None                 # a notification: initialized, cancelled. Nothing to say.
        method, params, mid = message["method"], message.get("params") or {}, message["id"]

        def result(value: dict) -> dict:
            return {"jsonrpc": "2.0", "id": mid, "result": value}

        def error(code: int, said: str) -> dict:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": said}}

        if method == "initialize":
            asked = params.get("protocolVersion")
            return result({"protocolVersion": asked if asked in VERSIONS else VERSIONS[0],
                           "capabilities": {"tools": {"listChanged": False}},
                           "serverInfo": SERVER if not settings.practice else {**SERVER, "title": f"{SERVER['title']} (practice copy)"},
                           "instructions": (PRACTICE.format(day=settings.practice) if settings.practice else "") + INSTRUCTIONS})
        if method == "ping":
            return result({})
        if method == "tools/list":
            return result({"tools": _listed(person)})
        if method == "tools/call":
            name = params.get("name")
            if name not in TOOLS:
                return error(-32602, f"no tool is called {name}")
            return result(self.call(person, name, params.get("arguments") or {}))
        return error(-32601, f"this server does not do {method}")


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    server = Server(read, write)

    @app.post(PATH, include_in_schema=False)
    async def mcp(request: Request) -> Response:
        # A page of another site must not ask as the one who is signed in in the browser. A program that carries
        # a token of its own asks as nobody but its person, whatever origin it names (an assistant's servers do).
        origin = request.headers.get("origin")
        if origin and urlparse(origin).netloc != request.headers.get("host") and "authorization" not in request.headers:
            return JSONResponse({"detail": "not from another site's page"}, status_code=403)
        person = auth.person_of(request)
        try:
            body = json.loads(await request.body())
        except ValueError:
            return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "not JSON"}},
                                status_code=400)

        def work():
            if isinstance(body, list):
                return [a for a in (server.answer(person, m) for m in body) if a is not None]
            return server.answer(person, body)

        answered = await to_thread.run_sync(work)
        if answered is None or answered == []:
            return Response(status_code=202)        # only notifications: taken, nothing to answer
        return JSONResponse(answered)

    @app.get(PATH, include_in_schema=False)
    def no_stream() -> Response:
        """There is nothing to listen for: every answer comes with its request."""
        return Response(status_code=405, headers={"Allow": "POST"})


# The tools of the routes and of the signs, which declare themselves as they load: here, at the end, so that once this
# module is loaded its list is whole, in the order it always had.
from stiflyt2.api import route_tools, sign_tools  # noqa: F401
