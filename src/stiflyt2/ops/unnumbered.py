"""DNT's trails without a route number (the feature `unnumbered`): what Turrutebasen has as DNT's under no number of any
area, so that no list by area shows it, and that is not ours either.

Turrutebasen gives a line a code of its own (f_19920701) where whoever reported it gave none. One such code can be on
trails all over the country, so it says nothing of what is a route: only that somebody marked it. Which area a segment
is of is worked out with the index (`index/tables.py`, UNNUMBERED). Here the area's segments that none of our routes
runs over are put together as they hang together, one maintainer's at a time, those that reach a hut first: they are
the likeliest to be a route that is missing. Where a route begins and ends in it, a person says.

Most are local trails and not ours to number. One says so of them, and they are not asked about again; kept by
Turrutebasen's segment, so that a trail reported later is.
"""
from __future__ import annotations

import json

from stiflyt2 import features
from stiflyt2.domain.whose import NORM_SQL
from stiflyt2.ops import events
from stiflyt2.refusals import Invalid
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

features.feature("unnumbered", "see DNT's trails that have no route number, and say which are local",
                 "ask the route responsible for the feature `unnumbered`")

OURS_M = 15         # a segment runs where a route of ours does within this of it,
OURS_SHARE = 0.5    # for this much of its length
JOIN_M = 5          # segments this near each other hang together
HUT_M = 100         # a trail this near a hut reaches it
NAME_M = 1000       # a place name this near says where a trail is
MOST = 5000         # segments said of at once

_event = events.about("trail")


def area(conn, area: str) -> dict:
    """The area's trails of DNT's without a route number that none of our routes runs over, as they hang together:
    those that reach a hut first, then the longest. What is said to be local is apart (`local`)."""
    segments = _rows(conn, f"""
        WITH here AS MATERIALIZED (
            SELECT t.id, t.geom, t.length_m, t.marked, t.codes, l.id IS NOT NULL AS local,
                   coalesce((SELECT min({NORM_SQL.format(m="m")}) FROM unnest(t.maintainers) m
                             WHERE m ~* '^dnt' AND {NORM_SQL.format(m="m")} <> 'dnt'), 'dnt') AS whose,
                   t.maintainers
            FROM source_index.unnumbered_segment u JOIN source_index.trail_segment t ON t.id = u.segment_id
            LEFT JOIN ops.local_trail l ON l.segment_id = t.id
            WHERE u.area = %(area)s),
        free AS MATERIALIZED (
            SELECT h.* FROM here h LEFT JOIN LATERAL (
                SELECT ST_Union(ST_Buffer(v.geom, %(ours)s)) AS near
                FROM core.edge_revision v JOIN core.edge e ON e.current_revision_id = v.id
                WHERE ST_DWithin(v.geom, h.geom, %(ours)s) AND EXISTS (
                    SELECT 1 FROM core.route_leg l JOIN core.route r ON r.id = l.route_id
                    WHERE l.edge_id = e.id AND r.status = 'active' AND r.season = 'summer')) o ON true
            WHERE o.near IS NULL
               OR ST_Length(ST_Intersection(h.geom, o.near)) < %(share)s * ST_Length(h.geom))
        SELECT id, round(length_m)::int AS length_m, marked, codes, local, whose, maintainers,
               ST_ClusterDBSCAN(geom, %(join)s, 1) OVER (PARTITION BY local, whose) AS piece,
               ST_AsGeoJSON(ST_Transform(ST_SimplifyPreserveTopology(geom, 2), 4326), 5)::json AS geometry,
               ARRAY(SELECT p.name FROM core.place p WHERE p.kind = 'hut' AND p.status = 'confirmed'
                       AND ST_DWithin(p.geom, free.geom, %(hut)s)
                     UNION SELECT s.name FROM source_index.place s WHERE s.type = 'turisthytte' AND NOT s.alternative
                       AND ST_DWithin(s.geom, free.geom, %(hut)s) ORDER BY 1) AS huts
        FROM free ORDER BY id""",
        {"area": area.lower(), "ours": OURS_M, "share": OURS_SHARE, "join": JOIN_M, "hut": HUT_M})
    groups: dict[tuple, dict] = {}
    for s in segments:
        g = groups.setdefault((s["local"], s["whose"], s["piece"]), {
            "id": s["id"], "local": s["local"], "maintainer": None, "codes": set(), "huts": set(), "length_m": 0,
            "segments": []})
        g["length_m"] += s["length_m"]
        g["codes"] |= set(s["codes"] or [])
        g["huts"] |= set(s["huts"])
        for m in s["maintainers"]:
            if g["maintainer"] is None or (len(m) > len(g["maintainer"]) and m.lower().startswith("dnt")):
                g["maintainer"] = m
        g["segments"].append({k: s[k] for k in ("id", "length_m", "marked", "geometry")})
    told = sorted(groups.values(), key=lambda g: (not g["huts"], -g["length_m"], g["id"]))
    near = _near(conn, [max(g["segments"], key=lambda s: s["length_m"])["id"] for g in told])
    for g, name in zip(told, near, strict=True):
        g.update(codes=sorted(g["codes"]), huts=sorted(g["huts"]), near=name)
    left = [g for g in told if not g["local"]]
    return {"area": area.lower(), "trails": left, "local": [g for g in told if g["local"]],
            "length_m": sum(g["length_m"] for g in left)}


def _near(conn, segments: list[str]) -> list[str | None]:
    """The place name nearest the middle of each of these segments: a word for where a trail is."""
    return [n for (n,) in conn.execute("""
        SELECT p.name FROM unnest(%(s)s::text[]) WITH ORDINALITY x(id, i)
        JOIN source_index.trail_segment t ON t.id = x.id
        LEFT JOIN LATERAL (SELECT p.name FROM source_index.place p
                           WHERE NOT p.alternative AND p.type NOT IN ('adressenavn', 'veg')
                             AND ST_DWithin(p.geom, ST_PointOnSurface(t.geom), %(m)s)
                           ORDER BY p.geom <-> ST_PointOnSurface(t.geom) LIMIT 1) p ON true
        ORDER BY x.i""", {"s": segments, "m": NAME_M})]


def say(conn, author, segments: list[str], local: bool) -> dict:
    """Say of trails without a route number that they are local, and not ours; or that they are not after all."""
    wanted = sorted(set(segments))
    known = dict(conn.execute("""SELECT segment_id, area FROM source_index.unnumbered_segment
                                 WHERE segment_id = ANY(%s) AND area IS NOT NULL""", (wanted,)).fetchall())
    lost = [s for s in wanted if s not in known]
    if local and lost:
        raise Invalid(tx("no such trail without a route number: {0}", lost[0]))
    if local:
        done = conn.execute("""INSERT INTO ops.local_trail (segment_id, area, said_by)
                               SELECT s, a, %(who)s FROM jsonb_each_text(%(known)s::jsonb) x(s, a)
                               ON CONFLICT (segment_id) DO NOTHING""",
                            {"who": str(author), "known": json.dumps(known)}).rowcount
    else:
        done = conn.execute("DELETE FROM ops.local_trail WHERE segment_id = ANY(%s)", (wanted,)).rowcount
    if done:
        _event(conn, author, wanted[0], "trail.local" if local else "trail.not_local", {"segments": wanted})
    return {"local": local, "segments": done}
