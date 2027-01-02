"""The front door: the areas that have routes of ours in use, and one area with its routes and what they add up to.
The routes that are discontinued and kept are listed apart, and counted in nothing."""
from __future__ import annotations

from collections import Counter

from stiflyt2 import height, seasons
from stiflyt2.domain import area_names, routes, whose
from stiflyt2.ops import areas as areas_of
from stiflyt2.sql import rows as _rows

# In use, and of the season asked for (%(season)s).
_IN_USE = ("t.status = 'active' AND t.season = %(season)s AND t.discontinued_since IS NULL AND t.unpublished_why IS NULL "
           "AND t.sketch IS NULL")
# Given up in the terrain and kept here for its history, of the season asked for. What is not published is not shown.
_GONE = ("t.status = 'active' AND t.season = %(season)s AND t.discontinued_since IS NOT NULL AND t.unpublished_why IS NULL "
         "AND t.sketch IS NULL")
# Sketches: laid out roughly by a script and not looked at; listed apart, and shown only when asked for.
_SKETCH = "t.status = 'active' AND t.season = %(season)s AND t.sketch IS NOT NULL AND t.unpublished_why IS NULL"
_LEGS = """core.route t JOIN core.route_leg l ON l.route_id = t.id
           JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision v ON v.id = e.current_revision_id"""
_LEN = "v.length_m"        # kept with the revision (d0028)


def areas(conn, *, season: str = seasons.SUMMER) -> list[dict]:
    """The areas that have routes of ours in use of the season asked for, by the three letters their codes start
    with, and with the routes added to them from another area (`added`, ids).

    For each how many routes, and how far they go on foot when each is
    walked for itself. Lengths are in metres.
    """
    season = seasons.known(season)
    more = areas_of.added(conn, season=season)
    pairs = [(a, r) for a, ids in more.items() for r in ids]
    told = _rows(conn, f"""
        WITH member AS (
            SELECT lower(left(t.code, 3)) AS area, t.id FROM core.route t WHERE {_IN_USE} AND t.code ~* '^[a-z]{{3}}'
            UNION SELECT m.area, m.id FROM unnest(%(a)s::text[], %(r)s::uuid[]) m(area, id))
        SELECT m.area, count(DISTINCT m.id)::int AS routes,
               round(coalesce(sum({_LEN}) FILTER (WHERE v.kind <> 'water'), 0))::int AS route_m,
               (SELECT ARRAY[round(ST_XMin(b)::numeric, 5), round(ST_YMin(b)::numeric, 5), round(ST_XMax(b)::numeric, 5),
                             round(ST_YMax(b)::numeric, 5)]::float8[]
                FROM (SELECT ST_Transform(ST_SetSRID(ST_Extent(v.geom)::geometry, 25833), 4326) AS b) x
                WHERE b IS NOT NULL) AS bbox,
               -- Where its name stands on a map: the middle of its routes, by their length.
               (SELECT ARRAY[round(ST_X(c)::numeric, 4), round(ST_Y(c)::numeric, 4)]::float8[]
                FROM (SELECT ST_Transform(ST_SetSRID(ST_Centroid(ST_Collect(v.geom)), 25833), 4326) AS c) x
                WHERE c IS NOT NULL) AS middle
        FROM member m JOIN core.route t ON t.id = m.id LEFT JOIN core.route_leg l ON l.route_id = t.id
        LEFT JOIN core.edge e ON e.id = l.edge_id LEFT JOIN core.edge_revision v ON v.id = e.current_revision_id
        GROUP BY 1 ORDER BY 2 DESC, 1""", {"a": [a for a, _ in pairs], "r": [r for _, r in pairs], "season": season})
    # Who maintains the routes of each area: each association once however it is spelt, with how many of the area's
    # routes it maintains, the whole route or a stretch of it, and how far on foot its stretches of them go (each
    # route walked for itself, as the area's own length). "DNT" alone is said as it is.
    named = conn.execute(f"""
        WITH member AS (
            SELECT lower(left(t.code, 3)) AS area, t.id FROM core.route t WHERE {_IN_USE} AND t.code ~* '^[a-z]{{3}}'
            UNION SELECT m.area, m.id FROM unnest(%(a)s::text[], %(r)s::uuid[]) m(area, id))
        SELECT m.area, t.id, x.m, coalesce(sum({_LEN}) FILTER (WHERE v.kind <> 'water'), 0)
        FROM member m JOIN core.route t ON t.id = m.id JOIN core.route_leg l ON l.route_id = t.id
        JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision v ON v.id = e.current_revision_id,
             unnest(coalesce(l.maintainers, t.maintainers)) AS x(m)
        GROUP BY 1, 2, 3""",
        {"a": [a for a, _ in pairs], "r": [r for _, r in pairs], "season": season}).fetchall()
    spelt: dict[str, Counter] = {}
    of: dict[str, dict[str, set]] = {}
    far: dict[str, Counter] = {}
    for area, route, name, metres in named:
        spelt.setdefault(whose.norm(name), Counter())[name] += 1
        of.setdefault(area, {}).setdefault(whose.norm(name), set()).add(route)
        far.setdefault(area, Counter())[whose.norm(name)] += metres
    for a in told:
        a["added"] = more.get(a["area"], [])
        a["name"] = area_names.name(a["area"])
        a["associations"] = sorted(({"name": spelt[k].most_common(1)[0][0], "routes": len(ids),
                                     "route_m": round(far[a["area"]][k])}
                                    for k, ids in of.get(a["area"], {}).items()), key=lambda x: (-x["routes"], x["name"]))
    return told


def _listed(conn, which: str, a: dict, more: str = "") -> list[dict]:
    """The routes of an area that `which` holds for, each with how far it goes on foot, over water and over glacier."""
    return _rows(conn, f"""
        SELECT t.id::text AS id, t.code, t.name, t.grading, t.manual{more},
               round(coalesce(sum({_LEN}) FILTER (WHERE v.kind <> 'water'), 0))::int AS on_foot_m,
               round(coalesce(sum({_LEN}) FILTER (WHERE v.kind = 'water'), 0))::int AS water_m,
               round(coalesce(sum({_LEN}) FILTER (WHERE v.kind = 'glacier'), 0))::int AS glacier_m
        FROM core.route t LEFT JOIN core.route_leg l ON l.route_id = t.id
        LEFT JOIN core.edge e ON e.id = l.edge_id LEFT JOIN core.edge_revision v ON v.id = e.current_revision_id
        WHERE {which} GROUP BY t.id ORDER BY core.by_number(t.code)""", a)


def area(conn, area: str, *, season: str = seasons.SUMMER) -> dict:
    """One area: its routes in use of the season asked for, each with its length, climb, time and grading, and what
    they add up to.

    `discontinued` is the routes given up in the terrain and kept for their
    history, each with its length, since when and why: they are in none of
    the numbers. `sketches` is the routes laid out roughly by a script and not
    looked at (`sketch` says why), apart from both: also in none of the numbers.
    Each route says what a person is to look at in it, if anything (`manual`).

    `statistics` counts ground once where routes share a stretch, and says
    how much of it is marked; the highest and lowest the routes go; how many
    routes there are of each grading (the one set, or the one length and
    climb give where none is set); and the places the routes pass, by kind.
    Lengths and heights are in metres.
    """
    season = seasons.known(season)
    a = {"a": area.lower(), "added": areas_of.added_to(conn, area, season=season), "season": season}
    here = "(lower(left(t.code, 3)) = %(a)s OR t.id = ANY(%(added)s::uuid[]))"
    mine = f"{_IN_USE} AND {here}"
    listed = _listed(conn, mine, a)
    gone = _listed(conn, f"{_GONE} AND {here}", a, ", t.discontinued_since AS since, t.discontinued_why AS why")
    sketches = _listed(conn, f"{_SKETCH} AND {here}", a, ", t.sketch AS sketch, t.discontinued_since AS since, "
                                                         "t.discontinued_why AS why")
    graphs = routes._graphs(conn, [r["id"] for r in listed + gone + sketches])
    heights = height.of_routes(conn, [r["id"] for r in listed])      # the area's at once, not route by route
    place = {n["id"]: n["name"] for n in _rows(conn, """
        SELECT n.id::text AS id, p.name FROM core.node n
        JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
        WHERE n.id = ANY(%(ids)s::uuid[])""", {"ids": [n for g in graphs.values() for n in g["ends"]]})}
    for r in listed:
        graph, high = graphs[r["id"]], heights[r["id"]]
        by_numbers = height.harder(high["there"]["at_least"], high["back"]["at_least"]) if high["there"] else None
        grading, said_by = routes.grading_of({"grading": r["grading"], "grading_by_numbers": by_numbers})
        r.update(name=r["name"] or routes.named_after(graph["shape"], [place.get(n) for n in graph["ends"]]),
                 walked=[place.get(high["from_node"]), place.get(high["to_node"])], shape=graph["shape"], grading=grading, grading_from=said_by,
                 up_m=high["up_m"], down_m=high["down_m"], low_m=high["low_m"], high_m=high["high_m"],
                 minutes=high["there"] and high["there"]["minutes"], minutes_back=high["back"] and high["back"]["minutes"])
    for r in gone:
        graph = graphs[r["id"]]
        r.update(name=r["name"] or routes.named_after(graph["shape"], [place.get(n) for n in graph["ends"]]),
                 discontinued={"since": r.pop("since"), "why": r.pop("why")})
        del r["grading"]
    for r in sketches:
        graph = graphs[r["id"]]
        since, why = r.pop("since"), r.pop("why")
        r.update(name=r["name"] or routes.named_after(graph["shape"], [place.get(n) for n in graph["ends"]]),
                 discontinued={"since": since, "why": why} if since else None)
        del r["grading"]
    ground = _rows(conn, f"""
        SELECT round(coalesce(sum(m) FILTER (WHERE kind <> 'water'), 0))::int AS ground_m,
               round(coalesce(sum(m) FILTER (WHERE kind <> 'water' AND marked), 0))::int AS marked_m,
               round(coalesce(sum(m) FILTER (WHERE kind <> 'water' AND marked IS FALSE), 0))::int AS unmarked_m,
               round(coalesce(sum(m) FILTER (WHERE kind <> 'water' AND marked IS NULL), 0))::int AS unknown_m,
               round(coalesce(sum(m) FILTER (WHERE kind = 'glacier'), 0))::int AS glacier_m,
               round(coalesce(sum(m) FILTER (WHERE kind = 'water'), 0))::int AS water_m
        FROM (SELECT DISTINCT e.id, v.kind, v.marked, {_LEN} AS m FROM {_LEGS} WHERE {mine}) x""", a)[0]
    passed = _rows(conn, f"""
        SELECT p.kind, count(DISTINCT p.id)::int AS n
        FROM {_LEGS} JOIN core.node n ON n.id IN (v.a_node, v.b_node)
        JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
        WHERE {mine} GROUP BY 1 ORDER BY 2 DESC, 1""", a)
    with_heights = [r for r in listed if r["high_m"] is not None]
    top = max(with_heights, key=lambda r: r["high_m"], default=None)
    bottom = min(with_heights, key=lambda r: r["low_m"], default=None)
    return {"area": a["a"], "routes": listed, "discontinued": gone, "sketches": sketches, "statistics": {
        "routes": len(listed),
        "route_m": sum(r["on_foot_m"] for r in listed), **ground,
        "highest": top and {"metres": top["high_m"], "route": top["code"]},
        "lowest": bottom and {"metres": bottom["low_m"], "route": bottom["code"]},
        "gradings": dict(Counter(r["grading"] or "none" for r in listed)),
        "places": {p["kind"]: p["n"] for p in passed}}}
