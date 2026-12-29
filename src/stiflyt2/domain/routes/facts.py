"""What is said of a route: its code, name, grading and the rest, where it leads on to, its twin of the other
season, what the books say of it; a route withdrawn; where it runs twice between two junctions, and its twigs.
"""
from __future__ import annotations

import json

from stiflyt2 import seasons
from stiflyt2.domain import identity, numbers
from stiflyt2.domain.routes.common import _LEN, _event, _graph, _route, _touch, season_of
from stiflyt2.refusals import Conflict, Invalid, NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

GRADINGS = ("G", "B", "R", "S", "I")     # green, blue, red, black, not graded: as Turrutebasen has them


def named_after(shape: str, places: list[str | None]) -> str | None:
    """What a route with no name of its own is called: the places at its two ends, when it is one line between two."""
    return " – ".join(places) if shape == "line" and all(places) and places[0] != places[1] else None


def twin(conn, route_id: str) -> dict | None:
    """The route of the other season that goes with this one, by its code (jot11v with jot11), if there is one in
    use: its id, code and season, and the places at its ends."""
    me = conn.execute("SELECT code FROM core.route WHERE id = %s", (route_id,)).fetchone()
    if not me:
        raise NotFound(tx("no such route"))
    found = _rows(conn, """SELECT id::text, code, season FROM core.route
                           WHERE status = 'active' AND lower(code) = lower(%(code)s) AND id <> %(id)s""",
                  {"code": seasons.twin(me[0]), "id": route_id})
    if not found:
        return None
    return {**found[0], "places": ends_named(conn, found[0]["id"])}


def ends_named(conn, route_id: str) -> list[str | None]:
    """The places at a route's ends, as named (None where an end is at no place), in walking order."""
    graph = _graph(conn, route_id)
    place = dict(conn.execute("""
        SELECT n.id::text, p.name FROM core.node n
        JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
        WHERE n.id = ANY(%s::uuid[])""", (graph["ends"],)).fetchall())
    return [place.get(n) for n in graph["ends"]]


def name_from_ends(conn, route_id: str) -> str | None:
    """The name a route gets from the places at its ends, worked out without the rest of what is said of it."""
    return named_after(_graph(conn, route_id)["shape"], ends_named(conn, route_id))


def called(conn, route_ids: list[str]) -> dict[str, str | None]:
    """What each of some routes is called: the name it was given, else the one its end places give."""
    found = {}
    for route_id, name in conn.execute("SELECT id::text, name FROM core.route WHERE id = ANY(%s::uuid[]) "
                                       "AND status = 'active'", (route_ids,)).fetchall():
        found[route_id] = name or name_from_ends(conn, route_id)
    return found


def grading_of(route: dict) -> tuple[str | None, str | None]:
    """The grading of a route and where it is from: set (by a person, or taken from Turrutebasen), or worked
    out from its length and climb where none is set. "Not graded" (I) is nobody having set one."""
    if route["grading"] and route["grading"] != "I":
        return route["grading"], "set"
    if route["grading_by_numbers"]:
        return route["grading_by_numbers"], "length and climb"
    return route["grading"], "set" if route["grading"] else None


def update(conn, route_id: str, version: int, author: str, *, code: str | None = None,
           name: str | None = None, code_provisional: bool | None = None,
           maintainers: list[str] | None = None, everywhere: bool = False,
           grading: str | None = None, description: str | None = None, description_back: str | None = None,
           utno_id: int | None = None) -> None:
    """Change what is said about the route as a whole: code, name, who maintains it, grading, description.

    `description` describes the route the way it is walked (from its first end to its last), `description_back`
    the other way.

    An empty name goes back to naming the route after the places at its ends.
    Who maintains it holds for every stretch that does not say otherwise; with
    everywhere, the stretches that do say otherwise are brought into line too.
    An empty grading means none is given. `utno_id` is the number of the
    route's page on UT.no, 0 to say it has none; a description given together
    with it is recorded as taken from there.
    """
    route = _route(conn, route_id, version)
    if utno_id is not None and (utno_id or None) != route["utno_id"]:
        conn.execute("UPDATE core.route SET utno_id = %s WHERE id = %s", (utno_id or None, route_id))
        _event(conn, author, "route.on_utno", route_id, {"from": route["utno_id"], "to": utno_id or None})
    if maintainers is not None:
        to = sorted({m.strip() for m in maintainers if m.strip()})
        cleared = conn.execute("""UPDATE core.route_leg SET maintainers = NULL
                                  WHERE route_id = %s AND maintainers IS NOT NULL
                                    AND (%s OR maintainers = %s)""",
                               (route_id, everywhere, to)).rowcount
        if to != sorted(route["maintainers"]) or cleared:
            conn.execute("UPDATE core.route SET maintainers = %s WHERE id = %s", (to, route_id))
            _event(conn, author, "route.maintainers_changed", route_id,
                   {"from": sorted(route["maintainers"]), "to": to, "exceptions_dropped": cleared})
    if grading is not None and (grading or None) != route["grading"]:
        if grading and grading not in GRADINGS:
            raise Invalid(tx("a grading is one of {0}", ', '.join(GRADINGS)))
        conn.execute("UPDATE core.route SET grading = %s WHERE id = %s", (grading or None, route_id))
        _event(conn, author, "route.grading_changed", route_id,
               {"from": route["grading"], "to": grading or None})
    if description is not None and (description.strip() or None) != route["description"]:
        conn.execute("UPDATE core.route SET description = %s WHERE id = %s", (description.strip() or None, route_id))
        _event(conn, author, "route.described", route_id,
               {"from": route["description"], "to": description.strip() or None,
                **({"taken_from": "ut.no"} if utno_id else {})})
    if description_back is not None and (description_back.strip() or None) != route["description_back"]:
        conn.execute("UPDATE core.route SET description_back = %s WHERE id = %s", (description_back.strip() or None, route_id))
        _event(conn, author, "route.described", route_id,
               {"way": "back", "from": route["description_back"], "to": description_back.strip() or None,
                **({"taken_from": "ut.no"} if utno_id else {})})
    if code is not None and code.strip() != route["code"]:
        code = code.strip()
        if not code:
            raise Invalid(tx("a route needs a code"))
        season = season_of(conn, route_id)
        unfit = seasons.code_fits(code.split("/")[0], season)
        if unfit:
            raise Invalid(unfit)
        # A summer route's winter route has its number: it follows (jot11 to jot12, and jot11v to jot12v).
        follows = twin(conn, route_id) if season == seasons.SUMMER else None
        if follows and seasons.twin(code) == follows["code"]:
            follows = None      # a piece of the same number: the winter route has its number already
        for wanted, owner in ((code, route_id), *(((seasons.twin(code), follows["id"]),) if follows else ())):
            if conn.execute(
                    """SELECT 1 FROM core.route WHERE lower(code) = lower(%s) AND status = 'active'
                       AND id <> %s""", (wanted, owner)).fetchone():
                raise Conflict(tx("the code {0} is already used by another of your routes: {1} would follow {2} to it",
                                  wanted, follows["code"], code) if owner != route_id else
                               tx("the code {0} is already used by another of your routes", wanted))
            numbers.check(conn, wanted, route_id=owner)
        conn.execute("UPDATE core.route SET code = %s, code_provisional = %s WHERE id = %s",
                     (code, "/" in code, route_id))
        numbers.use(conn, code, route_id, author)
        identity.remember(conn, "route", route_id, "code", route["code"])
        _event(conn, author, "route.code_changed", route_id, {"from": route["code"], "to": code})
        if follows:
            conn.execute("UPDATE core.route SET code = %s, code_provisional = %s, version = version + 1, "
                         "updated_at = now() WHERE id = %s", (seasons.twin(code), "/" in code, follows["id"]))
            numbers.use(conn, seasons.twin(code), follows["id"], author)
            identity.remember(conn, "route", follows["id"], "code", follows["code"])
            _event(conn, author, "route.code_changed", follows["id"],
                   {"from": follows["code"], "to": seasons.twin(code), "following": code})
    if code_provisional is not None:
        conn.execute("UPDATE core.route SET code_provisional = %s WHERE id = %s",
                     (code_provisional, route_id))
    if name is not None and (name.strip() or None) != route["name"]:
        conn.execute("UPDATE core.route SET name = %s WHERE id = %s",
                     (name.strip() or None, route_id))
        identity.remember(conn, "route", route_id, "name", route["name"])
        _event(conn, author, "route.renamed", route_id,
               {"from": route["name"], "to": name.strip() or None})
    _touch(conn, route_id, author)


def set_leg(conn, route_id: str, version: int, edge_id: str, author: str,
            maintainers: list[str] | None) -> None:
    """Say who maintains one stretch of the route, where that is not who maintains the route.

    None, or the same as the route says, takes the exception away again.
    """
    route = _route(conn, route_id, version)
    to = None if maintainers is None else sorted({m.strip() for m in maintainers if m.strip()})
    if to == sorted(route["maintainers"]):
        to = None
    was = conn.execute("SELECT maintainers FROM core.route_leg WHERE route_id = %s AND edge_id = %s",
                       (route_id, edge_id)).fetchone()
    if not was:
        raise NotFound(tx("the route has no such stretch"))
    if was[0] != to:
        conn.execute("UPDATE core.route_leg SET maintainers = %s WHERE route_id = %s AND edge_id = %s",
                     (to, route_id, edge_id))
        _event(conn, author, "route.stretch_maintainers", route_id,
               {"edge_id": edge_id, "from": was[0], "to": to})
        _touch(conn, route_id, author)


def lead_on(conn, route_id: str, version: int, author: str, place_id: str | None, to: str | None = None,
            metres: int | None = None) -> None:
    """Say where the route leads on to past the place at one of its ends, and how far on from there: fem9 ends at
    the border by Reva and leads on to Skedbrostugan. Its signs then say that and the whole distance. No place
    given: it leads nowhere on past its ends (as worked out)."""
    _route(conn, route_id, version)
    was = conn.execute("SELECT onward_from::text, onward_to, onward_m FROM core.route WHERE id = %s", (route_id,)).fetchone()
    to = (to or "").strip() or None
    if place_id:
        if not to or metres is None or metres < 0:
            raise Invalid(tx("say where it leads on to, and how far on from the place"))
        if not conn.execute("""
                SELECT 1 FROM core.route_leg l JOIN core.edge_revision r ON r.id = (
                    SELECT current_revision_id FROM core.edge WHERE id = l.edge_id)
                JOIN core.node n ON n.id IN (r.a_node, r.b_node) AND n.status = 'active'
                JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
                WHERE l.route_id = %s AND p.id::text = %s""", (route_id, place_id)).fetchone():
            raise Invalid(tx("the route does not come to that place"))
        now = (place_id, to, int(metres))
    else:
        now = (None, None, None)
    if tuple(was) == now:
        return
    conn.execute("UPDATE core.route SET onward_from = %s, onward_to = %s, onward_m = %s WHERE id = %s", (*now, route_id))
    _event(conn, author, "route.leads_on", route_id,
           {"from": dict(zip(("place", "to", "metres"), was, strict=True)) if was[0] else None,
            "to": dict(zip(("place", "to", "metres"), now, strict=True)) if now[0] else None})
    _touch(conn, route_id, author)


def retire(conn, route_id: str, author: str, why: str | None = None) -> None:
    """Withdraw the route. Its edges and nodes stay, for other routes; its candidates are free again.

    Said why (fem56–fem66: boat legs that are part of the walking routes, not routes of their own), Kartverket is
    asked to take its number off wherever it is, as for a route discontinued; without, only where other routes of
    yours run over what it ran over (`corrections`).
    """
    _route(conn, route_id)
    why = (why or "").strip() or None
    conn.execute("""UPDATE core.route SET status = 'retired', version = version + 1,
                    updated_at = now() WHERE id = %s""", (route_id,))
    _event(conn, author, "route.retired", route_id, {"why": why} if why else {})


def doubles(conn, route_id: str) -> list[dict]:
    """Where a route runs along more than one stretch between the same two junctions: each such place.

    Turrutebasen has a few of these, two segments drawn for one bit of path.
    Of each set, the stretches are given with the one to keep first: the one
    that most of your other routes use, then the shorter.
    """
    legs = _rows(conn, f"""
        SELECT l.edge_id::text AS edge, least(r.a_node, r.b_node)::text AS a, greatest(r.a_node, r.b_node)::text AS b,
               round({_LEN})::int AS metres,
               (SELECT count(*) FROM core.route_leg o JOIN core.route t ON t.id = o.route_id AND t.status = 'active'
                WHERE o.edge_id = l.edge_id AND o.route_id <> l.route_id)::int AS others,
               round(ST_X(ST_Transform(ST_LineInterpolatePoint(r.geom, 0.5), 4326))::numeric, 6)::float8 AS lon,
               round(ST_Y(ST_Transform(ST_LineInterpolatePoint(r.geom, 0.5), 4326))::numeric, 6)::float8 AS lat
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE l.route_id = %(id)s AND r.a_node <> r.b_node ORDER BY l.seq""", {"id": route_id})
    between: dict[tuple, list[dict]] = {}
    for leg in legs:
        between.setdefault((leg["a"], leg["b"]), []).append(leg)
    return [{"stretches": sorted(same, key=lambda g: (-g["others"], g["metres"], g["edge"])),
             "lon": same[0]["lon"], "lat": same[0]["lat"]}
            for same in between.values() if len(same) > 1]


def _twigs(conn, route_id: str) -> list[dict]:
    """For a route with more than two ends: each end with the stretches from it in to the fork.

    Taking the stretches of one twig out leaves the route with one end fewer.
    """
    legs = _rows(conn, f"""
        SELECT l.edge_id::text AS edge, r.a_node::text AS a, r.b_node::text AS b, {_LEN} AS metres
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE l.route_id = %(id)s AND r.a_node <> r.b_node""", {"id": route_id})
    touching: dict[str, list[dict]] = {}
    for leg in legs:
        touching.setdefault(leg["a"], []).append(leg)
        touching.setdefault(leg["b"], []).append(leg)
    twigs = []
    for end in (n for n, at in touching.items() if len(at) == 1):
        here, edges, metres, came = end, [], 0.0, None
        while len(touching[here]) <= 2:
            leg = next((g for g in touching[here] if g is not came), None)
            if leg is None:
                break       # the other end of a plain line
            edges.append(leg["edge"])
            metres += leg["metres"]
            here, came = (leg["b"] if leg["a"] == here else leg["a"]), leg
        twigs.append({"end": end, "metres": round(metres), "edges": edges})
    return sorted(twigs, key=lambda t: t["metres"])


def described_from(conn, route_ids: list) -> dict[str, str]:
    """Where the descriptions of routes were last taken from (`ut.no`), by route; one written here is not in it."""
    return {r: f for r, f in conn.execute("""
        SELECT DISTINCT ON (subject_id) subject_id::text, payload->>'taken_from' FROM history.event
        WHERE subject_type = 'route' AND type = 'route.described' AND subject_id::text = ANY(%s)
        ORDER BY subject_id, seq DESC""", ([str(r) for r in route_ids],)).fetchall() if f}


BOOK = "til_fots_i_norge"     # what «Til fots i Norge» says of a route, kept beside its description (2026-12-14)


def in_the_books(conn, route_id: str) -> list[dict]:
    """What each book of the series «Til fots i Norge» (and the books before it, the guides to single areas among
    them) said of the route, where it is kept, the earliest first: a timeline of the route. Each says which book
    (`book`, its key, and `series`), the edition (the year), its page, the number, the heading, the time and the
    text, read from a scan of the book. Beside the route's own description, never it."""
    return [d for (d,) in conn.execute("""
        SELECT detail FROM core.source_reference WHERE subject_type = 'route' AND subject_id = %s
           AND source_key = %s AND ref_type = 'claim'
        ORDER BY (detail->>'edition')::int NULLS FIRST, detail->>'book', id""", (route_id, BOOK)).fetchall()]


def in_the_book(conn, route_id: str) -> dict | None:
    """What the latest book kept said of the route (`in_the_books`)."""
    found = in_the_books(conn, route_id)
    return found[-1] if found else None


def from_the_book(conn, route_id: str, author: str, said: dict) -> None:
    """Keep what a book says of the route (`book`, `series`, `edition`, `page`, `no`, `title`, `time`, `text`), in
    place of what was kept from that book under that number before; what other books say stays. A book left out is
    «Til fots i Norge» of the edition. Not the route's description: one who knows the route takes from it what is
    right (the book may be out of date, and is read from a scan)."""
    _route(conn, route_id)
    kept = {k: said.get(k) for k in ("book", "series", "edition", "page", "no", "title", "time", "text")}
    if not kept["edition"] or not kept["no"] or not (kept["title"] or "").strip():
        raise Invalid(tx("say which edition of the book, the route's number in it and its heading"))
    kept["book"] = kept["book"] or f"til-fots-i-norge-{int(kept['edition'])}"
    kept["series"] = kept["series"] or "Til fots i Norge"
    _event(conn, author, "route.in_the_book", route_id, {"edition": kept["edition"], "no": kept["no"], "book": kept["book"]})
    conn.execute("""DELETE FROM core.source_reference WHERE subject_type = 'route' AND subject_id = %s
                    AND source_key = %s AND ref_type = 'claim' AND detail->>'book' = %s AND detail->>'no' = %s""",
                 (route_id, BOOK, kept["book"], str(kept["no"])))
    conn.execute("""INSERT INTO core.source_reference (subject_type, subject_id, source_key, external_id, ref_type, detail)
                    VALUES ('route', %s, %s, %s, 'claim', %s)""",
                 (route_id, BOOK, f"{kept['book']}:{kept['no']}", json.dumps(kept, ensure_ascii=False)))
    _touch(conn, route_id, author)
