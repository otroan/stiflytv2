"""DNT's trails without a route number (the feature `unnumbered`): what Turrutebasen has as DNT's under no number of any
area, so that no list by area shows it, and that is not ours either.

Turrutebasen gives a line a code of its own (f_19920701) where whoever reported it gave none. One such code can be on
trails all over the country, so it says nothing of what is a route: only that somebody marked it. Which area and which
association a segment is of is worked out with the index (`index/tables.py`, UNNUMBERED). Here those that none of our
routes runs over are put together: what has the same name, and what hangs together without one, one association's at a
time. First come those that reach a hut, then those that pass a building with a name (it may be a hut nobody has made
a place of ours), then the longest. Where a route begins and ends in it, a person says.

Three things can be done with one. A route of the network is made of it, with a number. Or it is a near route: DNT's,
by its name and its association, with no number and in no area's numbers. Or it is not ours. What is said is kept by
Turrutebasen's segment, so that a trail reported later is listed.
"""
from __future__ import annotations

import json

from stiflyt2 import features
from stiflyt2.domain import associations
from stiflyt2.ops import events
from stiflyt2.refusals import Invalid
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

features.feature("unnumbered", "see DNT's trails that have no route number, and say what each is",
                 "ask the route responsible for the feature `unnumbered`")

KINDS = ("near", "not_ours")
OURS_M = 15         # a segment runs where a route of ours does within this of it,
OURS_SHARE = 0.5    # for this much of its length
JOIN_M = 5          # segments this near each other hang together,
NAMED_M = 500       # and with the same name, though there is a gap this long
HUT_M = 100         # a trail this near a hut reaches it
BUILDING_M = 25     # and this near a building with a name, passes it
NAME_M = 1000       # a place name this near says where a trail is
MOST = 5000         # segments said of at once

_event = events.about("trail")


def listed(conn, area: str | None = None, association: str | None = None) -> dict:
    """The trails of DNT's without a route number that none of our routes runs over, of an area or of an association
    (in whatever area, or none): those nobody has said anything of (`trails`), the near routes (`near`), and those
    that are not ours (`not_ours`)."""
    if (area is None) == (association is None):
        raise Invalid(tx("say an area or an association, one of them"))
    segments = _rows(conn, """
        WITH here AS MATERIALIZED (
            SELECT t.id, t.geom, t.length_m, t.marked, t.codes, l.kind, u.maintainer, u.name, u.area
            FROM source_index.unnumbered_segment u JOIN source_index.trail_segment t ON t.id = u.segment_id
            LEFT JOIN ops.local_trail l ON l.segment_id = t.id
            WHERE u.area = %(area)s OR u.maintainer = %(association)s),
        free AS MATERIALIZED (
            SELECT h.* FROM here h LEFT JOIN LATERAL (
                SELECT ST_Union(ST_Buffer(v.geom, %(ours)s)) AS near
                FROM core.edge_revision v JOIN core.edge e ON e.current_revision_id = v.id
                WHERE ST_DWithin(v.geom, h.geom, %(ours)s) AND EXISTS (
                    SELECT 1 FROM core.route_leg l JOIN core.route r ON r.id = l.route_id
                    WHERE l.edge_id = e.id AND r.status = 'active' AND r.season = 'summer')) o ON true
            WHERE o.near IS NULL
               OR ST_Length(ST_Intersection(h.geom, o.near)) < %(share)s * ST_Length(h.geom))
        SELECT id, round(length_m)::int AS length_m, marked, codes, kind, maintainer, name, area,
               CASE WHEN name IS NULL THEN ST_ClusterDBSCAN(geom, %(join)s, 1) OVER (PARTITION BY kind, maintainer, name)
                    ELSE ST_ClusterDBSCAN(geom, %(named)s, 1) OVER (PARTITION BY kind, maintainer, name) END AS piece,
               ST_AsGeoJSON(ST_Transform(ST_SimplifyPreserveTopology(geom, 2), 4326), 5)::json AS geometry,
               ARRAY(SELECT p.name FROM core.place p WHERE p.kind = 'hut' AND p.status = 'confirmed'
                       AND ST_DWithin(p.geom, free.geom, %(hut)s)
                     UNION SELECT s.name FROM source_index.place s WHERE s.type = 'turisthytte' AND NOT s.alternative
                       AND ST_DWithin(s.geom, free.geom, %(hut)s)
                     UNION SELECT h.name FROM ops.utno_hut h WHERE h.whose = 'dnt' AND h.gone_at IS NULL
                       AND h.name IS NOT NULL AND ST_DWithin(h.geom, free.geom, %(hut)s)) AS huts,
               ARRAY(SELECT DISTINCT s.name FROM source_index.place s WHERE s.type = 'fritidsbolig' AND NOT s.alternative
                       AND ST_DWithin(s.geom, free.geom, %(building)s)) AS buildings
        FROM free ORDER BY id""",
        {"area": area and area.lower(), "association": association, "ours": OURS_M, "share": OURS_SHARE, "join": JOIN_M,
         "named": NAMED_M, "hut": HUT_M, "building": BUILDING_M})
    groups: dict[tuple, dict] = {}
    for s in segments:
        g = groups.setdefault((s["kind"], s["maintainer"], s["name"], s["piece"]), {
            "id": s["id"], "kind": s["kind"], "name": s["name"], "maintainer": s["maintainer"],
            "parent": associations.PARENT.get(s["maintainer"]), "areas": set(), "codes": set(), "huts": set(),
            "buildings": set(), "length_m": 0, "segments": []})
        g["length_m"] += s["length_m"]
        for key, what in (("codes", s["codes"] or []), ("huts", s["huts"]), ("buildings", s["buildings"]),
                          ("areas", [s["area"]] if s["area"] else [])):
            g[key] |= set(what)
        g["segments"].append({k: s[k] for k in ("id", "length_m", "marked", "geometry")})
    told = sorted(groups.values(), key=lambda g: (not g["huts"], not g["buildings"], -g["length_m"], g["id"]))
    near = _near(conn, [max(g["segments"], key=lambda s: s["length_m"])["id"] for g in told])
    for g, place in zip(told, near, strict=True):
        g.update({k: sorted(g[k]) for k in ("areas", "codes", "huts", "buildings")}, near=place)
    left = [g for g in told if g["kind"] is None]
    return {"area": area and area.lower(), "association": association, "trails": left,
            **{k: [g for g in told if g["kind"] == k] for k in KINDS}, "length_m": sum(g["length_m"] for g in left)}


def by_association(conn) -> dict:
    """How far DNT's trails without a route number go, by the association that looks after them: in all, and outside
    every area (`outside_m`), less what has been said of. And the names Turrutebasen has that are not on DNT's list of
    its associations, though they say DNT, or call themselves a turlag or turistforening (`not_listed`)."""
    told = _rows(conn, """
        SELECT u.maintainer AS name, u.association IS NOT NULL AS listed,
               round(sum(t.length_m))::int AS length_m,
               round(coalesce(sum(t.length_m) FILTER (WHERE u.area IS NULL), 0))::int AS outside_m
        FROM source_index.unnumbered_segment u JOIN source_index.trail_segment t ON t.id = u.segment_id
        WHERE NOT EXISTS (SELECT 1 FROM ops.local_trail l WHERE l.segment_id = u.segment_id)
        GROUP BY 1, 2 ORDER BY 3 DESC, 1""")
    for a in told:
        a["parent"] = associations.PARENT.get(a["name"])
    return {"associations": told, "not_listed": _rows(conn, r"""
        SELECT name, dnt, round(length_m)::int AS length_m FROM source_index.maintainer
        WHERE association IS NULL AND lower(btrim(name)) <> 'dnt'
          AND (dnt OR name ~* '(turlag|turistforening)') ORDER BY 3 DESC, 1""")}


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


def say(conn, author, segments: list[str], kind: str | None) -> dict:
    """Say of trails without a route number that they are near routes, or not ours; or take back what was said."""
    wanted = sorted(set(segments))
    known = dict(conn.execute("SELECT segment_id, area FROM source_index.unnumbered_segment WHERE segment_id = ANY(%s)",
                              (wanted,)).fetchall())
    lost = [s for s in wanted if s not in known]
    if kind and lost:
        raise Invalid(tx("no such trail without a route number: {0}", lost[0]))
    if kind:
        done = conn.execute("""INSERT INTO ops.local_trail (segment_id, area, kind, said_by)
                               SELECT s, a, %(kind)s, %(who)s FROM jsonb_each_text(%(known)s::jsonb) x(s, a)
                               ON CONFLICT (segment_id) DO UPDATE SET kind = EXCLUDED.kind, said_at = now(),
                                   said_by = EXCLUDED.said_by WHERE local_trail.kind <> EXCLUDED.kind""",
                            {"who": str(author), "kind": kind, "known": json.dumps(known)}).rowcount
    else:
        done = conn.execute("DELETE FROM ops.local_trail WHERE segment_id = ANY(%s)", (wanted,)).rowcount
    if done:
        _event(conn, author, wanted[0], f"trail.{kind or 'open'}", {"segments": wanted})
    return {"kind": kind, "segments": done}
