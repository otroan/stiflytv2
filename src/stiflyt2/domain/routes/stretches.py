"""A stretch: its revisions, what it is (kind, marked, signed), and its line put onto the mapped paths and
roads (`_Paths`) or traced over them. Who changed what last, for a page to notice.
"""
from __future__ import annotations

import heapq
import itertools
import math

from stiflyt2.domain.changesets import current_changeset
from stiflyt2.domain.routes.common import BORDER_JOIN_M, CORRIDOR_M, KINDS, NODE_M, REACH_M, _event
from stiflyt2.refusals import Conflict, Invalid, NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows


def _revise(conn, edge_id: str, author: str, origin: str | None = None, wkt: str | None = None,
            nodes: tuple[str, str] | None = None, **facts) -> dict:
    """A new revision of an edge: other geometry, other end nodes, or other facts about the stretch."""
    found = _rows(conn, """
        SELECT r.rev_no, r.kind, r.marked, r.signed, r.maintainers, r.origin, r.a_node, r.b_node,
               round(r.length_m)::int AS length_m
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE e.id = %(id)s AND e.status = 'active' FOR UPDATE OF e""", {"id": edge_id})
    if not found:
        raise NotFound(tx("no such stretch"))
    was = found[0]
    now = {**{k: was[k] for k in ("kind", "marked", "signed", "maintainers")}, **facts}
    revision = conn.execute(
        """INSERT INTO core.edge_revision (edge_id, rev_no, geom, a_node, b_node, kind, origin,
                                           marked, signed, maintainers, changeset_id, author)
           SELECT r.edge_id, (SELECT max(x.rev_no) + 1 FROM core.edge_revision x WHERE x.edge_id = r.edge_id),
                  coalesce(ST_SetSRID(ST_GeomFromText(%(wkt)s), 25833), r.geom),
                  coalesce(%(a)s::uuid, r.a_node), coalesce(%(b)s::uuid, r.b_node),
                  %(kind)s, %(origin)s, %(marked)s, %(signed)s, %(maintainers)s, %(cs)s, %(author)s
           FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
           WHERE e.id = %(id)s RETURNING id""",
        {"id": edge_id, "wkt": wkt, "origin": origin or was["origin"], "author": author,
         "a": nodes[0] if nodes else None, "b": nodes[1] if nodes else None,
         "cs": current_changeset(conn, author), **now}).fetchone()[0]
    conn.execute("""UPDATE core.edge SET current_revision_id = %s, version = version + 1
                    WHERE id = %s""", (revision, edge_id))
    return was


def as_seen(conn, edge_id: str, rev_no: int | None) -> None:
    """Refuse a change to a stretch that somebody has changed since the one asking last saw it.

    A stretch is shared: two people, or a person and an assistant, may have it
    on their maps at once. Whoever comes second is told, and looks again.
    """
    if rev_no is None:
        return
    now = conn.execute("""SELECT r.rev_no, r.author FROM core.edge e
                          JOIN core.edge_revision r ON r.id = e.current_revision_id
                          WHERE e.id = %s AND e.status = 'active' FOR UPDATE OF e""", (edge_id,)).fetchone()
    if now and now[0] != rev_no:
        raise Conflict(tx("{0} has changed that stretch since your map was drawn: look at it as it is now, and do it "
                         "again if it is still wanted", now[1]))


def latest(conn) -> dict | None:
    """The latest thing anybody changed: for a page to notice that it shows what is no longer so."""
    found = _rows(conn, """SELECT seq, at, author, coalesce(through, 'viewer') AS through, type
                           FROM history.event ORDER BY seq DESC LIMIT 1""", {})
    return found[0] if found else None


def set_stretch(conn, edge_id: str, author: str, **facts) -> None:
    """Change what a stretch is, and whether it is marked and signed.

    Given only a kind: a glacier is signed and not marked, water is not marked.
    The stretch is shared, so the change shows on every route that uses it.
    """
    facts = {k: v for k, v in facts.items() if k in ("kind", "marked", "signed", "maintainers")}
    if facts.get("kind") is not None and facts["kind"] not in KINDS:
        raise Invalid(tx("a stretch is one of {0}", ', '.join(KINDS)))
    if facts.get("kind") == "glacier":
        facts = {"marked": False, "signed": True, **facts}
    if facts.get("kind") == "water":
        facts = {"marked": False, **facts}
    was = _revise(conn, edge_id, author, **facts)
    changed = {k: [was[k], v] for k, v in facts.items() if was[k] != v}
    _event(conn, author, "edge.changed", edge_id, changed, subject="edge")


def _order_key(node) -> str:
    """Graph nodes are names and coordinate pairs; the queue needs them comparable."""
    return str(node)


def abroad(geom: str) -> str:
    """SQL that says a point, or a line by its middle, lies outside Norway, where Norway's outline is known
    (`walk.border`, with the planner's network): what lies abroad is not told to Kartverket, and has no signs."""
    point = f"(CASE WHEN GeometryType({geom}) = 'LINESTRING' THEN ST_LineInterpolatePoint({geom}, 0.5) ELSE {geom} END)"
    return (f"(EXISTS (SELECT 1 FROM walk.border) AND NOT EXISTS "
            f"(SELECT 1 FROM walk.border b WHERE ST_Intersects(b.geom, {point})))")


def mapped_lines(conn) -> str:
    """SQL for every mapped line a route can be laid onto: paths, and roads where they are loaded; and abroad,
    where Kartverket maps nothing, the ways of OpenStreetMap that the planner's network has over the border
    (Ole, 2026-12-09: "Lisens er akseptabel inntil videre"). Never OpenStreetMap inside Norway."""
    sql = "SELECT 'fkb_wfs' AS source, id, geom FROM source_index.path"
    road, abroad = conn.execute("""
        SELECT to_regclass('source_index.road') IS NOT NULL,
               CASE WHEN EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'walk') AND has_schema_privilege('walk', 'USAGE')
                    THEN to_regclass('walk.abroad') IS NOT NULL ELSE false END""").fetchone()
    if road:
        sql += " UNION ALL SELECT 'vegnett', id, geom FROM source_index.road"
    if abroad:      # cut at the border: what of a way lies inside Norway is not among them
        sql += " UNION ALL SELECT 'osm', ref, geom FROM walk.abroad"
    return f"({sql})"


class _Paths:
    """Mapped paths and roads as a graph that a way can be found over.

    Lines join where their ends meet. An end lying on the middle of another
    line joins it there too: a path coming out on a road is cut into the road.
    """

    def __init__(self, lines):
        """lines: (ref, coords, cuts). A cut is (fraction along, x, y): another line's end on this one."""
        self.pieces = []            # (ref, coords, key at its start, key at its end)
        self.graph: dict = {}
        self.stops = 0
        self._grid = None
        for ref, coords, cuts in lines:
            for u, v, part in self._split(coords, cuts):
                self.pieces.append((ref, part, u, v))
                self._link(u, v, part, ref)

    @classmethod
    def near(cls, conn, geom, margin: float = CORRIDOR_M, lines: str | None = None, join_m: float = NODE_M) -> _Paths:
        """The mapped lines within the margin of a geometry.

        `lines` is SQL for (source, id, geom) of other lines than those a route can be laid onto; `join_m`, how
        near the end of one line must lie to another for the two to join.
        """
        # Kartverket's lines and OpenStreetMap's over the border are drawn apart and do not share their ends at
        # the border: there an end is joined to the other's line as far off as `BORDER_JOIN_M`.
        rows = conn.execute(f"""
            WITH net AS MATERIALIZED (
                SELECT m.source, m.id, m.geom FROM {lines or mapped_lines(conn)} m
                WHERE ST_DWithin(m.geom, %s::geometry, %s) AND GeometryType(m.geom) = 'LINESTRING')
            SELECT a.source, a.id, ST_AsGeoJSON(a.geom)::json,
                   (SELECT json_agg(json_build_array(ST_LineLocatePoint(a.geom, e.pt),
                                                     ST_X(e.pt), ST_Y(e.pt)))
                    FROM net b, LATERAL (VALUES (ST_StartPoint(b.geom)), (ST_EndPoint(b.geom))) e(pt)
                    WHERE (b.source, b.id) <> (a.source, a.id)
                      AND ST_DWithin(a.geom, e.pt, CASE WHEN (a.source = 'osm') <> (b.source = 'osm') THEN %s ELSE %s END))
            FROM net a""", (geom, margin, BORDER_JOIN_M, join_m)).fetchall()
        return cls([((source, pid), [tuple(c[:2]) for c in g["coordinates"]], cuts or [])
                    for source, pid, g, cuts in rows])

    @staticmethod
    def along(coords) -> float:
        return sum(math.dist(p, q) for p, q in itertools.pairwise(coords))

    @staticmethod
    def _key(point):
        return (round(point[0], 1), round(point[1], 1))

    @classmethod
    def _split(cls, coords, cuts) -> list:
        """The line in pieces, cut where other lines end on it, each piece with the keys of its ends."""
        total = cls.along(coords)
        inner = sorted((f * total, (x, y)) for f, x, y in cuts if 1e-9 < f < 1 - 1e-9)
        pieces, part, start, walked, k = [], [coords[0]], cls._key(coords[0]), 0.0, 0
        for p, q in itertools.pairwise(coords):
            step = math.dist(p, q)
            while k < len(inner) and step > 0 and inner[k][0] <= walked + step:
                t = (inner[k][0] - walked) / step
                at, node = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])), cls._key(inner[k][1])
                pieces.append((start, node, [*part, at]))
                part, start, k = [at], node, k + 1
            part.append(q)
            walked += step
        pieces.append((start, cls._key(coords[-1]), part))
        for f, x, y in cuts:        # ends that nearly meet: a step between them
            if not 1e-9 < f < 1 - 1e-9:
                end = coords[0] if f <= 1e-9 else coords[-1]
                if cls._key(end) != cls._key((x, y)):
                    pieces.append((cls._key(end), cls._key((x, y)), [end, (x, y)]))
        return pieces

    def _link(self, u, v, coords, ref) -> None:
        self.graph.setdefault(u, []).append((v, self.along(coords), coords, ref))
        self.graph.setdefault(v, []).append((u, self.along(coords), coords[::-1], ref))

    CELL_M = 50

    def _cells(self) -> dict:
        """Every part of every piece, by the squares of the ground it passes through."""
        if self._grid is None:
            self._grid = {}
            for n, (_, coords, _, _) in enumerate(self.pieces):
                for i, (p, q) in enumerate(itertools.pairwise(coords)):
                    for cx in range(int(min(p[0], q[0]) // self.CELL_M), int(max(p[0], q[0]) // self.CELL_M) + 1):
                        for cy in range(int(min(p[1], q[1]) // self.CELL_M), int(max(p[1], q[1]) // self.CELL_M) + 1):
                            self._grid.setdefault((cx, cy), []).append((n, i))
        return self._grid

    def _nearest(self, at, parts) -> tuple | None:
        best = None
        for n, i in parts:
            p, q = self.pieces[n][1][i], self.pieces[n][1][i + 1]
            dx, dy = q[0] - p[0], q[1] - p[1]
            t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, (
                (at[0] - p[0]) * dx + (at[1] - p[1]) * dy) / (dx * dx + dy * dy)))
            foot = (p[0] + t * dx, p[1] + t * dy)
            d = math.dist(at, foot)
            if best is None or (d, n, i) < best[:3]:
                best = (d, n, i, foot)
        return best

    def locate(self, at, reach: float) -> dict | None:
        """The nearest point on any mapped line within reach of a point, not yet tied into the network."""
        grid, span = self._cells(), range(-int(reach // self.CELL_M) - 1, int(reach // self.CELL_M) + 2)
        cx, cy = int(at[0] // self.CELL_M), int(at[1] // self.CELL_M)
        best = self._nearest(at, {part for dx in span for dy in span for part in grid.get((cx + dx, cy + dy), ())})
        if best is None or best[0] > reach:
            return None
        _, n, i, foot = best
        ref, coords, _, _ = self.pieces[n]
        return {"tied": True, "piece": n, "ref": ref, "coords": coords, "i": i, "foot": foot}

    def named(self, spot: dict) -> dict:
        """Tie a located point into the network as a stop that a way can start or end at."""
        if "name" not in spot:
            _, coords, u, v = self.pieces[spot["piece"]]
            self.stops += 1
            spot["name"] = f"stop {self.stops}"
            self._link(spot["name"], u, [spot["foot"], *coords[spot["i"]::-1]], spot["ref"])
            self._link(spot["name"], v, [spot["foot"], *coords[spot["i"] + 1:]], spot["ref"])
        return spot

    def attach(self, at, reach: float) -> dict:
        """Tie a point to the nearest point on any mapped line, if one lies within reach."""
        spot = self.locate(at, reach)
        if spot:
            return self.named(spot)
        # Nothing within reach: how far off the nearest is, for saying so.
        best = self._nearest(at, ((n, i) for n, (_, coords, _, _) in enumerate(self.pieces)
                                  for i in range(len(coords) - 1)))
        return {"tied": False, "metres": best[0] if best else None}

    def parts(self, start: dict, end: dict) -> list[tuple[list, tuple]] | None:
        """The shortest way over the lines between two tied points, as its parts in order: (line, which mapped line)."""
        if start["piece"] == end["piece"]:  # on the same piece: the part of it between them
            lo, hi = sorted((start, end), key=lambda a: (a["i"], math.dist(a["coords"][a["i"]], a["foot"])))
            between = [lo["foot"], *lo["coords"][lo["i"] + 1:hi["i"] + 1], hi["foot"]]
            self._link(start["name"], end["name"], between if lo is start else between[::-1],
                       start["ref"])
        first, last = start["name"], end["name"]
        best, queue, came = {first: 0.0}, [(0.0, _order_key(first), first)], {}
        while queue:
            cost, _, here = heapq.heappop(queue)
            if here == last:
                break
            if cost > best.get(here, math.inf):
                continue
            for there, weight, coords, ref in self.graph.get(here, []):
                if cost + weight < best.get(there, math.inf):
                    best[there] = cost + weight
                    came[there] = (here, coords, ref)
                    heapq.heappush(queue, (cost + weight, _order_key(there), there))
        if last not in came:
            return None
        found, here = [], last
        while here != first:
            here, part, ref = came[here]
            found.append((part, ref))
        return found[::-1]

    def reach(self, start: dict, goals: set[str], first: str) -> list[tuple[list, tuple]] | None:
        """The shortest way from a tied point to the nearest of some stops, setting out along its line towards `first`.

        `first` is one of the two ends of the piece the point lies on: the way leaves the point in that direction.
        """
        origin = start["name"]
        best, queue, came = {origin: 0.0}, [], {}
        for there, weight, coords, ref in self.graph.get(origin, []):
            if there == first and weight < best.get(there, math.inf):
                best[there] = weight
                came[there] = (origin, coords, ref)
                heapq.heappush(queue, (weight, _order_key(there), there))
        last = None
        while queue:
            cost, _, here = heapq.heappop(queue)
            if here in goals:
                last = here
                break
            if cost > best.get(here, math.inf):
                continue
            for there, weight, coords, ref in self.graph.get(here, []):
                if there != origin and cost + weight < best.get(there, math.inf):
                    best[there] = cost + weight
                    came[there] = (here, coords, ref)
                    heapq.heappush(queue, (cost + weight, _order_key(there), there))
        if last is None:
            return None
        found, here = [], last
        while here != origin:
            here, part, ref = came[here]
            found.append((part, ref))
        return found[::-1]

    def way(self, start: dict, end: dict) -> tuple[list, set] | None:
        """The shortest way over the lines between two tied points, and the lines it uses."""
        found = self.parts(start, end)
        if found is None:
            return None
        return [c for part, _ in found for c in part], {ref for _, ref in found}


def _line(conn, coords) -> dict:
    """A line in map coordinates as text, as GeoJSON and with its length on the ground."""
    coords = [c for i, c in enumerate(coords) if i == 0 or math.dist(c, coords[i - 1]) > 0.05]
    if len(coords) < 2:
        coords = [coords[0], coords[0]]
    wkt = "LINESTRING(" + ",".join(f"{x:.2f} {y:.2f}" for x, y in coords) + ")"
    geometry, length = conn.execute(
        """SELECT ST_AsGeoJSON(ST_Transform(g, 4326), 6)::json,
                  round(ST_Length(ST_Transform(g, 4326)::geography))::int
           FROM (SELECT ST_SetSRID(ST_GeomFromText(%s), 25833) AS g) x""", (wkt,)).fetchone()
    return {"wkt": wkt, "geometry": geometry, "length_m": length, "planar": _Paths.along(coords)}


def _trace(conn, edge_id: str) -> dict:
    """The mapped path between the two ends of a stretch, found over the path network."""
    found = _rows(conn, """
        SELECT r.geom, r.kind, ST_X(a.geom) AS ax, ST_Y(a.geom) AS ay, ST_X(b.geom) AS bx,
               ST_Y(b.geom) AS by, ST_Length(r.geom) AS planar,
               round(r.length_m)::int AS length_m
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
        JOIN core.node a ON a.id = r.a_node JOIN core.node b ON b.id = r.b_node
        WHERE e.id = %(id)s AND e.status = 'active'""", {"id": edge_id})
    if not found:
        raise NotFound(tx("no such stretch"))
    edge = found[0]
    if edge["kind"] in ("water", "glacier"):
        raise Invalid(tx("a crossing has no mapped path to follow"))
    paths = _Paths.near(conn, edge["geom"])
    if not paths.pieces:
        raise Invalid(tx("no mapped paths are loaded along this stretch"))
    a, b = (edge["ax"], edge["ay"]), (edge["bx"], edge["by"])
    start, end = paths.attach(a, REACH_M), paths.attach(b, REACH_M)
    for tied in (start, end):
        if not tied["tied"]:
            raise Invalid(tx("no mapped path within {0} m of one end of this stretch (the nearest is {1} m away)", REACH_M, round(tied['metres'])))
    way = paths.way(start, end)
    if not way:
        raise Invalid(tx("the mapped paths do not connect the two ends of this stretch"))
    line = _line(conn, [a, *way[0], b])
    if line["planar"] > 3 * edge["planar"] + 500:
        raise Invalid(tx("the mapped way between the two ends is {0} m, against {1} m now, so it is probably not the "
                        "same path", round(line['planar']), round(edge['planar'])))
    return {**line, "was_m": edge["length_m"], "paths": sorted(way[1])}


VIA_REACH_M = 25   # a clicked point this near a mapped path is taken to mean the path


def _locate(coords, p) -> float:
    """How far along a line its nearest point to p lies."""
    best, walked = (math.inf, 0.0), 0.0
    for u, v in itertools.pairwise(coords):
        dx, dy = v[0] - u[0], v[1] - u[1]
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, (
            (p[0] - u[0]) * dx + (p[1] - u[1]) * dy) / (dx * dx + dy * dy)))
        d = math.dist(p, (u[0] + t * dx, u[1] + t * dy))
        step = math.hypot(dx, dy)
        if d < best[0]:
            best = (d, walked + t * step)
        walked += step
    return best[1]


def _between(coords, lo: float, hi: float) -> list:
    """The part of a line between two distances along it, both ends included."""
    out, walked = [], 0.0
    for u, v in itertools.pairwise(coords):
        step = math.dist(u, v)
        for at in (lo, hi):
            if walked <= at <= walked + step and step > 0:
                t = (at - walked) / step
                out.append((at, (u[0] + t * (v[0] - u[0]), u[1] + t * (v[1] - u[1]))))
        if lo < walked + step < hi:
            out.append((walked + step, v))
        walked += step
    out.sort(key=lambda x: x[0])
    points = [q for i, (_, q) in enumerate(out) if i == 0 or math.dist(q, out[i - 1][1]) > 1e-6]
    return points or [coords[0] if lo <= 0 else coords[-1]]


def _follow(conn, a, b, via: list, end_reach: float = REACH_M) -> tuple[list, set, int]:
    """A line from a to b through the points, along mapped paths wherever they join two stops.

    Each stop is tied to the nearest mapped path within reach. Between two
    tied stops the line takes the way over the paths, unless that is a long
    way round; otherwise it runs straight. Returns the line, the paths used
    and how many of its parts follow a path.
    """
    stops = [a, *via, b]
    paths = _Paths.near(
        conn, "SRID=25833;LINESTRING(" + ",".join(f"{x:.2f} {y:.2f}" for x, y in stops) + ")")
    tied = [paths.attach(p, end_reach if i in (0, len(stops) - 1) else VIA_REACH_M)
            for i, p in enumerate(stops)]
    coords, used, followed = [a], set(), 0
    for i in range(len(stops) - 1):
        way = paths.way(tied[i], tied[i + 1]) if tied[i]["tied"] and tied[i + 1]["tied"] else None
        if way and _Paths.along(way[0]) > 4 * math.dist(stops[i], stops[i + 1]) + 200:
            way = None      # a long way round is not what was meant
        if way:
            coords += way[0]
            used |= way[1]
            followed += 1
        last = i + 1 == len(stops) - 1
        if last or not tied[i + 1]["tied"]:
            coords.append(stops[i + 1])     # an end stays where it is; a free point is kept as clicked
        elif not way:
            coords.append(tied[i + 1]["foot"])
    return coords, used, followed


def _lies_on(conn, edge_id: str, wkt: str) -> bool:
    """Whether a stretch's line is this line already, to half a metre."""
    return conn.execute(
        """SELECT ST_HausdorffDistance(r.geom, ST_SetSRID(ST_GeomFromText(%s), 25833)) < 0.5
           FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
           WHERE e.id = %s""", (wkt, edge_id)).fetchone()[0]


def snap_preview(conn, edge_id: str) -> dict:
    """What snapping a stretch to the mapped path would give, without changing anything."""
    traced = _trace(conn, edge_id)
    return {k: traced[k] for k in ("geometry", "length_m", "was_m")}


def snap(conn, edge_id: str, author: str) -> dict:
    """Replace a stretch's line with the mapped path between its two ends.

    The ends stay where they are. The stretch is shared, so the new line shows
    on every route that uses it. The earlier line remains as the old revision.
    """
    traced = _trace(conn, edge_id)
    if _lies_on(conn, edge_id, traced["wkt"]):
        raise Conflict(tx("this stretch already follows the mapped path"))
    before = _revise(conn, edge_id, author, origin="edited", wkt=traced["wkt"])
    for source, line in traced["paths"]:
        conn.execute(
            """INSERT INTO core.source_reference
                   (subject_type, subject_id, source_key, external_id, ref_type)
               VALUES ('edge', %s, %s, %s, 'traced')""", (edge_id, source, line))
    _event(conn, author, "edge.snapped", edge_id,
           {"from_m": traced["was_m"], "to_m": traced["length_m"], "paths": len(traced["paths"])},
           subject="edge")
    return {**{k: traced[k] for k in ("geometry", "length_m", "was_m")}, "undo_rev": before["rev_no"]}


def snap_meeting(conn, node_id: str, author: str, dry_run: bool = False) -> dict:
    """Lay every stretch that meets at a junction on the mapped path between its ends: each that has one and does
    not follow it already. For when a junction has been moved onto a path, and the stretches there are to lie on
    it as well. One action; dry, what it would give. A stretch is shared, so each line shows on every route on it."""
    if not conn.execute("SELECT 1 FROM core.node WHERE id = %s AND status = 'active'", (node_id,)).fetchone():
        raise NotFound(tx("no such junction"))
    meeting = _rows(conn, """
        SELECT e.id::text AS edge, (SELECT string_agg(t.code, ', ' ORDER BY t.code) FROM core.route_leg l
                                    JOIN core.route t ON t.id = l.route_id AND t.status = 'active'
                                    WHERE l.edge_id = e.id) AS routes
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE e.status = 'active' AND %(n)s IN (r.a_node, r.b_node) AND r.a_node <> r.b_node
          AND r.kind NOT IN ('water', 'glacier', 'connector') ORDER BY e.id""", {"n": node_id})
    told = []
    for stretch in meeting:
        try:
            traced = _trace(conn, stretch["edge"])
            if _lies_on(conn, stretch["edge"], traced["wkt"]):
                continue
            if not dry_run:
                snap(conn, stretch["edge"], author)
        except (Invalid, Conflict, NotFound):
            continue        # no mapped path between its ends: it lies as it did
        told.append({"edge_id": stretch["edge"], "routes": stretch["routes"],
                     "length_m": traced["length_m"], "was_m": traced["was_m"]})
    return {"stretches": told}
