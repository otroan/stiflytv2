"""A route as the panel shows it, and what the lists say of many routes at once."""
from __future__ import annotations

import math

from stiflyt2 import height
from stiflyt2.domain import identity
from stiflyt2.domain.places import suggest
from stiflyt2.domain.routes.common import _LEN, _graph, _graphs
from stiflyt2.domain.routes.facts import (
    _twigs,
    described_from,
    doubles,
    in_the_books,
    named_after,
    twin,
)
from stiflyt2.refusals import NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows


def detail(conn, route_id: str) -> dict:
    found = _rows(conn, """SELECT r.id, r.code, r.code_provisional, r.name, r.version, r.reviewed, r.season,
                                  r.maintainers AS maintained_by, r.grading, r.special_type,
                                  r.discontinued_since, r.discontinued_why, r.description, r.description_back,
                                  r.unpublished_why, r.utno_id, r.onward_from::text, p.name AS onward_place,
                                  r.onward_to, r.onward_m, r.sketch, r.manual
                           FROM core.route r LEFT JOIN core.place p ON p.id = r.onward_from
                           WHERE r.id = %(id)s AND r.status = 'active'""",
                  {"id": route_id})
    if not found:
        raise NotFound(tx("no such route"))
    route = found[0]
    onward = route.pop("onward_from"), route.pop("onward_place"), route.pop("onward_to"), route.pop("onward_m")
    # Where it leads on to past one of its ends, over the border: the place at that end, where to, how far on.
    route["onward"] = ({"place_id": onward[0], "place": onward[1], "to": onward[2], "metres": onward[3]}
                       if onward[0] else None)
    since, why = route.pop("discontinued_since"), route.pop("discontinued_why")
    route["discontinued"] = {"since": since, "why": why} if since else None
    kept_back = route.pop("unpublished_why")
    route["unpublished"] = {"why": kept_back} if kept_back else None
    route["described_from"] = described_from(conn, [route_id]).get(str(route_id)) if route["description"] or route["description_back"] else None
    route["in_the_books"] = in_the_books(conn, route_id)
    route["in_the_book"] = route["in_the_books"][-1] if route["in_the_books"] else None
    graph = _graph(conn, route_id)
    # Water is travelled, not walked: it joins the route but is not in its walking distance.
    route["length"] = _rows(conn, f"""
        SELECT round(coalesce(sum(m) FILTER (WHERE kind <> 'water'), 0))::int AS on_foot_m,
               round(coalesce(sum(m) FILTER (WHERE kind = 'water'), 0))::int AS water_m,
               round(coalesce(sum(m) FILTER (WHERE kind = 'glacier'), 0))::int AS glacier_m,
               round(coalesce(sum(m) FILTER (WHERE kind <> 'water' AND marked IS FALSE), 0))::int
                   AS unmarked_m,
               count(*)::int AS legs
        FROM (SELECT r.kind, r.marked, {_LEN} AS m
              FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
              JOIN core.edge_revision r ON r.id = e.current_revision_id
              WHERE l.route_id = %(id)s) x""", {"id": route_id})[0]
    # Who maintains how much of it: the route's own word, and each stretch that says otherwise.
    route["maintainers"] = _rows(conn, f"""
        SELECT m AS name, round(sum({_LEN}))::int AS length_m
        FROM core.route_leg l JOIN core.route t ON t.id = l.route_id
        JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id,
             unnest(coalesce(l.maintainers, t.maintainers)) AS m
        WHERE l.route_id = %(id)s AND r.kind <> 'water' GROUP BY 1 ORDER BY 2 DESC, 1""",
        {"id": route_id})
    route["exceptions"] = _rows(conn, f"""
        SELECT l.edge_id::text AS edge_id, l.maintainers, round({_LEN})::int AS metres
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE l.route_id = %(id)s AND l.maintainers IS NOT NULL ORDER BY l.seq""", {"id": route_id})
    route["shape"], route["pieces"] = graph["shape"], len(graph["pieces"])
    piece_of = {n: i for i, p in enumerate(graph["pieces"]) for n in p["nodes"]}
    ends = _rows(conn, """
        SELECT n.id::text AS id, p.name AS place, p.id AS place_id,
               round(ST_X(ST_Transform(n.geom, 4326))::numeric, 6)::float8 AS lon,
               round(ST_Y(ST_Transform(n.geom, 4326))::numeric, 6)::float8 AS lat
        FROM core.node n LEFT JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
        WHERE n.id = ANY(%(ids)s::uuid[])""", {"ids": graph["ends"]})
    by_id = {e["id"]: e for e in ends}
    for e in ends:      # an end at no place: what a place there would be called, if something there has a name
        after = None if e["place"] else suggest(conn, e["id"])
        e["near"] = after["name"] if after else None
    route["ends"] = [{**by_id[n], "piece": piece_of[n]} for n in graph["ends"]]
    # A round trip has no ends: it starts and ends at one junction.
    route["round_trip"] = _rows(conn, """
        SELECT n.id::text AS id, p.name AS place, p.id AS place_id,
               round(ST_X(ST_Transform(n.geom, 4326))::numeric, 6)::float8 AS lon,
               round(ST_Y(ST_Transform(n.geom, 4326))::numeric, 6)::float8 AS lat
        FROM core.node n LEFT JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
        WHERE n.id = %(id)s""", {"id": graph["starts"]})[0] if graph["starts"] else None
    # Every node: where one stretch stops and the next begins.
    route["nodes"] = _rows(conn, """
        SELECT n.id::text AS id, round(ST_X(ST_Transform(n.geom, 4326))::numeric, 6)::float8 AS lon,
               round(ST_Y(ST_Transform(n.geom, 4326))::numeric, 6)::float8 AS lat
        FROM core.node n WHERE n.id = ANY(%(ids)s::uuid[])""", {"ids": list(graph["at"])})
    # Named after the places at its two ends, unless named by hand.
    route["generated_name"] = named_after(graph["shape"], [e["place"] for e in route["ends"]])
    # Which end it is walked from: the first stretch's start and the last one's end, as its description goes.
    way = conn.execute("""
        SELECT (SELECT CASE WHEN l.reversed THEN v.b_node ELSE v.a_node END FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
                JOIN core.edge_revision v ON v.id = e.current_revision_id WHERE l.route_id = %(r)s ORDER BY l.seq LIMIT 1)::text,
               (SELECT CASE WHEN l.reversed THEN v.a_node ELSE v.b_node END FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
                JOIN core.edge_revision v ON v.id = e.current_revision_id WHERE l.route_id = %(r)s ORDER BY l.seq DESC LIMIT 1)::text""",
        {"r": route_id}).fetchone()
    names = {str(e["id"]): e["place"] for e in route["ends"]}
    route["walked"] = {"from": names.get(way[0]) if way else None, "to": names.get(way[1]) if way else None}
    route["gaps"] = _gaps(graph)
    route["twigs"] = _twigs(conn, route_id) if graph["shape"] == "branched" else []
    route["twin"] = twin(conn, route_id)
    route["doubles"] = doubles(conn, route_id) if graph["shape"] == "doubled" else []
    route["sources"] = _rows(conn, """
        SELECT sr.external_id AS code, sr.detail->>'label' AS label, sr.detail->>'name' AS name,
               sr.detail->>'candidate_id' AS candidate_id
        FROM core.source_reference sr WHERE sr.subject_type = 'route' AND sr.subject_id = %(id)s
        ORDER BY sr.id""", {"id": route_id})
    route["geometry"] = conn.execute("""
        SELECT ST_AsGeoJSON(ST_Transform(ST_Collect(r.geom), 4326), 6)::json
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE l.route_id = %s""", (route_id,)).fetchone()[0]
    route["bbox"] = conn.execute("""
        SELECT ARRAY[ST_XMin(b), ST_YMin(b), ST_XMax(b), ST_YMax(b)]
        FROM (SELECT Box2D(ST_Transform(ST_Collect(r.geom), 4326)) AS b
              FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
              JOIN core.edge_revision r ON r.id = e.current_revision_id
              WHERE l.route_id = %s) x""", (route_id,)).fetchone()[0]
    route["earlier"] = identity.earlier(conn, "route", route_id)
    # What it climbs, walked from its first end, as far as heights are known for its line.
    route["height"] = height.of_route(conn, route_id)
    # The grading its numbers give, the harder of the two ways. It stands in where nobody has set one.
    route["grading_by_numbers"] = (height.harder(route["height"]["there"]["at_least"], route["height"]["back"]["at_least"])
                                   if route["height"]["there"] else None)
    route["history"] = _rows(conn, """
        SELECT at, author, type, payload FROM history.event
        WHERE subject_type = 'route' AND subject_id = %(id)s ORDER BY seq DESC LIMIT 30""",
        {"id": route_id})
    return route


def _gaps(graph: dict) -> list[dict]:
    """For a route in pieces: the closest pair of loose ends between neighbouring pieces."""
    at, gaps = graph["at"], []
    for i in range(len(graph["pieces"]) - 1):
        pairs = [(math.dist(at[a], at[b]), a, b) for a in graph["pieces"][i]["ends"] or
                 graph["pieces"][i]["nodes"] for b in graph["pieces"][i + 1]["ends"] or
                 graph["pieces"][i + 1]["nodes"]]
        metres, a, b = min(pairs)
        gaps.append({"from_node": a, "to_node": b, "metres": round(metres)})
    return gaps


def _rounded(metres: float) -> int:
    """Rounded as the database rounds (half away from zero), so that a sum here says what `detail` says."""
    return math.floor(metres + 0.5)


def summaries(conn, route_ids: list[str]) -> dict[str, dict]:
    """What a list of routes says of each, for many routes at once, as `detail` has it: its code and name (or the
    name its ends give), whether it is done, discontinued, not published or on the manual list, its shape, ends,
    gaps and doubles, its length and who maintains it. An end says only its node and its place.

    A few questions for them all, where `detail` asks some twenty for each: the to-do list of a large area asked
    1,900. Routes not in use (withdrawn) are left out.
    """
    found = {r["id"]: r for r in _rows(conn, """
        SELECT r.id::text AS id, r.code, r.code_provisional, r.name, r.reviewed, r.maintainers AS maintained_by,
               r.discontinued_since, r.discontinued_why, r.unpublished_why, r.manual
        FROM core.route r WHERE r.id = ANY(%(ids)s::uuid[]) AND r.status = 'active'""",
        {"ids": [str(i) for i in route_ids]})}
    graphs = _graphs(conn, list(found))
    legs: dict[str, list[dict]] = {}
    for leg in _rows(conn, """
            SELECT l.route_id::text AS route, r.kind, r.marked, r.length_m AS m,
                   coalesce(l.maintainers, t.maintainers) AS who
            FROM core.route_leg l JOIN core.route t ON t.id = l.route_id JOIN core.edge e ON e.id = l.edge_id
            JOIN core.edge_revision r ON r.id = e.current_revision_id
            WHERE l.route_id = ANY(%(ids)s::uuid[])""", {"ids": list(found)}):
        legs.setdefault(leg["route"], []).append(leg)
    place = dict(conn.execute("""
        SELECT n.id::text, p.name FROM core.node n JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
        WHERE n.id = ANY(%s::uuid[])""", ([n for g in graphs.values() for n in g["ends"]],)).fetchall())
    out = {}
    for route_id, route in found.items():
        graph, walked = graphs[route_id], legs.get(route_id, [])
        on_foot = [g for g in walked if g["kind"] != "water"]
        since, why = route.pop("discontinued_since"), route.pop("discontinued_why")
        kept_back = route.pop("unpublished_why")
        by: dict[str, float] = {}
        for g in on_foot:
            for name in g["who"] or []:
                by[name] = by.get(name, 0.0) + g["m"]
        ends = [{"id": n, "place": place.get(n)} for n in graph["ends"]]
        out[route_id] = {
            **route, "discontinued": {"since": since, "why": why} if since else None,
            "unpublished": {"why": kept_back} if kept_back else None,
            "shape": graph["shape"], "pieces": len(graph["pieces"]), "ends": ends,
            "generated_name": named_after(graph["shape"], [e["place"] for e in ends]),
            "gaps": _gaps(graph), "doubles": doubles(conn, route_id) if graph["shape"] == "doubled" else [],
            "length": {"on_foot_m": _rounded(sum(g["m"] for g in on_foot)),
                       "water_m": _rounded(sum(g["m"] for g in walked if g["kind"] == "water")),
                       "glacier_m": _rounded(sum(g["m"] for g in walked if g["kind"] == "glacier")),
                       "unmarked_m": _rounded(sum(g["m"] for g in on_foot if g["marked"] is False)),
                       "legs": len(walked)},
            "maintainers": sorted(({"name": n, "length_m": _rounded(m)} for n, m in by.items()),
                                  key=lambda x: (-x["length_m"], x["name"]))}
    return out
