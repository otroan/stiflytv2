"""A trail network (the feature `networks`): the marked trails of a wood near a town, where people walk from junction to
junction and not from A to B, so that routes with numbers are the wrong unit (docs/reference/networks.md).

A network is a name, who looks after it, and a boundary. What lies in it is not picked out by anybody: it is every
segment of Turrutebasen inside the boundary that is DNT's, as `source_index.maintainer` has it. The lines stay
Turrutebasen's, and are worked out anew with each delivery of it.

Turrutebasen divides a trail wherever something was reported or a road is crossed: Lillomarka is 700 pieces, a third of
them under 50 m. Here they are put together to what a person means by a stretch: the trail from one junction to the
next, or to where it ends. A junction is a spot where three or more meet; what lies closer together than `CROSSING_M`
is one junction. Each is called by the nearest name, which goes to the one junction it fits best.

To look at only, so far (step 1). A stretch has no name or id that holds from one delivery to the next: nothing may be
kept about one yet.
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from itertools import pairwise

from stiflyt2 import features
from stiflyt2.ops import events
from stiflyt2.refusals import Invalid, NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

features.feature("networks", "see the trail networks near the towns: their stretches and junctions",
                 "ask the route responsible for the feature `networks`")

TOUCH_M = 3         # ends this near each other meet, and an end this near a line meets it
CROSSING_M = 20     # junctions with no more than this between them are one
SAME_M = 8          # two lines between the same ends that lie this near each other at the middle are one trail reported twice
NAME_M = 800        # a junction is called by a name this near
AT_M = 120          # and is at it, not near it, within this
MOST_KM2 = 2000     # a boundary is of a wood, not of a county
# Names a person finds a junction by, the best first; what is not here (a street, a brook, a slope) names none.
NAMED = {"turisthytte": 0, "serveringssted": 0, "stasjon": 0, "holdeplass": 0, "seterStøl": 1, "gard": 1, "vann": 1, "tjern": 1,
         "fritidsbolig": 1, "høyde": 2, "haug": 2, "ås": 2, "navnegard": 2, "bruk": 2, "gammelBosettingsplass": 2, "berg": 2, "dal": 3,
         "bru": 2, "myr": 3, "skog": 3, "idrettsanlegg": 2, "alpinanlegg": 2, "kirke": 1, "boligfelt": 3, "bakke": 3, "vik": 3, "nes": 3}

_event = events.about("network")
Point = tuple[float, float, float, float]       # x, y in metres (EPSG:25833), longitude, latitude


def listed(conn) -> list[dict]:
    """The networks there are."""
    return _rows(conn, """SELECT id::text, name, association, round((ST_Area(geom) / 1e6)::numeric, 1)::float8 AS km2,
                                 ST_AsGeoJSON(ST_Transform(geom, 4326), 5)::json AS boundary
                          FROM ops.trail_network ORDER BY name""")


def keep(conn, author, name: str, association: str, boundary: dict) -> str:
    """Make a network, or draw the boundary of the one with that name anew. The boundary is one polygon (GeoJSON,
    longitude and latitude)."""
    name, association = " ".join((name or "").split()), " ".join((association or "").split())
    if not name or not association:
        raise Invalid(tx("a network needs a name and an association that looks after it"))
    if (boundary or {}).get("type") != "Polygon":
        raise Invalid(tx("the boundary of a network is one polygon"))
    text = json.dumps(boundary)
    sound, km2 = conn.execute("""SELECT ST_IsValid(g), ST_Area(ST_Transform(g, 25833)) / 1e6
                                 FROM (SELECT ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326) AS g) x""", (text,)).fetchone()
    if not sound:
        raise Invalid(tx("the boundary crosses itself"))
    if km2 > MOST_KM2:
        raise Invalid(tx("that is {0} km²: a network is of a wood, not of a county", round(km2)))
    made = str(conn.execute("""
        INSERT INTO ops.trail_network (name, association, geom, said_by)
        VALUES (%(name)s, %(association)s, ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%(g)s), 4326), 25833), %(who)s)
        ON CONFLICT (name) DO UPDATE SET association = EXCLUDED.association, geom = EXCLUDED.geom, said_by = EXCLUDED.said_by,
            said_at = now() RETURNING id""", {"name": name, "association": association, "g": text, "who": str(author)}).fetchone()[0])
    _event(conn, author, made, "network.kept", {"name": name, "association": association, "km2": round(km2, 1)})
    return made


_worked_out: dict[str, tuple[tuple, dict]] = {}      # the networks as last worked out, each with what it was made from


def network(conn, network_id: str) -> dict:
    """A network with its stretches and its junctions, as Turrutebasen has the trails now. Worked out in a few seconds and
    then kept, until the trails, its boundary or the names it is told by are others. Not to be changed by who asks."""
    made_from = conn.execute("""
        SELECT n.said_at, n.name, (SELECT max(built_at) FROM source_index.index_state), (SELECT count(*) FROM source_index.trail_segment),
               (SELECT max(updated_at) FROM core.place), (SELECT count(*) FROM core.place), (SELECT max(listed_at) FROM ops.utno_hut)
        FROM ops.trail_network n WHERE n.id = %s""", (network_id,)).fetchone()
    if made_from and (last := _worked_out.get(str(network_id))) and last[0] == made_from:
        return last[1]
    made = _work_out(conn, network_id)
    _worked_out[str(network_id)] = (made_from, made)
    return made


def _work_out(conn, network_id: str) -> dict:
    found = [n for n in listed(conn) if n["id"] == str(network_id)]
    if not found:
        raise NotFound(tx("no such network"))
    segments = _segments(conn, network_id)
    pieces = _cut(segments, _meetings(conn, [s["id"] for s in segments]))
    junctions, stretches = _put_together(pieces)
    # A few metres left by themselves, where a line was drawn anew beside what was there, are no trail.
    far: dict[int, int] = defaultdict(int)
    for s in stretches:
        far[s["part"]] += s["length_m"]
    stretches = [s for s in stretches if far[s["part"]] > CROSSING_M]
    junctions = [j for j in junctions if far[j["part"]] > CROSSING_M]
    parts = sorted({j["part"] for j in junctions}, key=lambda p: -far[p])
    names = _names(conn, junctions)
    for j, (name, at) in zip(junctions, names, strict=True):
        j["name"], j["at"] = name, at
    said = {j["id"]: j for j in junctions}
    for i, s in enumerate(sorted(stretches, key=lambda s: -s["length_m"])):
        s["id"] = i + 1
        for end in s["ends"]:
            said[end]["stretches"].append(s["id"])
    order = {p: i + 1 for i, p in enumerate(parts)}
    for x in [*junctions, *stretches]:
        x["part"] = order[x["part"]]
    stretches.sort(key=lambda s: s["id"])
    return {**found[0], "stretches": stretches, "junctions": junctions, "facts": {
        "length_m": sum(s["length_m"] for s in stretches), "stretches": len(stretches),
        "numbered_m": sum(s["length_m"] for s in stretches if s["routes"]),
        "junctions": sum(len(j["stretches"]) > 2 for j in junctions), "ends": sum(len(j["stretches"]) == 1 for j in junctions),
        "parts": len(parts), "segments": len(segments)}}


def _segments(conn, network_id: str) -> list[dict]:
    """DNT's segments of the network, each with its line as points."""
    return _rows(conn, """
        SELECT t.id, t.marked, coalesce(t.codes, '{}') AS codes, x.whose,
               (SELECT array_agg(ARRAY[ST_X(d.geom), ST_Y(d.geom), ST_X(g.geom), ST_Y(g.geom)] ORDER BY d.path)
                FROM ST_DumpPoints(t.geom) d JOIN ST_DumpPoints(ST_Transform(t.geom, 4326)) g ON g.path = d.path) AS line
        FROM ops.trail_network n JOIN source_index.trail_segment t ON ST_Intersects(t.geom, n.geom)
             AND ST_Covers(n.geom, ST_LineInterpolatePoint(t.geom, 0.5))
        JOIN LATERAL (SELECT array_agg(DISTINCT coalesce(m.association, m.name)) AS whose FROM source_index.maintainer m
                      WHERE m.dnt AND m.name = ANY(t.maintainers)) x ON x.whose IS NOT NULL
        WHERE n.id = %s AND ST_Length(t.geom) > 0 ORDER BY t.id""", (network_id,))


def _meetings(conn, ids: list[str]) -> dict[str, list[float]]:
    """Where along each segment another meets it with neither divided there: how far along it, as a share."""
    where: dict[str, list[float]] = defaultdict(list)
    for segment, at in conn.execute("""
            WITH s AS MATERIALIZED (SELECT id, geom FROM source_index.trail_segment WHERE id = ANY(%(ids)s)),
            met AS (
                SELECT a.id, a.geom, p.p FROM s b CROSS JOIN LATERAL (VALUES (ST_StartPoint(b.geom)), (ST_EndPoint(b.geom))) p(p)
                JOIN s a ON a.id <> b.id AND ST_DWithin(a.geom, p.p, %(touch)s)
              UNION ALL
                SELECT a.id, a.geom, (ST_Dump(ST_CollectionExtract(ST_Intersection(a.geom, b.geom), 1))).geom
                FROM s a JOIN s b ON a.id <> b.id AND ST_Crosses(a.geom, b.geom))
            SELECT DISTINCT id, ST_LineLocatePoint(geom, p) FROM met
            WHERE NOT ST_DWithin(ST_StartPoint(geom), p, %(touch)s) AND NOT ST_DWithin(ST_EndPoint(geom), p, %(touch)s)
            """, {"ids": ids, "touch": TOUCH_M}):
        where[segment].append(at)
    return where


def _far(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _length(line: list[Point]) -> float:
    return sum(_far(a, b) for a, b in pairwise(line))


def _along(line: list[Point], share: float) -> Point:
    """The point this share of the way along a line."""
    left = share * _length(line)
    for a, b in pairwise(line):
        step = _far(a, b)
        if step and left <= step:
            return tuple(p + (q - p) * left / step for p, q in zip(a, b, strict=True))
        left -= step
    return tuple(line[-1])


def _cut(segments: list[dict], where: dict[str, list[float]]) -> list[dict]:
    """The segments divided where others meet them."""
    pieces = []
    for s in segments:
        line = [tuple(p) for p in s["line"]]
        whole = _length(line)
        cuts: list[float] = []
        for at in sorted(where.get(s["id"], [])):
            if not cuts or (at - cuts[-1]) * whole > TOUCH_M:
                cuts.append(at)
        rest, gone = line, 0.0
        for at in cuts:
            run, walked = [rest[0]], 0.0
            for i, (a, b) in enumerate(pairwise(rest)):
                if gone + walked + _far(a, b) >= at * whole:
                    spot = _along(line, at)
                    pieces.append({**s, "line": [*run, spot]})
                    rest, gone = [spot, *rest[i + 1:]], at * whole
                    break
                walked += _far(a, b)
                run.append(b)
        pieces.append({**s, "line": rest})
    return [p for p in pieces if len(p["line"]) > 1]


class _Groups:
    """Things that turn out to be one and the same."""

    def __init__(self) -> None:
        self.of: dict = {}

    def find(self, a):
        self.of.setdefault(a, a)
        while self.of[a] != a:
            self.of[a] = self.of[self.of[a]]
            a = self.of[a]
        return a

    def join(self, a, b) -> None:
        self.of[self.find(a)] = self.find(b)


def _nodes(pieces: list[dict]) -> _Groups:
    """The ends of the pieces, those that meet as one."""
    ends, cells = _Groups(), defaultdict(list)
    for p in pieces:
        for spot in (p["line"][0], p["line"][-1]):
            cx, cy = int(spot[0] // TOUCH_M), int(spot[1] // TOUCH_M)
            ends.find(spot)
            for x in (cx - 1, cx, cx + 1):
                for y in (cy - 1, cy, cy + 1):
                    for other in cells[x, y]:
                        if _far(spot, other) <= TOUCH_M:
                            ends.join(spot, other)
            cells[cx, cy].append(spot)
    return ends


def _put_together(pieces: list[dict]) -> tuple[list[dict], list[dict]]:
    """The junctions and ends, and the stretches between them."""
    node = _nodes(pieces)
    # One trail reported twice, each time with its own line, is one.
    single: dict[tuple, list[dict]] = defaultdict(list)
    for p in pieces:
        a, b = node.find(p["line"][0]), node.find(p["line"][-1])
        middle = _along(p["line"], 0.5)
        for other in single[min(a, b), max(a, b)]:
            if _far(middle, _along(other["line"], 0.5)) <= SAME_M:
                other["codes"], other["whose"] = {*other["codes"], *p["codes"]}, {*other["whose"], *p["whose"]}
                other["segments"].add(p["id"])
                other["marked"] = other["marked"] or p["marked"]
                break
        else:
            single[min(a, b), max(a, b)].append({"line": p["line"], "codes": {*p["codes"]}, "whose": {*p["whose"]}, "segments": {p["id"]},
                                                 "marked": p["marked"], "a": a, "b": b, "m": _length(p["line"])})
    edges = [e for same in single.values() for e in same]
    # What lies between two junctions close by is the crossing itself. A short end stays: it may lead to a door.
    meets: dict = defaultdict(int)
    for e in edges:
        meets[e["a"]] += 1
        meets[e["b"]] += 1
    crossing = [e for e in edges if e["m"] <= CROSSING_M and meets[e["a"]] > 2 and meets[e["b"]] > 2]
    for e in crossing:
        node.join(e["a"], e["b"])
    inside = {id(e) for e in crossing}
    edges = [e for e in edges if id(e) not in inside]
    at: dict = defaultdict(list)
    for e in edges:
        e["a"], e["b"] = node.find(e["a"]), node.find(e["b"])
        at[e["a"]].append(e)
        at[e["b"]].append(e)
    runs, walked = [], set()

    def walk(start, first) -> None:
        run, here, e = [], start, first
        while True:
            walked.add(id(e))
            run.append((e, e["a"] == here))
            here = e["b"] if e["a"] == here else e["a"]
            on = [o for o in at[here] if id(o) not in walked]
            if len(at[here]) != 2 or not on:
                break
            e = on[0]
        runs.append((start, here, run))

    for spot in [*(n for n in at if len(at[n]) != 2), *at]:         # first from the junctions and ends, then the rings
        for e in at[spot]:
            if id(e) not in walked:
                walk(spot, e)
    parts = _Groups()
    for a, b, _ in runs:
        parts.join(a, b)
    used = {n for a, b, _ in runs for n in (a, b)}
    number = {n: i + 1 for i, n in enumerate(sorted(used))}
    part = {n: number[min(m for m in used if parts.find(m) == parts.find(n))] for n in used}
    junctions = [{"id": number[n], "x": n[0], "y": n[1], "lon": round(n[2], 6), "lat": round(n[3], 6), "part": part[n],
                  "stretches": []} for n in sorted(used)]
    stretches = []
    for a, b, run in runs:
        line: list[Point] = []
        for e, forward in run:
            line += e["line"] if forward else e["line"][::-1]
        codes, whose = set().union(*(e["codes"] for e, _ in run)), set().union(*(e["whose"] for e, _ in run))
        stretches.append({
            "ends": [number[a], number[b]], "length_m": round(sum(e["m"] for e, _ in run)), "part": part[a],
            "routes": sorted(c for c in codes if len(c) > 3 and c[:3].isalpha() and c[3].isdigit() and c[3] != "0"),
            "maintainers": sorted(w for w in whose if w != "DNT" or len(whose) == 1), "segments": sorted(set().union(*(e["segments"] for e, _ in run))),
            "marked": all(e["marked"] for e, _ in run),
            "geometry": {"type": "LineString", "coordinates": [[round(p[2], 5), round(p[3], 5)] for p in line]}})
    return junctions, stretches


def _names(conn, junctions: list[dict]) -> list[tuple[str | None, bool]]:
    """What each junction is called, and whether it is at the name or near it. A name goes to the junction nearest it;
    the others by it are near it. DNT's huts come first, then our places, then what the map says."""
    if not junctions:
        return []
    near = _rows(conn, """
        SELECT j.i::int AS i, n.name, n.type, n.rank, ST_Distance(n.geom, j.p) AS m
        FROM unnest(%(x)s::float8[], %(y)s::float8[]) WITH ORDINALITY q(x, y, i)
        CROSS JOIN LATERAL (SELECT q.i, ST_SetSRID(ST_MakePoint(q.x, q.y), 25833) AS p) j
        CROSS JOIN LATERAL (
            SELECT h.name, 'hut' AS type, -1 AS rank, h.geom FROM ops.utno_hut h
            WHERE h.whose = 'dnt' AND h.gone_at IS NULL AND h.name IS NOT NULL AND ST_DWithin(h.geom, j.p, %(m)s)
          UNION ALL
            SELECT p.name, 'place', -1, p.geom FROM core.place p WHERE p.status = 'confirmed' AND ST_DWithin(p.geom, j.p, %(m)s)
          UNION ALL
            SELECT s.name, s.type, (%(rank)s::jsonb->>s.type)::int, s.geom FROM source_index.place s
            WHERE NOT s.alternative AND %(rank)s::jsonb ? s.type AND ST_DWithin(s.geom, j.p, %(m)s)) n""",
        {"x": [j["x"] for j in junctions], "y": [j["y"] for j in junctions], "m": NAME_M, "rank": json.dumps(NAMED)})
    best: dict[str, tuple[float, int]] = {}
    for n in near:
        if n["m"] < best.get(n["name"], (math.inf, 0))[0]:
            best[n["name"]] = (n["m"], n["i"])
    told: list[tuple[str | None, bool]] = []
    of: dict[int, list[dict]] = defaultdict(list)
    for n in near:
        of[n["i"]].append(n)
    for i in range(1, len(junctions) + 1):
        # Its own first (the junction nearest the name); each step down in rank is worth 60 m.
        mine = sorted(of[i], key=lambda n: (best[n["name"]][1] != i or n["m"] > AT_M, n["m"] + 60 * n["rank"], n["name"]))
        told.append((mine[0]["name"], best[mine[0]["name"]][1] == i and mine[0]["m"] <= AT_M) if mine else (None, False))
    return told
