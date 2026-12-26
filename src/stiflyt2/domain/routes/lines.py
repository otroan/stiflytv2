"""Lines and junctions changed by hand: a stretch drawn, bent or put back to a revision; a junction moved, along
a stretch or onto another junction; a stretch added to a route or divided. Two stretches that leave a junction
together are laid on one line as far as they go together.
"""
from __future__ import annotations

import itertools
import math

from stiflyt2.domain import identity
from stiflyt2.domain.places import Conflict, Invalid, NotFound
from stiflyt2.domain.routes.common import (
    _LEN,
    NODE_M,
    REACH_M,
    _add_legs,
    _event,
    _graph,
    _new_edge,
    _reorder,
    _route,
    _segment_edges,
    _touch,
    season_of,
)
from stiflyt2.domain.routes.pieces import remove_leg, take_away
from stiflyt2.domain.routes.stretches import (
    _between,
    _follow,
    _line,
    _locate,
    _Paths,
    _revise,
    mapped_lines,
)
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

MOVE_M = 500     # as far as a junction is moved in one go
DRAWN_POINTS = 2000


def redraw(conn, edge_id: str, author: str, points: list[tuple[float, float]], *,
           follow: bool = False, dry_run: bool = False) -> dict:
    """Replace a stretch's line with one laid through these points (lon, lat).

    The ends stay at the stretch's two nodes, and the points may run from
    either end. With follow, the line takes the mapped paths between the
    points wherever they join them, and runs straight elsewhere; without, it
    is straight from point to point. A dry run returns the line and changes
    nothing. The stretch is shared, so the line shows on every route using it.
    """
    if len(points) > DRAWN_POINTS:
        raise Invalid(tx("a drawn line has at most {0} points", DRAWN_POINTS))
    found = conn.execute(f"""
        SELECT ST_X(a.geom), ST_Y(a.geom), ST_X(b.geom), ST_Y(b.geom), ST_Length(r.geom),
               round({_LEN})::int
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
        JOIN core.node a ON a.id = r.a_node JOIN core.node b ON b.id = r.b_node
        WHERE e.id = %s AND e.status = 'active'""", (edge_id,)).fetchone()
    if not found:
        raise NotFound(tx("no such stretch"))
    a, b, was, was_m = found[:2], found[2:4], found[4], found[5]
    xy = conn.execute("""
        SELECT ST_X(p.g), ST_Y(p.g)
        FROM unnest(%s::float8[], %s::float8[]) WITH ORDINALITY AS t(lon, lat, i),
             LATERAL (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(t.lon, t.lat), 4326), 25833) AS g) p
        ORDER BY t.i""", ([p[0] for p in points], [p[1] for p in points])).fetchall()
    if xy and (math.dist(xy[0], a) + math.dist(xy[-1], b)
               > math.dist(xy[0], b) + math.dist(xy[-1], a)):
        xy.reverse()        # drawn from the other end
    reach = max(2000, 2 * was)
    if any(min(math.dist(q, a), math.dist(q, b)) > reach for q in xy):
        raise Invalid(tx("a point of the drawn line lies far from the stretch"))
    coords, used, followed = _follow(conn, a, b, xy) if follow else ([a, *xy, b], set(), 0)
    line = _line(conn, coords)
    result = {"geometry": line["geometry"], "length_m": line["length_m"], "was_m": was_m,
              "parts": len(xy) + 1, "followed": followed}
    if dry_run:
        return result
    result["undo_rev"] = _revise(conn, edge_id, author, origin="edited", wkt=line["wkt"])["rev_no"]
    for source, line in sorted(used):
        conn.execute(
            """INSERT INTO core.source_reference
                   (subject_type, subject_id, source_key, external_id, ref_type)
               VALUES ('edge', %s, %s, %s, 'traced')""", (edge_id, source, line))
    _event(conn, author, "edge.redrawn", edge_id,
           {"from_m": was_m, "to_m": line["length_m"], "points": len(xy), "followed": followed},
           subject="edge")
    return result


PULL_M = 500     # as far as a line is pulled in one go


FREE = ("glacier", "water", "off_trail")    # stretches drawn by hand over ground with no path: a line of straights
FREE_PULL_M = 10_000


def _stretched(old: list, at: float, to: tuple, near: float) -> list:
    """A line of straights pulled like a rubber band: the point that was grabbed goes to the spot.

    Grabbed at one of its corners, that corner moves. Grabbed between two, a new
    corner is made there. A corner let go on the one before or after it goes
    away. The two ends stay where they are.
    """
    walked = [0.0, *itertools.accumulate(math.dist(p, q) for p, q in itertools.pairwise(old))]
    corner = min(range(len(old)), key=lambda i: abs(walked[i] - at))
    if 0 < corner < len(old) - 1 and abs(walked[corner] - at) <= near:
        if min(math.dist(to, old[corner - 1]), math.dist(to, old[corner + 1])) <= near:
            return [*old[:corner], *old[corner + 1:]]
        return [*old[:corner], to, *old[corner + 1:]]
    after = next(i for i in range(1, len(old)) if walked[i] >= at or i == len(old) - 1)
    return [*old[:after], to, *old[after:]]


def bend(conn, edge_id: str, author: str, grab: tuple[float, float], drop: tuple[float, float],
         dry_run: bool = False, corner_m: float = 25.0) -> dict:
    """Pull a stretch, where it was grabbed, over to another spot (both as lon, lat).

    Only the line near the grab changes: a part three times as long as the pull
    to each side, at least 50 m. That part is laid through the spot, along the
    mapped paths and roads where they join it up, and straight otherwise. The
    rest of the line, and both ends, stay as they are.

    A stretch over a glacier, over water or through the terrain has no path to
    follow and is a line of straights. It is pulled like a rubber band instead:
    the corner that was grabbed (within corner_m) moves, or a new corner is
    made where it was grabbed, however far it is pulled.
    """
    found = conn.execute(f"""
        SELECT ST_AsGeoJSON(r.geom)::json, round({_LEN})::int, r.kind,
               ST_X(g.p), ST_Y(g.p), ST_X(d.p), ST_Y(d.p)
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
             LATERAL (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 25833) AS p) g,
             LATERAL (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 25833) AS p) d
        WHERE e.id = %s AND e.status = 'active'""", (*grab, *drop, edge_id)).fetchone()
    if not found:
        raise NotFound(tx("no such stretch"))
    old, was_m, kind = [tuple(c[:2]) for c in found[0]["coordinates"]], found[1], found[2]
    grabbed, to = found[3:5], found[5:7]
    at = _locate(old, grabbed)
    on_line = _between(old, at, at)[0]
    pull = math.dist(on_line, to)
    if math.dist(grabbed, on_line) > max(100, 4 * corner_m):
        raise Invalid(tx("the stretch was not grabbed on its line"))
    if kind in FREE:
        if pull > FREE_PULL_M:
            raise Invalid(tx("that is {0} km away: a line is pulled at most {1} km at a time", format(pull / 1000, '.0f'), FREE_PULL_M // 1000))
        line = _line(conn, _stretched(old, at, to, corner_m))
        result = {"geometry": line["geometry"], "length_m": line["length_m"], "was_m": was_m,
                  "pulled_m": round(pull, 1), "followed": False, "corners": len(old)}
        if dry_run:
            return result
        result["undo_rev"] = _revise(conn, edge_id, author, origin="edited", wkt=line["wkt"])["rev_no"]
        _event(conn, author, "edge.bent", edge_id,
               {"from_m": was_m, "to_m": line["length_m"], "pulled_m": round(pull, 1), "followed": False}, subject="edge")
        return result
    if pull > PULL_M:
        raise Invalid(tx("that is {0} m away: a line is pulled at most {1} m at a time", format(pull, '.0f'), PULL_M))
    reach = max(3 * pull, 50)
    head = _between(old, 0, max(0.0, at - reach))
    tail = _between(old, min(_Paths.along(old), at + reach), _Paths.along(old))
    if head[0] != old[0]:
        head.insert(0, old[0])
    if tail[-1] != old[-1]:
        tail.append(old[-1])    # the ends stay exactly where the junctions are
    middle, used, followed = _follow(conn, head[-1], tail[0], [to], end_reach=min(REACH_M, pull + 15))
    line = _line(conn, [*head[:-1], *middle, *tail[1:]])
    result = {"geometry": line["geometry"], "length_m": line["length_m"], "was_m": was_m,
              "pulled_m": round(pull, 1), "followed": followed > 0}
    if dry_run:
        return result
    result["undo_rev"] = _revise(conn, edge_id, author, origin="edited", wkt=line["wkt"])["rev_no"]
    for source, mapped in sorted(used):
        conn.execute(
            """INSERT INTO core.source_reference
                   (subject_type, subject_id, source_key, external_id, ref_type)
               VALUES ('edge', %s, %s, %s, 'traced')""", (edge_id, source, mapped))
    _event(conn, author, "edge.bent", edge_id,
           {"from_m": was_m, "to_m": line["length_m"], "pulled_m": round(pull, 1),
            "followed": followed > 0}, subject="edge")
    return result


def restore(conn, edge_id: str, rev_no: int, author: str) -> None:
    """Give a stretch back the line and the facts it had at an earlier revision: undo."""
    old = conn.execute("""
        SELECT ST_AsText(o.geom), o.kind, o.marked, o.signed,
               (o.a_node, o.b_node) = (r.a_node, r.b_node)
               AND ST_Distance(ST_StartPoint(o.geom), a.geom) + ST_Distance(ST_EndPoint(o.geom), b.geom) < 0.5
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
        JOIN core.edge_revision o ON o.edge_id = e.id AND o.rev_no = %s
        JOIN core.node a ON a.id = r.a_node JOIN core.node b ON b.id = r.b_node
        WHERE e.id = %s AND e.status = 'active'""", (rev_no, edge_id)).fetchone()
    if not old:
        raise NotFound(tx("no such earlier line"))
    if not old[4]:
        raise Conflict(tx("the ends of the stretch have moved since, so the earlier line no longer fits"))
    _revise(conn, edge_id, author, origin="edited", wkt=old[0], kind=old[1], marked=old[2],
            signed=old[3])
    _event(conn, author, "edge.restored", edge_id, {"to_revision": rev_no}, subject="edge")


def merge_node(conn, node_id: str, into_id: str, author: str) -> dict:
    """Join one junction to another: every stretch that met at the first now meets at the second.

    A stretch that ran between the two is left with nowhere to go, and is taken
    out of the routes that used it. The first junction is retired.
    """
    found = {str(n): (place, primary) for n, place, primary in conn.execute("""
        SELECT n.id, n.place_id, EXISTS (SELECT 1 FROM core.place p WHERE p.primary_node_id = n.id)
        FROM core.node n WHERE n.id = ANY(%s::uuid[]) AND n.status = 'active' FOR UPDATE""",
        ([node_id, into_id],))}
    if node_id == into_id or len(found) != 2:
        raise NotFound(tx("no such pair of junctions"))
    if found[node_id][0] and found[node_id][0] != found[into_id][0]:
        raise Invalid(tx("that is an arrival point of a place: take it out of the place first"))
    apart, to = conn.execute("""SELECT ST_Distance(a.geom, b.geom), b.geom FROM core.node a, core.node b
                                WHERE a.id = %s AND b.id = %s""", (node_id, into_id)).fetchone()
    if apart > MOVE_M:
        raise Invalid(tx("they are {0} m apart: junctions are joined over at most {1} m", format(apart, '.0f'), MOVE_M))
    meeting = conn.execute("""
        SELECT e.id::text, r.a_node::text, r.b_node::text, ST_AsText(
                   CASE WHEN r.b_node = %(n)s THEN ST_SetPoint(x.g, -1, %(to)s::geometry) ELSE x.g END)
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
             LATERAL (SELECT CASE WHEN r.a_node = %(n)s THEN ST_SetPoint(r.geom, 0, %(to)s::geometry)
                                  ELSE r.geom END AS g) x
        WHERE e.status = 'active' AND %(n)s IN (r.a_node, r.b_node)""",
        {"n": node_id, "to": to}).fetchall()
    dropped = 0
    for edge, a, b, wkt in meeting:
        a, b = (into_id if a == node_id else a), (into_id if b == node_id else b)
        if a == b:      # it ran between the two junctions, or back to where it started
            for (route_id,) in conn.execute(
                    "DELETE FROM core.route_leg WHERE edge_id = %s RETURNING route_id", (edge,)).fetchall():
                _reorder(conn, str(route_id))
                _event(conn, author, "route.leg_removed", str(route_id),
                       {"edge_id": edge, "because": "its two ends were joined"})
                _touch(conn, str(route_id), author)
            conn.execute("UPDATE core.edge SET status = 'retired', version = version + 1 WHERE id = %s",
                         (edge,))
            dropped += 1
        else:
            _revise(conn, edge, author, origin="edited", wkt=wkt, nodes=(a, b))
    if found[node_id][1]:
        conn.execute("UPDATE core.place SET primary_node_id = %s, version = version + 1 "
                     "WHERE primary_node_id = %s", (into_id, node_id))
    conn.execute("UPDATE core.node SET status = 'retired', place_id = NULL, version = version + 1 "
                 "WHERE id = %s", (node_id,))
    identity.succeed(conn, "node", node_id, [into_id], "joined")
    _event(conn, author, "node.merged", node_id,
           {"into": into_id, "metres": round(apart, 1), "stretches": len(meeting) - dropped,
            "dropped": dropped}, subject="node")
    return {"moved_m": round(apart, 1), "stretches": len(meeting) - dropped, "dropped": dropped}


ALONG_M = 5      # a junction dropped this far along one of its own stretches, or further, has been moved along it


def _own_stretch_at(conn, node_id: str, at, reach: float) -> dict | None:
    """The stretch that meets at a junction and that a spot lies on, where the junction has been moved along it:
    the nearest of them within reach, how far off its line the spot lies, and how far along it from the junction."""
    found = _rows(conn, """
        SELECT e.id::text AS edge, r.kind, e.season, r.a_node = %(n)s AS from_a,
               ST_Distance(s.g, %(at)s::geometry) AS off, ST_LineLocatePoint(s.g, %(at)s::geometry) AS f,
               ST_Length(s.g) AS planar
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
             LATERAL (SELECT CASE WHEN r.a_node = %(n)s THEN r.geom ELSE ST_Reverse(r.geom) END AS g) s
        WHERE e.status = 'active' AND %(n)s IN (r.a_node, r.b_node) AND r.a_node <> r.b_node
          AND r.kind <> 'connector' AND ST_DWithin(s.g, %(at)s::geometry, %(reach)s)
        ORDER BY off LIMIT 1""", {"n": node_id, "at": at, "reach": reach})
    if not found:
        return None
    own = found[0]
    along = own["f"] * own["planar"]
    # Along it, and not aside from it: a junction moved a few metres off its line has not been moved along it.
    if along < max(ALONG_M, 2 * own["off"]) or own["planar"] - along < SPLIT_END_M:
        return None
    return {**own, "along_m": along}


def _move_along(conn, node_id: str, author: str, own: dict, dry_run: bool) -> dict:
    """A junction moved along one of its own stretches: the stretch is cut back to the new spot.

    Another stretch there that leaves the junction by the same line (two stretches laid on a path step over to a
    junction that lies beside it, both by the same few metres) is cut back to the spot with it: the routes do
    not go out to where the junction lay and back. Of the rest, where one carries the same routes on (they run
    over both, through the junction, or over it and one that is cut back), it is carried on along what was cut
    off, so that those routes go as they did. The ends of the others move to the new spot, as when a junction is
    moved anywhere else: their lines are for the person to lay anew.
    """
    others = _rows(conn, """
        SELECT e.id::text AS edge, r.kind, e.season, r.a_node::text AS a, r.b_node::text AS b,
               ARRAY(SELECT x.route_id::text FROM core.route_leg x JOIN core.route t ON t.id = x.route_id
                     AND t.status = 'active' WHERE x.edge_id = e.id) AS routes,
               CASE WHEN r.a_node <> r.b_node AND r.kind <> 'connector' AND ST_Length(o.g) - %(along)s >= %(least)s
                    THEN ST_HausdorffDistance(ST_LineSubstring(o.g, 0, %(along)s / ST_Length(o.g)), c.piece) <= %(near)s
                    ELSE false END AS beside, %(along)s / ST_Length(o.g) AS f
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
             LATERAL (SELECT CASE WHEN r.a_node = %(n)s THEN r.geom ELSE ST_Reverse(r.geom) END AS g) o,
             (SELECT ST_LineSubstring(CASE WHEN v.a_node = %(n)s THEN v.geom ELSE ST_Reverse(v.geom) END, 0, %(f)s) AS piece
              FROM core.edge w JOIN core.edge_revision v ON v.id = w.current_revision_id WHERE w.id = %(s)s) c
        WHERE e.status = 'active' AND %(n)s IN (r.a_node, r.b_node) AND e.id <> %(s)s ORDER BY e.id""",
        {"n": node_id, "s": own["edge"], "f": own["f"], "along": own["along_m"], "least": SPLIT_END_M, "near": ALONG_M})
    beside = [o["edge"] for o in others if o["beside"]]
    # The routes that come to the junction along what is cut back: a stretch that takes one of them on carries it.
    through = {r for (r,) in conn.execute("""SELECT l.route_id::text FROM core.route_leg l JOIN core.route t
                                             ON t.id = l.route_id AND t.status = 'active' WHERE l.edge_id = %s""",
                                          (own["edge"],))}
    through.update(r for o in others if o["beside"] for r in o["routes"])
    carrying = [o["edge"] for o in others if through & set(o["routes"]) and not o["beside"] and o["a"] != o["b"]
                and o["kind"] == own["kind"] and o["season"] == own["season"]]
    carried = carrying[0] if len(carrying) == 1 else None
    if dry_run:
        return {"outcome": "along", "metres": round(own["along_m"]), "carried": bool(carried), "cut_back": len(beside)}
    spot, rest, piece = conn.execute("""
        SELECT ST_LineInterpolatePoint(s.g, %(f)s),
               ST_AsText(CASE WHEN %(from_a)s THEN ST_LineSubstring(s.g, %(f)s, 1)
                              ELSE ST_Reverse(ST_LineSubstring(s.g, %(f)s, 1)) END),
               ST_LineSubstring(s.g, 0, %(f)s)
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
             LATERAL (SELECT CASE WHEN r.a_node = %(n)s THEN r.geom ELSE ST_Reverse(r.geom) END AS g) s
        WHERE e.id = %(s)s""", {"n": node_id, "s": own["edge"], "f": own["f"], "from_a": own["from_a"]}).fetchone()
    _revise(conn, own["edge"], author, origin="edited", wkt=rest)
    for other in others:
        if other["beside"]:                 # it left the junction by the same line: cut back to the spot as well
            wkt = conn.execute("""
                SELECT ST_AsText(CASE WHEN r.a_node = %(n)s THEN ST_SetPoint(ST_LineSubstring(r.geom, %(f)s, 1), 0, %(to)s::geometry)
                                      ELSE ST_SetPoint(ST_LineSubstring(r.geom, 0, 1 - %(f)s), -1, %(to)s::geometry) END)
                FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id WHERE e.id = %(e)s""",
                {"n": node_id, "f": other["f"], "to": spot, "e": other["edge"]}).fetchone()[0]
        elif other["edge"] == carried:      # on along what was cut off the other
            wkt = conn.execute("""
                SELECT ST_AsText(ST_RemoveRepeatedPoints(
                           CASE WHEN r.b_node = %(n)s THEN ST_MakeLine(r.geom, %(piece)s::geometry)
                                ELSE ST_MakeLine(ST_Reverse(%(piece)s::geometry), r.geom) END, 0.05))
                FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id WHERE e.id = %(e)s""",
                {"n": node_id, "piece": piece, "e": other["edge"]}).fetchone()[0]
        else:                               # its end moves along
            wkt = conn.execute("""
                SELECT ST_AsText(CASE WHEN r.b_node = %(n)s THEN ST_SetPoint(x.g, -1, %(to)s::geometry) ELSE x.g END)
                FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
                     LATERAL (SELECT CASE WHEN r.a_node = %(n)s THEN ST_SetPoint(r.geom, 0, %(to)s::geometry)
                                          ELSE r.geom END AS g) x
                WHERE e.id = %(e)s""", {"n": node_id, "to": spot, "e": other["edge"]}).fetchone()[0]
        _revise(conn, other["edge"], author, origin="edited", wkt=wkt)
    conn.execute("UPDATE core.node SET geom = %s, version = version + 1 WHERE id = %s", (spot, node_id))
    _event(conn, author, "node.moved", node_id,
           {"metres": round(own["along_m"], 1), "stretches": len(others) + 1, "along": own["edge"],
            "carried": carried, "cut_back": beside}, subject="node")
    return {"moved_m": round(own["along_m"], 1), "stretches": len(others) + 1, "snapped": False,
            "outcome": "along", "carried": bool(carried), "cut_back": len(beside)}


TOGETHER_M = 2.0    # two stretches this near each other from their junction on are laid on the same line


def _to_where_they_part(conn, nodes, author: str) -> int:
    """Junctions where two stretches, laid on a mapped path, leave by the same line for a while: each is moved
    along to where they part, and both are cut back to there (`_move_along`). Returns how many were moved.

    A junction lay a little off where two paths part (ron83 and ron32 ran 51 m together into one, ron36 went 80 m
    out and the same way back). Laid on the path, two of its stretches run on one line from it, crossing each other
    at spots without a junction. Left as it is: an arrival point of a place, a junction where a route ends, and
    one where more than two stretches leave together, or they run together further than a junction is moved in
    one go (a stretch twice, for the person to look at).
    """
    moved = 0
    for node in sorted(set(nodes)):
        if conn.execute("""SELECT n.status <> 'active' OR n.place_id IS NOT NULL OR EXISTS (
                               SELECT 1 FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id AND e.status = 'active'
                               JOIN core.edge_revision r ON r.id = e.current_revision_id
                               JOIN core.route t ON t.id = l.route_id AND t.status = 'active'
                               WHERE n.id IN (r.a_node, r.b_node)
                               GROUP BY l.route_id HAVING count(*) FILTER (WHERE r.a_node <> r.b_node) < 2)
                           FROM core.node n WHERE n.id = %s""", (node,)).fetchone()[0]:
            continue
        pairs = _rows(conn, """
            WITH s AS (
                SELECT e.id::text AS edge, r.kind, e.season, r.a_node = %(n)s AS from_a, ST_Length(o.g) AS planar, o.g
                FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
                     LATERAL (SELECT CASE WHEN r.a_node = %(n)s THEN r.geom ELSE ST_Reverse(r.geom) END AS g) o
                WHERE e.status = 'active' AND %(n)s IN (r.a_node, r.b_node) AND r.a_node <> r.b_node
                  AND r.kind NOT IN ('water', 'glacier', 'connector'))
            SELECT a.edge, b.edge AS other, a.kind, a.season, a.from_a, a.planar, b.planar AS other_m,
                   (SELECT max(greatest(ST_LineLocatePoint(a.g, ST_StartPoint(d.geom)),
                                        ST_LineLocatePoint(a.g, ST_EndPoint(d.geom))))
                    FROM ST_Dump(ST_Intersection(a.g, ST_Buffer(b.g, %(near)s))) d
                    WHERE GeometryType(d.geom) = 'LINESTRING'
                      AND least(ST_LineLocatePoint(a.g, ST_StartPoint(d.geom)),
                                ST_LineLocatePoint(a.g, ST_EndPoint(d.geom))) * a.planar < %(near)s) * a.planar AS together
            FROM s a JOIN s b ON a.edge < b.edge AND a.season = b.season
            WHERE ST_DWithin(ST_LineInterpolatePoint(a.g, least(1, %(least)s / a.planar)), b.g, %(near)s)""",
            {"n": node, "near": TOGETHER_M, "least": ALONG_M})
        pairs = [p for p in pairs if p["together"] is not None and p["together"] >= ALONG_M]
        if len(pairs) != 1:
            continue
        pair = pairs[0]
        if pair["together"] > MOVE_M:
            continue
        if pair["planar"] - pair["together"] < SPLIT_END_M or pair["other_m"] - pair["together"] < SPLIT_END_M:
            moved += _fold_back(conn, node, pair, author)
            continue
        _move_along(conn, node, author, {**pair, "f": pair["together"] / pair["planar"],
                                         "along_m": pair["together"]}, dry_run=False)
        moved += 1
    return moved


def _fold_back(conn, node: str, pair: dict, author: str) -> int:
    """Two stretches from a junction, the one lying wholly along the first part of the other, to its own far end
    (gap 635: at Øyvassosen hul22 came in from the place by a stretch of 57 m, and went on by one laid on the path
    that ran the same 55 m back past the place first). Routes that come in by the one and go on by the other walk
    that bit twice. The longer is divided where the shorter ends, the two joined there, and those routes go on from
    there: the bit walked twice is taken out of them, and taken away where no route uses it any more. Left as it
    is where a route comes in by the shorter and not on by the longer. Returns 1 where it was done."""
    short, long_ = ((pair["other"], pair["edge"]) if pair["other_m"] - pair["together"] < SPLIT_END_M
                    else (pair["edge"], pair["other"]))
    far, lon, lat = conn.execute("""
        SELECT n.id::text, ST_X(ST_Transform(n.geom, 4326)), ST_Y(ST_Transform(n.geom, 4326))
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
        JOIN core.node n ON n.id = CASE WHEN r.a_node = %s THEN r.b_node ELSE r.a_node END
        WHERE e.id = %s""", (node, short)).fetchone()
    on = [r for (r,) in conn.execute("""SELECT DISTINCT l.route_id::text FROM core.route_leg l
                                        JOIN core.route t ON t.id = l.route_id AND t.status = 'active'
                                        WHERE l.edge_id = %s""", (short,))]
    if not on or any(not conn.execute("SELECT 1 FROM core.route_leg WHERE route_id = %s AND edge_id = %s",
                                      (r, long_)).fetchone() for r in on):
        return 0
    cut = split(conn, long_, author, lon, lat)
    if cut != far:
        move_node(conn, cut, author, lon, lat, snap_m=FOLD_JOIN_M)
    twice = [e for (e,) in conn.execute("""
        SELECT e.id::text FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE e.status = 'active' AND r.a_node <> r.b_node
          AND ((r.a_node = %(n)s AND r.b_node = %(f)s) OR (r.a_node = %(f)s AND r.b_node = %(n)s))""",
        {"n": node, "f": far})]
    if len(twice) != 2:
        return 0
    for route_id in on:
        for edge_id in twice:
            version = conn.execute("SELECT version FROM core.route WHERE id = %s", (route_id,)).fetchone()[0]
            if conn.execute("SELECT 1 FROM core.route_leg WHERE route_id = %s AND edge_id = %s",
                            (route_id, edge_id)).fetchone():
                remove_leg(conn, route_id, version, edge_id, author)
    for edge_id in twice:
        if not conn.execute("""SELECT 1 FROM core.route_leg l JOIN core.route t ON t.id = l.route_id
                               AND t.status = 'active' WHERE l.edge_id = %s""", (edge_id,)).fetchone():
            take_away(conn, edge_id, author)
    return 1


FOLD_JOIN_M = 10     # where the shorter of two stretches that fold back ends, the longer is joined to it this near


def move_node(conn, node_id: str, author: str, lon: float, lat: float,
              snap_m: float | None = None, dry_run: bool = False) -> dict:
    """Move a junction or an end. Every stretch that meets there follows: its last point moves along.

    With snap_m, a spot that near another junction means that junction, and the
    two are joined; a spot that near a mapped path or road lands on it. A spot
    on one of the stretches that meet there, some metres along it, means the
    junction has been moved along that stretch: it is cut back to there
    (`_move_along`). A dry run only says which of these it would be.
    """
    reach = min(snap_m or 0, 50)
    found = conn.execute(f"""
        SELECT ST_Distance(n.geom, s.g), s.g, s.g IS DISTINCT FROM p.g, p.g,
               ST_X(ST_Transform(n.geom, 4326)), ST_Y(ST_Transform(n.geom, 4326)), ST_Distance(p.g, s.g)
        FROM core.node n,
             LATERAL (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326), 25833) AS g) p,
             LATERAL (SELECT coalesce((
                 SELECT ST_ClosestPoint(m.geom, p.g) FROM {mapped_lines(conn)} m
                 WHERE ST_DWithin(m.geom, p.g, %(snap)s) ORDER BY m.geom <-> p.g LIMIT 1), p.g) AS g) s
        WHERE n.id = %(id)s AND n.status = 'active' {"" if dry_run else "FOR UPDATE OF n"}""",
        {"lon": lon, "lat": lat, "id": node_id, "snap": reach}).fetchone()
    if not found:
        raise NotFound(tx("no such junction"))
    moved, to, snapped, clicked, was_lon, was_lat, to_mapped = found
    # Dropped on another junction in use: the two become one.
    other = conn.execute("""
        SELECT n.id::text, (SELECT p.name FROM core.place p
                            WHERE p.id = n.place_id AND p.status = 'confirmed')
        FROM core.node n
        WHERE n.status = 'active' AND n.id <> %(id)s AND ST_DWithin(n.geom, %(at)s::geometry, %(reach)s)
          AND (n.place_id IS NOT NULL OR EXISTS (
                -- a junction of the seasons of the stretches that meet at the one moved: the summer's and the
                -- winter's junctions are joined only at a place, where both arrive
                SELECT 1 FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
                WHERE e.status = 'active' AND n.id IN (r.a_node, r.b_node)
                  AND e.season IN (SELECT m.season FROM core.edge m JOIN core.edge_revision mr ON mr.id = m.current_revision_id
                                   WHERE m.status = 'active' AND %(id)s IN (mr.a_node, mr.b_node))))
        ORDER BY n.geom <-> %(at)s::geometry LIMIT 1""",
        {"id": node_id, "at": clicked, "reach": max(reach, NODE_M)}).fetchone()
    if other:
        if dry_run:
            # The stretches that run between the two would have nowhere to go.
            between = _rows(conn, """
                SELECT round(ST_Length(r.geom))::int AS metres,
                       (SELECT string_agg(t.code, ', ' ORDER BY t.code) FROM core.route_leg l
                        JOIN core.route t ON t.id = l.route_id AND t.status = 'active'
                        WHERE l.edge_id = e.id) AS routes
                FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
                WHERE e.status = 'active' AND r.kind <> 'connector'
                  AND (r.a_node, r.b_node) IN ((%(a)s::uuid, %(b)s::uuid), (%(b)s::uuid, %(a)s::uuid))""",
                {"a": node_id, "b": other[0]})
            return {"outcome": "join", "place": other[1], "drops": between}
        return {**merge_node(conn, node_id, other[0], author), "outcome": "join", "place": other[1]}
    # Along one of its own stretches, unless a mapped path lies nearer the spot than that stretch does.
    own = _own_stretch_at(conn, node_id, clicked, max(reach, NODE_M))
    if own and not (snapped and to_mapped < own["off"]):
        if own["along_m"] > MOVE_M:
            raise Invalid(tx("that is {0} m away: a junction is moved at most {1} m at a time", format(own["along_m"], '.0f'), MOVE_M))
        return {**_move_along(conn, node_id, author, own, dry_run), **({} if dry_run else {"from": [was_lon, was_lat]})}
    if moved > MOVE_M:
        raise Invalid(tx("that is {0} m away: a junction is moved at most {1} m at a time", format(moved, '.0f'), MOVE_M))
    if dry_run:
        return {"outcome": "snap" if snapped else "move"}
    meeting = conn.execute("""
        SELECT e.id::text, ST_AsText(
                   CASE WHEN r.b_node = %(n)s THEN ST_SetPoint(x.g, -1, %(to)s::geometry) ELSE x.g END)
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
             LATERAL (SELECT CASE WHEN r.a_node = %(n)s THEN ST_SetPoint(r.geom, 0, %(to)s::geometry)
                                  ELSE r.geom END AS g) x
        WHERE e.status = 'active' AND %(n)s IN (r.a_node, r.b_node)""",
        {"n": node_id, "to": to}).fetchall()
    for edge, wkt in meeting:
        _revise(conn, edge, author, origin="edited", wkt=wkt)
    conn.execute("UPDATE core.node SET geom = %s, version = version + 1 WHERE id = %s", (to, node_id))
    _event(conn, author, "node.moved", node_id,
           {"metres": round(moved, 1), "stretches": len(meeting)}, subject="node")
    return {"moved_m": round(moved, 1), "stretches": len(meeting), "snapped": snapped,
            "outcome": "snap" if snapped else "move", "from": [was_lon, was_lat]}


def add_stretch(conn, route_id: str, version: int, author: str, *, edge_id: str | None = None,
                segment_id: str | None = None) -> None:
    """Carry a route on along a stretch that exists and touches it.

    The stretch is one of yours (shared from then on), of the route's season, or a Turrutebasen segment of the
    route's season (a foot route's, or a winter route's among the ski trails), which becomes yours now.
    """
    _route(conn, route_id, version)
    if segment_id:
        made = _segment_edges(conn, author, "t.id = %(id)s", segment_id, season=season_of(conn, route_id))
        if not made:
            raise NotFound(tx("no such segment"))
        edge_id = made[0]
    ends = conn.execute("""
        SELECT r.a_node::text, r.b_node::text, round(ST_Length(r.geom))::int
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE e.id = %s AND e.status = 'active'""", (edge_id,)).fetchone()
    if not ends:
        raise NotFound(tx("no such stretch"))
    if conn.execute("SELECT 1 FROM core.route_leg WHERE route_id = %s AND edge_id = %s",
                    (route_id, edge_id)).fetchone():
        raise Conflict(tx("that stretch is already part of this route"))
    on_route = _graph(conn, route_id)["at"]
    if on_route and not {ends[0], ends[1]} & set(on_route):
        raise Invalid(tx("that stretch does not touch this route"))
    _add_legs(conn, route_id, [edge_id])
    _event(conn, author, "route.stretch_added", route_id, {"edge_id": edge_id, "metres": ends[2]})
    _touch(conn, route_id, author)


SPLIT_END_M = 3      # a stretch is not divided nearer one of its ends than this: that end is meant


def split(conn, edge_id: str, author: str, lon: float, lat: float) -> str:
    """Divide a stretch in two at the spot on it nearest a point, and return the junction made there.

    Every route that used the stretch now uses both parts, and each part still
    says which Turrutebasen segment it came from. Asked nearer than a few
    metres from an end, nothing is divided and that end is returned.
    """
    found = conn.execute("""
        SELECT r.a_node::text, r.b_node::text, r.kind, r.origin, r.marked, r.signed, r.maintainers,
               ST_Length(r.geom), ST_LineLocatePoint(r.geom, p.g), r.geom, e.season
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
             LATERAL (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 25833) AS g) p
        WHERE e.id = %s AND e.status = 'active' FOR UPDATE OF e""", (lon, lat, edge_id)).fetchone()
    if not found:
        raise NotFound(tx("no such stretch"))
    a, b, kind, origin, marked, signed, maintainers, metres, at, geom, season = found
    if at * metres < SPLIT_END_M or a == b:
        return a
    if (1 - at) * metres < SPLIT_END_M:
        return b
    node = str(conn.execute(
        "INSERT INTO core.node (geom, kind) VALUES (ST_LineInterpolatePoint(%s::geometry, %s), 'junction') "
        "RETURNING id", (geom, at)).fetchone()[0])
    parts = []
    for n, (lo, hi, start, end) in enumerate(((0, at, a, node), (at, 1, node, b)), 1):
        part = _new_edge(conn, author, "ST_LineSubstring(%(g)s::geometry, %(lo)s, %(hi)s)",
                         {"g": geom, "lo": lo, "hi": hi}, start, end, kind, origin, marked, signed,
                         maintainers, season=season)
        conn.execute("""
            INSERT INTO core.source_reference
                   (subject_type, subject_id, source_key, external_id, snapshot_id, ref_type, detail)
            SELECT 'edge', %s, source_key, external_id, snapshot_id, ref_type,
                   detail || jsonb_build_object('part', %s::int, 'of', %s::text, 'from', %s::float8, 'to', %s::float8)
            FROM core.source_reference WHERE subject_type = 'edge' AND subject_id = %s""",
            (part, n, edge_id, lo, hi, edge_id))
        parts.append(part)
    # Each route walks both parts where it walked the one.
    for route_id, said in conn.execute(
            "DELETE FROM core.route_leg WHERE edge_id = %s RETURNING route_id::text, maintainers",
            (edge_id,)).fetchall():
        _add_legs(conn, route_id, parts)
        if said is not None:
            conn.execute("UPDATE core.route_leg SET maintainers = %s WHERE route_id = %s "
                         "AND edge_id = ANY(%s::uuid[])", (said, route_id, parts))
        _touch(conn, route_id, author)
    conn.execute("UPDATE core.edge SET status = 'retired', version = version + 1 WHERE id = %s", (edge_id,))
    identity.succeed(conn, "edge", edge_id, parts, "divided")
    _event(conn, author, "edge.split", edge_id,
           {"at_m": round(at * metres), "of_m": round(metres), "into": parts, "node": node}, subject="edge")
    return node
