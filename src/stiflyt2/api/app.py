"""Read-only HTTP API over source_index, and the map page that uses it.

Connects as stiflyt2_api, which can read the index but not source_raw. Every
statement is read-only and limited in time, so a heavy question cannot hold up
the database this service shares.

    uvicorn stiflyt2.api.app:app --host 127.0.0.1 --port 8100
"""
from __future__ import annotations

import datetime as dt
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import psycopg
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg_pool import ConnectionPool

from stiflyt2 import refusals, say, scope, seasons
from stiflyt2.api import about as about_api
from stiflyt2.api import admin as admin_api
from stiflyt2.api import auth as auth_api
from stiflyt2.api import authorities as authorities_api
from stiflyt2.api import books as books_api
from stiflyt2.api import contacts as contacts_api
from stiflyt2.api import feedback as feedback_api
from stiflyt2.api import field as field_api
from stiflyt2.api import huts as huts_api
from stiflyt2.api import issues as issues_api
from stiflyt2.api import landowners as landowners_api
from stiflyt2.api import limits, pages
from stiflyt2.api import lookup as lookup_api
from stiflyt2.api import mcp as mcp_api
from stiflyt2.api import networks as networks_api
from stiflyt2.api import numbers as numbers_api
from stiflyt2.api import oauth as oauth_api
from stiflyt2.api import owned_routes as routes_api
from stiflyt2.api import photos as photos_api
from stiflyt2.api import places as places_api
from stiflyt2.api import planner as planner_api
from stiflyt2.api import practice as practice_api
from stiflyt2.api import presence as presence_api
from stiflyt2.api import profile as profile_api
from stiflyt2.api import reports as reports_api
from stiflyt2.api import routecard as routecard_api
from stiflyt2.api import signs as signs_api
from stiflyt2.api import tracks as tracks_api
from stiflyt2.api import trailbase as trailbase_api
from stiflyt2.api import trips as trips_api
from stiflyt2.api import unnumbered as unnumbered_api
from stiflyt2.api import winter as winter_api
from stiflyt2.api.params import AreaOrAll, AreaQuery, Season
from stiflyt2.config import settings
from stiflyt2.domain import routes as owned_routes
from stiflyt2.index import query
from stiflyt2.ops import winter as winter_ops
from stiflyt2.say import tx

STATIC = Path(__file__).parent / "static"
V1 = "/api/v1"
Text = Annotated[str, Query(min_length=1, max_length=80)]


class _Fresh(StaticFiles):
    """Scripts and styles. Asked for by a page, each with the mark of what is in it (`pages`): the browser keeps it
    for good, since what changes gets another address. Asked for without (by a script, or the field app), the
    browser asks about it every time: a page and its scripts change together, and a page run with yesterday's
    script fails in ways nobody can make sense of."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        # A library kept under its version (static/vendor/<name>-<version>/) never changes: the browser keeps it.
        keep = path.startswith("vendor/") or b"v=" in scope.get("query_string", b"")
        response.headers["Cache-Control"] = pages.KEPT if keep and response.status_code == 200 else "no-cache"
        return response


# Compiling a statement before running it pays off for long reports over millions of rows. Here it
# cost more than it saved: most of a second on a statement that then ran for two.
QUICK = "-c jit=off"


def create_app() -> FastAPI:
    # Reading: enough connections that the map's tiles do not wait behind a long report. Each is checked before it is
    # lent, so that one the database dropped (it was restarted, for an upgrade) is not handed to a request.
    pool = ConnectionPool(
        settings.api_dsn, min_size=2, max_size=12, open=False, timeout=20, check=ConnectionPool.check_connection,
        kwargs={"options": f"-c statement_timeout=15000 -c default_transaction_read_only=on {QUICK}"},
    )

    # Changes to owned data go through their own pool, which may write; so do signing in (when one was last here) and
    # what is kept of refusals. Two were too few: a burst of 43 requests waited 30 s each and none was answered.
    # Each change is checked, as it is about to be kept, against what the one asking may change (`stiflyt2.scope`).
    writes = ConnectionPool(settings.api_dsn, min_size=1, max_size=6, open=False, timeout=10, connection_class=scope.Checked,
                            check=ConnectionPool.check_connection, kwargs={"options": f"-c statement_timeout=15000 {QUICK}"})

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool.open()
        writes.open()
        yield
        writes.close()
        pool.close()

    app = FastAPI(title="Stiflyt v2", lifespan=lifespan, docs_url="/api/docs",
                  openapi_url="/api/openapi.json")
    # What is added first sits innermost: the gate knows who is asking before anything is answered,
    # and what is refused or fails is collected inside the compression, as it was written.
    auth_api.install(app, writes)
    app.add_middleware(feedback_api.Collect, pool=writes)
    # Level 5, not the 9 by default: all the summer's lines (7.5 MB) take a tenth of the time to pack, and are 2 %
    # larger packed.
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
    # Outermost: whatever is said while a request is answered, also a refusal by the gate, is in its language.
    app.add_middleware(say.Language)
    # Every answer: not to be shown inside another site, its type as said, no address told elsewhere.
    app.add_middleware(limits.Hardened)
    # Outermost of all: a request larger than it may be is refused before anything reads it.
    app.add_middleware(limits.BodyLimit)

    # What is refused, and what another service did not give, is answered alike from every endpoint (F3 of the
    # review): the sentence it was refused with, under the status its kind has.
    def answer(status: int):
        return lambda request, exc: JSONResponse({"detail": str(exc)}, status_code=status)
    for kind, status in ((refusals.NotFound, 404), (refusals.Conflict, 409), (refusals.Invalid, 422),
                         (scope.OutOfScope, 403), (refusals.Unavailable, 502)):
        app.add_exception_handler(kind, answer(status))

    @app.exception_handler(psycopg.errors.QueryCanceled)
    def too_slow(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": "the question took too long to answer"}, status_code=504)

    @app.get("/", include_in_schema=False)
    def operations(request: Request) -> Response:
        """The front door: operations. What happens to the routes: signs, and later work and reports."""
        return pages.page(request, "drift.html")

    @app.get("/ruter", include_in_schema=False)
    def page(request: Request) -> Response:
        """The route editor: where the routes and the graph themselves are put right."""
        return pages.page(request, "index.html")

    @app.get("/guide", include_in_schema=False)
    def guide(request: Request) -> Response:
        """How to use it, for someone new: in the language the pages were last shown in."""
        return pages.page(request, ("guide.nb.html" if say.language() == "nb" else "guide.html"))

    @app.get("/om", include_in_schema=False)
    def about_page(request: Request) -> Response:
        """About Stiflyt: what is running, who made it, and the sources and their licences."""
        return pages.page(request, "about.html")         # one page: its words are put into the language chosen as it loads

    @app.get("/bok", include_in_schema=False)
    def book_page(request: Request) -> Response:
        """A page of a guidebook as it was scanned (the feature `books`): /bok?b=til-fots-i-norge-2005&s=124."""
        return pages.page(request, "book.html")          # one page: its words are put into the language chosen as it loads

    @app.get("/nett", include_in_schema=False)
    def networks_page(request: Request) -> Response:
        """The trail networks near the towns, on a map (the feature `networks`): /nett?n=Lillomarka."""
        return pages.page(request, "networks.html")      # one page: its words are put into the language chosen as it loads

    @app.get("/rutenumre", include_in_schema=False)
    def numbers_page(request: Request) -> Response:
        """Every route number of the country, to look among and to take out as an Excel list."""
        return pages.page(request, "numbers.html")       # one page: its words are put into the language chosen as it loads

    @app.get("/kom-i-gang", include_in_schema=False)
    def getting_started(request: Request) -> Response:
        """Getting started: what an area contact or a route inspector does on the front page."""
        return pages.page(request, "start.nb.html" if say.language() == "nb" else "start.html")

    @app.get("/hjelp", include_in_schema=False)
    def help_page(request: Request) -> Response:
        """Help: what Stiflyt is, its pages, and questions people ask."""
        return pages.page(request, ("help.nb.html" if say.language() == "nb" else "help.html"))

    about_api.install(app, pool)

    @app.get("/api/v1/alive")
    def alive() -> JSONResponse:
        """Whether the service answers and the database with it: for a check from outside, which needs no sign-in
        and is told nothing else."""
        try:
            with pool.connection(timeout=5) as conn:
                conn.execute("SELECT 1")
        except Exception:      # noqa: BLE001 - whatever it is, the answer is the same: not alive
            return JSONResponse({"alive": False}, status_code=503)
        return JSONResponse({"alive": True})

    @app.get(f"{V1}/status")
    def status() -> list[dict]:
        """When each source's index tables were built, and how many rows they hold."""
        with pool.connection() as conn:
            return query.index_state(conn)

    @app.get(f"{V1}/placenames")
    def placenames(q: Text, lon: float | None = None, lat: float | None = None,
               limit: Annotated[int, Query(ge=1, le=50)] = 15) -> list[dict]:
        """Place names matching q, misspellings and historical spellings included."""
        near = (lon, lat) if lon is not None and lat is not None else None
        with pool.connection() as conn:
            return query.search_places(conn, q, limit=limit, near=near, near_srid=4326)

    @app.get(f"{V1}/areas")
    def areas(season: Season = seasons.SUMMER) -> list[dict]:
        """The three-letter route code prefixes in use, with route counts: of Turrutebasen's routes of the season."""
        with pool.connection() as conn:
            return query.areas(conn, season)

    @app.get(f"{V1}/routes")
    def routes(q: Annotated[str | None, Query(min_length=1, max_length=80)] = None,
               area: AreaOrAll = None,
               segment: Annotated[str | None, Query(max_length=64)] = None,
               limit: Annotated[int, Query(ge=1, le=100)] = 30) -> list[dict]:
        """Route candidates: by code or name (q), by area prefix, or by a segment they use."""
        with pool.connection() as conn:
            if segment:
                return query.segment_routes(conn, segment)
            if area:
                return query.area_routes(conn, area)
            if q:
                return query.search_routes(conn, q, limit=limit)
        raise HTTPException(422, tx("give q, area or segment"))

    @app.get(f"{V1}/anchors")
    def anchors(area: AreaQuery) -> list[dict]:
        """The huts and parking places where routes of an area end, most scattered first."""
        with pool.connection() as conn:
            return query.area_anchors(conn, area)

    @app.get(f"{V1}/anchors/{{anchor_id}}")
    def anchor(anchor_id: str) -> dict:
        """One anchor: a place routes end at, and the route ends that belong to it."""
        with pool.connection() as conn:
            found = query.anchor_detail(conn, anchor_id)
            if found is None:
                raise HTTPException(404, tx("no such anchor"))
            # The owned place made from this proposal, if it has been adopted.
            adopted = conn.execute(
                """SELECT p.id FROM core.source_reference sr JOIN core.place p ON p.id = sr.subject_id
                   WHERE sr.subject_type = 'place' AND sr.ref_type = 'adopted_from'
                     AND sr.detail->>'anchor_id' = %s AND p.status = 'confirmed'""",
                (anchor_id,)).fetchone()
        found["place_id"] = str(adopted[0]) if adopted else None
        return found

    @app.get(f"{V1}/routes/{{route_id}}")
    def route(route_id: str) -> dict:
        """One route candidate: geometry, and the paths, heritage sites and parcels along it."""
        with pool.connection() as conn:
            found = query.route_detail(conn, route_id)
            if found is None:
                raise HTTPException(404, tx("no such route"))
            # Your route that this candidate has been made into or added to, if any.
            found["owned_route_id"] = owned_routes.owner_of(conn, route_id)
        return found

    @app.get(f"{V1}/tiles/{{layer}}/{{z}}/{{x}}/{{y}}.mvt")
    def tile(layer: str, z: int, x: int, y: int, season: Season = seasons.SUMMER,
             v: Annotated[str | None, Query(max_length=40)] = None, on: dt.date | None = None) -> Response:
        """A vector tile of a layer. `owned`: the routes of ours of a season, as the front page draws them; asked for
        with the mark of `owned/routes.version` (`v`), it is kept by the browser until that changes. In the winter,
        each line says where its routes stand on the day `on` (today): a tile of a day is kept as that day's."""
        if layer not in query.TILE_LAYERS and layer != "owned":
            raise HTTPException(404, tx("no such layer"))
        if not (0 <= z <= 22 and 0 <= x < 2**z and 0 <= y < 2**z):
            raise HTTPException(404, tx("no such tile"))
        if layer == "owned":
            with pool.connection() as conn:
                states = ({r: d["state"] for r, d in winter_ops.this_winter(conn, on).items()}
                          if season == seasons.WINTER else None)
                body = owned_routes.tile(conn, z, x, y, season=season, states=states)
            return Response(body, media_type="application/vnd.mapbox-vector-tile",
                            headers={"Cache-Control": "private, max-age=604800, immutable"
                                     if v and (season != seasons.WINTER or on) else "no-cache"})
        with pool.connection() as conn:
            body = query.tile(conn, layer, z, x, y)
        return Response(body, media_type="application/vnd.mapbox-vector-tile",
                        headers={"Cache-Control": "max-age=300"})

    # The pages' scripts and styles, behind the same gate as the pages.
    app.mount("/static", _Fresh(directory=STATIC), name="static")
    places_api.register(app, pool, writes)
    routes_api.register(app, pool, writes)
    feedback_api.register(app, pool, writes)
    auth_api.register(app, pool)
    oauth_api.register(app, pool, writes)
    mcp_api.register(app, pool, writes)
    lookup_api.register(app, pool)
    signs_api.register(app, pool, writes)
    trips_api.register(app, pool)
    planner_api.register(app, pool)
    presence_api.register(app, pool)
    issues_api.register(app, pool, writes)
    photos_api.register(app, pool, writes)
    tracks_api.register(app, pool, writes)
    books_api.register(app, pool, writes)
    reports_api.register(app, pool, writes)
    numbers_api.register(app, pool, writes)
    landowners_api.register(app, pool, writes)
    authorities_api.register(app, pool, writes)
    routecard_api.register(app, pool, writes)
    profile_api.register(app, pool, writes)
    practice_api.register(app)
    field_api.register(app, pool)
    admin_api.register(app, pool, writes)
    trailbase_api.register(app)
    winter_api.register(app, pool, writes)
    unnumbered_api.register(app, pool, writes)
    contacts_api.register(app, pool, writes)
    networks_api.register(app, pool, writes)
    huts_api.register(app, pool, writes)
    return app


app = create_app()
