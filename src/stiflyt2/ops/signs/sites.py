"""The sign sites the routes give, before what a person has decided: a post at each end, fork, hut and parking
place, its signs to the next destination each way, and onward from a hut near an end; signs that go the same way
shared, and the destinations a person has added. Which way a stretch leaves a junction, where points lie, what
a glacier and a site with no name are called.
"""
from __future__ import annotations

import math
from collections import Counter

from stiflyt2 import seasons
from stiflyt2.ops import areas as areas_of
from stiflyt2.ops.signs.common import (
    BEARING_OVER_M,
    FACTOR,
    ICE_EDGE,
    NEAR_KM,
    NEARBY_GROUPS,
    NEARBY_M,
    NEARBY_TYPES,
    NO_STRETCH,
    ONWARD_KM,
    SAME_M,
    VIA,
    bearing,
    shown_km,
)
from stiflyt2.ops.signs.network import _Network
from stiflyt2.sql import rows as _rows


def _of_area(conn, area: str | None, season: str = seasons.SUMMER):
    """Whether a route counts with an area, by its code: one whose code begins with the area's letters, or one
    added to it from another area (`ops/areas`). The signs along an added route are the area's to decide and to
    order, as its issues and reports are."""
    if not area:
        return lambda code: True
    letters = area.lower()
    added = {code for (code,) in conn.execute("SELECT code FROM core.route WHERE id = ANY(%s::uuid[])",
                                              (areas_of.added_to(conn, area, season=season),))}
    return lambda code: code.lower().startswith(letters) or code in added


def _sites(conn, net: _Network, area: str | None) -> list[dict]:
    """The sign sites as the graph gives them, before what a person has decided: posts, and the signs on each."""
    mine = _of_area(conn, area)
    with_post = [n for n in net.at if net.has_post(n)]
    # One post for the junctions of a place that lie close together; the best connected one is where it stands.
    posts: list[list[str]] = []
    for node in sorted(with_post, key=lambda n: (-len(net.at[n]), -len(net.routes_at[n]), n)):
        spot = net.node[node]
        near = next((p for p in posts if spot["place"] and net.place(p[0]) == spot["place"]
                     and math.dist((spot["x"], spot["y"]), (net.node[p[0]]["x"], net.node[p[0]]["y"])) <= SAME_M), None)
        if near:
            near.append(node)
        else:
            posts.append([node])
    # What the routes give each post, for every post there is: a post near a hut points on to where the hut's do.
    gives: list[dict] = []
    at_place: dict[str, list[int]] = {}
    for nodes in posts:
        signs: dict[tuple, dict] = {}
        for node in nodes:
            for route in sorted(net.routes_at[node]):
                for first in net.of_route[route][node]:
                    for dest in net.reach(route, node, first):
                        # One sign per destination and route: from the junction of the post it is nearest by.
                        seen = signs.get((dest["to_id"], route))
                        if seen is None or dest["metres"] < seen["metres"]:
                            signs[(dest["to_id"], route)] = {**dest, "node": node, "edge": first["edge"], "route": route}
        if net.place(nodes[0]):
            at_place.setdefault(net.place(nodes[0]), []).append(len(gives))
        gives.append(signs)
    sites: dict[tuple, dict] = {}
    for nodes, signs in zip(posts, gives, strict=True):
        main = net.node[nodes[0]]
        routes = sorted({c for n in nodes for c in net.routes_at[n]}, key=lambda c: (len(c), c))
        if not any(mine(c) for c in routes) or main["id"] in net.abroad:
            continue
        key = ("place", main["place"]) if main["place"] else ("node", main["id"])
        site = sites.setdefault(key, {"at_type": key[0], "at_id": key[1], "place_name": main["name"],
                                      "kind": main["kind"], "routes": set(), "posts": [], "free": False})
        site["routes"].update(routes)
        on = _onward(signs, main["place"], gives, at_place, net.turns_back) if _end_point(net, nodes) else {}
        site["posts"].append({"node": main["id"], "nodes": nodes, "at": (main["x"], main["y"]),
                              "signs": _shared({**signs, **on})})
    for spot in net.spots:      # a site a person has put on a route: signs both ways along its stretch
        routes = sorted(net.routes_on.get(spot["edge"], ()), key=lambda c: (len(c), c))
        if not spot["site"] or not routes or not any(mine(c) for c in routes):
            continue
        signs = {}
        for route in routes:
            for to, metres, leaves in ((spot["a"], spot["to_a_m"], spot["leaves_a"]), (spot["b"], spot["to_b_m"], spot["leaves_b"])):
                first = {"edge": spot["edge"], "to": to, "metres": metres, "kind": spot["kind"]}
                for dest in net.reach(route, spot["id"], first):
                    seen = signs.get((dest["to_id"], route))
                    if seen is None or dest["metres"] < seen["metres"]:
                        signs[(dest["to_id"], route)] = {**dest, "node": spot["id"], "edge": spot["edge"], "route": route,
                                                         "leaves": leaves}
        sites[("point", spot["id"])] = {
            "at_type": "point", "at_id": spot["id"], "place_name": None, "kind": None, "routes": set(routes), "free": True,
            "posts": [{"node": spot["id"], "nodes": [spot["id"]], "at": (spot["x"], spot["y"]),
                       "ways": [spot["leaves_a"], spot["leaves_b"]], "signs": _shared(signs)}]}
    return list(sites.values())


def _end_point(net: _Network, nodes: list[str]) -> bool:
    """Whether a post stands at an end point: a place where a route ends. A junction in the terrain is not one,
    though a route may end there; neither is a place that routes only pass, nor the edge of a glacier."""
    return (bool(net.place(nodes[0])) and net.node[nodes[0]]["kind"] != ICE_EDGE
            and any(net.is_end(n) for n in nodes))


def _onward(mine: dict, home: str | None, gives: list[dict], at_place: dict[str, list[int]],
            turns_back=lambda came, on: bool(came & on)) -> dict:
    """The signs a post at an end point has because a hut is near: to where the signs at that hut point.

    Only at an end point, a place where a route ends: at a junction on the
    way no such thing is weighed, and the edge of a glacier has no part in it:
    not as where the post stands, not as the place that is near, not as
    where to point on to (decided 2026-11-17). From a post with a place
    under `NEAR_KM` off, people walk the next stage too. So the post points, the same way as to that place, on to each
    place its posts point to, where that is under `ONWARD_KM` in all, is not
    back the way one came, and is not somewhere the post points to already.
    The shortest way to each.
    """
    have = {s["to_id"] for s in mine.values()}
    onward: dict[tuple, dict] = {}
    for near in mine.values():
        if near["to_type"] != "place" or near.get("kind") == ICE_EDGE or near["metres"] * FACTOR >= NEAR_KM * 1000:
            continue
        for i in at_place.get(near["to_id"], ()):
            for on in gives[i].values():
                total = near["metres"] + on["metres"]
                if (on["to_type"] != "place" or on.get("kind") == ICE_EDGE or on["to_id"] in have
                        or on["to_id"] in (home, near["to_id"])
                        or turns_back(near["way"], on["way"]) or total * FACTOR >= ONWARD_KM * 1000):
                    continue
                seen = onward.get((on["to_id"], "onward"))
                if seen is None or total < seen["metres"]:
                    via = near["via"] or (on["via"] and {**on["via"], "after_m": near["metres"] + on["via"]["after_m"]})
                    onward[(on["to_id"], "onward")] = {
                        **near, "to_type": on["to_type"], "to_id": on["to_id"], "name": on["name"], "metres": total,
                        "via": via, "way": near["way"] | on["way"], "then": [on["route"]], "onward": near["name"]}
    return onward


def _shared(signs: dict) -> list[dict]:
    """Routes that go the same way to the same place share a sign. Two that set out along one stretch and
    reach the place by different ways have a sign each, told apart by a route of each, unless the two signs
    would say the same."""
    merged: dict[tuple, dict] = {}
    for sign in signs.values():
        key = (sign["node"], sign["edge"], sign["to_type"], sign["to_id"], sign["way"], sign["name"])
        routes = [sign["route"], *sign.get("then", ())]
        if key in merged:
            merged[key]["routes"].extend(routes)
        else:
            merged[key] = {**sign, "routes": routes}
    # Two ways that come to the same on the sign (the same kilometres, over the same ice or water) are one
    # sign all the same: there is nothing to tell them apart by on the wood.
    says: dict[tuple, dict] = {}
    for key, sign in merged.items():
        via = sign["via"]
        same = (*key[:4], sign["name"], shown_km(via["after_m"] if via else sign["metres"]), via and (via["kind"], via["from"]))
        if same in says:
            says[same]["routes"].extend(sign["routes"])
        else:
            says[same] = sign
    for sign in says.values():
        sign["routes"] = list(dict.fromkeys(sign["routes"]))
    together = Counter(same[:4] for same in says)
    for same, sign in says.items():
        sign["apart"] = min(sign["routes"], key=lambda c: (len(c), c)) if together[same[:4]] > 1 else ""
    return sorted(says.values(), key=lambda s: (s["edge"], s["metres"]))


def _with_added(conn, net: _Network, sites: list[dict], added: list[dict]) -> None:
    """Hang on each post the destinations a person has added to it: each the shortest way there over the routes."""
    if not added:
        return
    names = dict(conn.execute("SELECT id::text, name FROM core.place WHERE status = 'confirmed' AND id = ANY(%s::uuid[])",
                              ([str(r["to_id"]) for r in added if r["to_type"] == "place"],)).fetchall())
    posts = {node: post for site in sites for post in site["posts"] for node in post["nodes"]}
    for row in added:
        node, to_id = str(row["node_id"]), str(row["to_id"])
        post = posts.get(node)
        if not post:
            continue            # no post there any more, or one of another area
        mine = net.spot.get(node)
        first = None if not mine else [
            {"edge": mine["edge"], "to": mine[end], "metres": mine[f"to_{end}_m"], "kind": mine["kind"]} for end in "ab"]
        goal = net.spot.get(to_id) if row["to_type"] == "point" else None
        goals = {n for n, v in net.node.items() if v["place"] == to_id} if row["to_type"] == "place" else set()
        way = net.shortest(node, first, goals, goal) if (goal or goals) else None
        sign = {"node": node, "key_edge": NO_STRETCH, "to_type": row["to_type"], "to_id": to_id, "apart": "",
                "name": names.get(to_id) if row["to_type"] == "place" else None, "added": True}
        if not way:
            post["signs"].append({**sign, "edge": None, "metres": None, "via": None, "routes": [], "leaves": None})
            continue
        over, so_far, via = [], 0.0, None
        for leg in way:
            if leg["kind"] in VIA and via is None:
                via = {"kind": leg["kind"], "after_m": so_far, "from": leg["from"]}
            so_far += leg["metres"]
            over.append(leg["edge"])
        sign.update(edge=over[0], metres=so_far, via=via, routes=net.along(over))
        if mine:
            sign["leaves"] = mine["leaves_a"] if way[0]["to"] == mine["a"] else mine["leaves_b"]
        post["signs"].append(sign)


def _leaving(conn, pairs: set[tuple]) -> dict[tuple, float]:
    """Which way each stretch leaves each junction: the bearing over its first metres from there."""
    if not pairs:
        return {}
    listed = sorted(pairs)
    found = _rows(conn, """
        SELECT v.node::text AS node, v.edge::text AS edge, ST_X(n.geom) AS x, ST_Y(n.geom) AS y,
               ST_X(p.at) AS px, ST_Y(p.at) AS py
        FROM unnest(%(nodes)s::uuid[], %(edges)s::uuid[]) AS v(node, edge)
        JOIN core.node n ON n.id = v.node JOIN core.edge e ON e.id = v.edge
        JOIN core.edge_revision r ON r.id = e.current_revision_id,
        LATERAL (SELECT ST_LineInterpolatePoint(
                     CASE WHEN r.a_node = v.node THEN r.geom ELSE ST_Reverse(r.geom) END,
                     least(1.0, %(over)s / greatest(ST_Length(r.geom), 0.01))) AS at) p""",
        {"nodes": [n for n, _ in listed], "edges": [e for _, e in listed], "over": BEARING_OVER_M})
    return {(f["node"], f["edge"]): bearing((f["x"], f["y"]), (f["px"], f["py"])) for f in found}


def _positions(conn, points: list[tuple]) -> list[dict]:
    """Longitude and latitude of some points, and each as UTM in the zone it lies in, to ten metres."""
    if not points:
        return []
    found = _rows(conn, """
        SELECT ST_X(g.w) AS lon, ST_Y(g.w) AS lat, g.zone,
               ST_X(ST_Transform(g.p, 25800 + g.zone)) AS e, ST_Y(ST_Transform(g.p, 25800 + g.zone)) AS n
        FROM unnest(%(x)s::float8[], %(y)s::float8[]) WITH ORDINALITY AS v(x, y, i),
        LATERAL (SELECT ST_SetSRID(ST_MakePoint(v.x, v.y), 25833) AS p) q,
        LATERAL (SELECT q.p, ST_Transform(q.p, 4326) AS w,
                        (floor((ST_X(ST_Transform(q.p, 4326)) + 180) / 6) + 1)::int AS zone) g
        ORDER BY v.i""", {"x": [p[0] for p in points], "y": [p[1] for p in points]})
    for f in found:
        band = "CDEFGHJKLMNPQRSTUVWX"[min(19, int((f["lat"] + 80) // 8))]
        f["utm"] = f"UTM {f['zone']}{band} {round(f['e'] / 10) * 10} {round(f['n'] / 10) * 10}"
        f["lon"], f["lat"] = round(f["lon"], 6), round(f["lat"], 6)
    return found


def _glaciers(conn, nodes: set[str]) -> dict[str, str]:
    """What the glacier is called where a way steps onto the ice: from the place made at its edge."""
    return {r["id"]: r["name"].split(" brekant")[0] for r in _rows(conn, """
        SELECT n.id::text AS id, p.name FROM core.node n JOIN core.place p ON p.id = n.place_id
        WHERE p.status = 'confirmed' AND p.kind = 'glacier_edge' AND n.id = ANY(%(ids)s::uuid[])""",
        {"ids": list(nodes)})}


def _nearby(conn, points: list[tuple]) -> list[dict | None]:
    """For each point, the nearest name in Stedsnavn within `NEARBY_M`: what a site with no name lies by."""
    if not points:
        return []
    found = {r["i"]: r for r in _rows(conn, """
        SELECT v.i, n.name, n.type, round(n.m)::int AS metres
        FROM unnest(%(x)s::float8[], %(y)s::float8[]) WITH ORDINALITY AS v(x, y, i),
        LATERAL (SELECT p.name, p.type, ST_Distance(p.geom, g.at) AS m
                 FROM (SELECT ST_SetSRID(ST_MakePoint(v.x, v.y), 25833) AS at) g, source_index.place p
                 WHERE ST_DWithin(p.geom, g.at, %(near)s) AND NOT p.alternative AND p.name_status = 'hovednavn'
                   AND (p.main_group = ANY(%(groups)s) OR p.type = ANY(%(types)s))
                 ORDER BY ST_Distance(p.geom, g.at), p.name LIMIT 1) n""",
        {"x": [p[0] for p in points], "y": [p[1] for p in points], "near": NEARBY_M,
         "groups": NEARBY_GROUPS, "types": NEARBY_TYPES})}
    return [({"name": found[i]["name"], "type": found[i]["type"], "metres": found[i]["metres"]} if i in found else None)
            for i in range(1, len(points) + 1)]
