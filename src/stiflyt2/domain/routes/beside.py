"""A stretch or a route laid beside the mapped paths and roads it follows, and compared with them; where the
mapped way went in along a spur and out again, the spur taken away.
"""
from __future__ import annotations

import bisect
import itertools
import math

from stiflyt2.domain.places import Invalid, NotFound
from stiflyt2.domain.routes.common import _LEN, _event, _route, _touch
from stiflyt2.domain.routes.lines import _to_where_they_part
from stiflyt2.domain.routes.stretches import _line, _Paths, _revise
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

BESIDE_M = 25       # a mapped path or road this near a stretch runs beside it
BESIDE_STEP_M = 10  # how often along a stretch it is compared with the mapped lines
BESIDE_RUN = 12     # looks in a row on a mapped line before it counts as followed (120 m)
BESIDE_PASSES = 16   # at most this many times over a stretch before what is found is taken as it is
BESIDE_SAME_M = 0.5 # two lines no further apart than this are the same line
BETWEEN_M = 250     # between two parts that follow a mapped line, the mapped way between them is taken too where it
BETWEEN_LEAST, BETWEEN_MOST = 0.6, 1.5      # keeps this near the line, and is about as long as the line is there


def _thin(coords: list, within: float = 0.02) -> list:
    """The line without the points that lie on the straight between their neighbours: it is the same line."""
    out = [coords[0]]
    for p, q in itertools.pairwise(coords[1:]):
        a = out[-1]
        dx, dy = q[0] - a[0], q[1] - a[1]
        span = math.hypot(dx, dy)
        off = math.dist(p, a) if span == 0 else abs(dx * (p[1] - a[1]) - dy * (p[0] - a[0])) / span
        along = 0 if span == 0 else ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / span
        if off > within or not 0 <= along <= span:
            out.append(p)
    out.append(coords[-1])
    return out


def _strays(way: list, line: list) -> float:
    """How far a way lies from a line where it lies furthest from it: by the way's own corners."""
    def off(p) -> float:
        best = math.inf
        for a, b in itertools.pairwise(line):
            dx, dy = b[0] - a[0], b[1] - a[1]
            span = dx * dx + dy * dy
            t = 0.0 if span == 0 else min(1.0, max(0.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / span))
            best = min(best, math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy))
        return best
    return max((off(p) for p in way), default=0.0)


def _beside(conn, coords: list, reach: float = BETWEEN_M) -> dict:
    """A line laid on the mapped paths and roads wherever one runs beside it, and left as it is elsewhere.

    The line is looked at every 10 m. Where looks in a row lie within 25 m of a
    mapped line, and the way over the mapped lines between them is about as
    long as the line itself there, that way is taken, if it goes on for 120 m
    or more. Between two parts that follow a mapped line so, the line was
    drawn for the same path with fewer corners (a zig-zag up a slope, a shore
    cut straight): where the mapped way between them is about as long as the
    line is there and keeps within 250 m of it, that way is taken as well.
    So also from a part that follows a mapped line to the stretch's end,
    where the junction there lies by a mapped line itself: a route does not
    stop following the path a little before its junction on it. A stretch
    that follows a mapped line nowhere is left as it is (that is `snap`'s,
    asked for by itself).
    Where no mapped line runs beside it or leads on between, or one only
    crosses it, the line keeps its own shape. `reach` is how far from the
    line the way between two such parts may lie: no further than 25 m, the
    line moves nowhere further than where a mapped line runs beside it.
    `between_m` is how much was taken that lay further off than that.
    """
    walked = [0.0, *itertools.accumulate(math.dist(p, q) for p, q in itertools.pairwise(coords))]
    total = walked[-1]
    n = max(1, round(total / BESIDE_STEP_M))

    def look(d: float) -> tuple:
        """The point this far along the line, and which of its points comes next."""
        k = min(max(bisect.bisect_right(walked, d), 1), len(coords) - 1)
        step = walked[k] - walked[k - 1]
        t = min(max((d - walked[k - 1]) / step, 0.0), 1.0) if step else 0.0
        p, q = coords[k - 1], coords[k]
        return (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])), k

    looks = [look(total * i / n) for i in range(n + 1)]
    spots = [point for point, _ in looks]
    paths = _Paths.near(conn, "SRID=25833;LINESTRING(" + ",".join(f"{x:.2f} {y:.2f}" for x, y in coords) + ")",
                        margin=BETWEEN_M + BESIDE_M)
    tied = [paths.locate(p, BESIDE_M) for p in spots]

    def mapped(start: dict, end: dict):
        """The way over the mapped lines from one spot on them to another."""
        if start["piece"] == end["piece"]:      # on one mapped line: the part of it between them
            lo, hi = sorted((start, end), key=lambda a: (a["i"], math.dist(a["coords"][a["i"]], a["foot"])))
            part = [lo["foot"], *lo["coords"][lo["i"] + 1:hi["i"] + 1], hi["foot"]]
            return part if lo is start else part[::-1], {start["ref"]}
        return paths.way(paths.named(start), paths.named(end))

    ways = []
    for i in range(n):
        start, end = tied[i], tied[i + 1]
        way = mapped(start, end) if start and end else None
        gap = math.dist(spots[i], spots[i + 1])
        if way and not 0.5 * gap <= _Paths.along(way[0]) <= 1.5 * gap + 15:
            way = None      # it only crosses there, or the mapped way goes round
        ways.append(way)
    i = 0
    while i < n:            # a few looks in a row on a mapped line is a chance meeting, not a path followed
        j = i
        while j < n and ways[j]:
            j += 1
        if 0 < j - i < BESIDE_RUN and not (i == 0 and j == n):
            ways[i:j] = [None] * (j - i)
        i = max(j, i + 1)
    # Between two parts that follow a mapped line, or one such part and an end that lies by a mapped line: the
    # mapped way between them, where it is the same path.
    bridges: dict[int, tuple] = {}
    i = 0
    while i < n:
        j = i
        while j < n and not ways[j]:
            j += 1
        if i < j and (i > 0 or j < n) and tied[i] and tied[j]:
            own = [spots[i], *coords[looks[i][1]:looks[j][1]], spots[j]]
            way, length = mapped(tied[i], tied[j]), _Paths.along(own)
            if way and BETWEEN_LEAST * length <= _Paths.along(way[0]) <= BETWEEN_MOST * length + 15:
                strays = _strays(way[0], own)
                if strays <= reach:
                    bridges[i] = (j, way, strays)
        i = max(j, i + 1)
    out, used, followed, moved, bridged = [coords[0]], set(), 0.0, 0.0, 0.0
    skip = 0
    for i in range(n):
        if i < skip:
            continue
        if i in bridges:
            skip, way, strays = bridges[i]
            out += way[0]
            used |= way[1]
            followed, moved = followed + _Paths.along(way[0]), max(moved, strays)
            if strays > BESIDE_M:       # further off than what runs beside it: said, since the line moves that far
                bridged += _Paths.along(way[0])
            continue
        if ways[i]:
            out += ways[i][0]
            used |= ways[i][1]
            followed += _Paths.along(ways[i][0])
            moved = max(moved, math.dist(spots[i], tied[i]["foot"]), math.dist(spots[i + 1], tied[i + 1]["foot"]))
            continue
        own = [spots[i], *coords[looks[i][1]:looks[i + 1][1]], spots[i + 1]]
        # Where it leaves or joins a mapped line it runs straight to its own next point: no step sideways.
        if i > 0 and ways[i - 1]:
            own = own[1:]
        if i + 1 < n and ways[i + 1]:
            own = own[:-1]
        out += own
    out.append(coords[-1])      # the ends stay exactly where the junctions are
    return {"coords": _thin(out), "used": used, "followed_m": followed, "moved_m": moved, "between_m": bridged,
            "beside_m": total * sum(1 for t in tied if t) / len(tied)}


def _apart(conn, a: list, b: list) -> float:
    """How far apart two lines lie where they lie furthest apart."""
    wkt = ["LINESTRING(" + ",".join(f"{x:.2f} {y:.2f}" for x, y in c) + ")" for c in (a, b)]
    return conn.execute("SELECT ST_HausdorffDistance(ST_GeomFromText(%s), ST_GeomFromText(%s))", wkt).fetchone()[0]


LAYING_S = 300      # laying a long route on the mapped paths (Rondanestien, 444 km), or a stretch in a town's streets


def _slow(conn) -> None:
    """Give laying a route or a stretch on the mapped lines the time it takes: in a town a stretch has hundreds of
    roads within reach, and a long route has hundreds of stretches (gap 667)."""
    conn.execute(f"SET LOCAL statement_timeout = '{LAYING_S}s'")


def lay_beside(conn, edge_id: str, author: str, dry_run: bool = False, reach: float = BETWEEN_M,
               settle: bool = True) -> dict:
    """Lay a stretch on the mapped paths and roads wherever one runs beside it, and between such parts where the
    mapped way between them is the same path (`_beside`); the rest stays as it is.

    Unlike `snap`, which replaces the whole line with the mapped way between
    its ends, this keeps the line where nothing is mapped beside it: for a
    long stretch that is a mapped path in the valley and cairns over the top.
    Returns how much of it has a mapped line beside it and follows one, how
    much of that lay further off, between parts that ran beside one
    (`between_m`), its length before and after, and how far it moves at
    most. A dry run changes nothing. `reach` is how far off the mapped way
    between two such parts may lie (`_beside`). Laid, a junction at either end
    that two stretches now leave by the same line is moved along to where they
    part (`_to_where_they_part`), unless `settle` is false.
    """
    _slow(conn)
    found = conn.execute(f"""
        SELECT ST_AsGeoJSON(r.geom)::json, round({_LEN})::int, r.kind
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE e.id = %s AND e.status = 'active'""", (edge_id,)).fetchone()
    if not found:
        raise NotFound(tx("no such stretch"))
    old, was_m, kind = [tuple(c[:2]) for c in found[0]["coordinates"]], found[1], found[2]
    if kind in ("water", "glacier", "connector") or len(old) < 2 or _Paths.along(old) < 1:
        raise Invalid(tx("a crossing has no mapped path to follow"))
    # Laid once, the line meets the mapped lines a little differently, and a further look can take
    # a few metres more. It is laid again until nothing more changes, so that doing this twice
    # gives what doing it once gives.
    first = laid = _beside(conn, old, reach)
    used, bridged = set(laid["used"]), laid["between_m"]
    for _ in range(BESIDE_PASSES - 1):
        again = _beside(conn, laid["coords"], reach)
        if _apart(conn, again["coords"], laid["coords"]) < BESIDE_SAME_M:
            break
        laid = again
        used |= again["used"]
        bridged += again["between_m"]
    laid = {**laid, "used": used, "beside_m": first["beside_m"], "between_m": bridged,
            "coords": _unspike([tuple(c[:2]) for c in laid["coords"]])}
    line = _line(conn, laid["coords"])
    differs = _apart(conn, laid["coords"], old)
    result = {"edge_id": edge_id, "geometry": line["geometry"], "length_m": line["length_m"], "was_m": was_m,
              "beside_m": round(laid["beside_m"]), "followed_m": round(laid["followed_m"]),
              "between_m": round(laid["between_m"]),
              "moves_m": round(differs, 1), "changes": bool(laid["used"]) and differs >= BESIDE_SAME_M}
    if dry_run or not result["changes"]:
        return result
    result["undo_rev"] = _revise(conn, edge_id, author, origin="edited", wkt=line["wkt"])["rev_no"]
    for source, mapped in sorted(laid["used"]):
        conn.execute(
            """INSERT INTO core.source_reference
                   (subject_type, subject_id, source_key, external_id, ref_type)
               VALUES ('edge', %s, %s, %s, 'traced')""", (edge_id, source, mapped))
    _event(conn, author, "edge.laid_beside", edge_id,
           {"from_m": was_m, "to_m": line["length_m"], "followed_m": round(laid["followed_m"]),
            "between_m": round(laid["between_m"]), "moves_m": round(differs, 1)}, subject="edge")
    if settle:
        result["junctions_moved"] = _to_where_they_part(conn, _ends_of(conn, [edge_id]), author)
    return result


SPIKE_NEAR_M = 6     # a line this near itself on the way out and on the way back is one line walked twice,
SPIKE_LEAST_M = 15   # for at least this far each way: a spur the mapped way went in along, not a path to walk
SPIKE_STEP_M = 2


def _at(coords: list, walked: list[float], d: float) -> tuple[float, float]:
    k = min(max(bisect.bisect_right(walked, d), 1), len(coords) - 1)
    p, q = coords[k - 1], coords[k]
    f = 0.0 if walked[k] == walked[k - 1] else (d - walked[k - 1]) / (walked[k] - walked[k - 1])
    return (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f)


def _spike(coords: list) -> tuple[float, float] | None:
    """Where along the line (from, to, in metres) it goes out and comes back the same way, if it does."""
    walked = [0.0, *itertools.accumulate(math.dist(p, q) for p, q in itertools.pairwise(coords))]
    steps = int(walked[-1] // SPIKE_STEP_M)
    points = [_at(coords, walked, i * SPIKE_STEP_M) for i in range(steps + 1)]
    for k in range(1, len(points) - 1):
        t = 1
        while k - t >= 0 and k + t < len(points) and math.dist(points[k - t], points[k + t]) <= SPIKE_NEAR_M:
            t += 1
        if (t - 1) * SPIKE_STEP_M >= SPIKE_LEAST_M:
            return (k - t + 1) * SPIKE_STEP_M, (k + t - 1) * SPIKE_STEP_M
    return None


def _unspike(coords: list) -> list:
    """A line without the spurs it goes out along and back the same way (gap 635: laid on the mapped paths, the
    way found between two parts of hul23 went 75 m up a side path and back). Its ends stay where they are."""
    for _ in range(20):
        found = _spike(coords)
        if found is None:
            break
        a, b = found
        walked = [0.0, *itertools.accumulate(math.dist(p, q) for p, q in itertools.pairwise(coords))]
        before = [c for c, w in zip(coords, walked) if w < a] or [coords[0]]
        after = [c for c, w in zip(coords, walked) if w > b] or [coords[-1]]
        coords = [*before, _at(coords, walked, a), *after]
    return coords


def _ends_of(conn, edges) -> list[str]:
    """The junctions at the ends of these stretches."""
    return [n for (n,) in conn.execute("""
        SELECT DISTINCT unnest(ARRAY[r.a_node, r.b_node])::text FROM core.edge e
        JOIN core.edge_revision r ON r.id = e.current_revision_id WHERE e.id = ANY(%s::uuid[])""", (list(edges),))]


def compare_with_mapped(conn, route_id: str, author: str, version: int | None = None,
                        dry_run: bool = True, seen: dict | None = None,
                        leave: frozenset = frozenset(), reach: float = BETWEEN_M) -> dict:
    """The whole route against the mapped paths and roads: how much runs beside one, and what laying it there gives.

    A dry run changes nothing and returns the lines as they would be. Otherwise
    every stretch that has a mapped line beside it is laid on it, as one action,
    and a junction that two of them now leave by the same line is moved along to
    where they part (`_to_where_they_part`; how many: `junctions_moved`).
    Comparing many routes, `seen` keeps what is found for a stretch they share.
    Stretches in `leave` are not changed. `reach` is how far off the mapped
    way between two parts that follow a mapped line may lie (`_beside`).
    """
    _slow(conn)
    if dry_run:     # only looked at: nothing is locked
        route = (_rows(conn, "SELECT code FROM core.route WHERE id = %(id)s AND status = 'active'",
                       {"id": route_id}) or [None])[0]
        if not route:
            raise NotFound(tx("no such route"))
    else:
        route = _route(conn, route_id, version)
    legs = conn.execute("""
        SELECT l.edge_id::text, r.kind FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE l.route_id = %s AND r.a_node <> r.b_node ORDER BY l.seq""", (route_id,)).fetchall()
    was = now = beside = followed = bridged = 0
    moves, changed, lines, laid = 0.0, 0, [], []
    for edge_id, kind in legs:
        if kind in ("water", "glacier", "connector"):
            continue        # not walked on a path: left out of the comparison
        if edge_id in leave:
            one = lay_beside(conn, edge_id, author, dry_run=True)
            was, now, beside = was + one["was_m"], now + one["was_m"], beside + one["beside_m"]
            continue
        one = (seen[edge_id] if seen is not None and edge_id in seen
               else lay_beside(conn, edge_id, author, dry_run, reach, settle=False))
        if seen is not None:
            seen[edge_id] = one
        was, now = was + one["was_m"], now + (one["length_m"] if one["changes"] else one["was_m"])
        beside, followed = beside + one["beside_m"], followed + one["followed_m"]
        if one["changes"]:
            changed, moves, bridged = changed + 1, max(moves, one["moves_m"]), bridged + one.get("between_m", 0)
            lines.append(one["geometry"])
            laid.append(edge_id)
    turrutebasen = conn.execute("""
        SELECT round(sum(length_m))::int FROM (
            SELECT DISTINCT t.id, t.length_m FROM core.route_leg l
            JOIN core.source_reference sr ON sr.subject_type = 'edge' AND sr.subject_id = l.edge_id
                 AND sr.source_key = 'turrutebasen' AND sr.ref_type = 'adopted_from'
            JOIN source_index.trail_segment t ON t.id = sr.external_id
            WHERE l.route_id = %s) x""", (route_id,)).fetchone()[0]
    settled = 0
    if not dry_run and changed:
        _event(conn, author, "route.laid_beside", route_id,
               {"stretches": changed, "from_m": was, "to_m": now, "followed_m": followed})
        settled = _to_where_they_part(conn, _ends_of(conn, laid), author)
        _touch(conn, route_id, author)
    return {"code": route["code"], "beside_m": min(beside, was), "followed_m": followed, "between_m": bridged,
            "was_m": was, "length_m": now, "turrutebasen_m": turrutebasen, "stretches": changed,
            "moves_m": round(moves, 1), "done": not dry_run and changed > 0, "junctions_moved": settled,
            "geometry": {"type": "GeometryCollection", "geometries": lines}}
