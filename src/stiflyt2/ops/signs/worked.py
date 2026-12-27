"""The signs worked out: each sign's key, what people have decided laid over what the routes give (`_said`),
the areas with signs, an area's sites with their posts and what the signs on them say, and the signs whose
arrow has turned.
"""
from __future__ import annotations

from collections import Counter

from stiflyt2 import seasons
from stiflyt2.domain import area_names
from stiflyt2.ops import anchor
from stiflyt2.ops import areas as areas_of
from stiflyt2.ops.signs.common import (
    _HANGS,
    AT_THE_EDGE_M,
    COLOURS,
    FACTOR,
    NEAR_KM,
    NO_SIGNS,
    NO_STRETCH,
    ONWARD_KM,
    VIA,
    arrow,
    in_season,
    season_of,
    shown_km,
    stands,
)
from stiflyt2.ops.signs.network import _Network, _spots
from stiflyt2.ops.signs.sites import (
    _glaciers,
    _leaving,
    _nearby,
    _of_area,
    _positions,
    _sites,
    _with_added,
)
from stiflyt2.refusals import NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows


def sign_key(node: str, edge: str, to_type: str, to_id: str, apart: str = "", season: str = seasons.SUMMER) -> str:
    """What a sign is found by: its junction, the stretch it points along, where it points to, and, where
    two signs share all three, a route of its own. A sign of the winter's says so first."""
    return in_season(f"{node}|{edge}|{to_type}:{to_id}" + (f"|{apart}" if apart else ""), season)


def _key_parts(key: str) -> tuple[str, str, str, str, str]:
    """The five parts of a sign's key, without its season (`season_of`)."""
    key = season_of(key)[1]
    try:
        node, edge, to, *apart = key.split("|")
        to_type, to_id = to.split(":")
        if to_type not in ("place", "node", "point") or len(apart) > 1:
            raise ValueError(key)
        return node, edge, to_type, to_id, apart[0] if apart else ""
    except ValueError:
        raise NotFound(tx("no such sign")) from None


def _said(conn, season: str, net: _Network | None = None) -> dict:
    """What people have decided about a season's signs, and what the latest order said of each, by what each is about now.

    A decision is kept under the ids of the junction, stretch and place as
    they were when it was made. Here each is brought to what stands for those
    now (`anchor`, ADR-004): a junction that was joined to another, the part of
    a divided stretch that leaves the sign's junction, a route end that has
    become a place, a code that was changed. What cannot be brought anywhere,
    and what lands where a later decision stands already, is `adrift`.
    `moved` are the rows whose ids are no longer the ones they are kept under.
    """
    site_rows = _rows(conn, "SELECT * FROM ops.sign_site WHERE season = %(s)s ORDER BY updated_at DESC", {"s": season})
    post_rows = _rows(conn, """
        SELECT id, node_id, no, taken_out, name_sign, name_text, name_to_order, name_up_order, updated_at,
               ST_X(geom) AS x, ST_Y(geom) AS y, arrows
        FROM ops.sign_post WHERE season = %(s)s ORDER BY updated_at DESC""", {"s": season})
    sign_rows = _rows(conn, "SELECT * FROM ops.sign WHERE season = %(s)s ORDER BY updated_at DESC", {"s": season})
    orders = _rows(conn, "SELECT id, at, by, rows FROM ops.sign_order ORDER BY id")
    spots = {i for (i,) in conn.execute("SELECT id::text FROM ops.sign_point WHERE NOT removed")}

    def parts(key: str) -> tuple | None:        # of a key an order kept: a name sign's post, or a sign
        of, bare = season_of(key)
        if of != season:
            return None
        if bare.endswith("|name"):
            node, _, no = bare[:-len("|name")].partition(":")
            return ("name", node, no)
        try:
            return ("sign", *_key_parts(key))
        except NotFound:
            return None

    ordered_parts = [(order, row, parts(row["key"])) for order in orders for row in order["rows"]]
    all_signs = [(str(r["node_id"]), str(r["first_edge"]), r["to_type"], str(r["to_id"]), r["route"]) for r in sign_rows]
    all_signs += [p[1:] for _, _, p in ordered_parts if p and p[0] == "sign"]
    nodes = ({str(r["at_id"]) for r in site_rows if r["at_type"] == "node"} | {str(r["node_id"]) for r in post_rows}
             | {g[0] for g in all_signs} | {g[3] for g in all_signs if g[2] == "node"}
             | {p[1] for _, _, p in ordered_parts if p and p[0] == "name"})
    places = {str(r["at_id"]) for r in site_rows if r["at_type"] == "place"} | {g[3] for g in all_signs if g[2] == "place"}
    now_node = anchor.stands_for(conn, "node", nodes - spots)
    now_place = anchor.stands_for(conn, "place", places)
    now_edge = anchor.stands_for(conn, "edge", {g[1] for g in all_signs} - {NO_STRETCH})
    ends = anchor.ends_of(conn, {e for now in now_edge.values() if len(now) > 1 for e in now})
    in_place = anchor.place_of(conn, {n for now in now_node.values() for n in now})
    codes: dict[str, str | None] = {}
    spot_edge: dict[str, str] = {}

    def junction(some_id) -> str | None:
        some_id = str(some_id)
        return some_id if some_id in spots else anchor.one(now_node.get(some_id))

    def about(kind: str, some_id) -> tuple[str, str] | None:
        """What a site is at, or a sign points to, now. A junction that has become part of a place is the place."""
        some_id = str(some_id)
        if kind == "point":
            return ("point", some_id) if some_id in spots else None
        if kind == "place":
            place = anchor.one(now_place.get(some_id))
            return ("place", place) if place else None
        node = junction(some_id)
        if node is None:
            return None
        return ("place", in_place[node]) if node in in_place else ("node", node)

    def stretch(edge, node: str) -> str | None:
        """The stretch a sign points along, now. Of a stretch that was divided, the part that leaves the sign's junction."""
        edge = str(edge)
        if edge == NO_STRETCH:
            return edge
        now = now_edge.get(edge) or []
        if len(now) <= 1:
            return anchor.one(now)
        if node in spots:
            if not spot_edge:
                spot_edge.update({spot["id"]: spot["edge"] for spot in (net.spots if net else _spots(conn))})
            return spot_edge[node] if spot_edge.get(node) in now else None
        leaves = [e for e in now if node in ends.get(e, ())]
        return leaves[0] if len(leaves) == 1 else None

    def sign_now(node, edge, to_type, to_id, apart) -> tuple | str:
        """The five parts of a sign's key as they are now, or in words what of it is no longer there."""
        here = junction(node)
        if here is None:
            return tx("the junction it stood at is gone")
        to = about(to_type, to_id)
        if to is None:
            return tx("where it pointed to is no longer there")
        along = stretch(edge, here)
        if along is None:
            return tx("the stretch it pointed along is gone, or no longer leaves its junction")
        if apart and apart not in codes:
            codes[apart] = anchor.code_now(conn, apart)
        if apart and not codes[apart]:
            return tx("the route it was told apart by, {0}, is no longer there", apart)
        return (here, along, to[0], to[1], codes[apart] if apart else "")

    adrift, moved = [], []
    signs: dict[str, dict] = {}
    for row, stored in zip(sign_rows, all_signs, strict=False):       # the latest said first: it stands where two land on one sign
        now = sign_now(*stored)
        if isinstance(now, str):
            adrift.append({"kind": "sign", "row": row, "why": now})
        elif sign_key(*now, season) in signs:
            adrift.append({"kind": "sign", "row": row, "why": tx("something else has been decided since about the sign this has become")})
        else:
            signs[sign_key(*now, season)] = {**row, "node_id": now[0], "first_edge": now[1], "to_type": now[2], "to_id": now[3], "route": now[4]}
            if now != stored:
                moved.append(("sign", row["id"], now))
    sites: dict[tuple, dict] = {}
    for row in site_rows:
        now = about(row["at_type"], row["at_id"])
        if now is None:
            adrift.append({"kind": "site", "row": row, "why": tx("the junction or place it was at is gone")})
        elif now in sites:
            adrift.append({"kind": "site", "row": row, "why": tx("the place its junction has become part of has a sign site of its own")})
        else:
            sites[now] = row
            if now != (row["at_type"], str(row["at_id"])):
                moved.append(("site", row["id"], now))
    posts: dict[tuple, dict] = {}
    for row in post_rows:
        node = junction(row["node_id"])
        if node is None:
            adrift.append({"kind": "post", "row": row, "why": tx("the junction it stood at is gone")})
        elif (node, row["no"]) in posts:
            adrift.append({"kind": "post", "row": row, "why": tx("the junction it stood at was joined to one that has a post of its own")})
        else:
            posts[(node, row["no"])] = row
            if node != str(row["node_id"]):
                moved.append(("post", row["id"], (node, row["no"])))
    # What the latest order said of each sign, under the key the sign has now.
    ordered: dict[str, dict] = {}
    for order, row, was in ordered_parts:
        if was and was[0] == "name":
            node = junction(was[1])
            key = in_season(f"{node}:{was[2]}|name", season) if node else None
        else:
            now = sign_now(*was[1:]) if was else None
            key = sign_key(*now, season) if isinstance(now, tuple) else None
        if key:
            ordered[key] = {**row, "key": key, "order": order["id"], "at": order["at"], "by": order["by"]}
    return {"sites": sites, "posts": posts, "signs": signs, "ordered": ordered, "adrift": adrift, "moved": moved}


def _the_one(kept: dict, key: str, same_way: int) -> dict | None:
    """What is kept for a sign: under its key, or, where it is the only sign from its junction along its
    stretch to where it points, under that with another route to tell it apart by. Two routes that reach a
    place by different ways have a sign each, told apart by a route; when one of the routes goes, or a
    second comes, the sign that was there is still the same sign."""
    if key in kept:
        return kept[key]
    if same_way != 1:
        return None
    way = key.split("|")[:3]
    others = [v for k, v in kept.items() if k.split("|")[:3] == way]
    return others[0] if len(others) == 1 else None


def areas(conn, season: str = seasons.SUMMER) -> list[dict]:
    """The areas that have routes of ours of a season in use: the three letters their codes start with, counting
    with an area the routes added to it from another."""
    by_code = {r["area"]: r["routes"] for r in _rows(conn, """
        SELECT lower(left(code, 3)) AS area, count(*)::int AS routes FROM core.route
        WHERE status = 'active' AND season = %(season)s AND discontinued_since IS NULL AND unpublished_why IS NULL
          AND code ~* '^[a-z]{3}'
        GROUP BY 1""", {"season": season})}
    for area, more in areas_of.added(conn, season=season).items():         # with the routes added to it from another area
        by_code[area] = by_code.get(area, 0) + len(more)
    return [{"area": a, "name": area_names.name(a), "routes": n} for a, n in sorted(by_code.items(), key=lambda x: (-x[1], x[0]))]


def listing(conn, area: str | None = None, season: str = seasons.SUMMER) -> dict:
    """The sign sites of an area (or of everything) in a season: each with its posts and what the signs on them say.

    What a person has decided is laid over what the graph gives; each sign
    also says what it would say untouched, and whether it has changed since
    it was last ordered.
    """
    return _worked_out(conn, area, season)[0]


def _worked_out(conn, area: str | None, season: str) -> tuple[dict, dict, set]:
    """The listing, what is kept as `_said` has it, and the ids of the kept rows that found what they are about."""
    net = _Network(conn, season)
    sites, said, mine = _sites(conn, net, area), _said(conn, season, net), _of_area(conn, area, season)
    found: set = set()
    posts_at: dict[str, dict[int, dict]] = {}       # what is kept about posts, by junction
    for (node, no), row in said["posts"].items():
        posts_at.setdefault(node, {})[no] = row
    _with_added(conn, net, sites, [s for s in said["signs"].values() if s["added"]])
    leaves = _leaving(conn, {(s["node"], s["edge"]) for site in sites for p in site["posts"] for s in p["signs"]
                             if "leaves" not in s and s["edge"]}
                      | {(p["node"], e) for site in sites for p in site["posts"] for e in net.at.get(p["node"], ())})
    ice = _glaciers(conn, {s["via"]["from"] for site in sites for p in site["posts"] for s in p["signs"]
                           if s["via"] and s["via"]["from"]})
    # A site with no name of its own says what it lies by, if something near has a name.
    nameless = [s for s in sites if not (said["sites"].get((s["at_type"], s["at_id"])) or {}).get("name") and not s["place_name"]]
    lies_by = {(s["at_type"], s["at_id"]): near
               for s, near in zip(nameless, _nearby(conn, [s["posts"][0]["at"] for s in nameless]), strict=True)}
    out = []
    for site in sites:
        kept = said["sites"].get((site["at_type"], site["at_id"])) or {}
        found.add(kept.get("id"))
        name = kept.get("name") or site["place_name"]
        posts = []
        for post in site["posts"]:
            ways = post.get("ways") or [leaves[(post["node"], e)] for e in net.at[post["node"]]
                                        if (post["node"], e) in leaves]
            # One post for the junctions of a place that lie close together: what is kept under any of them is
            # this post's, the junction it stands at first. Which of them that is can change as routes come and go.
            rows: dict[int, dict] = {}
            for node in (post["node"], *(n for n in post["nodes"] if n != post["node"])):
                for no, row in posts_at.get(node, {}).items():
                    rows.setdefault(no, row)
            found.update(row["id"] for row in rows.values())
            same_way = Counter(sign_key(g["node"], g.get("key_edge", g["edge"]), g["to_type"], g["to_id"])
                               for g in post["signs"])
            # Further posts at the same junction are a person's; each sign hangs on the post it is said to, or the first.
            numbers = sorted({1} | set(rows))
            by_no = {}
            for no in numbers:
                row = rows.get(no) or {}
                at = (row["x"], row["y"]) if row.get("x") is not None else stands(post["at"], ways)
                if no > 1 and row.get("x") is None:
                    at = (at[0] + 2.0 * (no - 1), at[1])
                by_no[no] = {"key": in_season(f"{post['node']}:{no}", season), "node": in_season(post["node"], season), "no": no, "at": at,
                             "assumed": row.get("x") is None, "taken_out": bool(row.get("taken_out")), "signs": [],
                             "_arrows": row.get("arrows") if row.get("x") is not None else None,
                             # A sign with the place's name and no arrow, where a person has said the post has one.
                             "name_sign": {"key": in_season(f"{post['node']}:{no}|name", season), "text": row.get("name_text") or name,
                                           "to_order": bool(row.get("name_to_order")), "ordered": None,
                                           "_up": row.get("name_up_order")}
                             if row.get("name_sign") else None}
            for sign in post["signs"]:
                key = sign_key(sign["node"], sign.get("key_edge", sign["edge"]), sign["to_type"], sign["to_id"], sign["apart"], season)
                alone = same_way[sign_key(sign["node"], sign.get("key_edge", sign["edge"]), sign["to_type"], sign["to_id"])]
                own = _the_one(said["signs"], key, alone) or {}
                found.add(own.get("id"))
                on = by_no.get(own.get("post_no") or 1) or by_no[1]
                if sign["metres"] is None:      # added by hand, and no way leads there over the routes
                    on["signs"].append({
                        "key": key, "text": own.get("text") or sign["name"], "km": None, "direction": own.get("direction"),
                        "colour": own.get("colour") or COLOURS[0], "routes": [],
                        "generated": {"text": sign["name"], "direction": None, "km": None}, "by_hand": [],
                        "bearing": None, "metres": None, "added": True, "no_way": True, "onward": None, "beyond": None,
                        "way": None, "turned": None,
                        "to_order": False, "why": None, "_up": None,
                        "to": {"type": sign["to_type"], "id": sign["to_id"], "name": sign["name"]},
                        "unnamed": not (own.get("text") or sign["name"]), "taken_out": bool(own.get("taken_out")),
                        "ordered": None})
                    continue
                via = sign["via"]
                metres = via["after_m"] if via else sign["metres"]
                generated, worked_km = sign["name"], shown_km(metres)
                if via:
                    word, till = VIA[via["kind"]]
                    generated = f"{sign['name'] or own.get('text') or '?'} via {ice.get(via['from']) or word}"
                    if metres < AT_THE_EDGE_M:
                        worked_km = None                        # at the edge already: a distance of nothing says nothing
                    else:
                        generated += f" ({till})"
                # A distance said by hand is what the sign says, rounded the same way.
                km = worked_km if own.get("distance_m") is None else shown_km(own["distance_m"], 1.0)
                node_at = (net.node[sign["node"]]["x"], net.node[sign["node"]]["y"])
                way = sign["leaves"] if "leaves" in sign else leaves.get((sign["node"], sign["edge"]))
                worked_out = arrow(node_at, on["at"], way) if way is not None else None
                # The way it leaves by, as the arrows of a placed post are remembered and asked ahead: the junction
                # and the stretch. Turned: it pointed the other way when the post was placed, and is not said by hand.
                leaves_by = f"{sign['node']}|{sign['edge']}" if sign.get("edge") and "leaves" not in sign else None
                was = (on["_arrows"] or {}).get(leaves_by) if leaves_by else None
                on["signs"].append({
                    "key": key, "text": own.get("text") or generated, "km": km,
                    "direction": own.get("direction") or worked_out, "colour": own.get("colour") or COLOURS[0],
                    "way": leaves_by,
                    "turned": was if was and worked_out and was != worked_out and not own.get("direction") else None,
                    "routes": sorted(sign["routes"], key=lambda c: (len(c), c)),
                    "generated": {"text": generated, "direction": worked_out, "km": worked_km},
                    "by_hand": sorted(k for k in ("text", "direction", "colour", "distance_m", "post_no")
                                      if own.get(k) is not None and not (k == "text" and sign["to_type"] == "point")),
                    "bearing": None if way is None else round(way), "metres": round(metres),
                    "to": {"type": sign["to_type"], "id": sign["to_id"], "name": sign["name"]},
                    "added": bool(sign.get("added")), "no_way": False, "onward": sign.get("onward"),
                    "beyond": sign.get("beyond"),
                    "to_order": bool(own.get("to_order")), "why": own.get("why"), "_up": own.get("up_order"),
                    "unnamed": not (own.get("text") or sign["name"]), "taken_out": bool(own.get("taken_out")),
                    "ordered": None, "_alone": alone})
            posts.extend(by_no.values())
        for post in posts:          # two signs on a post that say the same are told apart by their routes
            texts = [s["text"] for s in post["signs"] if not s["taken_out"]]
            for sign in post["signs"]:
                if sign["text"] and texts.count(sign["text"]) > 1 and "text" not in sign["by_hand"]:
                    sign["text"] = f"{sign['text']} ({', '.join(sign['routes'])})"
            # What it said when it was last ordered, whether it says the same now, and whether it is up.
            for sign in post["signs"]:
                before, up = _the_one(said["ordered"], sign["key"], sign.pop("_alone", 0)), sign.pop("_up")
                if before:
                    sign["ordered"] = {"order": before["order"], "at": before["at"], "by": before["by"],
                                       "changed": any(before.get(k) != sign[k] for k in ("text", "km", "direction", "colour")),
                                       "up": up == before["order"]}
            if post["name_sign"]:
                before, up = said["ordered"].get(post["name_sign"]["key"]), post["name_sign"].pop("_up")
                if before:
                    post["name_sign"]["ordered"] = {"order": before["order"], "at": before["at"], "by": before["by"],
                                                    "changed": before.get("text") != post["name_sign"]["text"],
                                                    "up": up == before["order"]}
            # As they hang (the sign manual): those that point right together, those that point left together,
            # and of signs that point the same way the longest distance on top. What is taken out, last.
            post["signs"].sort(key=lambda g: (g["taken_out"], _HANGS.get(g["direction"], 3),
                                              g["bearing"] if g["bearing"] is not None else 999,
                                              -(g["km"] if g["km"] is not None else -1), g["text"] or ""))
        where = _positions(conn, [p["at"] for p in posts] + [site["posts"][0]["at"]])
        for post, at in zip(posts, where, strict=False):
            post.update(lon=at["lon"], lat=at["lat"], utm=at["utm"])
            del post["at"], post["_arrows"]
        centre = where[-1]
        foreign = sorted({c[:3].lower() for c in site["routes"] if not mine(c)})
        out.append({
            "key": in_season(f"{site['at_type']}:{site['at_id']}", season), "name": name, "named": bool(name), "kind": site["kind"],
            "free": site["free"], "near": lies_by.get((site["at_type"], site["at_id"])),
            "no_signs": kept.get("status") == NO_SIGNS, "code": kept.get("code"),
            "routes": sorted(site["routes"], key=lambda c: (len(c), c)), "other_areas": foreign if area else [],
            "lon": centre["lon"], "lat": centre["lat"],
            "back_text": kept.get("back_text") or "\n".join(filter(None, (name, centre["utm"]))),
            "back_text_by_hand": bool(kept.get("back_text")), "name_by_hand": bool(kept.get("name")),
            "send_to_name": kept.get("send_to_name"), "send_to_address": kept.get("send_to_address"),
            "posts": posts})
    out.sort(key=lambda s: (s["name"] is None, s["name"] or "", s["key"]))
    signs = [s for site in out for p in site["posts"] if not p["taken_out"] for s in p["signs"] if not s["taken_out"]]
    return ({"area": area, "season": season, "factor": FACTOR, "near_km": NEAR_KM, "onward_km": ONWARD_KM, "sites": out,
            "totals": {"sites": len(out), "no_signs": sum(s["no_signs"] for s in out),
                       "posts": sum(not p["taken_out"] for s in out for p in s["posts"]), "signs": len(signs),
                       "onward": sum(bool(s["onward"]) for s in signs),
                       "waiting": sum(bool(s["ordered"]) and not s["ordered"]["up"] for s in signs) + sum(
                           bool(p["name_sign"] and p["name_sign"]["ordered"] and not p["name_sign"]["ordered"]["up"])
                           and not p["taken_out"] for s in out for p in s["posts"]),
                       "to_order": sum(s["to_order"] for s in signs) + sum(
                           bool(p["name_sign"] and p["name_sign"]["to_order"]) and not p["taken_out"]
                           for s in out for p in s["posts"]),
                       "name_signs": sum(bool(p["name_sign"]) and not p["taken_out"] for s in out for p in s["posts"]),
                       "unnamed": sum(s["unnamed"] for s in signs),
                       "turned": sum(bool(s.get("turned")) for s in signs),
                       "changed_since_ordered": sum(bool(s["ordered"] and s["ordered"]["changed"]) for s in signs)}},
            said, found - {None})


def turned(conn, area: str | None = None, season: str = seasons.SUMMER) -> list[dict]:
    """The signs on placed posts whose arrow has come out the other way since the post was placed: the routes
    were mended underneath them. For a person to look at: move the post, or say that the arrows are right."""
    return [{"site": site["key"], "name": site["name"], "post": post["key"], "sign": sign["key"], "text": sign["text"],
             "was": sign["turned"], "now": sign["direction"], "lon": post["lon"], "lat": post["lat"]}
            for site in listing(conn, area, season)["sites"] for post in site["posts"] if not post["taken_out"]
            for sign in post["signs"] if sign.get("turned") and not sign["taken_out"]]
