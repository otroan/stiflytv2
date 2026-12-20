"""Owned routes over HTTP: make a candidate yours, add pieces, join them with crossings (ADR-003)."""
from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import FastAPI, Header, Path, Query, Request, Response
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from stiflyt2 import height, seasons, utno
from stiflyt2.api import auth, kept
from stiflyt2.api.params import Season
from stiflyt2.api.places import Editor, Liner
from stiflyt2.domain import (
    corrections,
    export,
    factsheet,
    gpx,
    identity,
    overview,
    places,
    proposals,
    report,
    routes,
    search,
    undo,
    worklist,
)
from stiflyt2.say import tx

V1 = "/api/v1/owned/routes"
HEIGHT_POINTS = 1500    # as many points as are asked of the height service while a person waits (some 8 seconds)


class Make(BaseModel):
    candidate_id: str = Field(max_length=40)
    code: str | None = Field(None, max_length=40)


class Change(BaseModel):
    version: int
    code: str | None = Field(None, max_length=40)
    name: str | None = Field(None, max_length=160)
    code_provisional: bool | None = None
    maintainers: list[Annotated[str, Field(max_length=120)]] | None = Field(None, max_length=10)
    everywhere: bool = False
    grading: Literal["", "G", "B", "R", "S", "I"] | None = None
    description: str | None = Field(None, max_length=12000)          # the way it is walked: from its first end to its last
    description_back: str | None = Field(None, max_length=12000)     # the other way
    utno_id: int | None = Field(None, ge=0, le=10**12)      # the number of its page on UT.no; 0: it has none


class Onward(BaseModel):
    version: int
    place_id: str = Field(max_length=40)        # the place at one of its ends that it leads on past
    to: str = Field(min_length=1, max_length=120)
    metres: int = Field(ge=0, le=500_000)       # how far on from that place


class Leg(BaseModel):
    version: int
    maintainers: list[Annotated[str, Field(max_length=120)]] | None = Field(None, max_length=10)


class Piece(BaseModel):
    version: int
    candidate_id: str = Field(max_length=40)


class MadeFrom(BaseModel):
    version: int
    candidate_id: str = Field(max_length=40)
    dry_run: bool = True


class Crossing(BaseModel):
    version: int
    from_node: str
    to_node: str
    kind: Literal["water", "glacier", "other", "connector"]


class Version(BaseModel):
    version: int
    done: bool = True


class Stretch(BaseModel):
    kind: Literal["trail", "tractor_road", "road", "glacier", "water", "off_trail", "connector",
                  "other"] | None = None
    marked: bool | None = None
    signed: bool | None = None


class Snap(BaseModel):
    dry_run: bool = False


class Line(BaseModel):
    points: list[tuple[Annotated[float, Field(ge=-180, le=180)],
                       Annotated[float, Field(ge=-90, le=90)]]] = Field(max_length=2000)
    follow: bool = False
    dry_run: bool = False


class Position(BaseModel):
    lon: float = Field(ge=-180, le=180)
    lat: float = Field(ge=-90, le=90)
    snap_m: float | None = Field(None, ge=0, le=50)
    dry_run: bool = False


class Revision(BaseModel):
    rev_no: int = Field(ge=1)


Spot = tuple[Annotated[float, Field(ge=-180, le=180)], Annotated[float, Field(ge=-90, le=90)]]


class Pull(BaseModel):
    grab: Spot
    drop: Spot
    corner_m: float = Field(25.0, ge=1, le=1000)      # as near a corner of a hand-drawn line as counts as the corner
    dry_run: bool = False


class Along(BaseModel):
    version: int
    edge_id: str | None = None
    segment_id: str | None = Field(None, max_length=60)


Points = list[tuple[Annotated[float, Field(ge=-180, le=180)], Annotated[float, Field(ge=-90, le=90)]]]


class Discontinued(BaseModel):
    version: int
    why: str = Field(min_length=1, max_length=400)
    since: date | None = None


class Manual(BaseModel):
    version: int
    why: str = Field(min_length=1, max_length=600)


class Unpublished(BaseModel):
    version: int
    why: str = Field(min_length=1, max_length=400)


class Way(BaseModel):
    points: Points = Field(min_length=2, max_length=50)
    reach_m: float | None = Field(None, ge=1, le=2000)
    code: str | None = Field(None, max_length=40)
    name: str | None = Field(None, max_length=160)
    version: int | None = None
    # The season of a new route: the one its code says when left out (a v after the number: the winter's).
    season: seasons.Season | None = None


class Moved(BaseModel):
    version: int
    lon: float = Field(ge=-180, le=180)
    lat: float = Field(ge=-90, le=90)
    end: str | None = Field(None, max_length=40)        # the end that is moved
    edge_id: str | None = Field(None, max_length=40)    # or the stretch that was grabbed
    reach_m: float | None = Field(None, ge=1, le=500)
    dry_run: bool = False


class Finding(BaseModel):
    key: str = Field(max_length=400)
    kind: str = Field(max_length=40)
    label: str = Field(max_length=200)
    text: str = Field(max_length=400)


class Undo(BaseModel):
    txid: int | None = None


class Action(BaseModel):
    kind: Literal["twig", "gap", "loop", "double", "snap", "reach", "place", "arrival", "passed"]
    node: str | None = Field(None, max_length=40)
    candidate: str | None = Field(None, max_length=40)
    route: str | None = Field(None, max_length=40)
    edge: str | None = Field(None, max_length=40)
    place: str | None = Field(None, max_length=40)


class Approved(BaseModel):
    actions: list[Action] = Field(max_length=1000)


# The revision of a stretch that the one asking has on their map: a change is refused if it is no longer that.
Seen = Annotated[int | None, Header(alias="X-Stiflyt-Seen-Rev")]
Area = Annotated[str, Path(pattern="^[A-Za-z]{3}$")]
AreaOrAll = Annotated[str | None, Query(pattern="^[A-Za-z]{3}$")]


def utno_says(route: dict, address: str | None) -> dict:
    """What UT.no's page says about a route of ours, and whether it looks like the same route."""
    if not address and not route["utno_id"]:
        raise places.Invalid(tx("which page on UT.no is {0}? Give the address of the route's page there, like "
                               "https://ut.no/rutebeskrivelse/13394424: it is asked for once, and kept. A web search for "
                               "it: {1}", route['code'], utno.search(route.get('name'), route['code'])))
    found = utno.fetch(utno.number(address or route["utno_id"]))
    ours = {route["code"].lower(), *(s["code"].lower() for s in route["sources"] if s["code"]),
            *(e["value"].lower() for e in route["earlier"] if e["kind"] == "code")}
    walked = route.get("walked") or {}
    # UT.no's two descriptions under this route's two directions: `this_way` as it is walked, `other_way` back.
    way = utno.ways(found, walked.get("from"), walked.get("to"))
    return {**found, "text": utno.described(found), "this_way": way["there"], "other_way": way["back"],
            "ways_sure": way["sure"], "same_code": bool(found["code"]) and found["code"].lower() in ours,
            "ours": {"code": route["code"], "length_m": route["length"]["on_foot_m"], "walked": walked,
                     "has_description": bool(route["description"] or route.get("description_back")), "utno_id": route["utno_id"]}}


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    @app.get("/api/v1/areas/{area}/worklist")
    def todo(area: Area, season: Season = seasons.SUMMER) -> dict:
        """What needs attention in an area's routes of the season: shapes, geometry, names, places."""
        with read.connection() as conn:
            return worklist.worklist(conn, area, season=season)

    @app.get("/api/v1/report")
    def areas_report(maintainer: Annotated[str | None, Query(max_length=120)] = None,
                     season: Season = seasons.SUMMER) -> dict:
        """Every area side by side: ground covered and how much of it is marked, shared stretches counted once."""
        with read.connection() as conn:
            return kept.answer(conn, "report.areas", (maintainer, season), lambda: report.areas(conn, maintainer, season=season))

    @app.get("/api/v1/owned/areas")
    def areas_in_use(season: Season = seasons.SUMMER) -> list[dict]:
        """The areas that have routes of yours of the season in use: how many, and how far they go."""
        with read.connection() as conn:
            return kept.answer(conn, "overview.areas", (season,), lambda: overview.areas(conn, season=season))

    @app.get("/api/v1/owned/areas/{area}")
    def area_in_use(area: Area, season: Season = seasons.SUMMER) -> dict:
        """One area: its routes of the season in use with length, climb, time and grading, and what they add up
        to."""
        with read.connection() as conn:
            return kept.answer(conn, "overview.area", (area.lower(), season), lambda: overview.area(conn, area, season=season))

    @app.get("/api/v1/maintainers")
    def who_maintains() -> dict:
        """Who maintains routes, by the ground they look after; and whose routes the page starts with."""
        from stiflyt2.config import settings

        with read.connection() as conn:
            return {"home": settings.home_maintainer or None, "maintainers": report.maintainers(conn)}

    @app.get("/api/v1/areas/{area}/report")
    def area_report(area: Area, season: Season = seasons.SUMMER) -> dict:
        """Where an area stands in a season: routes, lengths, maintainers, the network, and what is left."""
        with read.connection() as conn:
            return kept.answer(conn, "report.report", (area.lower(), season), lambda: report.report(conn, area, season=season))

    @app.get("/api/v1/current/{subject}/{subject_id}")
    def stands_for(subject: Literal["route", "node", "edge", "place"],
                   subject_id: Annotated[str, Path(max_length=40)]) -> dict:
        """What an id stands for now: itself, what came instead of it, or nothing."""
        with read.connection() as conn:
            return identity.current(conn, subject, subject_id)

    @app.get("/api/v1/lookup")
    def known_as(q: Annotated[str, Query(min_length=1, max_length=160)]) -> list[dict]:
        """Routes and places that are, or once were, known by this code or name."""
        with read.connection() as conn:
            return identity.lookup(conn, q)

    @app.get("/api/v1/areas/{area}/mapped")
    def against_mapped(area: Area, season: Season = seasons.SUMMER) -> dict:
        """Every route of the area against the mapped paths and roads: what laying each on them would give."""
        with read.connection() as conn:
            return proposals.against_mapped(conn, area, season=season)

    @app.post("/api/v1/areas/{area}/mapped")
    def lay_all_beside(area: Area, author: Liner, season: Season = seasons.SUMMER) -> dict:
        """Lay every route of the area that is not done on the mapped paths and roads beside it. One action.
        What lies further off, between parts beside a path, is left: that is laid route by route."""
        with write.connection() as conn:
            return proposals.lay_all_beside(conn, area, author, season=season)

    @app.get("/api/v1/health")
    def health() -> dict:
        """Whether the nightly check of the sources and the nightly copy have run, and what to warn of."""
        from pathlib import Path as Folder

        from stiflyt2 import health as nightly
        from stiflyt2.config import settings

        if settings.practice:       # a practice copy has no nightly jobs of its own: nothing to warn of
            return {"checked_at": None, "copied_at": None, "copies": 0, "warnings": []}
        with read.connection() as conn:
            return nightly.status(conn, Folder("var/backup"))

    @app.get("/api/v1/search/routes")
    def search_routes(q: Annotated[str, Query(min_length=1, max_length=100)],
                      limit: Annotated[int, Query(ge=1, le=30)] = 10, season: Season = seasons.SUMMER) -> list[dict]:
        """Routes of ours by code, by name, or by a place they pass: those in use, and those that are discontinued
        and kept (each says so). For the search on the front page."""
        with read.connection() as conn:
            return search.routes(conn, q, limit, season=season)

    @app.get("/api/v1/search/ours")
    def search_ours(q: Annotated[str, Query(min_length=1, max_length=100)],
                    limit: Annotated[int, Query(ge=1, le=30)] = 10) -> list[dict]:
        """Every route of ours by code or by name, in use or not (discontinued, not published) and of either
        season: for the search in the route editor."""
        with read.connection() as conn:
            return search.ours(conn, q, limit)

    @app.get("/api/v1/owned/route-names")
    def route_names(ids: Annotated[str, Query(max_length=1000)]) -> dict[str, str | None]:
        """What some of your routes are called, by id (at most 20, with commas between): a code alone says little."""
        wanted = []
        for one in ids.split(",")[:20]:
            try:
                wanted.append(str(uuid.UUID(one.strip())))
            except ValueError:
                continue
        with read.connection() as conn:
            return routes.called(conn, wanted)

    @app.get("/api/v1/latest")
    def latest() -> dict | None:
        """The latest thing anybody changed. A page asks now and then, to notice what others have done."""
        with read.connection() as conn:
            return routes.latest(conn)

    @app.get("/api/v1/undo")
    def undoable(request: Request) -> dict | None:
        """Your latest change that has not been undone, made the way you are asking: what an undo would take back."""
        who = auth.person_of(request)
        if not who.edits:
            return None
        with read.connection() as conn:
            return undo.last(conn, (who.name, who.through))

    @app.post("/api/v1/undo")
    def take_back(body: Undo, author: Editor) -> dict:
        """Take the latest change back, whatever it was."""
        with write.connection() as conn:
            return undo.undo(conn, author, body.txid)

    @app.get("/api/v1/undo/recent")
    def latest_changes(request: Request) -> list[dict]:
        """Your latest changes that stand, newest first: any of them can be gone back to in one go."""
        who = auth.person_of(request)
        if not who.edits:
            return []
        with read.connection() as conn:
            return undo.recent(conn, (who.name, who.through))

    @app.get("/api/v1/work")
    def item_of_work(request: Request) -> dict:
        """Your item of work: what you have changed since you last saved, the routes it changed, what bars discarding it."""
        who = auth.person_of(request)
        if not who.edits:
            return {"changes": [], "in_the_way": None, "routes": []}
        with read.connection() as conn:
            return undo.item(conn, (who.name, who.through))

    @app.get("/api/v1/work/others")
    def items_of_others(request: Request) -> list[dict]:
        """What others have changed and not yet saved: who, how many changes, to which routes."""
        who = auth.person_of(request)
        with read.connection() as conn:
            return undo.open_items(conn, (who.name, who.through))

    @app.post("/api/v1/work/save")
    def save_work(author: Editor) -> dict:
        """Say that your item of work is to stay. The next change starts another."""
        with write.connection() as conn:
            return undo.save(conn, author)

    @app.post("/api/v1/work/discard")
    def discard_work(author: Editor) -> dict:
        """Take back all of your item of work, in one go."""
        with write.connection() as conn:
            return undo.discard(conn, author)

    @app.post("/api/v1/undo/back")
    def take_back_to(body: Undo, author: Editor) -> dict:
        """Take back one of your latest changes and every change of yours after it."""
        if body.txid is None:
            raise routes.Invalid(tx("say down to which change"))
        with write.connection() as conn:
            return undo.back_to(conn, author, body.txid)

    @app.get("/api/v1/redo")
    def redoable(request: Request) -> dict | None:
        """What you took back last, while nothing of yours has come in its place: what a redo would bring back."""
        who = auth.person_of(request)
        if not who.edits:
            return None
        with read.connection() as conn:
            return undo.undone_last(conn, (who.name, who.through))

    @app.post("/api/v1/redo")
    def redo_last(body: Undo, author: Editor) -> dict:
        """Bring back what was taken back last."""
        with write.connection() as conn:
            return undo.redo(conn, author, body.txid)

    @app.post("/api/v1/findings/accepted", status_code=204)
    def accept(body: Finding, author: Editor) -> Response:
        """A person has looked at a network finding and it is right as it is: do not list it again."""
        with write.connection() as conn:
            conn.execute("""INSERT INTO core.accepted_finding (key, kind, label, text, author)
                            VALUES (%s, %s, %s, %s, %s) ON CONFLICT (key) DO NOTHING""",
                         (body.key, body.kind, body.label, body.text, author))
        return Response(status_code=204)

    @app.delete("/api/v1/findings/accepted", status_code=204)
    def bring_back(key: Annotated[str, Query(max_length=400)], author: Editor) -> Response:
        """List the finding again."""
        with write.connection() as conn:
            conn.execute("DELETE FROM core.accepted_finding WHERE key = %s", (key,))
        return Response(status_code=204)

    @app.get("/api/v1/areas/{area}/proposals")
    def proposed(area: Area, season: Season = seasons.SUMMER) -> list[dict]:
        """Repairs simple enough to approve at a glance. Each is tried out first; nothing is kept."""
        with write.connection() as conn:
            try:
                return kept.answer(conn, "proposals", (area.lower(), season),
                                   lambda: proposals.proposals(conn, area, season=season))
            finally:
                conn.rollback()

    @app.post("/api/v1/proposals/approve")
    def approve(body: Approved, author: Liner) -> dict:
        """Carry out the proposals a person has approved. One that no longer applies is skipped."""
        done, failed = 0, []
        with write.connection() as conn:
            for action in body.actions:
                what = action.model_dump(exclude_none=True)
                try:
                    with conn.transaction():
                        proposals.approve(conn, author, what)
                    done += 1
                except (places.Invalid, places.Conflict, places.NotFound) as err:
                    failed.append({"action": what, "why": str(err)})
        return {"done": done, "failed": failed}

    @app.get("/api/v1/corrections")
    def to_turrutebasen(area: AreaOrAll = None, season: Season = seasons.SUMMER) -> list[dict]:
        """What to ask Kartverket to change in Turrutebasen, by its own segment ids: of the summer's routes in its
        foot routes, of the winter's in its ski trails (each says its `layer`)."""
        with read.connection() as conn:
            found = kept.answer(conn, "corrections.list", ((area or "").lower(), season),
                                lambda: corrections.corrections(conn, area, season=season, lines=False))
        return [{k: v for k, v in c.items() if k not in ("geometry", "was_geometry")} for c in found]

    @app.get("/api/v1/corrections.geojson")
    def to_turrutebasen_file(area: AreaOrAll = None,
                             srid: Annotated[Literal[4326, 25833], Query()] = 4326,
                             season: Season = seasons.SUMMER) -> JSONResponse:
        """The same as a GeoJSON file to hand over: each line as proposed, and as it is now."""
        with read.connection() as conn:
            found = corrections.corrections(conn, area, srid, season=season)
        layer = seasons.CANDIDATES[season].layer
        name = f"turrutebasen-corrections-{area.lower() if area else 'all'}-{layer}.geojson"
        return JSONResponse(corrections.as_geojson(found, srid, layer=layer), media_type="application/geo+json",
                            headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/v1/routes.geojson")
    def routes_file(area: AreaOrAll = None, changed: bool = False, discontinued: bool | None = None,
                    srid: Annotated[Literal[4326, 25833], Query()] = 4326) -> JSONResponse:
        """Your routes as they are now, one feature per route, with what has changed from Turrutebasen.

        In use and discontinued, each saying which; `discontinued=false` gives only
        those in use, `discontinued=true` only the discontinued ones.
        """
        with read.connection() as conn:
            found = export.routes_geojson(conn, area, changed, srid, discontinued)
        name = f"{found['name']}{'-changed' if changed else ''}.geojson"
        return JSONResponse(found, media_type="application/geo+json",
                            headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.post("/api/v1/areas/{area}/routes", status_code=201)
    def make_all(area: Area, author: Liner, maintainer: Annotated[str | None, Query(max_length=120)] = None) -> dict:
        """Make every clean candidate of the area yours, marked as not reviewed. Given a maintainer, only theirs
        (names compared as `domain.whose` does: no case, no "DNT | ", and "DNT" alone is DNT Oslo og omegn's)."""
        with write.connection() as conn:
            return routes.make_default(conn, area, maintainer)

    @app.post("/api/v1/areas/{area}/places", status_code=201)
    def make_places(area: Area, author: Liner, maintainer: Annotated[str | None, Query(max_length=120)] = None) -> dict:
        """Make a place of every proposed hut and parking place where routes of the area end, marked as not
        reviewed. Given a maintainer, only where their routes end."""
        from stiflyt2.domain import places as owned_places

        with write.connection() as conn:
            return owned_places.make_default(conn, area, maintainer)

    @app.post(f"{V1}/{{route_id}}/review")
    def review(route_id: str, body: Version, author: Editor) -> dict:
        with write.connection() as conn:
            routes.review(conn, route_id, body.version, author, body.done)
            return routes.detail(conn, route_id)

    @app.patch("/api/v1/owned/stretches/{edge_id}", status_code=204)
    def change_stretch(edge_id: str, body: Stretch, author: Editor, seen: Seen = None) -> Response:
        """Say what a stretch is, and whether it is marked and signed."""
        with write.connection() as conn:
            routes.as_seen(conn, edge_id, seen)
            routes.set_stretch(conn, edge_id, author, **body.model_dump(exclude_unset=True))
        return Response(status_code=204)

    @app.delete("/api/v1/owned/stretches/{edge_id}", status_code=204)
    def take_stretch_away(edge_id: Annotated[str, Path(max_length=40)], author: Liner) -> Response:
        """Take away a stretch that was made here and that no route uses."""
        with write.connection() as conn:
            routes.take_away(conn, edge_id, author)
        return Response(status_code=204)

    @app.post("/api/v1/owned/stretches/{edge_id}/snap")
    def snap(edge_id: str, body: Snap, author: Liner, seen: Seen = None) -> dict:
        """Replace a stretch's line with the mapped path between its ends, or preview that."""
        if body.dry_run:
            with read.connection() as conn:
                return routes.snap_preview(conn, edge_id)
        with write.connection() as conn:
            routes.as_seen(conn, edge_id, seen)
            return routes.snap(conn, edge_id, author)

    @app.post("/api/v1/owned/stretches/{edge_id}/beside")
    def lay_beside(edge_id: str, body: Snap, author: Liner, seen: Seen = None) -> dict:
        """Lay a stretch on the mapped paths and roads where one runs beside it, or preview that."""
        with (read if body.dry_run else write).connection() as conn:
            routes.as_seen(conn, edge_id, None if body.dry_run else seen)
            return routes.lay_beside(conn, edge_id, author, body.dry_run)

    @app.get("/api/v1/owned/routes/{route_id}/mapped")
    def compare_with_mapped(route_id: str) -> dict:
        """A route against the mapped paths and roads: how much runs beside one, and its length laid there."""
        with read.connection() as conn:
            return routes.compare_with_mapped(conn, route_id, "")

    @app.post("/api/v1/owned/routes/{route_id}/mapped")
    def lay_on_mapped(route_id: str, body: Version, author: Liner) -> dict:
        """Lay every stretch of the route on the mapped path or road beside it, where one runs. One action."""
        with write.connection() as conn:
            return routes.compare_with_mapped(conn, route_id, author, body.version, dry_run=False)

    @app.put("/api/v1/owned/stretches/{edge_id}/line")
    def redraw(edge_id: str, body: Line, author: Liner, seen: Seen = None) -> dict:
        """Replace a stretch's line with one through these points, between the same ends.

        With follow it takes the mapped paths between the points; a dry run only shows the line.
        """
        with (read if body.dry_run else write).connection() as conn:
            routes.as_seen(conn, edge_id, None if body.dry_run else seen)
            return routes.redraw(conn, edge_id, author, body.points, follow=body.follow,
                                 dry_run=body.dry_run)

    @app.post("/api/v1/owned/nodes/{node_id}/move")
    def move_node(node_id: str, body: Position, author: Liner) -> dict:
        """Move a junction or an end; the stretches that meet there follow.

        Dropped on another junction the two are joined; on a mapped path or road it lands there; along one of
        its own stretches, that stretch is cut back to the spot.
        """
        with (read if body.dry_run else write).connection() as conn:
            return routes.move_node(conn, node_id, author, body.lon, body.lat, body.snap_m,
                                    body.dry_run)

    @app.post("/api/v1/owned/nodes/{node_id}/snap")
    def snap_meeting(node_id: str, body: Snap, author: Liner) -> dict:
        """Lay every stretch that meets at a junction on the mapped path between its ends, or say what that would give."""
        with (read if body.dry_run else write).connection() as conn:
            return routes.snap_meeting(conn, node_id, author, body.dry_run)

    @app.post("/api/v1/owned/stretches/{edge_id}/split")
    def split(edge_id: str, body: Position, author: Liner, seen: Seen = None) -> dict:
        """Divide a stretch in two at the spot on it nearest the point."""
        with write.connection() as conn:
            routes.as_seen(conn, edge_id, seen)
            return {"node": routes.split(conn, edge_id, author, body.lon, body.lat)}

    @app.post("/api/v1/owned/stretches/{edge_id}/bend")
    def bend(edge_id: str, body: Pull, author: Liner, seen: Seen = None) -> dict:
        """Pull a stretch, where it was grabbed, over to another spot; it follows paths and roads there."""
        with (read if body.dry_run else write).connection() as conn:
            routes.as_seen(conn, edge_id, None if body.dry_run else seen)
            return routes.bend(conn, edge_id, author, body.grab, body.drop, dry_run=body.dry_run, corner_m=body.corner_m)

    @app.post("/api/v1/owned/stretches/{edge_id}/restore", status_code=204)
    def restore(edge_id: str, body: Revision, author: Liner) -> Response:
        """Give a stretch back the line it had at an earlier revision: undo."""
        with write.connection() as conn:
            routes.restore(conn, edge_id, body.rev_no, author)
        return Response(status_code=204)

    @app.post(f"{V1}/{{route_id}}/stretches", status_code=201)
    def add_stretch(route_id: str, body: Along, author: Liner) -> dict:
        """Carry the route on along a stretch of yours or a Turrutebasen segment."""
        if (body.edge_id is None) == (body.segment_id is None):
            raise routes.Invalid(tx("name one stretch: yours, or a Turrutebasen segment"))
        with write.connection() as conn:
            routes.add_stretch(conn, route_id, body.version, author, edge_id=body.edge_id,
                               segment_id=body.segment_id)
            return routes.detail(conn, route_id)

    @app.post(f"{V1}/{{route_id}}/end")
    def move_end(route_id: str, body: Moved, author: Liner) -> dict:
        """Move one end of the route to another spot. Only which stretches it uses changes."""
        with write.connection() as conn:
            try:
                told = routes.move_end(conn, route_id, body.version, author, body.end or "", body.lon,
                                       body.lat, body.reach_m, body.dry_run)
                return told if body.dry_run else {**routes.detail(conn, route_id), "told": told}
            finally:
                if body.dry_run:
                    conn.rollback()

    @app.post(f"{V1}/{{route_id}}/via")
    def send_via(route_id: str, body: Moved, author: Liner) -> dict:
        """Send the route by way of another spot, in place of the stretch that was grabbed."""
        with write.connection() as conn:
            try:
                told = routes.send_via(conn, route_id, body.version, author, body.edge_id or "", body.lon,
                                       body.lat, body.reach_m, body.dry_run)
                return told if body.dry_run else {**routes.detail(conn, route_id), "told": told}
            finally:
                if body.dry_run:
                    conn.rollback()

    @app.post(f"{V1}/plan")
    def plan(body: Way) -> dict:
        """The shortest way through the points over what exists of the season, as a route would be laid. Keeps
        nothing."""
        season = body.season or (seasons.of_code(body.code) if body.code else seasons.SUMMER)
        with write.connection() as conn:
            try:
                return routes.plan(conn, body.points, body.reach_m, season=season)
            finally:
                conn.rollback()

    @app.post(f"{V1}/{{route_id}}/discontinued")
    def discontinue(route_id: str, body: Discontinued, author: Editor) -> dict:
        """Say that the route is discontinued, since when and why. It is kept, with its history."""
        with write.connection() as conn:
            routes.discontinue(conn, route_id, body.version, author, body.why, body.since)
            return routes.detail(conn, route_id)

    @app.delete(f"{V1}/{{route_id}}/discontinued")
    def take_up_again(route_id: str, version: int, author: Editor) -> dict:
        """The route is in use after all."""
        with write.connection() as conn:
            routes.take_up_again(conn, route_id, version, author)
            return routes.detail(conn, route_id)

    @app.delete(f"{V1}/{{route_id}}/sketch")
    def promote(route_id: str, version: int, author: Editor) -> dict:
        """Make a sketch (laid out roughly by a script) a route proper: shown as any route from then on."""
        with write.connection() as conn:
            routes.promote(conn, route_id, version, author)
            return routes.detail(conn, route_id)

    @app.put(f"{V1}/{{route_id}}/manual")
    def to_manual(route_id: str, body: Manual, author: Editor) -> dict:
        """Put the route on the manual list, saying what a person is to look at. Said again, that changes."""
        with write.connection() as conn:
            routes.to_manual(conn, route_id, body.version, author, body.why)
            return routes.detail(conn, route_id)

    @app.delete(f"{V1}/{{route_id}}/manual")
    def off_manual(route_id: str, version: int, author: Editor) -> dict:
        """Take the route off the manual list: it has been looked at, or is not to be."""
        with write.connection() as conn:
            routes.off_manual(conn, route_id, version, author)
            return routes.detail(conn, route_id)

    @app.get(f"{V1}/{{route_id}}/changes")
    def changes(route_id: str) -> list[dict]:
        """The changes to a route and its line that can be taken back, newest first."""
        with read.connection() as conn:
            return undo.of_route(conn, route_id)

    @app.post(f"{V1}/{{route_id}}/back")
    def put_back(route_id: str, body: Undo, author: Liner) -> dict:
        """Put the route back as it was before one of its changes: that change and every later one to it."""
        if body.txid is None:
            raise routes.Invalid(tx("say before which change"))
        with write.connection() as conn:
            return undo.back(conn, author, route_id, body.txid)

    @app.post(f"{V1}/{{route_id}}/unpublished")
    def unpublish(route_id: str, body: Unpublished, author: Editor) -> dict:
        """Say that the route is not to be published, and why. It is kept, and not handed on."""
        with write.connection() as conn:
            routes.unpublish(conn, route_id, body.version, author, body.why)
            return routes.detail(conn, route_id)

    @app.delete(f"{V1}/{{route_id}}/unpublished")
    def publish(route_id: str, version: int, author: Editor) -> dict:
        """The route is to be published after all."""
        with write.connection() as conn:
            routes.publish(conn, route_id, version, author)
            return routes.detail(conn, route_id)

    @app.post(f"{V1}/between", status_code=201)
    def lay_out(body: Way, author: Liner) -> dict:
        """Make a new route through the points."""
        with write.connection() as conn:
            return routes.detail(conn, routes.lay_out(conn, author, body.points, body.code or "",
                                                      body.name, body.reach_m, season=body.season))

    @app.post(f"{V1}/{{route_id}}/between")
    def lay_out_again(route_id: str, body: Way, author: Liner) -> dict:
        """Replace the route's stretches by the shortest way through the points."""
        if body.version is None:
            raise routes.Invalid(tx("say which version of the route this replaces"))
        with write.connection() as conn:
            routes.lay_out_again(conn, route_id, body.version, author, body.points, body.reach_m)
            return routes.detail(conn, route_id)

    @app.get(f"{V1}.geojson")
    def collection(edges: Annotated[str | None, Query(max_length=8000)] = None,
                   season: Season = seasons.SUMMER,
                   area: Annotated[str | None, Query(pattern="^[A-Za-z0-9_]{3}$")] = None) -> dict:
        """Every stretch used by one of your routes of the season, with its kind and whether it is marked.

        With `edges` (ids with commas between, at most 200), only those: what a page reads anew after a change.
        """
        wanted = None
        if edges is not None:
            wanted = []
            for one in edges.split(",")[:200]:
                try:
                    wanted.append(str(uuid.UUID(one.strip())))
                except ValueError:
                    continue
        with read.connection() as conn:
            return routes.collection(conn, wanted, season=season, area=area)

    @app.get(f"{V1}.version")
    def lines_version() -> dict:
        """A mark that changes whenever what the map shows of the routes may have: the front page asks for its tiles
        (`/api/v1/tiles/owned/…`) with it."""
        with read.connection() as conn:
            return {"v": routes.lines_version(conn)}

    @app.get("/api/v1/owned/bounds")
    def where_they_are(season: Season = seasons.SUMMER, area: Annotated[str | None, Query(pattern="^[A-Za-z]{3}$")] = None,
                       route: Annotated[str | None, Query(max_length=40)] = None) -> dict:
        """Where on the map an area's routes in use are, or one route: [west, south, east, north], or null."""
        with read.connection() as conn:
            return {"bbox": routes.bounds(conn, season=season, area=area, route=route)}

    @app.get(f"{V1}.marks")
    def marks(season: Season = seasons.SUMMER,
              area: Annotated[str | None, Query(pattern="^[A-Za-z0-9_]{3}$")] = None) -> dict[str, str]:
        """A mark per stretch on the map, or of an area's, that changes when anything the map says of it does."""
        with read.connection() as conn:
            return routes.marks(conn, season=season, area=area)

    @app.get(f"{V1}/{{route_id}}")
    def route(route_id: str) -> dict:
        with read.connection() as conn:
            return routes.detail(conn, route_id)

    @app.get(f"{V1}/{{route_id}}/gpx", response_class=Response)
    def route_gpx(route_id: str) -> Response:
        """The route as GPX, for a navigation app: its line as it is walked, with heights where they are known, and
        the places it passes as waypoints (`stiflyt2.domain.gpx`)."""
        with read.connection() as conn:
            made, name = gpx.route_gpx(conn, route_id)
        return Response(made, media_type="application/gpx+xml",
                        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-cache"})

    @app.get(f"{V1}/{{route_id}}/height")
    def how_high(route_id: str) -> dict:
        """The route's height profile, walked in the order of its stretches, and what it climbs.

        A stretch whose line is new or has been moved has no heights yet. They
        are asked of Kartverket's height service here, as far as a short wait
        allows; `waiting` says what is still left, and why.
        """
        with read.connection() as conn:
            routes.detail(conn, route_id)       # refuses a route that is not there
            todo = height.lacking(conn, route_id=route_id)
        waiting = None
        if todo:
            def store(got: dict) -> None:
                with write.connection() as conn:
                    height.keep(conn, got)

            with height.client(timeout_s=10.0) as http:
                went = height.fill(todo, store, http=http, points=HEIGHT_POINTS, tries=2)
            if went["left"]:
                waiting = {"stretches": went["left"], "why": went["stopped"]}
        with read.connection() as conn:
            return {**height.of_route(conn, route_id, samples=True), "waiting": waiting}

    @app.get(f"{V1}/{{route_id}}/facts")
    def facts(route_id: str) -> dict:
        """The route as it is walked, in facts: sections, places and junctions passed, climb, time, ground, names.

        What a description can be written from, and what it cannot tell (`not_known`).
        """
        with read.connection() as conn:
            return factsheet.of_route(conn, route_id)

    @app.exception_handler(utno.Unavailable)
    def utno_is_away(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=502)

    @app.get(f"{V1}/{{route_id}}/utno")
    def on_utno(route_id: str, address: Annotated[str | None, Query(max_length=300)] = None) -> dict:
        """What UT.no says about the route: read from the route's page there. Nothing is changed.

        `address` is the address of that page, or the number in it; left out,
        the page the route is known to have. `text` is UT.no's description as
        it would be taken: to take it, change the route's description to it
        and give `utno_id` with it.
        """
        with read.connection() as conn:
            route = routes.detail(conn, route_id)
        return utno_says(route, address)

    @app.post(V1, status_code=201)
    def make(body: Make, author: Liner) -> dict:
        """Make a route candidate yours, under a code of your choosing."""
        with write.connection() as conn:
            return routes.detail(conn, routes.make(conn, body.candidate_id, author, body.code))

    @app.patch(f"{V1}/{{route_id}}")
    def change(route_id: str, body: Change, author: Editor) -> dict:
        with write.connection() as conn:
            routes.update(conn, route_id, body.version, author, code=body.code, name=body.name,
                          code_provisional=body.code_provisional, maintainers=body.maintainers,
                          everywhere=body.everywhere, grading=body.grading, description=body.description,
                          description_back=body.description_back, utno_id=body.utno_id)
            return routes.detail(conn, route_id)

    @app.put(f"{V1}/{{route_id}}/onward")
    def lead_on(route_id: str, body: Onward, author: Editor) -> dict:
        """Say where the route leads on to past the place at one of its ends (over the border), and how far on:
        its signs say that, and the whole distance."""
        with write.connection() as conn:
            routes.lead_on(conn, route_id, body.version, author, body.place_id, body.to, body.metres)
            return routes.detail(conn, route_id)

    @app.delete(f"{V1}/{{route_id}}/onward")
    def lead_nowhere_on(route_id: str, version: int, author: Editor) -> dict:
        """The route leads nowhere on past its ends: its signs say where it ends."""
        with write.connection() as conn:
            routes.lead_on(conn, route_id, version, author, None)
            return routes.detail(conn, route_id)

    @app.patch(f"{V1}/{{route_id}}/legs/{{edge_id}}")
    def change_leg(route_id: str, edge_id: str, body: Leg, author: Editor) -> dict:
        """Say who maintains one stretch of the route, or (with none given) that the route's word holds."""
        with write.connection() as conn:
            routes.set_leg(conn, route_id, body.version, edge_id, author, body.maintainers)
            return routes.detail(conn, route_id)

    @app.post(f"{V1}/{{route_id}}/made-from")
    def made_from(route_id: str, body: MadeFrom, author: Editor) -> dict:
        """Say afterwards that the route is a candidate of Turrutebasen's: one laid out anew over the candidate's own
        stretches, not made from it. Its line is not changed. Dry (the default), it says how much of the candidate
        the route runs on, and whether it may."""
        with write.connection() as conn:
            told = routes.made_from(conn, route_id, body.version, body.candidate_id, author, dry_run=body.dry_run)
            if body.dry_run:
                conn.rollback()
                return told
            return {"told": told, "route": routes.detail(conn, route_id)}

    @app.post(f"{V1}/{{route_id}}/pieces", status_code=201)
    def add_piece(route_id: str, body: Piece, author: Liner) -> dict:
        """Add another candidate to the route, as a further piece of it."""
        with write.connection() as conn:
            routes.add_piece(conn, route_id, body.version, body.candidate_id, author)
            return routes.detail(conn, route_id)

    @app.post(f"{V1}/{{route_id}}/crossings", status_code=201)
    def add_crossing(route_id: str, body: Crossing, author: Liner) -> dict:
        """Join two points of the route over water, over a glacier, or by a short walk."""
        with write.connection() as conn:
            routes.add_crossing(conn, route_id, body.version, body.from_node, body.to_node,
                                body.kind, author)
            return routes.detail(conn, route_id)

    @app.delete(f"{V1}/{{route_id}}/legs/{{edge_id}}")
    def remove_leg(route_id: str, edge_id: str, version: int, author: Liner) -> dict:
        with write.connection() as conn:
            routes.remove_leg(conn, route_id, version, edge_id, author)
            return routes.detail(conn, route_id)

    @app.delete(f"{V1}/{{route_id}}", status_code=204)
    def retire(route_id: str, author: Liner, why: Annotated[str | None, Query(max_length=400)] = None) -> Response:
        """Withdraw the route. Its candidates go back to being candidates. Said why, Kartverket is asked to take
        its number off wherever it is."""
        with write.connection() as conn:
            routes.retire(conn, route_id, author, why)
        return Response(status_code=204)
