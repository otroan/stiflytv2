"""A route laid out between points: the shortest way over the stretches there are, Turrutebasen's and the mapped
paths and roads (`_Net`), and the line drawn along what was found.
"""
from __future__ import annotations

import heapq
import itertools
import math

from stiflyt2 import seasons
from stiflyt2.domain import numbers
from stiflyt2.domain.changesets import AUTOMATIC
from stiflyt2.domain.routes.common import (
    _LEN,
    NODE_M,
    REACH_M,
    NoWay,
    _add_legs,
    _adopted,
    _event,
    _graph,
    _new_edge,
    _node_at,
    _route,
    _segment_edges,
    _touch,
    season_of,
)
from stiflyt2.domain.routes.lines import split
from stiflyt2.domain.routes.stretches import _line, _Paths, mapped_lines
from stiflyt2.refusals import Conflict, Invalid
from stiflyt2.say import later, tx
from stiflyt2.sql import rows as _rows

WAY_NODE_M = 30        # a point this near a junction or an end means that junction
WAY_LINE_M = 300       # else it means the spot on the nearest stretch, when one lies this near


# The stretches a way may be found over: of the season of the route it is for (`%(season)s`), never the other's.
_WALKED = """e.status = 'active' AND e.season = %(season)s AND r.a_node <> r.b_node AND r.kind <> 'water'
             AND NOT (r.kind = 'connector' AND r.origin = 'derived')
             AND NOT (EXISTS (SELECT 1 FROM core.route_leg dl JOIN core.route dr ON dr.id = dl.route_id
                              WHERE dl.edge_id = e.id AND dr.status = 'active'
                                AND dr.discontinued_since IS NOT NULL)
                      AND NOT EXISTS (SELECT 1 FROM core.route_leg ul JOIN core.route ur ON ur.id = ul.route_id
                                      WHERE ul.edge_id = e.id AND ur.status = 'active'
                                        AND ur.discontinued_since IS NULL))"""


class _Net:
    """Your stretches and Turrutebasen's segments of a season around a line, as one graph to find a way over.

    Turrutebasen segments that are not stretches yet are made stretches, so
    that both kinds have the junctions a route made from them will have: all
    segments around the line, or only the ones named. Building it therefore
    changes things. A plan builds it in a transaction that is rolled back; the
    real thing builds it again with only the segments the plan used. A winter
    route's way is found over the winter's stretches and Turrutebasen's winter
    routes, a summer route's over the summer's: never over the other season's.
    """

    def __init__(self, conn, author: str, xy: list, only: list[str] | None = None, *, season: str):
        self.conn, self.author, self.season = conn, author, seasons.known(season)
        t = seasons.CANDIDATES[self.season]
        straight = sum(math.dist(a, b) for a, b in itertools.pairwise(xy))
        if straight > 150_000:
            raise Invalid(tx("the points lie too far apart to find a way between them in one go"))
        self.around = "SRID=25833;LINESTRING(" + ",".join(
            f"{x:.1f} {y:.1f}" for x, y in (xy if len(xy) > 1 else [xy[0], xy[0]])) + ")"
        self.margin = max(1500.0, 0.5 * straight)
        self.fresh: dict[str, str] = {}     # stretch made here -> the segment it stands for
        self.divided = 0
        for (segment,) in conn.execute(f"""
                SELECT t.id FROM source_index.{t.segment} t
                WHERE ST_DWithin(t.geom, %(g)s::geometry, %(m)s) AND GeometryType(t.geom) = 'LINESTRING'
                  AND (%(only)s::text[] IS NULL OR t.id = ANY(%(only)s::text[]))
                  AND NOT EXISTS (SELECT 1 FROM core.source_reference sr
                                  JOIN core.edge known ON known.id = sr.subject_id AND known.status <> 'undone'
                                  WHERE sr.subject_type = 'edge' AND sr.source_key = 'turrutebasen'
                                    AND sr.ref_type = 'adopted_from' AND sr.external_id = t.id
                                    AND {_adopted(t.layer)})""",
                {"g": self.around, "m": self.margin, "only": only}).fetchall():
            for edge in _segment_edges(conn, author, "t.id = %(id)s", segment, season=self.season):
                self.fresh[edge] = segment

    def stop(self, x: float, y: float, reach: float, what: str = later("that point"), far: float | None = None) -> str:
        """The junction a point means: one within reach, else the spot on the nearest stretch, divided there.

        How far off a stretch may lie and still be meant: 300 m for a point given by its position (a hut
        beside the path), or `far` where the point was pointed at on the map and means what is under it.
        """
        far = max(reach, WAY_LINE_M) if far is None else far
        here = {"x": x, "y": y, "reach": reach, "far": far, "season": self.season}
        node = self.conn.execute(f"""
            SELECT n.id::text FROM (SELECT ST_SetSRID(ST_MakePoint(%(x)s, %(y)s), 25833) AS g) p, core.node n
            WHERE n.status = 'active' AND ST_DWithin(n.geom, p.g, %(reach)s) AND EXISTS (
                SELECT 1 FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
                WHERE {_WALKED} AND n.id IN (r.a_node, r.b_node))
            ORDER BY n.geom <-> p.g LIMIT 1""", here).fetchone()
        if node:
            return node[0]
        line = self.conn.execute(f"""
            SELECT e.id::text, ST_Distance(r.geom, p.g) FROM (SELECT ST_SetSRID(ST_MakePoint(%(x)s, %(y)s), 25833) AS g) p,
                 core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
            WHERE {_WALKED} AND ST_DWithin(r.geom, p.g, %(far)s)
            ORDER BY r.geom <-> p.g LIMIT 1""", here).fetchone()
        if not line:
            raise NoWay(tx("no stretch within {0} m of {1}", format(far, ".0f"), tx(what)))
        if line[1] > reach:
            # The point was not put on a stretch. Where a mapped path or road lies clearly nearer
            # it than any stretch does, that is what was pointed at.
            mapped = self.conn.execute(f"""
                SELECT min(ST_Distance(m.geom, p.g)) FROM (SELECT ST_SetSRID(ST_MakePoint(%(x)s, %(y)s), 25833) AS g) p,
                     {mapped_lines(self.conn)} m WHERE ST_DWithin(m.geom, p.g, %(near)s)""",
                {**here, "near": min(line[1], MAPPED_REACH_M)}).fetchone()[0]
            if mapped is not None and mapped < line[1] - 20:
                raise NoWay(tx("a mapped path or road lies nearer {0} than any stretch", tx(what)))
        lon, lat = self.conn.execute(
            "SELECT ST_X(g), ST_Y(g) FROM ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 25833), 4326) g",
            (x, y)).fetchone()
        was = line[0]
        at = split(self.conn, was, self.author, lon, lat)
        if was in self.fresh:       # its two parts stand for the same segment
            for (part,) in self.conn.execute(
                    """SELECT e.id::text FROM core.source_reference sr JOIN core.edge e ON e.id = sr.subject_id
                       WHERE sr.subject_type = 'edge' AND sr.external_id = %s AND e.status = 'active'""",
                    (self.fresh[was],)).fetchall():
                self.fresh[part] = self.fresh[was]
        self.divided += self.conn.execute("SELECT status = 'retired' FROM core.edge WHERE id = %s",
                                          (was,)).fetchone()[0]
        return at

    def load(self) -> None:
        """Read the graph. After every stop has been found, since finding one may divide a stretch."""
        self.reach_from: dict[str, list] = {}
        for edge, a, b, metres in self.conn.execute(f"""
                SELECT e.id::text, r.a_node::text, r.b_node::text, ST_Length(r.geom)
                FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
                WHERE {_WALKED} AND ST_DWithin(r.geom, %(around)s::geometry, %(margin)s)""",
                {"around": self.around, "margin": self.margin, "season": self.season}).fetchall():
            self.reach_from.setdefault(a, []).append((b, metres, edge))
            self.reach_from.setdefault(b, []).append((a, metres, edge))

    def shortest(self, start: str, goals: set[str], avoid: frozenset = frozenset()) -> tuple[list[str], str]:
        """The stretches of the shortest way from a junction to the nearest of some junctions, and which."""
        best, queue, came = {start: 0.0}, [(0.0, start)], {}
        while queue:
            cost, here = heapq.heappop(queue)
            if here in goals and here != start:
                way, at = [], here
                while at != start:
                    at, edge = came[at]
                    way.append(edge)
                return way[::-1], here
            if cost > best.get(here, math.inf):
                continue
            for there, metres, edge in self.reach_from.get(here, []):
                if edge not in avoid and cost + metres < best.get(there, math.inf):
                    best[there] = cost + metres
                    came[there] = (here, edge)
                    heapq.heappush(queue, (cost + metres, there))
        raise NoWay(tx("no way over your stretches and Turrutebasen's joins those points"))

    def told(self, edges: list[str], stops: list[str]) -> dict:
        """A way as it is reported: its line, its length, and what of it is new."""
        geometry, metres = self.conn.execute(f"""
            SELECT ST_AsGeoJSON(ST_Transform(ST_Collect(r.geom ORDER BY o.i), 4326), 6)::json,
                   coalesce(round(sum({_LEN})), 0)::int
            FROM unnest(%s::uuid[]) WITH ORDINALITY AS o(id, i)
            JOIN core.edge e ON e.id = o.id JOIN core.edge_revision r ON r.id = e.current_revision_id""",
            (edges,)).fetchone()
        where = _rows(self.conn, """
            SELECT ST_X(ST_Transform(n.geom, 4326)) AS lon, ST_Y(ST_Transform(n.geom, 4326)) AS lat,
                   (SELECT pl.name FROM core.place pl WHERE pl.id = n.place_id AND pl.status = 'confirmed') AS place
            FROM unnest(%(ids)s::uuid[]) WITH ORDINALITY AS o(id, i) JOIN core.node n ON n.id = o.id
            ORDER BY o.i""", {"ids": stops})
        segments = sorted({self.fresh[e] for e in edges if e in self.fresh})
        return {"edges": edges, "segments": segments, "stops": where, "length_m": metres,
                "stretches": len(edges), "new": len(segments), "divided": self.divided,
                "geometry": geometry}


def _to_xy(conn, points: list[tuple[float, float]]) -> list:
    return conn.execute("""
        SELECT ST_X(p.g), ST_Y(p.g)
        FROM unnest(%s::float8[], %s::float8[]) WITH ORDINALITY AS t(lon, lat, i),
             LATERAL (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(t.lon, t.lat), 4326), 25833) AS g) p
        ORDER BY t.i""", ([p[0] for p in points], [p[1] for p in points])).fetchall()


def _way(conn, author: str, points: list[tuple[float, float]], reach_m: float | None = None,
         only: list[str] | None = None, *, season: str) -> dict:
    """The shortest way through the points (lon, lat), over your stretches and Turrutebasen's segments of a season.

    A point within reach_m of a junction or end means that junction. Otherwise
    it means the spot on the nearest stretch (a hut beside the path), and the
    stretch is divided there. Place links and water are not walked.

    A point with no stretch near it means the mapped path or road it was put
    on, and two points that no stretch joins are joined along the mapped paths
    and roads, which become new stretches. That is how a route is laid where
    Turrutebasen has nothing: with a point or two along the way it is to take.

    A point with nothing at all under it, no stretch and no mapped line, is
    the point itself: the way goes straight to it and on from it, and the
    points of that kind in a row become one stretch in the terrain. That is
    how a route is laid over a glacier or across open ground. Two points on
    lines that nothing joins also go straight to each other, as do two within
    500 m of each other where the mapped way between them goes far round.
    """
    if not 2 <= len(points) <= 50:
        raise Invalid(tx("a route is laid out between at least two points"))
    reach = min(reach_m or WAY_NODE_M, 500)
    xy = _to_xy(conn, points)
    net = _Net(conn, author, xy, only, season=season)
    lines: list = []        # the mapped paths and roads, read when a point or a step needs them

    def mapped() -> _Paths:
        if not lines:
            longest = max(math.dist(a, b) for a, b in itertools.pairwise(xy))
            lines.append(_Paths.near(conn, "SRID=25833;LINESTRING(" + ",".join(f"{x:.1f} {y:.1f}" for x, y in xy) + ")",
                                     margin=max(1500.0, 0.5 * longest)))
        return lines[0]

    def spot_of(node: str) -> tuple:
        return tuple(conn.execute("SELECT ST_X(geom), ST_Y(geom) FROM core.node WHERE id = %s", (node,)).fetchone())

    # Each point: a junction or a spot on a stretch; else the mapped path or road it was put on;
    # else, with nothing there, the point itself, which the way goes straight through.
    stops: list = []
    free: set[int] = set()      # points that are themselves, with no line under them
    for i, (x, y) in enumerate(xy):
        try:
            with conn.transaction():        # finding a spot may divide a stretch: not to stay if it is refused
                at = net.stop(x, y, reach, f"point {i + 1}")
        except NoWay:
            on = mapped().locate((x, y), MAPPED_REACH_M)
            if on:
                at = _node_at(conn, f"SRID=25833;POINT({on['foot'][0]:.2f} {on['foot'][1]:.2f})")
            elif i in (0, len(xy) - 1):     # where the route begins or ends, a junction is made
                at = _node_at(conn, f"SRID=25833;POINT({x:.2f} {y:.2f})")
                free.add(i)
            else:
                at = None
                free.add(i)
        if at and stops and stops[-1] == at:
            raise Invalid(tx("points {0} and {1} mean the same junction", i, i + 1))
        stops.append(at)
    net.load()
    steps: list[str] = []
    along = straight = 0.0
    i = 0
    while i < len(stops) - 1:
        j = i + 1
        while stops[j] is None:
            j += 1          # the points between that are only themselves
        start, end = stops[i], stops[j]
        a, b = spot_of(start), spot_of(end)
        if j > i + 1 or i in free or j in free:
            # Nothing is mapped at one of the points: straight from point to point, as one stretch
            # in the terrain. What it is (a glacier, a marked way over scree) is said afterwards.
            line = _line(conn, [a, *xy[i + 1:j], b])
            longest = max(math.dist(p, q) for p, q in itertools.pairwise([a, *xy[i + 1:j], b]))
            if longest > STRAIGHT_M:
                raise Invalid(tx("nothing is mapped between points {0} and {1}, and they lie {2} km apart: put points between "
                                "them, {3} km apart at most", i + 1, j + 1, format(longest / 1000, '.0f'), STRAIGHT_M // 1000))
            steps.append(_new_edge(conn, author, "ST_SetSRID(ST_GeomFromText(%(wkt)s), 25833)", {"wkt": line["wkt"]},
                                   start, end, "off_trail", "drawn", None, None, season=season))
            straight += line["planar"]
            i = j
            continue
        try:
            steps += net.shortest(start, {end})[0]
            i = j
            continue
        except NoWay:
            pass
        # No stretch joins the two. The way between them along the mapped paths and roads, as new
        # stretches, unless that way goes far round: then a short hop goes straight across, and a
        # longer one is for the person to steer.
        gap = math.dist(a, b)
        tied = mapped().attach(a, REACH_M), mapped().attach(b, REACH_M)
        found = mapped().parts(*tied) if tied[0]["tied"] and tied[1]["tied"] else None
        metres = sum(_Paths.along(part) for part, _ in found) if found else 0.0
        if found and metres <= 4 * gap + 500:
            steps += _draw_along(conn, author, found, start, a, end, b, season=season)
            along += metres
        elif found and gap > HOP_M:
            raise Invalid(tx("the mapped way between points {0} and {1} is {2} km for {3} km as the crow flies: put a "
                            "point between them on the way it is to take", i + 1, j + 1, format(metres / 1000, '.1f'), format(gap / 1000, '.1f')))
        elif gap > STRAIGHT_M:
            raise Invalid(tx("nothing joins points {0} and {1}, and they lie {2} km apart: put points between them, {3} "
                            "km apart at most", i + 1, j + 1, format(gap / 1000, '.0f'), STRAIGHT_M // 1000))
        else:
            line = _line(conn, [a, b])
            steps.append(_new_edge(conn, author, "ST_SetSRID(ST_GeomFromText(%(wkt)s), 25833)", {"wkt": line["wkt"]},
                                   start, end, "off_trail", "drawn", None, None, season=season))
            straight += line["planar"]
        i = j
    if len(set(steps)) != len(steps):
        raise Invalid(tx("that way would walk the same stretch twice: a route is one line"))
    return {**net.told(steps, [s for s in stops if s]), "mapped_m": round(along), "straight_m": round(straight)}


def plan(conn, points: list[tuple[float, float]], reach_m: float | None = None, *,
         season: str = seasons.SUMMER) -> dict:
    """What a route of a season laid out through the points would be. Needs a connection that may write; keeps
    nothing."""
    with conn.transaction(force_rollback=True):
        way = _way(conn, AUTOMATIC, points, reach_m, season=season)
    return {k: v for k, v in way.items() if k != "edges"}


def _lay(conn, author: str, points: list[tuple[float, float]], reach_m: float | None, *, season: str) -> dict:
    """Find the way as `plan` does, then make it real: only the segments on it become stretches."""
    return _way(conn, author, points, reach_m, only=plan(conn, points, reach_m, season=season)["segments"],
                season=season)


def lay_out(conn, author: str, points: list[tuple[float, float]], code: str,
            name: str | None = None, reach_m: float | None = None, *, season: str | None = None) -> str:
    """Make a new route through the points, along the shortest way over what exists of its season. The season is
    the one its code says (a v after the number: a winter route), and must be the one asked for."""
    code = (code or "").strip()
    if not code:
        raise Invalid(tx("a route needs a code"))
    season = seasons.known(season) if season else seasons.of_code(code)
    unfit = seasons.code_fits(code, season)
    if unfit:
        raise Invalid(unfit)
    if conn.execute("SELECT 1 FROM core.route WHERE lower(code) = lower(%s) AND status = 'active'",
                    (code,)).fetchone():
        raise Conflict(tx("the code {0} is already used by another of your routes", code))
    way = _lay(conn, author, points, reach_m, season=season)
    route_id = str(conn.execute(
        "INSERT INTO core.route (code, code_provisional, reviewed, name, season) VALUES (%s, %s, false, %s, %s) "
        "RETURNING id", (code, "/" in code, (name or "").strip() or None, season)).fetchone()[0])
    _add_legs(conn, route_id, way["edges"])
    if _graph(conn, route_id)["shape"] != "line":
        raise Invalid(tx("that way does not come out as one line"))
    numbers.check(conn, code, route_id=route_id)
    numbers.use(conn, code, route_id, author)
    _event(conn, author, "route.made", route_id,
           {"code": code, "legs": way["stretches"], "laid_out_between": [
               s["place"] or [round(s["lon"], 5), round(s["lat"], 5)] for s in way["stops"]]})
    return route_id


def lay_out_again(conn, route_id: str, version: int, author: str,
                  points: list[tuple[float, float]], reach_m: float | None = None) -> None:
    """Replace the stretches of a route by the shortest way through the points.

    The route stays the same route: its code, name and what is said about it
    are kept, as is what a stretch said for itself where the stretch remains.
    """
    _route(conn, route_id, version)
    way = _lay(conn, author, points, reach_m, season=season_of(conn, route_id))
    said = dict(conn.execute("DELETE FROM core.route_leg WHERE route_id = %s "
                             "RETURNING edge_id::text, maintainers", (route_id,)).fetchall())
    _add_legs(conn, route_id, way["edges"])
    for edge in way["edges"]:
        if said.get(edge) is not None:
            conn.execute("UPDATE core.route_leg SET maintainers = %s WHERE route_id = %s AND edge_id = %s",
                         (said[edge], route_id, edge))
    if _graph(conn, route_id)["shape"] != "line":
        raise Invalid(tx("that way does not come out as one line"))
    _event(conn, author, "route.laid_out_again", route_id,
           {"from_legs": len(said), "to_legs": len(way["edges"]),
            "kept": len(set(said) & set(way["edges"])), "metres": way["length_m"]})
    _touch(conn, route_id, author)


MAPPED_REACH_M = 150     # where an end is dropped, a mapped path or road this near is what is meant
STRAIGHT_M = 10_000      # as far as a way goes straight from one point to the next where nothing is mapped
HOP_M = 500              # two points this near go straight to each other where the mapped way goes far round
_KIND_OF = {"vegnett": "road", "fkb_wfs": "trail"}


def _draw_along(conn, author: str, found: list, from_node: str, from_xy: tuple | None,
                to_node: str, to_xy: tuple | None, *, season: str) -> list[str]:
    """New stretches of yours along a way over the mapped lines, between two junctions.

    One stretch for each run of the same kind of mapped line (paths, roads); a
    few metres of another kind do not make a stretch of their own. Each says
    which mapped lines it follows. The way is tied to the junctions' own spots
    where those are given.
    """
    runs: list[dict] = []
    for part, ref in found:
        if runs and (runs[-1]["source"] == ref[0] or _Paths.along(part) < 5):
            runs[-1]["coords"] += part
            runs[-1]["used"].add(ref)
        else:
            runs.append({"source": ref[0], "coords": list(part), "used": {ref}})
    if len(runs) > 1 and _Paths.along(runs[0]["coords"]) < 5:
        runs[1]["coords"], runs[1]["used"] = runs[0]["coords"] + runs[1]["coords"], runs[0]["used"] | runs[1]["used"]
        runs.pop(0)
    if not runs:
        return []
    if from_xy:
        runs[0]["coords"].insert(0, from_xy)
    if to_xy:
        runs[-1]["coords"].append(to_xy)
    made, here = [], from_node
    for i, run in enumerate(runs):
        tip = run["coords"][-1]
        there = to_node if i == len(runs) - 1 else _node_at(conn, f"SRID=25833;POINT({tip[0]:.2f} {tip[1]:.2f})")
        line = _line(conn, run["coords"])
        if here == there or line["planar"] < NODE_M:
            continue
        edge = _new_edge(conn, author, "ST_SetSRID(ST_GeomFromText(%(wkt)s), 25833)", {"wkt": line["wkt"]},
                         here, there, _KIND_OF.get(run["source"], "trail"), "drawn", None, None, season=season)
        for source, mapped in sorted(run["used"]):
            conn.execute(
                """INSERT INTO core.source_reference
                       (subject_type, subject_id, source_key, external_id, ref_type)
                   VALUES ('edge', %s, %s, %s, 'traced')""", (edge, source, mapped))
        made.append(edge)
        here = there
    return made
