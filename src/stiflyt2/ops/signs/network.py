"""The routes as the signs see them (`_Network`): the junctions and the stretches out of each, the places they
lead to and the glaciers and boats on the way; and the spots on a route where people have put sign sites.
"""
from __future__ import annotations

import heapq
import math

from stiflyt2 import seasons
from stiflyt2.domain import identity
from stiflyt2.domain.routes import abroad as routes_abroad
from stiflyt2.ops.signs.common import _LEN, BEARING_OVER_M, DESTINATIONS, STUB_M, VIA, bearing
from stiflyt2.refusals import NotFound
from stiflyt2.sql import rows as _rows


class _Network:
    """Every route of a season in use, as walked: its stretches from junction to junction, and what lies at the
    junctions. A winter route never runs over a summer stretch, so the two seasons' signs have nothing to do with
    each other, but for the places both lead to."""

    def __init__(self, conn, season: str = seasons.SUMMER) -> None:
        self.season = season
        legs = _rows(conn, f"""
            SELECT t.code, e.id::text AS edge, r.kind, r.a_node::text AS a, r.b_node::text AS b, {_LEN} AS metres
            FROM core.route t JOIN core.route_leg l ON l.route_id = t.id
            JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision r ON r.id = e.current_revision_id
            WHERE t.status = 'active' AND t.season = %(season)s AND t.discontinued_since IS NULL
              AND t.unpublished_why IS NULL AND r.a_node <> r.b_node""", {"season": season})
        self.of_route: dict[str, dict[str, list[dict]]] = {}      # route -> junction -> the stretches of it there
        self.at: dict[str, dict[str, dict]] = {}                  # junction -> stretch -> the stretch
        self.routes_at: dict[str, set[str]] = {}
        self.routes_on: dict[str, set[str]] = {}                  # stretch -> the routes that walk it
        self.metres = {leg["edge"]: leg["metres"] for leg in legs}
        for leg in legs:
            self.routes_on.setdefault(leg["edge"], set()).add(leg["code"])
            for here, there in ((leg["a"], leg["b"]), (leg["b"], leg["a"])):
                way = {"edge": leg["edge"], "to": there, "metres": leg["metres"], "kind": leg["kind"]}
                self.of_route.setdefault(leg["code"], {}).setdefault(here, []).append(way)
                self.at.setdefault(here, {})[leg["edge"]] = way
                self.routes_at.setdefault(here, set()).add(leg["code"])
        self.node = {n["id"]: n for n in _rows(conn, """
            SELECT n.id::text AS id, ST_X(n.geom) AS x, ST_Y(n.geom) AS y,
                   p.id::text AS place, p.name, p.kind
            FROM core.node n LEFT JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
            WHERE n.id = ANY(%(ids)s::uuid[])""", {"ids": list(self.at)})}
        # Sign sites at a spot on a stretch. Each is a place to stand on the way, with a way to either end.
        # The junctions abroad (a route that leads on over the border): no signs of ours stand there.
        self.abroad = {n for (n,) in conn.execute(
            f"SELECT n.id::text FROM core.node n WHERE n.id = ANY(%s::uuid[]) AND {routes_abroad('n.geom')}",
            (list(self.at),))}
        self.spots = _spots(conn)
        self.spot = {spot["id"]: spot for spot in self.spots}
        # Where a route leads on to past the place at one of its ends (over the border), and how far on.
        self.onward = {code: (place, to, metres) for code, place, to, metres in conn.execute(
            """SELECT code, onward_from::text, onward_to, onward_m FROM core.route
               WHERE status = 'active' AND season = %s AND onward_from IS NOT NULL""", (season,))}
        for spot in self.spots:
            self.node[spot["id"]] = {"id": spot["id"], "x": spot["x"], "y": spot["y"], "place": None, "name": None,
                                     "kind": None}

    def place(self, node: str) -> str | None:
        return self.node[node]["place"]

    def is_end(self, node: str) -> bool:
        # Only the routes that meet at the junction can end there: asked of them, not of every route (4.9 → 2.4 s).
        return any(len(self.of_route[route].get(node, ())) == 1 for route in self.routes_at.get(node, ()))

    def has_post(self, node: str) -> bool:
        if len(self.at[node]) >= 3 or self.node[node]["kind"] in DESTINATIONS:
            return True
        # In the winter an end that is at no place has no post: many are where the line of the ski trails stops, and
        # nowhere anybody arrives (decided 2026-12-27). A person can put a site there.
        return self.is_end(node) and (self.season == seasons.SUMMER or bool(self.place(node)))

    def turns_back(self, came: frozenset, on: frozenset) -> bool:
        """Whether going on over some stretches is going back over those one came by: any of them, or in the winter
        more of them than the short stretch the routes share at a hut."""
        both = came & on
        if self.season == seasons.SUMMER or not both:
            return bool(both)
        return sum(self.metres[edge] for edge in both) > STUB_M

    def reach(self, route: str, start: str, first: dict) -> list[dict]:
        """Where a sign at `start` points along `first` on this route: the next hut or parking, or the route's end."""
        home, ways, found = self.place(start), self.of_route[route], []
        stack = [({**first, "from": start}, 0.0, None, frozenset())]
        while stack:
            way, so_far, via, walked = stack.pop()
            if way["kind"] in VIA and via is None:          # from here it is over ice or by boat: the sign says how far to there
                via = {"kind": way["kind"], "after_m": so_far, "from": way["from"]}
            here, so_far, walked = way["to"], so_far + way["metres"], walked | {way["edge"]}
            spot = self.node[here]
            onward = [w for w in ways.get(here, ()) if w["edge"] not in walked]
            arrived = spot["kind"] in DESTINATIONS and spot["place"] != home
            if here == start:
                continue                                    # round and back: no sign to where one stands
            if arrived or not onward:
                if spot["place"] == home and home is not None:
                    continue                                # the route ends inside the place the post is at
                sign = {"to_type": "place" if spot["place"] else "node", "to_id": spot["place"] or here,
                        "name": spot["name"], "kind": spot["kind"], "metres": so_far, "via": via, "way": walked}
                on = self.onward.get(route)
                if on and spot["place"] and on[0] == spot["place"]:
                    # The route leads on past this place, over the border: the sign says where to, and how far in all.
                    sign.update(name=on[1], metres=so_far + on[2], beyond=spot["name"])
                found.append(sign)
                continue
            stack.extend(({**w, "from": here}, so_far, via, walked) for w in onward)
        return found

    def shortest(self, start: str, first: list[dict] | None, goals: set[str], spot: dict | None = None) -> list[dict] | None:
        """The shortest way over the routes from a junction to one of some junctions, or to a spot on a stretch.

        `first`: the ways out, where the start is itself a spot on a stretch.
        Given as the stretches walked, each with where it is walked from.
        """
        best, came = {start: 0.0}, {}
        heap = [(0.0, start)]
        while heap:
            so_far, here = heapq.heappop(heap)
            if so_far > best.get(here, math.inf):
                continue
            for way in (first if here == start and first is not None else self.at.get(here, {}).values()):
                there = so_far + way["metres"]
                if there < best.get(way["to"], math.inf):
                    best[way["to"]], came[way["to"]] = there, (here, way)
                    heapq.heappush(heap, (there, way["to"]))
        last = None
        if spot:        # the last of the way is along the spot's own stretch, from whichever end is nearer by
            ends = [(best[n] + m, n, m) for n, m in ((spot["a"], spot["to_a_m"]), (spot["b"], spot["to_b_m"])) if n in best]
            if not ends:
                return None
            _, end, metres = min(ends)
            last = {"edge": spot["edge"], "to": spot["id"], "metres": metres, "kind": spot["kind"], "from": end}
        else:
            reached = [n for n in goals if n in best and n != start]
            if not reached:
                return None
            end = min(reached, key=best.get)
        walked = [last] if last else []
        while end != start:
            before, way = came[end]
            walked.append({**way, "from": before})
            end = before
        return walked[::-1]

    def along(self, edges: list[str]) -> list[str]:
        """The routes a way follows, in order: each for as long as it lasts."""
        def lasts(code: str, i: int) -> int:
            j = i
            while j < len(edges) and code in self.routes_on.get(edges[j], ()):
                j += 1
            return j - i

        routes, i = [], 0
        while i < len(edges):
            on = sorted(self.routes_on.get(edges[i], ()), key=lambda c: (len(c), c))
            if not on:
                i += 1
                continue
            far = [lasts(code, i) for code in on]
            routes.append(on[far.index(max(far))])
            i += max(far)
        return routes


def _spots(conn) -> list[dict]:
    """The spots on a route that people have put sign sites at: where on which stretch, and the ways from there.

    A spot keeps the stretch it was put on. When that stretch has been
    divided or replaced since, it is on the one of those that it lies nearest.
    """
    spots = []
    for point in _rows(conn, """
            SELECT sp.id::text AS id, sp.edge_id::text AS edge,
                   EXISTS (SELECT 1 FROM ops.sign_site s WHERE s.at_type = 'point' AND s.at_id = sp.id) AS site
            FROM ops.sign_point sp WHERE NOT sp.removed"""):
        try:
            now = identity.current(conn, "edge", point["edge"])["now"]
        except NotFound:
            continue
        found = _rows(conn, f"""
            SELECT e.id::text AS edge, r.kind, r.a_node::text AS a, r.b_node::text AS b,
                   ST_X(c.at) AS x, ST_Y(c.at) AS y, l.f * {_LEN} AS to_a_m, (1 - l.f) * {_LEN} AS to_b_m,
                   ST_X(c.back) AS ax, ST_Y(c.back) AS ay, ST_X(c.onward) AS bx, ST_Y(c.onward) AS by
            FROM ops.sign_point sp JOIN core.edge e ON e.id = ANY(%(now)s::uuid[]) AND e.status = 'active'
            JOIN core.edge_revision r ON r.id = e.current_revision_id,
            LATERAL (SELECT ST_LineLocatePoint(r.geom, sp.geom) AS f,
                            %(over)s / greatest(ST_Length(r.geom), 0.01) AS step) l,
            LATERAL (SELECT ST_LineInterpolatePoint(r.geom, l.f) AS at,
                            ST_LineInterpolatePoint(r.geom, greatest(0, l.f - l.step)) AS back,
                            ST_LineInterpolatePoint(r.geom, least(1, l.f + l.step)) AS onward) c
            WHERE sp.id = %(id)s ORDER BY ST_Distance(r.geom, sp.geom) LIMIT 1""",
            {"now": now, "id": point["id"], "over": BEARING_OVER_M})
        if found:
            f = found[0]
            spots.append({"id": point["id"], "site": point["site"], **{k: f[k] for k in ("edge", "kind", "a", "b", "x", "y", "to_a_m", "to_b_m")},
                          "leaves_a": bearing((f["x"], f["y"]), (f["ax"], f["ay"])),
                          "leaves_b": bearing((f["x"], f["y"]), (f["bx"], f["by"]))})
    return spots
