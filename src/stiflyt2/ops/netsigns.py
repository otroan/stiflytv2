"""The signs of a trail network near a town, as a person says them (docs/reference/networks.md): where they stand, and
which of the places on the network's list (`ops/signplaces.py`) each points to.

In the mountains the routes say what a sign says. Here a person does; what follows from it is worked out each time: how
far it is by the trails, which way the sign points from where its post stands, and what it is to say when the trails, a
place or its name are changed. What hangs there is kept beside that, so that the two can be told apart. From where a sign
is marked to be made it is as any other (`ops/signs/made.py`).

The signs of the sign database (`ops/hungsigns.py`) are taken over place by place, by whoever changes something there:
they are then ours, and the database's are no longer shown.
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import date

from stiflyt2.ops import events
from stiflyt2.ops.netgraph import Graph
from stiflyt2.ops.signs import made
from stiflyt2.ops.signs.common import COLOURS, POST_OUT_M, arrow, shown_km, stands
from stiflyt2.refusals import Conflict, Invalid, NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

ON_TRAIL_M = 60     # a sign place is on the trails: a click this near one means it
FROM_JUNCTION_M = 60        # and within this of a junction, it is told to be the junction's
MAIN_M = 8000       # a main place is suggested from this far off
SURE_M = 3          # two ways to a place no more different than this are as good as one
OTHER_KM, OTHER_SHARE = 0.3, 0.1        # a sign that says this much else than it should says something else
NAMELESS = "?"
STATES = {"Ok": "ok", "Må fornyes": "renew", "Slitt": "renew", "Endre tekst": "renew", "Fjernes": "remove", "Er bestilt": "new"}
ARROWS = {"Høyre": "høyre", "Dobbel høyre": "høyre", "Venstre": "venstre", "Dobbel venstre": "venstre", "Høyre og venstre": "begge", "Toppskilt": "ingen"}
_site_event, _sign_event = events.about("net_site"), events.about("net_sign")


# ---- What there is. ----
def listing(conn, network_id: str, graph: Graph, places: list[dict], first: int = 1) -> dict:
    """The sign places a person has said, each with its signs as they are to be now, numbered on from `first`; how the
    network shows distances; and its orders."""
    name, tenths, factor = conn.execute("SELECT name, tenths, factor FROM ops.trail_network WHERE id = %s", (network_id,)).fetchone()
    settings = {"tenths": tenths, "factor": round(factor, 3)}
    known = {p["id"]: p for p in places if not p["no_place"]}
    away = {i: _from_place(graph, p) for i, p in known.items() if p["lon"] is not None}
    before = {row["key"]: row for row, _ in made.ordered(conn)}
    signs = defaultdict(list)
    for g in _rows(conn, """SELECT g.id::text, g.site_id::text AS site, g.no, g.lines, g.direction, g.two_sided, g.state, g.hangs, g.hung_number,
                                   g.put_up::text, g.checked::text, g.to_order, g.why, g.up_order
                            FROM ops.net_sign g JOIN ops.net_site s ON s.id = g.site_id WHERE s.network_id = %s ORDER BY g.no, g.id""", (network_id,)):
        signs[g.pop("site")].append(g)
    sites = []
    for n, s in enumerate(_rows(conn, """
            SELECT s.id::text AS own, s.name, s.back_text, ST_X(ST_Transform(s.at, 4326)) AS lon, ST_Y(ST_Transform(s.at, 4326)) AS lat,
                   ST_X(ST_Transform(s.post, 4326)) AS post_lon, ST_Y(ST_Transform(s.post, 4326)) AS post_lat, ST_Covers(n.geom, s.at) AS inside, s.verified_at, s.verified_by
            FROM ops.net_site s JOIN ops.trail_network n ON n.id = s.network_id WHERE n.id = %s ORDER BY lower(s.name), s.id""", (network_id,)), start=first):
        spot, ways = graph.ways(s["lon"], s["lat"])
        off, start = graph.nearest(graph.flat(s["lon"], s["lat"]))
        assumed = s["post_lon"] is None
        post = _where_it_must_stand(spot, ways, signs[s["own"]], away) if assumed else graph.flat(s["post_lon"], s["post_lat"])
        lon, lat = graph.lonlat(post)
        near = min(((math.dist(graph.flat(s["lon"], s["lat"]), p), j) for j, p in graph.meeting.items()), default=(math.inf, None))
        site = {**{k: s[k] for k in ("own", "name", "back_text", "inside")}, "id": n, "area": None, "lon": s["lon"], "lat": s["lat"],
                "post": {"lon": lon, "lat": lat, "assumed": assumed, "verified": made.verified(s)}, "off_m": round(off) if off < math.inf else None,
                "junction": near[1] if near[0] <= FROM_JUNCTION_M else None, "from": spot, "start": start, "far": graph.far(start)}
        site["signs"] = [_as_it_is(g, known, away, ways, spot, post, settings, before) for g in signs[s["own"]]]
        for g in site["signs"]:
            g["unsure"] = made.unsure(g["direction"], by_hand=g["arrow_by_hand"], verified=site["post"]["verified"])
        site["could"] = _could(known, away, ways, site["signs"], settings)
        sites.append(site)
    all_signs = [g for s in sites for g in s["signs"]]
    return {"sites": sites, "settings": settings, "orders": made.orders(conn, name), "to_order": sum(g["to_order"] for g in all_signs),
            "waiting": sum(bool(g["ordered"]) and not g["ordered"]["up"] for g in all_signs)}


def _from_place(graph: Graph, place: dict) -> dict:
    """How far it is from a place to every junction and end; and where on which trail it is."""
    spot = graph.flat(place["lon"], place["lat"])
    _, start = graph.nearest(spot)
    return {"far": graph.far(start), "line": graph.on_line(spot)} if start else {"far": {}, "line": None}


def _where_it_must_stand(spot: tuple, ways: list[dict], signs: list[dict], away: dict) -> tuple:
    """Where the post is taken to stand when nobody has said: in the opening between two ways from where the arrows that
    are said by hand, as those of the signs that hang there are, point the ways their signs go. Where they do not tell one
    from another, in the widest."""
    widest = stands(spot, [w["leaves"] for w in ways])
    said = []
    for g in signs:
        if g["direction"] in ("venstre", "høyre"):
            way = next((w for line in g["lines"] if (w := _best(ways, away.get(line.get("place")))[1]) is not None), None)
            if way is not None:
                said.append((ways[way]["leaves"], g["direction"]))
    leaving = sorted({w["leaves"] for w in ways})
    if not said or len(leaving) < 2:
        return widest
    middles = [(a + ((b - a) % 360 or 360) / 2) % 360 for a, b in zip(leaving, [*leaving[1:], leaving[0]], strict=True)]
    posts = [widest, *((spot[0] + POST_OUT_M * math.sin(math.radians(m)), spot[1] + POST_OUT_M * math.cos(math.radians(m))) for m in middles)]
    return max(posts, key=lambda post: sum(arrow(spot, post, leaves) == direction for leaves, direction in said))     # the first of the best


def _best(ways: list[dict], away: dict | None) -> tuple[float, int | None]:
    """How far it is to a place, and by which of the ways out."""
    best = (math.inf, None)
    for i, w in enumerate(ways) if away else ():
        metres = w["metres"] + away["far"].get(w["to"], math.inf)
        if away["line"] and away["line"][0] == w["line"]:       # it is on the trail that way: not to its end and back
            left = away["line"][2 if w["to"] == away["line"][4] else 1]
            if left < w["metres"]:
                metres = w["metres"] - left
        if metres < best[0] - SURE_M:
            best = (metres, i)
    return best


def km_of(metres: float, settings: dict) -> float | None:
    """The kilometres a sign says, as the network has them: to the tenth, or as the mountains' signs."""
    if metres == math.inf:
        return None
    if not settings["tenths"]:
        return shown_km(metres, settings["factor"])
    km = metres / 1000 * settings["factor"]
    return max(0.1, round(km, 1)) if km < 10 else float(round(km))


def _as_it_is(sign: dict, places: dict, away: dict, ways: list[dict], spot: tuple, post: tuple, settings: dict, before: dict) -> dict:
    """A sign as it is to be: its lines with how far it is now, which way it points, and what has become of it."""
    lines, by = [], None
    for line in sign["lines"]:
        place = places.get(line.get("place"))
        metres, way = _best(ways, away.get(line.get("place")))
        if place and by is None:
            by = way
        km = line["km"] if line.get("km") is not None else km_of(metres, settings) if place else None
        lines.append({"place": place and place["id"], "text": place["name"] if place else line.get("text") or NAMELESS, "km": km, "by_hand": line.get("km") is not None,
                      "worked_out": km_of(metres, settings) if place else None, "other_way": bool(place) and way is not None and by is not None and way != by})
    points = arrow(spot, post, ways[by]["leaves"]) if by is not None else None
    direction = sign["direction"] or points
    key = f"net:{sign['id']}"
    row = {"text": lines[0]["text"] if lines else None, "km": lines[0]["km"] if lines else None, "direction": direction, "colour": COLOURS[0],
           "more": [{"text": x["text"], "km": x["km"]} for x in lines[1:]]}
    return {"id": sign["id"], "key": key, "number": sign["hung_number"], "lines": lines, "direction": direction, "points": points, "arrow_by_hand": bool(sign["direction"]),
            "way": by, "two_sided": sign["two_sided"], "state": sign["state"], "status": None, "hangs": sign["hangs"], "differs": _differs(lines, sign["hangs"]),
            "put_up": sign["put_up"], "checked": sign["checked"], "to_order": sign["to_order"], "why": sign["why"],
            "ordered": made.as_ordered(row, before.get(key), sign["up_order"])}


def _differs(lines: list[dict], hangs: list[dict] | None) -> bool:
    """Whether what hangs there says something else than it should: other words, or a distance that is well off."""
    if hangs is None:
        return False
    return len(lines) != len(hangs) or any(
        a["text"] != b["text"] or (a["km"] is None) != (b["km"] is None)
        or (a["km"] is not None and abs(a["km"] - b["km"]) > max(OTHER_KM, OTHER_SHARE * b["km"]) + 1e-9) for a, b in zip(lines, hangs, strict=True))


def _could(places: dict, away: dict, ways: list[dict], signs: list[dict], settings: dict) -> list[dict]:
    """A sign each way out that has none, as it could be: the nearest place that way, and up to two main ones beyond it.
    A person decides: near a town no rule says what a sign is to say."""
    taken = {g["way"] for g in signs}
    by_way = defaultdict(list)
    for i, p in places.items():
        metres, way = _best(ways, away.get(i))
        if way is not None and metres > FROM_JUNCTION_M:
            by_way[way].append((metres, p))
    could = []
    for way in range(len(ways)):
        if way in taken or not by_way[way]:
            continue
        near = sorted(by_way[way], key=lambda x: x[0])
        chosen = [near[0], *[x for x in near[1:] if x[1]["main"] and x[0] <= MAIN_M][:made.MOST_LINES - 1]]
        could.append({"way": way, "lines": [{"place": p["id"], "text": p["name"], "km": km_of(m, settings)} for m, p in chosen]})
    return could


# ---- What a person says. ----
def _network(conn, network_id: str) -> str:
    found = conn.execute("SELECT name FROM ops.trail_network WHERE id = %s FOR SHARE", (network_id,)).fetchone()
    if not found:
        raise NotFound(tx("no such network"))
    return found[0]


def _site(conn, network_id: str, site_id: str) -> str:
    found = conn.execute("SELECT name FROM ops.net_site WHERE id = %s AND network_id = %s FOR UPDATE", (site_id, network_id)).fetchone()
    if not found:
        raise NotFound(tx("no such sign place"))
    return found[0]


def _on_trail(graph: Graph, lon: float, lat: float) -> tuple[float, float]:
    """The spot a click means: the junction it is at, or the nearest point of a trail."""
    if graph.nearest(graph.flat(lon, lat))[0] > ON_TRAIL_M:
        raise Invalid(tx("there is no trail of the network within {0} m of that", ON_TRAIL_M))
    return graph.lonlat(graph.ways(lon, lat)[0])


def add_site(conn, author, network_id: str, graph: Graph, lon: float, lat: float, name: str) -> str:
    """A new sign place, where a person has clicked: at the junction there, or on the trail."""
    _network(conn, network_id)
    name = " ".join((name or "").split())
    if not name:
        raise Invalid(tx("a sign place needs a name"))
    at = _on_trail(graph, lon, lat)
    made_ = conn.execute("""INSERT INTO ops.net_site (network_id, name, at, said_by)
                            VALUES (%s, %s, ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 25833), %s) RETURNING id::text""",
                         (network_id, name, *at, str(author))).fetchone()[0]
    _site_event(conn, author, made_, "net_site.made", {"network": network_id, "name": name, "at": at})
    return made_


def set_site(conn, author, network_id: str, site_id: str, graph: Graph, *, name: str | None = None, back_text: str | None = None,
             at: tuple[float, float] | None = None, post: tuple[float, float] | None = None, assumed: bool = False,
             verified: bool | None = None) -> None:
    """Say something else of a sign place: its name, what is on the back of its signs (empty: its name), where it is, and
    where its post stands (or that nobody has said: `assumed`), and that somebody has looked (`verified`)."""
    _site(conn, network_id, site_id)
    said: dict = {}
    if name is not None:
        said["name"] = " ".join(name.split())
        if not said["name"]:
            raise Invalid(tx("a sign place needs a name"))
        conn.execute("UPDATE ops.net_site SET name = %s WHERE id = %s", (said["name"], site_id))
    if back_text is not None:
        said["back_text"] = back_text.strip() or None
        conn.execute("UPDATE ops.net_site SET back_text = %s WHERE id = %s", (said["back_text"], site_id))
    for column, spot in (("at", at and _on_trail(graph, *at)), ("post", post)):
        if spot:
            said[column] = spot
            conn.execute(f"UPDATE ops.net_site SET {column} = ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 25833) WHERE id = %s", (*spot, site_id))
    if assumed or at:       # moved: where the post stood says nothing of where it stands
        said.setdefault("post", None)
        if said["post"] is None:
            conn.execute("UPDATE ops.net_site SET post = NULL WHERE id = %s", (site_id,))
    if post or assumed or at:       # as for the mountains' posts: moved, it is not verified until that is said again
        conn.execute("UPDATE ops.net_site SET verified_at = NULL, verified_by = NULL WHERE id = %s", (site_id,))
    if verified is not None:
        if verified and not conn.execute("SELECT 1 FROM ops.net_site WHERE id = %s AND post IS NOT NULL", (site_id,)).fetchone():
            raise Invalid(tx("say where the post stands: only then can it be verified"))
        said["verified"] = verified
        conn.execute("UPDATE ops.net_site SET verified_at = CASE WHEN %(v)s THEN now() END, verified_by = CASE WHEN %(v)s THEN %(who)s END WHERE id = %(id)s",
                     {"v": verified, "who": str(author), "id": site_id})
    if said:
        conn.execute("UPDATE ops.net_site SET said_at = now(), said_by = %s WHERE id = %s", (str(author), site_id))
        _site_event(conn, author, site_id, "net_site.changed", said)


def drop_site(conn, author, network_id: str, site_id: str) -> None:
    """Take a sign place away, and its signs. Those that were the sign database's are shown as it has them again."""
    name = _site(conn, network_id, site_id)
    conn.execute("DELETE FROM ops.net_site WHERE id = %s", (site_id,))
    _site_event(conn, author, site_id, "net_site.dropped", {"network": network_id, "name": name})


def _lines(conn, network_id: str, lines: list[dict]) -> list[dict]:
    """The lines of a sign as they are kept: a place on the list, or words; and a distance only where a person says it."""
    if not lines:
        raise Invalid(tx("a sign needs a line"))
    if len(lines) > made.MOST_LINES:
        raise Invalid(tx("a sign has room for {0} lines", made.MOST_LINES))
    known = {i for (i,) in conn.execute("SELECT id::text FROM ops.sign_place WHERE network_id = %s AND NOT no_place", (network_id,))}
    kept = []
    for line in lines:
        place, text = line.get("place"), " ".join((line.get("text") or "").split())
        if place and str(place) not in known:
            raise Invalid(tx("that place is not on the list of the network"))
        if not place and not text:
            raise Invalid(tx("a line needs a place, or words"))
        kept.append({"place": str(place) if place else None, "text": None if place else text, "km": line.get("km")})
    return kept


def add_sign(conn, author, network_id: str, site_id: str, lines: list[dict], *, direction: str | None = None, two_sided: bool = False) -> str:
    """A new sign at a sign place: it does not hang there yet."""
    _site(conn, network_id, site_id)
    kept = _lines(conn, network_id, lines)
    made_ = conn.execute("""INSERT INTO ops.net_sign (site_id, no, lines, direction, two_sided, state, said_by)
                            SELECT %s, coalesce(max(no), 0) + 1, %s, %s, %s, 'new', %s FROM ops.net_sign WHERE site_id = %s RETURNING id::text""",
                         (site_id, json.dumps(kept), direction, two_sided, str(author), site_id)).fetchone()[0]
    _sign_event(conn, author, made_, "net_sign.made", {"site": site_id, "lines": kept, "direction": direction, "two_sided": two_sided})
    return made_


_MAY = ("direction", "two_sided", "state", "checked", "put_up", "to_order", "why")


def set_sign(conn, author, network_id: str, sign_id: str, said: dict) -> None:
    """Say something else of a sign: its lines, its arrow (None: as worked out), its state, when it was looked at, and that
    it is to be made (`to_order`, with `why`)."""
    found = conn.execute("""SELECT g.state FROM ops.net_sign g JOIN ops.net_site s ON s.id = g.site_id
                            WHERE g.id = %s AND s.network_id = %s FOR UPDATE OF g""", (sign_id, network_id)).fetchone()
    if not found:
        raise NotFound(tx("no such sign"))
    now = {k: said[k] for k in _MAY if k in said}
    if "lines" in said:
        now["lines"] = json.dumps(_lines(conn, network_id, said["lines"]))
    if now.get("state", found[0]) == "remove" and now.get("to_order"):
        raise Conflict(tx("that sign is to be taken down: it is not to be made"))
    if now.get("state") == "remove":
        now["to_order"] = False
    if now.get("to_order") is False:
        now["why"] = None
    if not now:
        return
    conn.execute(f"UPDATE ops.net_sign SET {', '.join(f'{k} = %({k})s' for k in now)}, said_at = now(), said_by = %(who)s WHERE id = %(id)s",
                 {**now, "who": str(author), "id": sign_id})
    _sign_event(conn, author, sign_id, "net_sign.to_order" if set(now) <= {"to_order", "why"} else "net_sign.changed",
                {k: str(v) if isinstance(v, date) else v for k, v in now.items()})


def drop_sign(conn, author, network_id: str, sign_id: str) -> None:
    """Take a sign away. One taken over from the sign database is kept, as one that is to be taken down: it hangs there."""
    found = conn.execute("""SELECT g.hung_number, g.up_order, g.hangs IS NOT NULL FROM ops.net_sign g JOIN ops.net_site s ON s.id = g.site_id
                            WHERE g.id = %s AND s.network_id = %s FOR UPDATE OF g""", (sign_id, network_id)).fetchone()
    if not found:
        raise NotFound(tx("no such sign"))
    if found[2]:
        raise Conflict(tx("that sign hangs there: say that it is to be taken down"))
    conn.execute("DELETE FROM ops.net_sign WHERE id = %s", (sign_id,))
    _sign_event(conn, author, sign_id, "net_sign.dropped", {})


def take_over(conn, author, network_id: str, graph: Graph, numbers: list[str]) -> str:
    """Make the signs of the sign database that hang at one place ours, to change them here. Each word that is of a place
    on the list becomes that place; the others stay words, with the distance the sign says. What hangs there is kept."""
    _network(conn, network_id)
    hung = _rows(conn, """SELECT number, spot, status, arrow, put_up, checked, lines, ST_X(ST_Transform(geom, 4326)) AS lon, ST_Y(ST_Transform(geom, 4326)) AS lat
                          FROM ops.hung_sign h WHERE number = ANY(%s) AND gone_at IS NULL
                            AND NOT EXISTS (SELECT 1 FROM ops.net_sign o WHERE o.hung_number = h.number) ORDER BY number""", (numbers,))
    if len(hung) != len(set(numbers)):
        raise Conflict(tx("some of those signs are not there any more, or have been taken over already: look again"))
    lon, lat = hung[0]["lon"], hung[0]["lat"]
    spot = graph.flat(lon, lat)
    if any(math.dist(spot, graph.flat(h["lon"], h["lat"])) > ON_TRAIL_M for h in hung):
        raise Invalid(tx("those signs do not hang at one place"))
    if graph.nearest(spot)[0] > ON_TRAIL_M:
        raise Invalid(tx("{0} is more than {1} m from every trail of the network: it cannot be said how far it is from there. Put it right in the sign database first",
                         hung[0]["spot"] or NAMELESS, ON_TRAIL_M))
    of = {w: i for i, name, words in conn.execute("SELECT id::text, name, words FROM ops.sign_place WHERE network_id = %s AND NOT no_place", (network_id,)) for w in (name, *words)}
    at = graph.lonlat(graph.ways(lon, lat)[0])
    site = conn.execute("""INSERT INTO ops.net_site (network_id, name, at, said_by) VALUES (%s, %s, ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 25833), %s)
                           RETURNING id::text""", (network_id, hung[0]["spot"] or NAMELESS, *at, str(author))).fetchone()[0]
    for n, h in enumerate(hung, start=1):
        hangs = [{"text": x["text"], "km": x.get("km")} for x in h["lines"]]
        lines = [{"place": of.get(x["text"]), "text": None if x["text"] in of else x["text"], "km": None if x["text"] in of else x["km"]} for x in hangs]
        conn.execute("""INSERT INTO ops.net_sign (site_id, no, lines, direction, two_sided, state, hangs, hung_number, put_up, checked, said_by)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                     (site, n, json.dumps(lines), ARROWS.get(h["arrow"]), (h["arrow"] or "").startswith("Dobbel"), STATES.get(h["status"], "unknown"),
                      json.dumps(hangs), h["number"], h["put_up"], h["checked"], str(author)))
    _site_event(conn, author, site, "net_site.taken_over", {"network": network_id, "name": hung[0]["spot"], "signs": [h["number"] for h in hung]})
    return site


def set_shown(conn, author, network_id: str, *, tenths: bool | None = None, factor: float | None = None) -> None:
    """How the network's signs say how far it is: to the tenth of a kilometre or not, and what is walked against the line."""
    _network(conn, network_id)
    conn.execute("UPDATE ops.trail_network SET tenths = coalesce(%s, tenths), factor = coalesce(%s, factor) WHERE id = %s", (tenths, factor, network_id))
    events.write(conn, author, "network", network_id, "network.shown", {"tenths": tenths, "factor": factor})


# ---- To be made, and up. ----
def order_rows(sites: list[dict]) -> list[dict]:
    """What an order for the network would hold: a row for each sign that is marked to be made."""
    return [{"key": g["key"], "site": None, "site_key": s["own"], "site_name": s["name"], "text": g["lines"][0]["text"], "km": g["lines"][0]["km"],
             "more": [{"text": x["text"], "km": x["km"]} for x in g["lines"][1:]], "direction": g["direction"], "two_sided": g["two_sided"], "colour": COLOURS[0],
             "back_text": s["back_text"] or s["name"], "routes": [], "send_to": "", "why": g["why"]}
            for s in sites if s.get("own") for g in s["signs"] if g["to_order"]]


def take_out_order(conn, author, network_id: str, sites: list[dict], note: str | None = None) -> dict:
    """Take out an order for the signs of the network that are marked to be made."""
    name = _network(conn, network_id)
    rows = order_rows(sites)
    if any(x["text"] == NAMELESS for r in rows for x in made.lines(r)):
        raise Invalid(tx("a sign that is marked points to a place that is no longer on the list: say where it points, or take it off the order"))
    return made.take_out(conn, author, name.lower(), rows, lambda rows: conn.execute(
        "UPDATE ops.net_sign SET to_order = false, why = NULL WHERE id = ANY(%s::uuid[])", ([r["key"][4:] for r in rows],)), note=note)


def mark_up(conn, author, network_id: str, sign_ids: list[str], up: bool = True) -> int:
    """Say that signs that were ordered are up: what the order said is what hangs there now. Or not after all."""
    before = {row["key"]: row for row, _ in made.ordered(conn)}
    said = 0
    for sign_id in sign_ids:
        row = before.get(f"net:{sign_id}")
        if not row or not conn.execute("SELECT 1 FROM ops.net_sign g JOIN ops.net_site s ON s.id = g.site_id WHERE g.id = %s AND s.network_id = %s", (sign_id, network_id)).fetchone():
            continue
        if up:
            conn.execute("""UPDATE ops.net_sign SET up_order = %s, hangs = %s, state = 'ok', put_up = current_date, checked = current_date, said_at = now(), said_by = %s
                            WHERE id = %s""", (row["order"], json.dumps(made.lines(row)), str(author), sign_id))
        else:
            conn.execute("UPDATE ops.net_sign SET up_order = NULL, state = 'new', put_up = NULL WHERE id = %s", (sign_id,))
        _sign_event(conn, author, sign_id, "net_sign.up" if up else "net_sign.not_up", {"order": row["order"]})
        said += 1
    return said
