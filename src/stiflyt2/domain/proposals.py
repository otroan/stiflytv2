"""Repairs that can be proposed without a person looking first, for a person to approve.

Each proposal is something simple enough to judge at a glance: a short extra
end to take out, two pieces lying close to join, a few metres that go nowhere,
a route to carry on the last stretch to where a place's routes meet, a named
spot at a route's end to make a place (a hut, a summit, a farm, the road it
ends on) or one more way in to a place, a stretch along a road to lay on the road. Anything less clear-cut is left in
the to-do list. A proposal is tried out before it is offered: it is made in a
transaction that is rolled back, and offered only if the route comes out as
one line.
"""
from __future__ import annotations

from psycopg.rows import dict_row

from stiflyt2 import seasons
from stiflyt2.domain import kept, places, routes, worklist
from stiflyt2.domain.places import AUTOMATIC
from stiflyt2.say import listed, num, tx

TWIG_M = 100        # an extra end no longer than this is proposed taken out
GAP_M = 150         # pieces no further apart than this are proposed joined on foot
SNAP_MOVE_M = 60    # a stretch is proposed laid on a road when no point of it moves further
SNAP_WORTH_M = 3    # and when some point of it moves at least this far: less is not worth a change
ALONG_A_WAY = ("BV", "TR", "TV", "SB", "GS")   # Turrutebasen says the segment follows a road or track


def _rows(conn, sql: str, params: dict) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


def _metres(m: float) -> str:
    return f"{num(m / 1000, 1)} km" if m >= 1000 else f"{round(m)} m"


def _version(conn, route_id: str) -> int:
    return conn.execute("SELECT version FROM core.route WHERE id = %s", (route_id,)).fetchone()[0]


def _between(conn, route_id: str, a: str, b: str) -> tuple[dict, float] | None:
    """A stretch that already runs between two nodes and is not part of the route: how to add it, and its length.

    One of yours first, else a Turrutebasen segment whose two ends lie at the two nodes: of the route's season.
    """
    season = routes.season_of(conn, route_id)
    yours = conn.execute("""
        SELECT e.id::text, ST_Length(r.geom) FROM core.edge e
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE e.status = 'active' AND e.season = %(season)s AND r.kind <> 'connector'
          AND (r.a_node, r.b_node) IN ((%(a)s::uuid, %(b)s::uuid), (%(b)s::uuid, %(a)s::uuid))
          AND NOT EXISTS (SELECT 1 FROM core.route_leg l WHERE l.edge_id = e.id AND l.route_id = %(r)s)
        ORDER BY 2 LIMIT 1""", {"a": a, "b": b, "r": route_id, "season": season}).fetchone()
    if yours:
        return {"edge_id": yours[0]}, yours[1]
    segment = conn.execute(f"""
        SELECT t.id, t.length_m FROM core.node x, core.node y, source_index.{seasons.CANDIDATES[season].segment} t
        WHERE x.id = %(a)s AND y.id = %(b)s AND GeometryType(t.geom) = 'LINESTRING'
          AND ST_DWithin(t.geom, x.geom, %(m)s) AND ST_DWithin(t.geom, y.geom, %(m)s)
          AND ((ST_DWithin(ST_StartPoint(t.geom), x.geom, %(m)s) AND ST_DWithin(ST_EndPoint(t.geom), y.geom, %(m)s))
            OR (ST_DWithin(ST_StartPoint(t.geom), y.geom, %(m)s) AND ST_DWithin(ST_EndPoint(t.geom), x.geom, %(m)s)))
          AND NOT EXISTS (SELECT 1 FROM core.source_reference sr
                          JOIN core.route_leg l ON l.edge_id = sr.subject_id AND l.route_id = %(r)s
                          WHERE sr.subject_type = 'edge' AND sr.source_key = 'turrutebasen'
                            AND sr.external_id = t.id)
        ORDER BY t.length_m LIMIT 1""", {"a": a, "b": b, "r": route_id, "m": routes.ACCESS_M}).fetchone()
    if segment:
        return {"segment_id": segment[0]}, segment[1]
    return None


def _repair(conn, route_id: str, author: str) -> dict | None:
    """Make a route one line by taking short extra ends out or joining close pieces.

    Returns what was done, or None when the route is a line already or cannot
    be made one this way. The caller decides whether the change is kept.
    """
    if routes._graph(conn, route_id)["shape"] in ("line", "loop", "empty"):
        return None             # nothing to mend, and no need to look the rest of it up
    route = routes.detail(conn, route_id)
    if route["shape"] == "branched":
        extra = route["twigs"][:len(route["twigs"]) - 2]
        if not extra or any(t["metres"] > TWIG_M for t in extra):
            return None
        place = {e["id"]: e for e in route["ends"]}
        for twig in extra:
            for edge in twig["edges"]:
                routes.remove_leg(conn, route_id, _version(conn, route_id), edge, author)
        at = place[extra[0]["end"]]
        ends = listed(tx("{0} end at {1}", _metres(t["metres"]), place[t["end"]]["place"]) if place[t["end"]]["place"]
                      else tx("{0} end", _metres(t["metres"])) for t in extra)
        done = {"kind": "twig", "what": ends, "lon": at["lon"], "lat": at["lat"],
                "metres": max(t["metres"] for t in extra)}
    elif route["shape"] == "doubled":
        if not route["doubles"]:
            return None         # a wider loop inside the route: for a person to look at
        extra = [g for d in route["doubles"] for g in d["stretches"][1:]]
        for g in extra:
            routes.remove_leg(conn, route_id, _version(conn, route_id), g["edge"], author)
        at = route["doubles"][0]
        done = {"kind": "double", "lon": at["lon"], "lat": at["lat"], "metres": max(g["metres"] for g in extra),
                "what": tx("the {0} stretch that runs between two junctions another stretch of it joins already",
                           _metres(extra[0]["metres"])) if len(extra) == 1 else
                        tx("{0} that run between two junctions another stretch of it joins already",
                           listed(tx("the {0} stretch", _metres(g["metres"])) for g in extra))}
    elif route["shape"] == "pieces":
        where = {e["id"]: e for e in route["ends"]}
        how = []
        for gap in route["gaps"]:
            # Where a stretch already runs between the two ends, the route is carried on along
            # it, however long it is. Only where there is none are the ends joined by a straight
            # link on foot, and only when they lie close.
            way = _between(conn, route_id, gap["from_node"], gap["to_node"])
            if not way and gap["metres"] > GAP_M:
                return None
            if way:
                routes.add_stretch(conn, route_id, _version(conn, route_id), author, **way[0])
                how.append(tx("along the stretch of {0} that runs between them", _metres(way[1])))
            else:
                routes.add_crossing(conn, route_id, _version(conn, route_id),
                                    gap["from_node"], gap["to_node"], "connector", author)
                how.append(tx("on foot across {0}", _metres(gap["metres"])))
        at = where.get(route["gaps"][0]["from_node"]) or route["ends"][0]
        done = {"kind": "gap", "lon": at["lon"], "lat": at["lat"],
                "metres": max(g["metres"] for g in route["gaps"]),
                "what": tx("its {0} pieces joined {1}", route["pieces"], listed(how))}
    else:
        return None
    if routes.detail(conn, route_id)["shape"] != "line":
        return None
    return done


def _try(conn, make) -> dict | None:
    """Run a repair to see what it gives, and leave no trace of it."""
    try:
        with conn.transaction(force_rollback=True):
            return make()
    except (places.Invalid, places.Conflict, places.NotFound):
        return None


def _snap(conn, edge_id: str) -> dict | None:
    """What laying a stretch on the mapped line would give, when that is worth proposing unseen."""
    try:
        traced = routes._trace(conn, edge_id)
    except (places.Invalid, places.NotFound):
        return None
    moved, lon, lat = conn.execute("""
        SELECT ST_HausdorffDistance(r.geom, g.new),
               ST_X(ST_Transform(ST_LineInterpolatePoint(g.new, 0.5), 4326)),
               ST_Y(ST_Transform(ST_LineInterpolatePoint(g.new, 0.5), 4326))
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
             LATERAL (SELECT ST_SetSRID(ST_GeomFromText(%s), 25833) AS new) g
        WHERE e.id = %s""", (traced["wkt"], edge_id)).fetchone()
    longer = traced["length_m"] / max(traced["was_m"], 1)
    if moved < SNAP_WORTH_M or moved > SNAP_MOVE_M or not 0.75 <= longer <= 1.33:
        return None             # there already, or too different to propose unseen
    return {"lon": lon, "lat": lat, "was_m": traced["was_m"], "moves_m": round(moved),
            "length_m": traced["length_m"], "geometry": traced["geometry"]}


def proposals(conn, area: str, *, season: str = seasons.SUMMER) -> list[dict]:
    """What can be proposed for an area's routes of a season now. Needs a connection that may write; keeps
    nothing."""
    area, season = area.lower(), seasons.known(season)
    out = []

    # Candidates that are not one line: would they be, with a short end out or two pieces joined? (Turrutebasen's
    # summer routes: of its winter routes nothing says their shape.)
    for c in _rows(conn, """
            SELECT r.id, r.label FROM source_index.route r
            JOIN source_index.route_shape s ON s.route_id = r.id
            WHERE r.area_prefix = %(a)s AND s.shape <> 'line' AND %(season)s = %(summer)s
            ORDER BY length(r.code), r.label""",
            {"a": area, "season": season, "summer": seasons.SUMMER}):
        if routes.owner_of(conn, c["id"]):
            continue
        done = _try(conn, lambda c=c: _repair(conn, routes.make(conn, c["id"], AUTOMATIC), AUTOMATIC))
        if done:
            text = (tx("Make {0} yours without its {1}", c["label"], done["what"]) if done["kind"] == "twig"
                    else tx("Make {0} yours without {1}", c["label"], done["what"]) if done["kind"] == "double"
                    else tx("Make {0} yours with {1}", c["label"], done["what"]))
            out.append({**done, "label": c["label"], "text": text,
                        "action": {"kind": done["kind"], "candidate": c["id"]}})

    mine = worklist.routes_of(conn, area, season=season)
    # Your routes that are not one line.
    for route in _rows(conn, """SELECT id::text AS id, code FROM core.route
                                WHERE id = ANY(%(ids)s::uuid[]) ORDER BY length(code), code""",
                       {"ids": mine}):
        done = _try(conn, lambda route=route: _repair(conn, route["id"], AUTOMATIC))
        if done:
            text = (tx("Take the {0} out of {1}", done["what"], route["code"]) if done["kind"] == "twig"
                    else tx("Take {0} out of {1}", done["what"], route["code"]) if done["kind"] == "double"
                    else tx("Give {0} {1}", route["code"], done["what"]))
            out.append({**done, "label": route["code"], "text": text,
                        "action": {"kind": done["kind"], "route": route["id"]}})

    # A few metres that begin and end at the same junction: nothing to walk.
    for loop in _rows(conn, f"""
            SELECT e.id::text AS edge, round({routes._LEN})::int AS metres,
                   string_agg(DISTINCT t.code, ', ') AS codes,
                   ST_X(ST_Transform(n.geom, 4326)) AS lon, ST_Y(ST_Transform(n.geom, 4326)) AS lat,
                   (SELECT p.name FROM core.place p WHERE p.id = n.place_id) AS place
            FROM core.route_leg l JOIN core.route t ON t.id = l.route_id AND t.status = 'active'
            JOIN core.edge e ON e.id = l.edge_id
            JOIN core.edge_revision r ON r.id = e.current_revision_id
            JOIN core.node n ON n.id = r.a_node
            WHERE l.route_id = ANY(%(ids)s::uuid[]) AND r.a_node = r.b_node AND e.status = 'active'
            GROUP BY e.id, r.id, n.id""", {"ids": mine}):
        out.append({"kind": "loop", "label": loop["codes"], "lon": loop["lon"], "lat": loop["lat"],
                    "metres": loop["metres"],
                    "text": tx("Take the {0} m at {1} that begin and end at the same junction out of {2}",
                               loop["metres"], loop["place"], loop["codes"]) if loop["place"] else
                            tx("Take the {0} m that begin and end at the same junction out of {1}",
                               loop["metres"], loop["codes"]),
                    "action": {"kind": "loop", "edge": loop["edge"]}})

    # A route that ends at a place, one stretch short of where the place's routes meet.
    for short in _rows(conn, f"""
            WITH legs AS (
                SELECT l.route_id, r.a_node, r.b_node FROM core.route_leg l
                JOIN core.edge e ON e.id = l.edge_id
                JOIN core.edge_revision r ON r.id = e.current_revision_id
                WHERE l.route_id = ANY(%(ids)s::uuid[]) AND r.a_node <> r.b_node),
            ends AS (SELECT route_id, n FROM (SELECT route_id, a_node AS n FROM legs
                                               UNION ALL SELECT route_id, b_node FROM legs) q
                     GROUP BY 1, 2 HAVING count(*) = 1)
            SELECT t.id::text AS route, t.code, p.name, e.id::text AS edge, round({routes._LEN})::int AS metres,
                   ST_X(ST_Transform(x.geom, 4326)) AS lon, ST_Y(ST_Transform(x.geom, 4326)) AS lat
            FROM ends JOIN core.route t ON t.id = ends.route_id
            JOIN core.node x ON x.id = ends.n
            JOIN core.place p ON p.id = x.place_id AND p.status = 'confirmed' AND p.primary_node_id <> x.id
            JOIN core.edge_revision r ON (r.a_node, r.b_node) IN ((x.id, p.primary_node_id), (p.primary_node_id, x.id))
            JOIN core.edge e ON e.current_revision_id = r.id AND e.status = 'active' AND e.season = t.season
            WHERE r.kind NOT IN ('connector', 'water')
              AND NOT EXISTS (SELECT 1 FROM core.route_leg l WHERE l.route_id = t.id AND l.edge_id = e.id)
            ORDER BY length(t.code), t.code""", {"ids": mine}):
        action = {"kind": "reach", "route": short["route"], "edge": short["edge"]}
        if _try(conn, lambda action=action: approve(conn, AUTOMATIC, action)):
            out.append({"kind": "reach", "label": short["code"], "lon": short["lon"], "lat": short["lat"],
                        "metres": short["metres"], "action": action,
                        "text": tx("Carry {0} on to where the routes of {1} meet, along the {2} stretch that runs there",
                                   short["code"], short["name"], _metres(short["metres"]))})

    # A route that ends at no place, where something there has a name: a hut, a summit, a farm,
    # a bridge, the road it ends on. A place of that name, or one more way in to the place that has it.
    seen = set()
    for end in _rows(conn, """
            WITH legs AS (
                SELECT l.route_id, r.a_node, r.b_node FROM core.route_leg l
                JOIN core.edge e ON e.id = l.edge_id
                JOIN core.edge_revision r ON r.id = e.current_revision_id
                WHERE l.route_id = ANY(%(ids)s::uuid[]) AND r.a_node <> r.b_node),
            ends AS (SELECT route_id, n FROM (SELECT route_id, a_node AS n FROM legs
                                               UNION ALL SELECT route_id, b_node FROM legs) q
                     GROUP BY 1, 2 HAVING count(*) = 1)
            SELECT x.id::text AS node, string_agg(t.code, ', ' ORDER BY length(t.code), t.code) AS codes,
                   ST_X(ST_Transform(x.geom, 4326)) AS lon, ST_Y(ST_Transform(x.geom, 4326)) AS lat
            FROM ends JOIN core.route t ON t.id = ends.route_id
            JOIN core.node x ON x.id = ends.n AND x.place_id IS NULL
            GROUP BY x.id ORDER BY 2""", {"ids": mine}):
        after = places.suggest(conn, end["node"])
        if not after:
            continue        # nothing there has a name: a person names it
        several = ", " in end["codes"]
        about = {"label": end["codes"], "lon": end["lon"], "lat": end["lat"], "metres": after["metres"]}
        existing = places._named(conn, after["name"], after["stedsnavn_id"])
        if existing and not conn.execute(
                """SELECT ST_DWithin(coalesce(pn.geom, p.geom), x.geom, %s) FROM core.place p
                   LEFT JOIN core.node pn ON pn.id = p.primary_node_id, core.node x
                   WHERE p.id = %s AND x.id = %s""", (places.SAME_NAME_M, existing, end["node"])).fetchone()[0]:
            # A place of that name far off (Haugen, Moen: farms by the hundred) is another place. This one is
            # made under the name, given, which a place made by default would not take while the other has it.
            out.append({**about, "kind": "place", "action": {"kind": "place", "node": end["node"], "name": after["name"]},
                        "text": tx("Make {0} a place where {1} end: named after {2}", after["name"], end["codes"], after["after"])
                                if several else
                                tx("Make {0} a place where {1} ends: named after {2}", after["name"], end["codes"], after["after"])})
            continue
        if existing:
            # What it would be named after is a place already. Near enough, this end is one more way in to it.
            if after["stedsnavn_id"] and after["metres"] <= places.ARRIVAL_M:
                out.append({**about, "kind": "arrival",
                            "action": {"kind": "arrival", "node": end["node"], "place": existing},
                            "text": tx("Make where {0} end an arrival point of {1}: it is {2} m from {3}",
                                       end["codes"], after["name"], after["metres"], after["what"]) if several else
                                    tx("Make where {0} ends an arrival point of {1}: it is {2} m from {3}",
                                       end["codes"], after["name"], after["metres"], after["what"])})
            continue
        key = after["stedsnavn_id"] or after["name"].lower()
        if key in seen:
            continue        # two ends beside the same thing: one place first
        seen.add(key)
        out.append({**about, "kind": "place", "action": {"kind": "place", "node": end["node"]},
                    "text": tx("Make {0} a place where {1} end: named after {2}", after["name"], end["codes"], after["after"])
                            if several else
                            tx("Make {0} a place where {1} ends: named after {2}", after["name"], end["codes"], after["after"])})

    # Where a route steps onto the ice or off it, and no place is: the edge of a glacier is somewhere
    # a sign points to. Named after the glacier and the side of the crossing.
    for edge in _rows(conn, """
            SELECT x.id::text AS node, string_agg(DISTINCT t.code, ', ') AS codes,
                   ST_X(ST_Transform(x.geom, 4326)) AS lon, ST_Y(ST_Transform(x.geom, 4326)) AS lat
            FROM core.route_leg l JOIN core.route t ON t.id = l.route_id
            JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision r ON r.id = e.current_revision_id
            JOIN core.node x ON x.id IN (r.a_node, r.b_node) AND x.place_id IS NULL AND x.status = 'active'
            WHERE l.route_id = ANY(%(ids)s::uuid[]) AND r.kind = 'glacier'
            GROUP BY x.id ORDER BY 2""", {"ids": mine}):
        after = places.glacier_edge(conn, edge["node"])
        if not after or places._named(conn, after["name"]):
            continue
        out.append({"kind": "place", "label": edge["codes"], "lon": edge["lon"], "lat": edge["lat"], "metres": 0,
                    "action": {"kind": "place", "node": edge["node"]},
                    "text": tx("Make {0} a place where {1} step onto the ice: somewhere a sign can point to",
                               after["name"], edge["codes"]) if ", " in edge["codes"] else
                            tx("Make {0} a place where {1} steps onto the ice: somewhere a sign can point to",
                               after["name"], edge["codes"])})

    # An arrival point of a place that your routes only pass: left from when the place was made
    # from where Turrutebasen's routes ended, before the routes were mended. Not one where a route
    # of yours ends, nor one where a Turrutebasen segment that is not yours yet ends.
    for spot in _rows(conn, f"""
            WITH touch AS (
                SELECT l.route_id, x.n AS node, count(*) AS legs
                FROM core.route_leg l JOIN core.route t ON t.id = l.route_id AND t.status = 'active'
                JOIN core.edge e ON e.id = l.edge_id AND e.status = 'active'
                JOIN core.edge_revision v ON v.id = e.current_revision_id AND v.a_node <> v.b_node
                     AND v.kind <> 'connector',
                     LATERAL (VALUES (v.a_node), (v.b_node)) x(n)
                GROUP BY 1, 2),
            -- Asked of each arrival point as sets, not by reading all of touch for each (3 s for jot).
            ours AS (SELECT DISTINCT node FROM touch WHERE route_id = ANY(%(ids)s::uuid[])),
            ending AS (SELECT DISTINCT node FROM touch WHERE legs = 1)
            SELECT p.id::text AS place, p.name, n.id::text AS node,
                   round(ST_Distance(n.geom, pn.geom))::int AS metres,
                   ST_X(ST_Transform(n.geom, 4326)) AS lon, ST_Y(ST_Transform(n.geom, 4326)) AS lat,
                   (SELECT array_agg(t.code ORDER BY length(t.code), t.code) FROM touch x
                    JOIN core.route t ON t.id = x.route_id WHERE x.node = n.id) AS codes
            FROM core.place p JOIN core.node pn ON pn.id = p.primary_node_id
            JOIN core.node n ON n.place_id = p.id AND n.status = 'active' AND n.id <> p.primary_node_id
            WHERE p.status = 'confirmed'
              AND n.id IN (SELECT node FROM ours)
              AND n.id NOT IN (SELECT node FROM ending)
              AND NOT EXISTS (
                  SELECT 1 FROM source_index.{seasons.CANDIDATES[season].segment} s
                  WHERE ST_DWithin(s.geom, n.geom, %(near)s) AND GeometryType(s.geom) = 'LINESTRING'
                    AND (ST_DWithin(ST_StartPoint(s.geom), n.geom, %(near)s)
                         OR ST_DWithin(ST_EndPoint(s.geom), n.geom, %(near)s))
                    AND NOT EXISTS (SELECT 1 FROM core.source_reference sr
                                    JOIN core.edge e ON e.id = sr.subject_id AND e.status = 'active'
                                    WHERE sr.subject_type = 'edge' AND sr.source_key = 'turrutebasen'
                                      AND sr.external_id = s.id))
            ORDER BY p.name, 4 DESC""", {"ids": mine, "near": routes.ACCESS_M}):
        codes = spot["codes"]
        out.append({"kind": "passed", "label": spot["name"], "lon": spot["lon"], "lat": spot["lat"],
                    "metres": spot["metres"],
                    "action": {"kind": "passed", "place": spot["place"], "node": spot["node"]},
                    "text": tx("Take the arrival point {0} from where the routes of {1} meet out of the place: {2} only "
                               "passes it", _metres(spot["metres"]), spot["name"], codes[0]) if len(codes) == 1 else
                            tx("Take the arrival point {0} from where the routes of {1} meet out of the place: {2} only "
                               "pass it", _metres(spot["metres"]), spot["name"], listed(codes))})

    # Stretches Turrutebasen says follow a road or track: lay them on the mapped line. What comes of
    # trying is kept for the stretch as it is now: finding the way over the mapped lines is slow.
    tried = kept.answers(conn, "snap")
    for stretch in _rows(conn, """
            SELECT DISTINCT e.id::text AS edge, t.attrs->>'rutefolger' AS follows,
                   r.id::text || ST_AsText(a.geom) || ST_AsText(b.geom) AS as_now,
                   (SELECT string_agg(rt.code, ', ' ORDER BY length(rt.code), rt.code)
                    FROM core.route_leg x JOIN core.route rt ON rt.id = x.route_id AND rt.status = 'active'
                    WHERE x.edge_id = e.id) AS codes
            FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id AND e.status = 'active'
            JOIN core.edge_revision r ON r.id = e.current_revision_id
            JOIN core.node a ON a.id = r.a_node JOIN core.node b ON b.id = r.b_node
            JOIN core.source_reference sr ON sr.subject_type = 'edge' AND sr.subject_id = e.id
                 AND sr.source_key = 'turrutebasen' AND sr.ref_type = 'adopted_from'
            JOIN source_index.trail_segment t ON t.id = sr.external_id
            WHERE l.route_id = ANY(%(ids)s::uuid[]) AND r.a_node <> r.b_node
              AND r.kind NOT IN ('water', 'glacier') AND t.attrs->>'rutefolger' = ANY(%(way)s)""",
            {"ids": mine, "way": list(ALONG_A_WAY)}):
        if stretch["as_now"] not in tried:
            tried[stretch["as_now"]] = _snap(conn, stretch["edge"])
        snap = tried[stretch["as_now"]]
        if snap:
            out.append({"kind": "snap", "label": stretch["codes"], "lon": snap["lon"], "lat": snap["lat"],
                        "metres": snap["was_m"], "moves_m": snap["moves_m"],
                        "text": tx("Lay {0} of {1} on the mapped path or road: it moves up to {2} m and becomes {3}",
                                   _metres(snap["was_m"]), stretch["codes"], snap["moves_m"], _metres(snap["length_m"])),
                        "geometry": snap["geometry"],
                        "action": {"kind": "snap", "edge": stretch["edge"]}})

    order = {"loop": 0, "double": 1, "twig": 2, "gap": 3, "reach": 4, "arrival": 5, "passed": 6, "place": 7,
             "snap": 8}
    out.sort(key=lambda p: (order[p["kind"]], p.get("moves_m", 0), len(p["label"]), p["label"]))
    return out


def approve(conn, author: str, action: dict) -> str | None:
    """Carry out one proposal, as the person who approved it. Returns the route it concerns, if one."""
    kind = action["kind"]
    if kind == "snap":
        routes.snap(conn, action["edge"], author)
        return None
    if kind == "loop":
        for route_id, version in conn.execute(
                """SELECT t.id::text, t.version FROM core.route_leg l
                   JOIN core.route t ON t.id = l.route_id AND t.status = 'active'
                   WHERE l.edge_id = %s""", (action["edge"],)).fetchall():
            routes.remove_leg(conn, route_id, version, action["edge"], author)
        return None
    if kind == "place":
        places.at_node(conn, action["node"], author, action.get("name"))
        return None
    if kind == "arrival":
        places.take_in(conn, action["place"], action["node"], author)
        return None
    if kind == "passed":
        places.remove_access_point(conn, action["place"], action["node"], author)
        return None
    if kind == "reach":
        routes.add_stretch(conn, action["route"], _version(conn, action["route"]), author,
                           edge_id=action["edge"])
        if routes.detail(conn, action["route"])["shape"] != "line":
            raise places.Conflict(tx("this no longer applies: the route would not be one line"))
        return action["route"]
    route_id = action.get("route") or routes.make(conn, action["candidate"], author)
    done = _repair(conn, route_id, author)
    if not done or done["kind"] != kind:
        raise places.Conflict(tx("this no longer applies: the route has changed since it was proposed"))
    return route_id


_TOLD = ("code", "was_m", "length_m", "turrutebasen_m", "beside_m", "followed_m", "between_m", "stretches", "moves_m")


def against_mapped(conn, area: str, *, season: str = seasons.SUMMER) -> dict:
    """Every route of the area against the mapped paths and roads: what laying each on them would give.

    Nothing is changed. A route is listed when a mapped line runs beside it
    somewhere it does not lie on one already.
    """
    done = {str(r) for (r,) in conn.execute("SELECT id FROM core.route WHERE status = 'active' AND reviewed")}
    seen, rows, compared, was, beside = {}, [], 0, 0, 0
    for route_id in worklist.routes_of(conn, area, season=season):
        found = routes.compare_with_mapped(conn, route_id, "", seen=seen)
        compared, was, beside = compared + 1, was + found["was_m"], beside + found["beside_m"]
        if found["stretches"]:
            rows.append({"id": route_id, "done": route_id in done, **{k: found[k] for k in _TOLD}})
    rows.sort(key=lambda r: (r["done"], len(r["code"]), r["code"]))
    return {"area": area.lower(), "compared": compared, "was_m": was, "beside_m": beside, "routes": rows}


def lay_all_beside(conn, area: str, author: str, *, season: str = seasons.SUMMER) -> dict:
    """Lay every route of the area that is not done on the mapped paths and roads beside it. One action.

    A stretch that a route said to be done runs over is left as it is, also
    where another route shares it: done means a person has found it right.
    No line is moved further than where a mapped line runs beside it (25 m):
    what lies further off, between two parts that follow a mapped line, can
    move a line by a couple of hundred metres and is laid route by route,
    where the line it would be is looked at first.
    """
    mine = worklist.routes_of(conn, area, season=season)
    done = {str(r) for (r,) in conn.execute("SELECT id FROM core.route WHERE status = 'active' AND reviewed")}
    leave = frozenset(str(e) for (e,) in conn.execute(
        "SELECT DISTINCT edge_id FROM core.route_leg WHERE route_id = ANY(%s::uuid[])", (sorted(done),)))
    laid, was, now, stretches = 0, 0, 0, 0
    for route_id in mine:
        if route_id in done:
            continue
        found = routes.compare_with_mapped(conn, route_id, author, dry_run=False, leave=leave, reach=routes.BESIDE_M)
        if found["done"]:
            laid, stretches = laid + 1, stretches + found["stretches"]
            was, now = was + found["was_m"], now + found["length_m"]
    return {"routes": laid, "stretches": stretches, "was_m": was, "length_m": now,
            "left_done": len(done & set(mine))}
