"""The assistants' tools for the routes and the places: looking, changing, taking back one's own latest change,
and telling what could not be done. Each calls the same domain functions as the map does.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import Field

from stiflyt2 import feedback, refusals, seasons
from stiflyt2.api import auth
from stiflyt2.api.mcp import (
    UUID,
    Area,
    Args,
    Call,
    DryRun,
    Lat,
    Lon,
    Point,
    RouteRef,
    Season,
    Stretch,
    _route_id,
    tool,
)
from stiflyt2.domain import (
    corrections,
    factsheet,
    identity,
    lookup,
    places,
    proposals,
    report,
    routes,
    undo,
)
from stiflyt2.index import query


def _lean(value, lines: bool = False):
    """A result without what an assistant cannot read: lines of hundreds of points, and ids of every junction."""
    drop = () if lines else ("geometry", "was_geometry", "nodes", "bbox")
    if isinstance(value, dict):
        return {k: _lean(v, lines) for k, v in value.items() if k not in drop}
    if isinstance(value, list | tuple):
        return [_lean(v, lines) for v in value]
    return value


def _stretches(conn, route_id: str) -> list[dict]:
    """The stretches of a route in walking order: what an assistant needs to point at one."""
    with conn.cursor() as cur:
        return [dict(zip(("stretch", "kind", "marked", "signed", "origin", "length_m", "from", "to", "also_on"), row,
                         strict=True))
                for row in cur.execute("""
            SELECT e.id::text, r.kind, r.marked, r.signed, r.origin, round(ST_Length(r.geom))::int,
                   ARRAY[round(ST_X(a.p)::numeric, 5), round(ST_Y(a.p)::numeric, 5)]::float8[],
                   ARRAY[round(ST_X(b.p)::numeric, 5), round(ST_Y(b.p)::numeric, 5)]::float8[],
                   (SELECT coalesce(array_agg(y.code ORDER BY y.code), '{}') FROM core.route_leg o
                    JOIN core.route y ON y.id = o.route_id AND y.status = 'active'
                    WHERE o.edge_id = e.id AND o.route_id <> l.route_id)
            FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
            JOIN core.edge_revision r ON r.id = e.current_revision_id,
                 LATERAL (SELECT ST_Transform(CASE WHEN l.reversed THEN ST_EndPoint(r.geom) ELSE ST_StartPoint(r.geom) END, 4326) AS p) a,
                 LATERAL (SELECT ST_Transform(CASE WHEN l.reversed THEN ST_StartPoint(r.geom) ELSE ST_EndPoint(r.geom) END, 4326) AS p) b
            WHERE l.route_id = %s ORDER BY l.seq""", (route_id,))]


def _told(conn, route_id: str) -> dict:
    """A route in brief, as the answer to a change."""
    r = routes.detail(conn, route_id)
    return {"route": r["code"], "id": r["id"], "shape": r["shape"], "length": r["length"],
            "name": r["name"] or r["generated_name"], "done": r["reviewed"], "manual": r["manual"],
            "ends": [{"junction": e["id"], "place": e["place"], "lon": e["lon"], "lat": e["lat"]} for e in r["ends"]],
            "round_trip_from": r["round_trip"] and r["round_trip"]["place"]}


# ---- Looking ----

class Find(Args):
    text: str = Field(min_length=1, max_length=80, description="A code, a route name or a place name, also an "
                                                               "earlier one. Part of a name will do.")


@tool("Find a route or a place")
def find(c: Call, a: Find) -> dict:
    """Find routes and places by what they are or were called: routes of ours (also by an earlier code or
    name), routes in Turrutebasen that are not ours yet, and place names (Stedsnavn) with their position.
    Start here when the person names something."""
    return {"ours": identity.lookup(c.conn, a.text),
            "turrutebasen": [{k: r.get(k) for k in ("label", "name", "maintainer", "length_km", "shape")}
                             for r in query.search_routes(c.conn, a.text, limit=12)],
            "place_names": [{k: p.get(k) for k in ("name", "type", "municipality", "lon", "lat")}
                            for p in query.search_places(c.conn, a.text, limit=8)]}


class OneRoute(Args):
    route: RouteRef
    with_line: bool = Field(False, description="Also give its line as coordinates. Long: ask only when needed.")


@tool("One route of ours")
def route(c: Call, a: OneRoute) -> dict:
    """Everything about one route of ours: its shape and lengths, what it climbs (`height`: metres up and down
    walked from its first end, lowest and highest), its ends and the places there, who maintains
    it, whether it is done, discontinued or not published, its latest history, and its stretches in walking
    order with their ids (for `send_via`, `take_stretch_out`, `set_stretch`, `divide_stretch`)."""
    rid = _route_id(c.conn, a.route)
    found = routes.detail(c.conn, rid)
    found["history"] = found["history"][:10]
    found["stretches"] = _stretches(c.conn, rid)
    return _lean(found, a.with_line)


class Areas(Args):
    maintainer: str | None = Field(None, max_length=120, description="Only the ground this maintainer looks after, "
                                                                     "e.g. 'DNT | DNT Oslo og omegn'")
    season: Season = seasons.SUMMER


@tool("Every area side by side")
def areas(c: Call, a: Areas) -> dict:
    """Every area side by side: kilometres of ground its routes cover and how much of it is marked, a stretch
    that routes share counted once. For Turrutebasen as it is and for what is ours. Use for 'how many km of
    marked route'."""
    return report.areas(c.conn, a.maintainer, season=a.season)


class OneArea(Args):
    area: Area
    season: Season = seasons.SUMMER


@tool("Where an area stands")
def area(c: Call, a: OneArea) -> dict:
    """Where one area stands: how many routes are ours and done, lengths, who maintains what, the network, and
    the to-do list (what is asked of which route), with every route of the area and its status."""
    found = report.report(c.conn, a.area, season=a.season)
    for heavy in ("yours", "accepted", "map_data"):
        found.pop(heavy, None)
    found["all"] = [{k: r.get(k) for k in ("code", "kind", "name", "km", "done", "withdrawn", "discontinued",
                                           "unpublished", "problems") if r.get(k) not in (None, False, [])}
                    for r in found["all"]]
    return _lean(found)


@tool("The odd things of an area")
def checks(c: Call, a: OneArea) -> dict:
    """What looks odd in an area and is otherwise only seen on a map: two numbers on one line, a route of a
    few metres, a number that looks misspelt, a maintainer that is none, a line that goes out and the same way
    back, ice not said to be ice. Each is a place to look, not an error."""
    return lookup.checks(c.conn, a.area, season=a.season)


@tool("Repairs proposed for an area", writes=True)
def proposed(c: Call, a: OneArea) -> list:
    """Repairs simple enough to approve one by one: a short extra end, pieces lying close, a place where a
    route ends at something with a name. Each has an `action` to give to `approve_proposal`."""
    return _lean(proposals.proposals(c.conn, a.area, season=a.season))


class Numbered(Args):
    code: str = Field(min_length=1, max_length=40, description="A route number as Turrutebasen has it, e.g. jot48")


@tool("What Turrutebasen has under a number")
def turrutebasen(c: Call, a: Numbered) -> dict:
    """Everything in Kartverket's Turrutebasen that carries a route number: its candidates, and each segment
    with its id, length, every number on it, what it follows, marked or not, who maintains it, the name it lies
    by, and which routes of ours run over it. Use to see what a route was made from, or why two routes overlap."""
    return lookup.turrutebasen(c.conn, a.code)


class Here(Args):
    lon: Lon
    lat: Lat
    radius_m: float = Field(200, gt=0, le=lookup.HERE_MAX_M)
    season: seasons.Season | None = Field(None, description="Only what is ours of this season; left out, all of it, "
                                                            "each stretch saying its season")


@tool("What lies around a point")
def what_is_here(c: Call, a: Here) -> dict:
    """What lies around a point, nearest first: place names, mapped paths and roads, Turrutebasen segments,
    stretches and junctions of ours with the routes on them, and places."""
    return lookup.here(c.conn, a.lon, a.lat, a.radius_m, season=a.season)


class Way(Args):
    points: list[Point] = Field(min_length=2, max_length=20, description="[lon, lat] of each point, in order")
    route: RouteRef | None = Field(None, description="A route of ours to hold the way against")
    with_line: bool = False


@tool("The mapped way between points")
def mapped_way(c: Call, a: Way) -> dict:
    """The shortest way over mapped paths and roads through some points, making nothing: its length, how much
    is path and how much road, and how much of it a named route of ours already follows. Use to see whether a
    path exists where a route should go."""
    rid = _route_id(c.conn, a.route) if a.route else None
    return _lean(lookup.mapped_way(c.conn, a.points, rid), a.with_line)


class Two(Args):
    a: RouteRef
    b: RouteRef


@tool("What two routes share")
def shared_line(c: Call, a: Two) -> dict:
    """How far two routes of ours run over the same stretches, and how far each goes alone."""
    return lookup.shared(c.conn, _route_id(c.conn, a.a), _route_id(c.conn, a.b))


class Points(Args):
    points: list[Point] = Field(min_length=2, max_length=50, description="[lon, lat] of each point, in order")
    reach_m: float | None = Field(None, ge=1, le=500, description="How near a junction a point must lie to mean it")
    season: seasons.Season = Field(seasons.SUMMER, description="summer, or winter: a winter route's way is found "
                                   "over the winter's stretches and Turrutebasen's winter routes only")


@tool("What a route laid through points would be", writes=True)
def plan_way(c: Call, a: Points) -> dict:
    """What a route laid out through the points would be, as `lay_out` and `lay_out_again` would lay it: over
    our stretches and Turrutebasen's segments where they lead, along mapped paths and roads where they do not,
    and straight where nothing is mapped. Says how much of each. Makes nothing."""
    return _lean(routes.plan(c.conn, a.points, a.reach_m, season=a.season))


class RouteOnly(Args):
    route: RouteRef


@tool("What Kartverket is asked")
def corrections_for(c: Call, a: OneArea) -> list:
    """What our changes mean for Turrutebasen, per segment, in an area: what Kartverket is to be asked. The
    summer's routes against its foot routes (fotrute), the winter's against its ski trails (skiloype)."""
    return [{k: x[k] for k in ("change", "layer", "lokalid", "rutenummer", "text")}
            for x in corrections.corrections(c.conn, a.area, season=a.season)]


@tool("A route as it is walked, in facts")
def route_facts(c: Call, a: RouteOnly) -> dict:
    """What a description of a route can be written from: the route cut into sections where something changes
    (a place, a junction with another route, path to road or glacier, the marking), each with its length, what
    it climbs, minutes each way (Naismith's rule), the ground under it and its steepest part; the points passed
    in order (places, junctions and which routes join, leave or meet there, water under the line with the
    bridge or ford if one is known, info points, highest and lowest point); the steep parts; and the names
    along it from Stedsnavn, with the side they lie on as it is walked. `whole.there` and `whole.back` give
    time and the grading that length and climb alone make it (G, B, R, S), for each way.

    When you write a description from this: write only what the facts say, in Norwegian, as it is walked from
    `route.from`; do not make up what `not_known` lists (what the path is like underfoot, exposure, fords,
    bridges the data lacks), ask the person about it instead. Show the person the text as a draft, and set it
    with `describe_route` only when they have said it is right.

    `in_the_book`, where there is one, is what «Til fots i Norge» said of the route (edition, page, heading, time,
    text), read from a scan of the book: it may be misread or out of date. You may draw on it for what the path is
    like, saying that it comes from the book, and where it and the facts disagree, say so. Where more editions are
    kept, `in_the_books` is what each said, the earliest first; with the feature `books`, `book_page` reads a page
    whole (the text here is cut, and often goes on to the next page)."""
    return factsheet.of_route(c.conn, _route_id(c.conn, a.route))


class OnUtno(Args):
    route: RouteRef
    address: str | None = Field(None, max_length=300, description="The address of the route's page on UT.no, like "
                                "https://ut.no/rutebeskrivelse/13394424, or the number in it. Needed the first "
                                "time; after that the route remembers it. Ask the person for it: it cannot be "
                                "searched for from here")


@tool("What UT.no says about a route")
def on_utno(c: Call, a: OnUtno) -> dict:
    """What UT.no's page for a route says: its code and name there, the places at its ends, the description for
    each direction, grading and length. Nothing is changed. `text` is the description as it would be taken, and
    `same_code` whether UT.no has the route under a code of ours: if not, make sure with the person that it is
    the same route. `this_way` and `other_way` are UT.no's two descriptions as this route is walked and back
    (`ways_sure`: the names of the ends said which is which). To take them: `describe_route` with `description`
    and `description_back` set to them (or what the person makes of them) and `utno_id` to `number`. One page is
    read per call; do not go through routes with it."""
    from stiflyt2.api.owned_routes import utno_says

    return utno_says(routes.detail(c.conn, _route_id(c.conn, a.route)), a.address)


@tool("The changes to a route that can be taken back")
def changes(c: Call, a: RouteOnly) -> list:
    """The changes to a route and its line that can be taken back, newest first, each with its `txid` for
    `put_back`, who made it, and what stands in the way if anything."""
    return undo.of_route(c.conn, _route_id(c.conn, a.route))


# ---- Changing ----

class Make(Args):
    turrutebasen: str = Field(min_length=1, max_length=40, description="The label of a candidate in Turrutebasen "
                                                                       "(from `find` or `turrutebasen`), e.g. ron2, "
                                                                       "jot91/1, or a winter route such as jot11v")


@tool("Take a route in from Turrutebasen", changes=True, lines=True)
def make_yours(c: Call, a: Make) -> dict:
    """Make a route in Turrutebasen ours, as it is there. It is then not done: a person looks at it. A label
    with a v after the number (jot11v) is one of DNT's winter routes: it is made a winter route, of stretches of
    its own, which no summer route shares."""
    label = a.turrutebasen.strip()
    table = seasons.CANDIDATES[seasons.of_code(label.split("/")[0])].route
    found = c.conn.execute(f"SELECT id FROM source_index.{table} WHERE lower(label) = lower(%s)", (label,)).fetchone()
    if not found:
        raise refusals.NotFound(f"Turrutebasen has no candidate labelled {a.turrutebasen}")
    return _told(c.conn, routes.make(c.conn, found[0], c.author))


class MadeFrom(Args):
    route: RouteRef
    turrutebasen: str = Field(min_length=1, max_length=40, description="The label of the candidate in Turrutebasen "
                                                                       "(from `find` or `turrutebasen`), e.g. nor5")
    dry_run: DryRun = True


@tool("Say a route is made from a candidate in Turrutebasen", changes=True)
def made_from(c: Call, a: MadeFrom) -> dict:
    """Say afterwards that a route of ours is Turrutebasen's route of that label: one laid out anew (`lay_out`) over
    the candidate's own stretches, with or without its number, that was not made from it. Its line is not changed:
    it is linked as a route made from the candidate is, so that the candidate is no longer listed as not ours,
    Kartverket is asked to change the route it has rather than to make a new one with that number, and who
    maintains it and its grading are taken from Turrutebasen where the route says nothing. Dry, it says how much of
    the candidate the route runs on (`held_m` of `of_m`). Refused where that is half or less, where the candidate
    is another route's, or of the other season. `undo_last` takes it back."""
    rid = _route_id(c.conn, a.route)
    label = a.turrutebasen.strip()
    table = seasons.CANDIDATES[seasons.of_code(label.split("/")[0])].route
    found = c.conn.execute(f"SELECT id FROM source_index.{table} WHERE lower(label) = lower(%s)", (label,)).fetchone()
    if not found:
        raise refusals.NotFound(f"Turrutebasen has no candidate labelled {a.turrutebasen}")
    told = routes.made_from(c.conn, rid, routes.detail(c.conn, rid)["version"], found[0], c.author, dry_run=a.dry_run)
    return told if a.dry_run else {"told": told, **_told(c.conn, rid)}


class MoveEnd(Args):
    route: RouteRef
    end: str = Field(pattern=UUID.pattern, description="The junction id of the end to move, from `route` (ends)")
    lon: Lon
    lat: Lat
    dry_run: DryRun = True


@tool("Move an end of a route", changes=True, lines=True)
def move_end(c: Call, a: MoveEnd) -> dict:
    """Move one end of a route to another spot. It follows our stretches and Turrutebasen's segments there, or
    the mapped paths and roads where none leads (new stretches). Dropped on the route itself it is cut back;
    dropped on its own other end it becomes a round trip. No line is moved and no other route is changed. Dry, it
    says how long the route becomes (`length_m`) and how much longer that is in metres (`longer_m`); `added` and
    `dropped` count stretches."""
    rid = _route_id(c.conn, a.route)
    told = routes.move_end(c.conn, rid, routes.detail(c.conn, rid)["version"], c.author, a.end, a.lon, a.lat,
                           dry_run=a.dry_run)
    return _lean(told) if a.dry_run else {"told": _lean(told), **_told(c.conn, rid)}


class Via(Args):
    route: RouteRef
    stretch: Stretch
    lon: Lon
    lat: Lat
    dry_run: DryRun = True


@tool("Send a route another way", changes=True, lines=True)
def send_via(c: Call, a: Via) -> dict:
    """Send a route by way of another spot: the stretch named gives way to the way round by the spot. Over our
    stretches and Turrutebasen's where they lead, else along mapped paths and roads. No line is moved."""
    rid = _route_id(c.conn, a.route)
    told = routes.send_via(c.conn, rid, routes.detail(c.conn, rid)["version"], c.author, a.stretch, a.lon, a.lat,
                           dry_run=a.dry_run)
    return _lean(told) if a.dry_run else {"told": _lean(told), **_told(c.conn, rid)}


class LayOut(Args):
    points: list[Point] = Field(min_length=2, max_length=50, description="[lon, lat] of each point, in order")
    code: str = Field(min_length=1, max_length=40, description="The code of the new route: a winter route's is the "
                                                              "summer route's with a v after it (jot11v)")
    name: str | None = Field(None, max_length=160)
    reach_m: float | None = Field(None, ge=1, le=500)


@tool("Make a new route through points", changes=True, lines=True)
def lay_out(c: Call, a: LayOut) -> dict:
    """Make a new route of ours through the points. Look at it with `plan_way` first (with the same season): this
    has no dry run. Its code says its season."""
    return _told(c.conn, routes.lay_out(c.conn, c.author, a.points, a.code, a.name, a.reach_m))


class LayAgain(Args):
    route: RouteRef
    points: list[Point] = Field(min_length=2, max_length=50, description="[lon, lat] of each point, in order")
    reach_m: float | None = Field(None, ge=1, le=500)


@tool("Lay a route out again through points", changes=True, lines=True)
def lay_out_again(c: Call, a: LayAgain) -> dict:
    """Replace the stretches of a route by the way through the points. It stays the same route. Look at it
    with `plan_way` first: this has no dry run. A point with no stretch and nothing mapped under it is the
    point itself, reached straight (a stretch of kind off_trail, to be said what it is with `set_stretch`)."""
    rid = _route_id(c.conn, a.route)
    routes.lay_out_again(c.conn, rid, routes.detail(c.conn, rid)["version"], c.author, a.points, a.reach_m)
    return _told(c.conn, rid)


class StretchOf(Args):
    route: RouteRef
    stretch: Stretch


@tool("Take a stretch out of a route", changes=True, lines=True)
def take_stretch_out(c: Call, a: StretchOf) -> dict:
    """Take a stretch out of a route. The stretch stays for other routes. Out of the middle it leaves the route
    in two pieces; out of a round trip it opens it."""
    rid = _route_id(c.conn, a.route)
    routes.remove_leg(c.conn, rid, routes.detail(c.conn, rid)["version"], a.stretch, c.author)
    return _told(c.conn, rid)


class SetStretch(Args):
    stretch: Stretch
    kind: Literal["trail", "tractor_road", "road", "glacier", "water", "off_trail", "connector", "other"] | None = None
    marked: bool | None = None
    signed: bool | None = None


@tool("Say what a stretch is", changes=True)
def set_stretch(c: Call, a: SetStretch) -> dict:
    """Say what a stretch is (path, road, glacier, water, bare ground with no path) and whether it is marked
    and signed. It holds for every route on the stretch. A glacier is signed and never marked."""
    facts = a.model_dump(exclude={"stretch"}, exclude_none=True)
    if not facts:
        raise refusals.Invalid("say what to change: kind, marked or signed")
    routes.set_stretch(c.conn, a.stretch, c.author, **facts)
    return {"stretch": a.stretch, **facts}


class Divide(Args):
    stretch: Stretch
    lon: Lon
    lat: Lat


@tool("Divide a stretch in two", changes=True, lines=True)
def divide_stretch(c: Call, a: Divide) -> dict:
    """Divide a stretch at the spot on it nearest a point, so that its parts can be said to be different
    things, or a route can end there. Every route on it then uses both parts."""
    return {"junction": routes.split(c.conn, a.stretch, c.author, a.lon, a.lat)}


class Describe(Args):
    route: RouteRef
    code: str | None = Field(None, max_length=40)
    name: str | None = Field(None, max_length=160)
    maintainers: list[Annotated[str, Field(max_length=120)]] | None = Field(None, max_length=10)
    everywhere: bool = Field(False, description="With maintainers: also on the stretches that say otherwise")
    grading: Literal["", "G", "B", "R", "S", "I"] | None = None
    description: str | None = Field(None, max_length=12000, description="The route described the way it is walked, "
                                    "from its first end to its last (`route_facts` says which end that is)")
    description_back: str | None = Field(None, max_length=12000, description="The route described the other way, "
                                         "from its last end to its first")
    utno_id: int | None = Field(None, ge=0, le=10**12, description="The number of the route's page on UT.no; "
                                "0: it has none. Given with a description: the description was taken from there")


@tool("Change what is said about a route", changes=True)
def describe_route(c: Call, a: Describe) -> dict:
    """Change a route's code, name, who maintains it, its grading, its description in words (each way), or which
    page on UT.no is this route's."""
    rid = _route_id(c.conn, a.route)
    said = a.model_dump(exclude={"route", "everywhere"}, exclude_none=True)
    if not said:
        raise refusals.Invalid("say what to change")
    routes.update(c.conn, rid, routes.detail(c.conn, rid)["version"], c.author, everywhere=a.everywhere, **said)
    return _told(c.conn, rid)


class OnMapped(Args):
    route: RouteRef
    dry_run: DryRun = True


@tool("Lay a route on the mapped paths beside it", changes=True, lines=True)
def lay_on_mapped(c: Call, a: OnMapped) -> dict:
    """Lay a route on the mapped paths and roads wherever one runs beside it (within 25 m), and between two such
    parts (or one such part and a junction that lies by a mapped line) where the mapped way between them is
    about as long as the line there and keeps within 250 m of it (`between_m`: a zig-zag drawn with a few
    corners, a shore cut straight); elsewhere its line stays. Dry, it says how much runs beside a mapped line
    and what the route would become. This moves lines, so every route on those stretches moves too."""
    rid = _route_id(c.conn, a.route)
    return _lean(routes.compare_with_mapped(c.conn, rid, c.author, routes.detail(c.conn, rid)["version"],
                                            dry_run=a.dry_run))


class State(Args):
    route: RouteRef
    state: Literal["done", "not done", "discontinued", "in use", "not published", "published", "withdrawn"]
    why: str | None = Field(None, max_length=400, description="For discontinued and not published: the reason. For "
                            "withdrawn, if given: Kartverket is then asked to take the number off wherever it is")
    since: date | None = Field(None, description="For discontinued: since when (today if left out)")
    the_person_said_so: bool = Field(False, description="True only when the person has said this in the conversation")


@tool("Say that a route is done, discontinued, not published or withdrawn", changes=True)
def set_state(c: Call, a: State) -> dict:
    """Say where a route stands. Done: a person has looked and it is right. Discontinued: given up in the
    terrain, kept for its history. Not published: kept, and not shown to the public. Withdrawn: no route of
    ours. Each has its opposite (not done, in use, published). Only on the person's word."""
    if not a.the_person_said_so:
        raise refusals.Invalid(f"a route is said to be {a.state} by a person, not by an assistant: ask them, and "
                             "say so with the_person_said_so")
    rid = _route_id(c.conn, a.route)
    now = routes.detail(c.conn, rid)
    version, code = now["version"], now["code"]
    if a.state == "withdrawn":
        if not c.person.lines:
            raise refusals.Invalid(auth.LINES_REFUSED)
        routes.retire(c.conn, rid, c.author, a.why)
        return {"route": code, "withdrawn": True}
    if a.state in ("done", "not done"):
        routes.review(c.conn, rid, version, c.author, done=a.state == "done")
    elif a.state == "discontinued":
        routes.discontinue(c.conn, rid, version, c.author, a.why or "", a.since)
    elif a.state == "in use":
        routes.take_up_again(c.conn, rid, version, c.author)
    elif a.state == "not published":
        routes.unpublish(c.conn, rid, version, c.author, a.why or "")
    else:
        routes.publish(c.conn, rid, version, c.author)
    told = routes.detail(c.conn, rid)
    return {**_told(c.conn, rid), "discontinued": told["discontinued"], "not_published": told["unpublished"]}


class Manual(Args):
    route: RouteRef
    why: str | None = Field(None, max_length=600, description="What a person is to look at, in a sentence or two "
                            "(the book names another hut; it stops 4 km short of the hut and no path leads there). "
                            "Left out: the route is taken off the manual list")


@tool("Put a route on the manual list, or take it off", changes=True)
def manual(c: Call, a: Manual) -> dict:
    """The manual list is what a person is to look at in a route: what you could not settle, or should not settle
    without them. The maps draw those routes apart until a person says the route is done (which takes it off) or
    the mark is taken away. Put a route there when you leave it unsettled, saying what is to be looked at."""
    rid = _route_id(c.conn, a.route)
    version = routes.detail(c.conn, rid)["version"]
    if a.why:
        routes.to_manual(c.conn, rid, version, c.author, a.why)
    else:
        routes.off_manual(c.conn, rid, version, c.author)
    return _told(c.conn, rid)


class Approve(Args):
    action: dict = Field(description="The `action` of one proposal, exactly as `proposed` gave it")


@tool("Carry out one proposed repair", changes=True, lines=True)
def approve_proposal(c: Call, a: Approve) -> dict:
    """Carry out one proposal from `proposed`, as the person who approved it."""
    return {"route": proposals.approve(c.conn, c.author, a.action)}


class Place(Args):
    junction: str = Field(pattern=UUID.pattern, description="The junction, e.g. an end of a route from `route`")
    name: str | None = Field(None, max_length=120, description="Left out: named after what lies there, if anything")


@tool("Make a place where a route ends", changes=True)
def make_place(c: Call, a: Place) -> dict:
    """Make a place at a junction, with that junction as its arrival point. A route is named after the places
    at its ends."""
    return _lean(places.detail(c.conn, places.at_node(c.conn, a.junction, c.author, a.name)))


class Undo(Args):
    dry_run: DryRun = True


@tool("Take back your own latest change", changes=True)
def undo_last(c: Call, a: Undo) -> dict:
    """Take back the latest change made through an assistant in this person's name. Not what the person did in
    the map, and not what others did. Dry, it says what it would take back."""
    mine = undo.whose(c.author)
    if a.dry_run:
        return {"would_take_back": undo.last(c.conn, mine)}
    return undo.undo(c.conn, c.author)


@tool("Bring back what you took back last", changes=True)
def redo_last(c: Call, a: Undo) -> dict:
    """Bring back the change that was taken back last through an assistant in this person's name, as long as
    nothing has been changed through an assistant since. Several taken back in a row come back in the order
    they were made. Dry, it says what it would bring back."""
    mine = undo.whose(c.author)
    if a.dry_run:
        return {"would_bring_back": undo.undone_last(c.conn, mine)}
    return undo.redo(c.conn, c.author)


class Back(Args):
    route: RouteRef
    txid: int = Field(description="From `changes`: that change and every later change to the route are taken back")


@tool("Put a route back as it was", changes=True, lines=True)
def put_back(c: Call, a: Back) -> dict:
    """Put a route back as it was before one of its changes, whoever made them: that change and every later
    one to the route and its line. What was done to other routes in between stays. Look at `changes` first."""
    return undo.back(c.conn, c.author, _route_id(c.conn, a.route), a.txid)


class Gap(Args):
    wanted: str = Field(min_length=1, max_length=2000, description="What the person wanted, in their words")
    tried: str | None = Field(None, max_length=2000, description="What you tried")
    why_not: str | None = Field(None, max_length=2000, description="Why it could not be done, or what looked wrong")
    route: RouteRef | None = None


@tool("Report what could not be done", changes=True)
def report_gap(c: Call, a: Gap) -> dict:
    """Tell whoever looks after the tool that something could not be done, had to be gone round, or looks
    wrong. Call it whenever that happens, with the person's own words."""
    about = None
    if a.route:
        try:
            about = ("route", _route_id(c.conn, a.route))
        except refusals.NotFound:
            about = None
    return {"kept_as": feedback.record(
        c.conn, "reported", "mcp", "report_gap", a.wanted, who=str(c.author), about=about,
        arguments={k: v for k, v in (("tried", a.tried), ("why_not", a.why_not)) if v})}
