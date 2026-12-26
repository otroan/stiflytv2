"""An end of a route moved, or the route sent by a spot: over its own stretches, Turrutebasen's or the mapped
ways, worked out first in a transaction that is rolled back. A new stretch on a line another route has already
is that stretch; a winter route that stops short of a place is carried on to it.
"""
from __future__ import annotations

import itertools
import math

from stiflyt2.domain.changesets import AUTOMATIC
from stiflyt2.domain.routes.beside import BESIDE_M
from stiflyt2.domain.routes.common import (
    _LEN,
    NODE_M,
    REACH_M,
    NoWay,
    _add_legs,
    _event,
    _GoesThere,
    _graph,
    _new_edge,
    _node_at,
    _NothingMapped,
    _reorder,
    _route,
    _touch,
    season_of,
)
from stiflyt2.domain.routes.lines import FOLD_JOIN_M, SPLIT_END_M, move_node, split
from stiflyt2.domain.routes.pieces import take_away
from stiflyt2.domain.routes.stretches import _between, _line, _locate, _Paths
from stiflyt2.domain.routes.way import HOP_M, MAPPED_REACH_M, WAY_NODE_M, _draw_along, _Net, _to_xy
from stiflyt2.refusals import Invalid
from stiflyt2.say import later, tx
from stiflyt2.sql import rows as _rows

ROUND_TRIP = later("the route is a round trip, with no ends to lay it between: take a stretch out of it to open it, "
                   "change it, and drop its end on its start again to close it")


def _in_order(conn, route_id: str) -> tuple[list[str], list[str]]:
    """A route that is one line, as its junctions in walking order and the stretches between them."""
    graph = _graph(conn, route_id)
    if graph["shape"] == "loop":
        raise Invalid(tx(ROUND_TRIP))
    if graph["shape"] != "line":
        raise Invalid(tx("the route must be one line with two ends for this: mend its shape first"))
    legs = _rows(conn, """
        SELECT l.edge_id::text AS edge, r.a_node::text AS a, r.b_node::text AS b
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE l.route_id = %(id)s AND r.a_node <> r.b_node""", {"id": route_id})
    at: dict[str, list] = {}
    for leg in legs:
        at.setdefault(leg["a"], []).append(leg)
        at.setdefault(leg["b"], []).append(leg)
    here, nodes, edges, used = graph["ends"][0], [graph["ends"][0]], [], set()
    while True:
        leg = next((g for g in at[here] if g["edge"] not in used), None)
        if leg is None:
            return nodes, edges
        used.add(leg["edge"])
        here = leg["b"] if leg["a"] == here else leg["a"]
        nodes.append(here)
        edges.append(leg["edge"])


def _piece_of(conn, route_id: str, end_node: str) -> tuple[list[str], list[str], list[str], int]:
    """The part of a route that ends at a junction: its junctions and stretches in order from its other end.

    For a route that is one line, that is all of it. For a route in pieces it is
    the piece with that loose end, so that an end can be moved to join it to
    another piece. Also the stretches of the other pieces, and how many pieces there are.
    """
    graph = _graph(conn, route_id)
    if graph["shape"] == "line":
        nodes, edges = _in_order(conn, route_id)
        if end_node not in (nodes[0], nodes[-1]):
            raise Invalid(tx("that is not an end of the route"))
        return (nodes, edges, [], 1) if nodes[-1] == end_node else (nodes[::-1], edges[::-1], [], 1)
    if graph["shape"] == "loop":
        raise Invalid(tx(ROUND_TRIP))
    if graph["shape"] != "pieces":
        raise Invalid(tx("the route must be one line with two ends for this: mend its shape first"))
    piece = next((p for p in graph["pieces"] if end_node in p["ends"]), None)
    if not piece:
        raise Invalid(tx("that is not an end of the route"))
    if len(piece["ends"]) != 2:
        raise Invalid(tx("that piece of the route has a fork: take the extra end out first"))
    mine = {edge for edge, _ in piece["order"]}
    legs = [g for g in _rows(conn, """
        SELECT l.edge_id::text AS edge, r.a_node::text AS a, r.b_node::text AS b
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE l.route_id = %(id)s ORDER BY l.seq""", {"id": route_id})]
    at: dict[str, list] = {}
    for leg in legs:
        if leg["edge"] in mine and leg["a"] != leg["b"]:
            at.setdefault(leg["a"], []).append(leg)
            at.setdefault(leg["b"], []).append(leg)
    here = next(n for n in piece["ends"] if n != end_node)
    nodes, edges, used = [here], [], set()
    while True:
        leg = next((g for g in at.get(here, []) if g["edge"] not in used), None)
        if leg is None:
            break
        used.add(leg["edge"])
        here = leg["b"] if leg["a"] == here else leg["a"]
        nodes.append(here)
        edges.append(leg["edge"])
    return nodes, edges, [g["edge"] for g in legs if g["edge"] not in mine], len(graph["pieces"])


def _relay(conn, route_id: str, edges: list[str], pieces: int = 1, round_trip: bool = False) -> None:
    """Give a route these stretches instead of the ones it had, keeping what a remaining stretch said for itself.

    It must come out as one line; a route that was in pieces, in no more pieces than it was. Or,
    where that is what was asked for, as a round trip: one line that ends where it starts.
    """
    if len(set(edges)) != len(edges):
        raise Invalid(tx("that would walk the same stretch twice: a route is one line"))
    if not edges:
        raise Invalid(tx("that would leave the route with no stretches"))
    said = dict(conn.execute("DELETE FROM core.route_leg WHERE route_id = %s "
                             "RETURNING edge_id::text, maintainers", (route_id,)).fetchall())
    _add_legs(conn, route_id, edges)
    for edge in edges:
        if said.get(edge) is not None:
            conn.execute("UPDATE core.route_leg SET maintainers = %s WHERE route_id = %s AND edge_id = %s",
                         (said[edge], route_id, edge))
    graph = _graph(conn, route_id)
    if round_trip and graph["shape"] == "loop":
        return
    if graph["shape"] != "line" and not (graph["shape"] == "pieces" and len(graph["pieces"]) <= pieces):
        raise Invalid(tx("the route would not come out as one line"))


def _onward_mapped(conn, net: _Net, route_id: str, author: str, end_node: str, to: tuple, reach: float,
                   mapped_reach: float = MAPPED_REACH_M, at_most: float | None = None) -> dict:
    """Carry a route on from an end to a spot where no stretch leads: along the mapped paths and roads.

    The way becomes new stretches of yours, one for each run of paths and each
    run of roads, drawn along the mapped lines. It ends at a place's arrival
    point or a junction of yours if one lies where it was dropped, else on the
    mapped line nearest that spot.

    Where the mapped lines do not lead there either (none at the end, none at
    the spot, the two not joined, or joined only far round) and the spot is no
    further off than a hop, the route goes straight to it, as a way laid out
    between two points does: one stretch in the terrain, for a person to say
    what it is.

    With `at_most`, only a mapped way no longer than that will do: else NoWay.
    """
    nodes, edges, rest, pieces = _piece_of(conn, route_id, end_node)
    a = conn.execute("SELECT ST_X(geom), ST_Y(geom) FROM core.node WHERE id = %s", (end_node,)).fetchone()
    straight = math.dist(a, to)
    if straight > 30_000:
        raise Invalid(tx("that is more than 30 km away: carry the route on in steps"))
    paths = _Paths.near(conn, f"SRID=25833;LINESTRING({a[0]:.1f} {a[1]:.1f},{to[0]:.1f} {to[1]:.1f})",
                        margin=max(400.0, 0.75 * straight))
    start, end = paths.attach(a, REACH_M), paths.attach(to, mapped_reach)
    found = paths.parts(start, end) if start["tied"] and end["tied"] else None
    metres = sum(_Paths.along(part) for part, _ in found) if found else 0.0
    hop = not found or metres > 4 * straight + 500
    if at_most is not None and (hop or metres > at_most):
        raise NoWay(tx("no short mapped way leads there from where the route passes"))
    if hop and straight > HOP_M:
        further = tx(": that is further than the {0} m a route goes straight where nothing leads", HOP_M)
        if not start["tied"]:
            raise NoWay(tx("no stretch leads there, and no mapped path or road lies within {0} m of that end of the "
                          "route{1}", REACH_M, further))
        if not end["tied"]:
            raise NoWay(tx("no stretch leads there, and no mapped path or road lies within {0} m of where the end was "
                          "dropped{1}. Over open ground or ice, lay the route out between points instead", format(mapped_reach, '.0f'), further))
        if not found:
            raise NoWay(tx("neither your stretches nor the mapped paths and roads join that end to where it was dropped{0}", further))
        raise Invalid(tx("the mapped way there is {0} km for {1} km as the crow flies: carry the route on in steps", format(metres / 1000, '.1f'), format(straight / 1000, '.1f')))
    # Where it ends: an arrival point or a junction of yours at the spot, else the mapped line there.
    at = conn.execute("""
        SELECT n.id::text, ST_X(n.geom), ST_Y(n.geom) FROM core.node n, (SELECT ST_SetSRID(ST_MakePoint(%(x)s, %(y)s), 25833) AS g) p
        WHERE n.status = 'active' AND n.id <> %(from)s AND ST_DWithin(n.geom, p.g, %(reach)s)
          AND (n.place_id IS NOT NULL OR EXISTS (
              SELECT 1 FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
              WHERE e.status = 'active' AND e.season = %(season)s AND n.id IN (r.a_node, r.b_node)
                AND e.id <> ALL(%(fresh)s::uuid[])))
        ORDER BY n.place_id IS NULL, n.geom <-> p.g LIMIT 1""",
        {"x": to[0], "y": to[1], "from": end_node, "reach": max(reach, WAY_NODE_M), "fresh": list(net.fresh),
         "season": net.season}).fetchone()
    tip = (at[1], at[2]) if at else tuple(end["foot"]) if end["tied"] else to
    last = at[0] if at else _node_at(conn, f"SRID=25833;POINT({tip[0]:.2f} {tip[1]:.2f})")
    round_trip = last == nodes[0] and pieces == 1
    if hop:
        line = _line(conn, [tuple(a), tip])
        if last == end_node or line["planar"] < NODE_M:
            raise Invalid(tx("the route already ends there"))
        made = [_new_edge(conn, author, "ST_SetSRID(ST_GeomFromText(%(wkt)s), 25833)", {"wkt": line["wkt"]},
                          end_node, last, "off_trail", "drawn", None, None, season=net.season)]
        _relay(conn, route_id, edges + made + rest, pieces, round_trip)
        told = net.told(edges + made + rest, [nodes[0], last])
        told.update(cut_m=0, added=1, dropped=0, segments=[], mapped_m=0, straight_m=round(line["planar"]),
                    round_trip=round_trip, joined=pieces > 1 and _graph(conn, route_id)["shape"] == "line")
        return told
    if round_trip:
        # Back to its own start: by another way than it came, or it is no round trip.
        way = _line(conn, [c for part, _ in found for c in part])
        beside = conn.execute("""
            SELECT ST_Length(ST_Intersection(w.g, ST_Buffer(ST_Collect(r.geom), %s))) / nullif(ST_Length(w.g), 0)
            FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
                 (SELECT ST_GeomFromText(%s, 25833) AS g) w
            WHERE e.id = ANY(%s::uuid[]) GROUP BY w.g""", (BESIDE_M, way["wkt"], edges)).fetchone()
        if beside and (beside[0] or 0) > 0.5:
            raise Invalid(tx("the shortest mapped way back to where the route starts is the way it came: carry it on a "
                            "bit at a time, the way round it is to go, and drop its end on its start last"))
    made = _draw_along(conn, author, found, end_node, tuple(a), last, (at[1], at[2]) if at else None,
                       season=net.season)
    here = last
    if not made:
        raise Invalid(tx("the route already ends there"))
    _relay(conn, route_id, edges + made + rest, pieces, round_trip)
    told = net.told(edges + made + rest, [nodes[0], here])
    told.update(cut_m=0, added=len(made), dropped=0, segments=[], mapped_m=round(metres), round_trip=round_trip,
                joined=pieces > 1 and _graph(conn, route_id)["shape"] == "line")
    return told


def _end(conn, route_id: str, author: str, end_node: str, lon: float, lat: float,
         reach_m: float | None, only: list[str] | None) -> dict:
    _piece_of(conn, route_id, end_node)     # refuses what is not an end
    (x, y), = _to_xy(conn, [(lon, lat)])
    ex, ey = conn.execute("SELECT ST_X(geom), ST_Y(geom) FROM core.node WHERE id = %s", (end_node,)).fetchone()
    net = _Net(conn, author, [(ex, ey), (x, y)], only, season=season_of(conn, route_id))
    reach = min(reach_m or WAY_NODE_M, 500)
    # With a reach, the spot was pointed at on a map: it means what lies under the pointer, as wide as that
    # is, and nothing further off. Without, it is a position somebody gave, and a line near it is meant.
    pointed = reach_m is not None
    try:
        # Finding the spot may divide a stretch. Where no way is found, that is not to stay.
        with conn.transaction():
            return _end_over_stretches(conn, net, route_id, end_node, x, y, reach, reach if pointed else None)
    except NoWay:
        foot = _passes_by(conn, route_id, end_node, x, y)
        if foot:
            try:
                with conn.transaction():
                    return _cut_and_carry(conn, net, route_id, author, end_node, foot, (x, y), reach,
                                          reach if pointed else MAPPED_REACH_M)
            except (NoWay, Invalid):
                pass
        return _onward_mapped(conn, net, route_id, author, end_node, (x, y), reach,
                              reach if pointed else MAPPED_REACH_M)


PASS_BY_M = 300     # a route that passes a spot this near, and at most half as far off as the end being moved, is cut there


def _passes_by(conn, route_id: str, end_node: str, x: float, y: float) -> tuple[float, float] | None:
    """Where a route that is one line passes nearest a spot, when that is within PASS_BY_M of it and at most half as
    far off as the end being moved: the spot on its line. Else None."""
    if _graph(conn, route_id)["shape"] != "line":
        return None
    fx, fy, foot_m, end_m = conn.execute("""
        WITH p AS (SELECT ST_SetSRID(ST_MakePoint(%(x)s, %(y)s), 25833) AS g),
             l AS (SELECT ST_Collect(r.geom) AS g FROM core.route_leg rl JOIN core.edge e ON e.id = rl.edge_id
                   JOIN core.edge_revision r ON r.id = e.current_revision_id WHERE rl.route_id = %(id)s)
        SELECT ST_X(f.g), ST_Y(f.g), ST_Distance(f.g, p.g), ST_Distance(n.geom, p.g)
        FROM p, l, core.node n, LATERAL (SELECT ST_ClosestPoint(l.g, p.g) AS g) f
        WHERE n.id = %(end)s""", {"x": x, "y": y, "id": route_id, "end": end_node}).fetchone()
    return (fx, fy) if foot_m <= PASS_BY_M and foot_m * 2 <= end_m else None


def _cut_and_carry(conn, net: _Net, route_id: str, author: str, end_node: str, foot: tuple, to: tuple,
                   reach: float, mapped_reach: float) -> dict:
    """Cut a route back to where it passes nearest a spot, and carry it on from there to the spot along the mapped
    paths, a short way (gap 760: ves10 was carried 2.4 km on from its end to Sørmyrseter along the path it had come
    by, though it passed the hut 108 m off, and so went out and back). NoWay where the mapped paths do not lead
    there from it by a short way: then it is carried on from its end as before."""
    at = net.stop(foot[0], foot[1], SPLIT_END_M, later("where the route passes nearest"), ALREADY_M)
    nodes, edges, rest, pieces = _piece_of(conn, route_id, end_node)
    if at not in nodes or at == end_node:
        raise NoWay(tx("the route does not pass there"))
    keep = edges[:nodes.index(at)]
    cut_m = round(sum(conn.execute(
        "SELECT ST_Length(r.geom) FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id "
        "WHERE e.id = %s", (e,)).fetchone()[0] for e in edges[len(keep):]))
    _relay(conn, route_id, keep + rest, pieces)
    straight = math.dist(foot, to)
    told = _onward_mapped(conn, net, route_id, author, at, to, reach, mapped_reach, at_most=2 * straight + 100)
    told.update(cut_m=cut_m, dropped=len(edges) - len(keep))
    return told


def _end_over_stretches(conn, net: _Net, route_id: str, end_node: str, x: float, y: float, reach: float,
                        far: float | None = None) -> dict:
    to = net.stop(x, y, reach, later("where the end was dropped"), far)
    # Again: finding the spot may have divided a stretch. Walked from the end that stays; of a
    # route in pieces, the piece that has this end, with the other pieces left as they are.
    nodes, edges, rest, pieces = _piece_of(conn, route_id, end_node)
    if to == end_node:
        # The end itself is the nearest junction with a stretch. Let go on another mark right there (an arrival
        # point beside it that no stretch leads to), that mark is what was meant: it is carried on to it.
        if conn.execute("""
                SELECT 1 FROM core.node n WHERE n.status = 'active' AND n.id <> %(end)s
                  AND ST_DWithin(n.geom, ST_SetSRID(ST_MakePoint(%(x)s, %(y)s), 25833), %(near)s)
                  AND (n.place_id IS NOT NULL OR EXISTS (
                      SELECT 1 FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
                      WHERE e.status = 'active' AND e.season = %(season)s AND n.id IN (r.a_node, r.b_node)))""",
                {"end": end_node, "x": x, "y": y, "near": ALREADY_M, "season": net.season}).fetchone():
            raise NoWay(tx("no stretch leads to the mark the end was dropped on"))
        raise Invalid(tx("the route already ends there"))
    net.load()
    round_trip = to == nodes[0] and pieces == 1
    if round_trip:                                   # dropped on its own start: carried on to there another way
        back, _ = net.shortest(to, {end_node}, frozenset(edges))
        keep, onward = edges, back[::-1]
    elif to in nodes:                                # dropped on the route itself: it is cut back to there
        keep, onward, joins = edges[:nodes.index(to)], [], to
    else:                                            # carried on from the nearest spot on the route
        back, joins = net.shortest(to, set(nodes), frozenset(rest))
        keep, onward = edges[:nodes.index(joins)], back[::-1]
    _relay(conn, route_id, keep + onward + rest, pieces, round_trip)
    told = net.told(keep + onward + rest, [nodes[0], to])
    told["round_trip"] = round_trip
    told.update(cut_m=round(sum(conn.execute(
        "SELECT ST_Length(r.geom) FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id "
        "WHERE e.id = %s", (e,)).fetchone()[0] for e in edges[len(keep):])),
        added=len(onward), dropped=len(edges) - len(keep),
        segments=sorted({net.fresh[e] for e in onward if e in net.fresh}), mapped_m=0,
        joined=pieces > 1 and _graph(conn, route_id)["shape"] == "line")
    return told


def _two_phase(conn, real: bool, run) -> dict:
    """Find out what a change of way would be in a transaction that is rolled back; then, if asked, do it."""
    with conn.transaction(force_rollback=True):
        planned = run(None)
    return run(planned["segments"]) if real else planned


def move_end(conn, route_id: str, version: int, author: str, end_node: str, lon: float, lat: float,
             reach_m: float | None = None, dry_run: bool = False) -> dict:
    """Move one end of a route to another spot, changing only which stretches the route uses.

    Dropped on the route itself, the route is cut back to there. Elsewhere, it
    is carried on to the spot along the shortest way from the nearest junction
    of the route, and what lay beyond that junction is left out. No stretch is
    moved and no other route is changed.

    Where no stretch of yours and no Turrutebasen segment leads to the spot,
    the route is carried on from that end along the mapped paths and roads,
    which become new stretches.

    A route in pieces has an end at each side of every gap. Moving one of them
    moves the end of its piece, and dropped on another piece it joins the two.

    Dropped on the route's own other end, the route is closed as a round trip:
    carried on to its start by another way than it came, and nothing is cut.
    """
    _route(conn, route_id, version)
    was = _metres(conn, route_id)
    told = _two_phase(conn, not dry_run, lambda only: _end(
        conn, route_id, AUTOMATIC if only is None else author, end_node, lon, lat, reach_m, only))
    # `added` and `dropped` count stretches; how much longer the route becomes is said in metres.
    told.update(was_m=was, longer_m=told["length_m"] - was)
    if not dry_run:
        told["shared"] = _onto_shared(conn, route_id, author)
        _end_moved(conn, author, route_id, told, **({"shared": told["shared"]} if told["shared"] else {}))
        _touch(conn, route_id, author)
    return {k: v for k, v in told.items() if k != "edges"}


BESIDE_SHARED_M = 6        # a new stretch this near one there was, nearly all its length, runs on the same line
BESIDE_SHARED_PART = 0.9


def _onto_shared(conn, route_id: str, author: str) -> int:
    """A route carried on along a mapped path that a stretch of another route runs on already gets that stretch,
    not a line of its own beside it (gap 632: hul1 carried on to Lenningen fjellstue drew 380 m beside hul2's road,
    har30 beside har32's last 6 km into Rauhelleren). The stretch there was is divided where the new one's ends
    lie on it, the ends joined, the route put on it, and the new line taken away. Returns how many."""
    shared = 0
    for new, a, b in conn.execute("""
            SELECT e.id::text, r.a_node::text, r.b_node::text FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
            JOIN core.edge_revision r ON r.id = e.current_revision_id
            WHERE l.route_id = %s AND e.created_at = now() AND r.a_node <> r.b_node AND ST_Length(r.geom) >= 30
              AND r.kind NOT IN ('water', 'glacier', 'connector')""", (route_id,)).fetchall():
        there = conn.execute("""
            SELECT o.id::text FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
                 core.edge o JOIN core.edge_revision q ON q.id = o.current_revision_id
            WHERE e.id = %(e)s AND o.id <> e.id AND o.status = 'active' AND o.season = e.season AND o.created_at < now()
              AND q.kind NOT IN ('water', 'glacier', 'connector') AND ST_DWithin(q.geom, r.geom, %(near)s)
              AND NOT EXISTS (SELECT 1 FROM core.route_leg x WHERE x.route_id = %(r)s AND x.edge_id = o.id)
              AND ST_Length(ST_Intersection(r.geom, ST_Buffer(q.geom, %(near)s))) >= %(part)s * ST_Length(r.geom)
            ORDER BY ST_Length(q.geom) LIMIT 1""",
            {"e": new, "r": route_id, "near": BESIDE_SHARED_M, "part": BESIDE_SHARED_PART}).fetchone()
        if not there:
            continue
        for end in (a, b):
            lon, lat = conn.execute("SELECT ST_X(ST_Transform(geom, 4326)), ST_Y(ST_Transform(geom, 4326)) "
                                    "FROM core.node WHERE id = %s", (end,)).fetchone()
            # The stretch of the line there was that lies nearest this end, now that it may have been divided.
            near, = conn.execute("""
                SELECT e.id::text FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
                     core.node n WHERE n.id = %(n)s AND e.status = 'active' AND e.id <> %(new)s
                  AND e.created_at < now() AND ST_DWithin(r.geom, n.geom, %(near)s)
                ORDER BY ST_Distance(r.geom, n.geom) LIMIT 1""", {"n": end, "new": new, "near": BESIDE_SHARED_M}).fetchone() \
                or (None,)
            if near is None:
                break
            cut = split(conn, near, author, lon, lat)
            if cut != end:
                move_node(conn, cut, author, lon, lat, snap_m=FOLD_JOIN_M)
        else:
            along = [e for (e,) in conn.execute("""
                SELECT e.id::text FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
                WHERE e.status = 'active' AND e.id <> %(new)s
                  AND ((r.a_node = %(a)s AND r.b_node = %(b)s) OR (r.a_node = %(b)s AND r.b_node = %(a)s))""",
                {"new": new, "a": a, "b": b})]
            if len(along) != 1:
                continue
            version = conn.execute("SELECT version FROM core.route WHERE id = %s", (route_id,)).fetchone()[0]
            conn.execute("UPDATE core.route_leg SET edge_id = %s WHERE route_id = %s AND edge_id = %s",
                         (along[0], route_id, new))
            _reorder(conn, route_id)        # which way the stretch there was is walked, in order
            _event(conn, author, "route.leg_swapped", route_id, {"from": new, "to": along[0], "version": version})
            take_away(conn, new, author)
            shared += 1
    return shared


def _metres(conn, route_id: str) -> int:
    """How long the route is now, as a way it is laid out is measured (`_Net.told`)."""
    return conn.execute(f"""SELECT coalesce(round(sum({_LEN})), 0)::int FROM core.route_leg l
                            JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision r ON r.id = e.current_revision_id
                            WHERE l.route_id = %s""", (route_id,)).fetchone()[0]


def _end_moved(conn, author: str, route_id: str, told: dict, **more) -> None:
    _event(conn, author, "route.end_moved", route_id,
           {"to": told["stops"][-1]["place"] or [round(told["stops"][-1]["lon"], 5), round(told["stops"][-1]["lat"], 5)],
            "added": told["added"], "dropped": told["dropped"], "metres": told["length_m"],
            **({"along_mapped_m": told["mapped_m"]} if told["mapped_m"] else {}),
            **({"straight_m": told["straight_m"]} if told.get("straight_m") else {}),
            **({"joined": True} if told.get("joined") else {}),
            **({"round_trip": True} if told.get("round_trip") else {}), **more})


TO_A_PLACE_M = 200      # a winter route made from Turrutebasen is carried on to a place's arrival point this near an end


def _to_places(conn, route_id: str, author: str) -> list[str]:
    """Carry each end of a route that is no place's on to the arrival point of a place near it (within
    TO_A_PLACE_M), the nearest, along the mapped path there or straight. Turrutebasen's winter routes stop some
    metres short of the huts, where the summer's routes end and the winter's are to end too. An end that cannot be
    carried there is left as it is. Returns the places it went to.

    Where a line of the route's season passes beside the arrival point, the way there stops on it first, at the
    spot nearest the point (no stretch of the season leads to the point itself yet): from there it is carried on,
    so that the route ends at the arrival point and not some metres beside it, nor do the routes made after it."""
    went = []
    for end in _graph(conn, route_id)["ends"]:
        found = conn.execute("""
            SELECT n.id::text, ST_X(ST_Transform(n.geom, 4326)), ST_Y(ST_Transform(n.geom, 4326)), p.name
            FROM core.node e, core.node n JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
            WHERE e.id = %s AND e.place_id IS NULL AND n.status = 'active' AND n.id <> e.id
              AND ST_DWithin(n.geom, e.geom, %s)
            ORDER BY n.geom <-> e.geom LIMIT 1""", (end, TO_A_PLACE_M)).fetchone()
        if not found:
            continue
        at = end
        for _ in range(2):
            before = set(_graph(conn, route_id)["ends"])
            try:
                with conn.transaction():
                    told = _two_phase(conn, True, lambda only, at=at, to=found: _end(
                        conn, route_id, AUTOMATIC if only is None else author, at, to[1], to[2], 10, only))
                    _end_moved(conn, author, route_id, told, as_made=True)
            except Invalid:
                break
            now = set(_graph(conn, route_id)["ends"])
            if found[0] in now:
                went.append(found[3])
                break
            beside = now - before        # the end it stopped at, beside the arrival point: on from there
            if len(beside) != 1:
                break
            at = beside.pop()
    return went


JOINS_M = 30       # a mapped way this near the route has come back to it, where the way round is a wide one
ALREADY_M = 5      # a spot this near the route is on it
_GOES_THERE = later("the route already goes there")


def _via_mapped(conn, net: _Net, route_id: str, author: str, to: tuple,
                mapped_reach: float = MAPPED_REACH_M) -> dict:
    """Send a route by way of a spot that no stretch leads to: along the mapped paths and roads.

    The spot lies on a mapped line. That line is followed from the spot in
    both directions, over the mapped lines, until each way meets the route.
    Between the two meeting points the route takes this way instead of its
    own, as new stretches; before and after it runs as it did. The stretches
    it leaves stay, for the routes that share them. How near the route a way
    must come to have met it follows from how far off the spot is: a way
    round of 30 m is as possible as one of 3 km.
    """
    nodes, edges = _in_order(conn, route_id)
    own: list = []      # the route's line from its first junction to its last
    for i, edge in enumerate(edges):
        coords, a_node = conn.execute(
            """SELECT ST_AsGeoJSON(r.geom)::json, r.a_node::text FROM core.edge e
               JOIN core.edge_revision r ON r.id = e.current_revision_id WHERE e.id = %s""", (edge,)).fetchone()
        part = [tuple(c[:2]) for c in coords["coordinates"]]
        own += part if a_node == nodes[i] else part[::-1]
    far = math.dist(_between(own, _locate(own, to), _locate(own, to))[0], to)
    paths = _Paths.near(conn, f"SRID=25833;POINT({to[0]:.1f} {to[1]:.1f})", margin=max(600.0, 2.5 * far + 500))
    spot = paths.attach(to, mapped_reach)
    if not spot["tied"]:
        raise _NothingMapped(tx("no stretch leads there, and no mapped path or road lies within {0} m "
                                "of where the line was dropped", format(mapped_reach, ".0f")))
    off = math.dist(_between(own, _locate(own, spot["foot"]), _locate(own, spot["foot"]))[0], spot["foot"])
    if off <= ALREADY_M:
        raise Invalid(tx("the route already goes there"))
    joins = min(JOINS_M, max(ALREADY_M, 0.5 * off))
    wkt = "LINESTRING(" + ",".join(f"{x:.2f} {y:.2f}" for x, y in own) + ")"
    # Where the mapped lines come to the route: looked for every 25 m along it, around the spot.
    total, goals = _Paths.along(own), set()
    for k in range(int(total // 25) + 1):
        at = _between(own, 25.0 * k, 25.0 * k)[0]
        if math.dist(at, spot["foot"]) <= max(600.0, 2.5 * far + 500):
            near = paths.locate(at, joins)
            if near:
                goals.add(paths.named(near)["name"])
    arms = []       # from the spot each way along its line: the way until it meets the route, and where
    for first in dict.fromkeys(paths.pieces[spot["piece"]][2:4]):
        found = paths.reach(spot, goals, first)
        if not found:
            continue
        # The way in steps of a few metres, to find where it first comes to the route.
        flat = []
        for n, (part, _) in enumerate(found):
            for p, q in itertools.pairwise(part):
                steps = max(1, int(math.dist(p, q) // 4))
                flat += [((p[0] + (q[0] - p[0]) * t / steps, p[1] + (q[1] - p[1]) * t / steps), n)
                         for t in range(1, steps + 1)]
        first_near = conn.execute("""
            SELECT min(i) FROM unnest(%s::float8[], %s::float8[]) WITH ORDINALITY AS p(x, y, i)
            WHERE ST_DWithin(ST_MakePoint(p.x, p.y), ST_GeomFromText(%s), %s)""",
            ([float(p[0]) for p, _ in flat], [float(p[1]) for p, _ in flat], wkt, joins)).fetchone()[0]
        if first_near is None:
            continue
        meets, n = flat[first_near - 1]
        kept = [(part, ref) for part, ref in found[:n]]
        cut, ref = found[n]
        upto = [cut[0]]
        for p, q in itertools.pairwise(cut):        # the part of this line up to where it meets the route
            if abs(math.dist(p, meets) + math.dist(meets, q) - math.dist(p, q)) < 0.01:
                upto.append(meets)
                break
            upto.append(q)
        kept.append((upto, ref))
        arms.append({"parts": kept, "meets": meets, "at": _locate(own, meets)})
    if len(arms) < 2:
        raise NoWay(tx("the mapped path or road there leads to the route in one direction only, or not at all: it "
                      "is no other way for the route to go"))
    arms.sort(key=lambda arm: arm["at"])
    if arms[1]["at"] - arms[0]["at"] < 2 * joins:
        raise Invalid(tx("the mapped paths and roads lead from there to the route at one spot only: that would be "
                        "there and back, not another way"))
    # A junction where the way leaves the route and one where it comes back, dividing the stretches there.
    forks = []
    for arm in arms:
        lon, lat = conn.execute("SELECT ST_X(g), ST_Y(g) FROM ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 25833), 4326) g",
                                arm["meets"]).fetchone()
        nodes, edges = _in_order(conn, route_id)
        on = conn.execute("""
            SELECT e.id::text FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
            WHERE e.id = ANY(%s::uuid[]) ORDER BY r.geom <-> ST_SetSRID(ST_MakePoint(%s, %s), 25833) LIMIT 1""",
            (edges, *arm["meets"])).fetchone()[0]
        forks.append(split(conn, on, author, lon, lat))
    nodes, edges = _in_order(conn, route_id)
    if nodes.index(forks[0]) >= nodes.index(forks[1]):
        raise Invalid(tx("the mapped way there meets the route in the wrong order: carry it on in steps instead"))
    middle = _node_at(conn, f"SRID=25833;POINT({spot['foot'][0]:.2f} {spot['foot'][1]:.2f})")
    xy = dict(conn.execute("SELECT id::text, ARRAY[ST_X(geom), ST_Y(geom)] FROM core.node WHERE id = ANY(%s::uuid[])",
                           (forks,)).fetchall())
    out = [(part[::-1], ref) for part, ref in arms[0]["parts"][::-1]]
    there = _draw_along(conn, author, out, forks[0], tuple(xy[forks[0]]), middle, None, season=net.season)
    back = _draw_along(conn, author, arms[1]["parts"], middle, None, forks[1], tuple(xy[forks[1]]), season=net.season)
    if not there or not back:
        raise Invalid(tx("the route already goes there"))
    head, tail = edges[:nodes.index(forks[0])], edges[nodes.index(forks[1]):]
    _relay(conn, route_id, head + there + back + tail)
    told = net.told(head + there + back + tail, [nodes[0], middle, nodes[-1]])
    metres = sum(_Paths.along(part) for arm in arms for part, _ in arm["parts"])
    told.update(added=len(there) + len(back), dropped=len(edges) - len(head) - len(tail), segments=[],
                mapped_m=round(metres))
    return told


def _via(conn, route_id: str, author: str, edge_id: str, lon: float, lat: float,
         reach_m: float | None, only: list[str] | None) -> dict:
    nodes, edges = _in_order(conn, route_id)
    if edge_id not in edges:
        raise Invalid(tx("that stretch is not part of the route"))
    i = edges.index(edge_id)
    before, after = nodes[i], nodes[i + 1]
    (x, y), = _to_xy(conn, [(lon, lat)])
    ends = conn.execute("SELECT ST_X(geom), ST_Y(geom) FROM core.node WHERE id = ANY(%s::uuid[])",
                        ([before, after],)).fetchall()
    net = _Net(conn, author, [ends[0], (x, y), ends[-1]], only, season=season_of(conn, route_id))
    reach, pointed = min(reach_m or WAY_NODE_M, 500), reach_m is not None      # as for an end that is moved
    try:
        # Finding the spot may divide a stretch. Where no way is found, that is not to stay.
        with conn.transaction():
            return _via_over_stretches(conn, net, route_id, before, after, x, y, reach, reach if pointed else None)
    except NoWay as first:
        try:
            return _via_mapped(conn, net, route_id, author, (x, y), reach if pointed else MAPPED_REACH_M)
        except NoWay as second:
            if isinstance(first, _GoesThere) and isinstance(second, _NothingMapped):
                raise Invalid(tx(_GOES_THERE)) from None
            raise


def _via_over_stretches(conn, net: _Net, route_id: str, before: str, after: str, x: float, y: float,
                        reach: float, far: float | None = None) -> dict:
    to = net.stop(x, y, reach, later("where the line was dropped"), far)
    nodes, edges = _in_order(conn, route_id)        # again: finding the spot may have divided a stretch
    if to in nodes:
        # The nearest junction is one the route passes already. Let go right on it, there is nothing to do.
        # Let go beside it, what was pointed at may be a mapped path or road there: that is tried instead.
        off = conn.execute("SELECT ST_Distance(geom, ST_SetSRID(ST_MakePoint(%s, %s), 25833)) FROM core.node "
                           "WHERE id = %s", (x, y, to)).fetchone()[0]
        if off > ALREADY_M:
            raise _GoesThere(tx(_GOES_THERE))
        raise Invalid(tx(_GOES_THERE))
    head, tail = edges[:nodes.index(before)], edges[nodes.index(after):]
    net.load()
    there = net.shortest(before, {to}, frozenset(head + tail))[0]
    back = net.shortest(to, {after}, frozenset(head + tail + there))[0]
    _relay(conn, route_id, head + there + back + tail)
    told = net.told(head + there + back + tail, [nodes[0], to, nodes[-1]])
    told.update(added=len(there) + len(back), dropped=len(edges) - len(head) - len(tail),
                segments=sorted({net.fresh[e] for e in there + back if e in net.fresh}), mapped_m=0)
    return told


def send_via(conn, route_id: str, version: int, author: str, edge_id: str, lon: float, lat: float,
             reach_m: float | None = None, dry_run: bool = False) -> dict:
    """Send a route by way of another spot: the stretch that was grabbed gives way to the way round.

    The route goes from the junction before the grabbed stretch to the spot,
    and from there to the junction after it, by the shortest way each time,
    without walking any stretch twice. No stretch is moved and no other route
    is changed.

    Where no stretch leads to the spot, the route goes there along the mapped
    paths and roads instead: it leaves its line where that way leaves it and
    comes back where that way comes back, and the way becomes new stretches.
    """
    _route(conn, route_id, version)
    told = _two_phase(conn, not dry_run, lambda only: _via(
        conn, route_id, AUTOMATIC if only is None else author, edge_id, lon, lat, reach_m, only))
    if not dry_run:
        _event(conn, author, "route.sent_via", route_id,
               {"via": told["stops"][1]["place"] or [round(told["stops"][1]["lon"], 5),
                                                    round(told["stops"][1]["lat"], 5)],
                "added": told["added"], "dropped": told["dropped"], "metres": told["length_m"],
                **({"along_mapped_m": told["mapped_m"]} if told["mapped_m"] else {})})
        _touch(conn, route_id, author)
    return {k: v for k, v in told.items() if k != "edges"}
