"""The staking map («kvistekart»): an area's staked winter routes on one sheet, to print (M1 of the review; after DNT's
own of 2022).

The winter routes between the huts, DNT's in red and others' in blue, with how many kilometres there are from hut to
hut and to where routes part; the huts by what kind they are; the winter routes of the areas round it, thinner. The
map under it is Kartverket's in grey, paled. With a day, it is of that day: a route that is not open then is dashed
grey, and a hut is what it is that day (staffed, self-service, closed), where UT.no says.

It is a page of HTML with print styles, as the route card is, its map worked out here: nothing to wait for when
printing. The work is the names: they are put, the most important first, where they cover neither each other nor a
symbol, and left out where there is no room.
"""
from __future__ import annotations

import datetime as dt
import html
import itertools
import math

from stiflyt2 import seasons
from stiflyt2.domain import area_names
from stiflyt2.ops import areas as areas_of
from stiflyt2.ops import huts, winter
from stiflyt2.ops.routecard import STONE, _mercator
from stiflyt2.refusals import NotFound
from stiflyt2.say import day, language, later, num, tx
from stiflyt2.sql import rows as _rows

TILES = "https://cache.kartverket.no/v1/wmts/1.0.0/topograatone/default/webmercator"
# The sheet, in millimetres (long side, short side), and the points of the page to a millimetre.
PAPERS = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594)}
MARGIN_MM, PX_MM, HEAD_PX = 8, 96 / 25.4, 74
RED, BLUE, GREY = "#d3161b", "#1f6fff", "#6b7780"
NEAR_M = 1500           # a private hut this near a staked route is on the map; DNT's are wherever they lie
SHORT_M = 1000          # a stretch shorter than this has no number of kilometres of its own
KIND = {"staffed": later("Staffed"), "self_service": later("Self-service"), "unstaffed": later("Unstaffed"),
        "food": later("Food served"), "day": later("Day hut"), "emergency": later("Emergency shelter"),
        "rental": later("For rent"), "closed": later("Closed hut"), "unknown": later("Hut, kind not known")}
# The symbols, as the pages draw them (`HUT_PARTS` in maplayers.js), on a field of 24 by 24.
_HOUSE = "M12 4.2l7.6 4.7v10.3H4.4V8.9z"
SYMBOLS = {
    "staffed": [("f", _HOUSE)], "self_service": [("o", _HOUSE), ("f", "M4.4 17L19.6 9.6v9.6H4.4z")], "unstaffed": [("o", _HOUSE)],
    "food": [("f", _HOUSE), ("w", "M9 9v8M7.4 9v2.4q0 1.4 1.6 1.4t1.6-1.4V9M15.2 17V9q-1.8 1.4-1.8 4.2h1.8")],
    "day": [("o", "M12 5l7.8 14H4.2z")],
    "emergency": [("f", "M12 4l5.4 14H6.6z"), ("o", "M3.8 18.8h16.4"), ("wf", "M12 11.4l2 6.2h-4z")],
    "rental": [("f", _HOUSE), ("w", "M8.9 15.1a1.9 1.9 0 1 1 .01 0M10.8 13.2h6v2M14.6 13.2v1.7")],
    "closed": [("f", _HOUSE), ("w", "M9.4 10.8l5.2 5.2M14.6 10.8l-5.2 5.2")], "unknown": [("o", _HOUSE)]}
e = html.escape


def symbol(kind: str, whose: str, x: float = 0, y: float = 0, size: float = 24) -> str:
    colour = RED if whose == "dnt" else GREY if whose == "unknown" else BLUE
    parts = "".join(
        f'<path d="{d}" fill="{colour if how == "f" else "#fff" if how == "wf" else "none"}" '
        f'stroke="{"#fff" if how[0] == "w" else colour}" stroke-width="{ {"f": 0.6, "wf": 0.6, "w": 1.6, "o": 2.1}[how]}"/>'
        for how, d in SYMBOLS.get(kind, SYMBOLS["unknown"]))
    f = size / 24
    return (f'<g transform="translate({x - size / 2:.1f} {y - size / 2:.1f}) scale({f:.3f})" stroke-linejoin="round" stroke-linecap="round">'
            f'<circle cx="12" cy="12.2" r="12.6" fill="#fff" stroke="none"/>{parts}</g>')


# ---- what is on it ----

def sections(stretches: list[dict], keep: set[str]) -> list[dict]:
    """The stretches put together from hut to hut and to where routes part (`keep`: the nodes that are places): each
    with its line, its length, and the routes over it. A node two stretches meet at, and no more, is passed."""
    at: dict[str, list[int]] = {}
    for i, s in enumerate(stretches):
        for n in (s["a"], s["b"]):
            at.setdefault(n, []).append(i)

    def stops(node: str) -> bool:
        return node in keep or len(at[node]) != 2

    done: set[int] = set()
    told = []

    def walk(i: int, start: str) -> None:
        coords: list = []
        metres, node, routes, own = 0.0, start, set(), False
        while i not in done:
            done.add(i)
            s = stretches[i]
            line = s["coords"] if s["a"] == node else s["coords"][::-1]
            coords += line[1:] if coords else line
            metres += s["metres"]
            routes |= set(s["routes"])
            own = own or s["own"]
            node = s["b"] if s["a"] == node else s["a"]
            if stops(node):
                break
            i = next((j for j in at[node] if j not in done), i)
        told.append({"coords": coords, "metres": metres, "routes": sorted(routes), "own": own})

    for i, s in enumerate(stretches):
        for n in (s["a"], s["b"]):
            if i not in done and stops(n):
                walk(i, n)
    for i, s in enumerate(stretches):           # a round with no hut on it
        if i not in done:
            walk(i, s["a"])
    return told


def gather(conn, area: str, on: dt.date | None = None) -> dict:
    """What the map shows: the area's winter routes in use, those round it, and the huts."""
    area = area.lower()
    added = areas_of.added_to(conn, area, season=seasons.WINTER)
    use = ("r.status = 'active' AND r.season = 'winter' AND r.discontinued_since IS NULL AND r.unpublished_why IS NULL "
           "AND r.sketch IS NULL")
    routes = {r["id"]: r for r in _rows(conn, f"""
        SELECT r.id::text AS id, r.code, r.maintainers,
               lower(left(r.code, 3)) = %(area)s OR r.id = ANY(%(added)s::uuid[]) AS own
        FROM core.route r WHERE {use}""", {"area": area, "added": added})}
    if not any(r["own"] for r in routes.values()):
        raise NotFound(tx("{0} has no winter routes in use", area))
    stretches = _rows(conn, """
        SELECT e.id::text AS id, v.a_node::text AS a, v.b_node::text AS b, v.length_m AS metres, v.kind,
               array_agg(DISTINCT l.route_id::text) AS routes,
               array_agg(DISTINCT m) FILTER (WHERE m IS NOT NULL) AS maintainers,
               ST_AsGeoJSON(ST_Transform(ST_SimplifyPreserveTopology(v.geom, 15), 4326), 5)::json->'coordinates' AS coords
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision v ON v.id = e.current_revision_id
        JOIN core.route r ON r.id = l.route_id LEFT JOIN LATERAL unnest(coalesce(l.maintainers, r.maintainers)) m ON true
        WHERE l.route_id = ANY(%s::uuid[]) GROUP BY e.id, v.id""", (list(routes),))
    states = {}
    if on:
        kept = winter._kept(conn, winter.winter_of(on))
        states = {i: winter.state(kept.get(i), on) for i in routes}
    for s in stretches:
        s["own"] = any(routes[r]["own"] for r in s["routes"])
        s["dnt"] = not s["maintainers"] or any("dnt" in m.lower() or "turlag" in m.lower() or "turistforening" in m.lower()
                                               for m in s["maintainers"])
        # On the day: shut where every route over it is said not to be open. One with no days said is drawn as ever.
        s["shut"] = bool(on) and all(states[r] in ("coming", "closed", "staked") for r in s["routes"])
    places = {n: p for n, p in conn.execute("""
        SELECT n.id::text, p.id::text FROM core.node n JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
        WHERE n.id::text = ANY(%s)""", ([n for s in stretches for n in (s["a"], s["b"])],))}
    own = [s for s in stretches if s["own"]]
    here = {places[n] for s in own for n in (s["a"], s["b"]) if n in places}
    return {"area": area, "name": area_names.name(area) or area.upper(), "on": on, "stretches": stretches,
            "sections": sections(own, set(places)), "huts": _huts(conn, here, on), "routes": sum(r["own"] for r in routes.values()),
            "metres": sum(s["metres"] for s in own), "unsaid": sum(1 for i, r in routes.items() if r["own"] and states.get(i) == "unknown") if on else 0}


def _huts(conn, here: set[str], on: dt.date | None) -> list[dict]:
    """The huts there may be on the map: each with its kind (on the day), whose it is, and whether a staked route of
    the area comes to it. The places the routes come to that are no hut are among them, with no kind."""
    ours, theirs = huts._match(conn)
    told, taken = [], set()

    def kind_of(u: dict | None, said: str | None) -> str:
        if on and u and not said:
            for p in ((u["page"] or {}).get("open") or []):
                if p["all_year"] or ((p["from"] or p["to"]) and (p["from"] or "") <= on.isoformat() < (p["to"] or "9999")):
                    return p["kind"]
        return said or (u["kind"] if u else "unknown")
    for o in ours:
        u = theirs.get(o["number"])
        taken.add(o["number"])
        told.append({"name": o["name"], "lon": o["lon"], "lat": o["lat"], "kind": kind_of(u, o["kind_said"]),
                     "whose": o["whose_said"] or (u["whose"] if u else "unknown"), "on_route": o["place"] in here, "utno": u})
    for u in theirs.values():
        if u["number"] not in taken and u["name"] and not u["gone_at"] and u["whose"] == "dnt":
            told.append({"name": u["name"], "lon": u["lon"], "lat": u["lat"], "kind": kind_of(u, None), "whose": "dnt", "on_route": False})
    others = _rows(conn, """
        SELECT p.name, round(ST_X(g)::numeric, 6)::float8 AS lon, round(ST_Y(g)::numeric, 6)::float8 AS lat
        FROM core.place p LEFT JOIN core.node n ON n.id = p.primary_node_id,
             LATERAL (SELECT ST_Transform(coalesce(n.geom, p.geom), 4326) AS g) x
        WHERE p.id::text = ANY(%s) AND p.kind <> 'hut'""", (list(here),))
    return told + [{**p, "kind": None, "whose": None, "on_route": True} for p in others]


# ---- where the names go ----

class Room:
    """The boxes taken on the sheet: a name is put where it covers none of them."""

    def __init__(self, w: float, h: float) -> None:
        self.w, self.h, self.boxes = w, h, []

    def free(self, box: tuple[float, float, float, float]) -> bool:
        x0, y0, x1, y1 = box
        return (x0 >= 3 and y0 >= 3 and x1 <= self.w - 3 and y1 <= self.h - 3
                and not any(x0 < b[2] and x1 > b[0] and y0 < b[3] and y1 > b[1] for b in self.boxes))

    def take(self, box: tuple[float, float, float, float]) -> None:
        self.boxes.append(box)

    def name(self, x: float, y: float, text: str, size: float, off: float) -> tuple[float, float, str] | None:
        """Where a name goes beside a symbol: (x, y of its line, how it is anchored), or None where there is no room."""
        w, h = len(text) * size * 0.5 + 4, size * 1.15
        for dx, dy, anchor in ((1, 0, "start"), (-1, 0, "end"), (0, 1, "middle"), (0, -1, "middle"), (.75, .8, "start"),
                               (.75, -.8, "start"), (-.75, .8, "end"), (-.75, -.8, "end")):
            cx, cy = x + dx * off, y + dy * (off + h * 0.45)
            x0 = cx if anchor == "start" else cx - w if anchor == "end" else cx - w / 2
            box = (x0, cy - h / 2, x0 + w, cy + h / 2)
            if self.free(box):
                self.take(box)
                return cx, cy + size * 0.34, anchor
        return None


def _frame(points: list, w: float, h: float) -> tuple:
    """The zoom and scale at which the points fill the sheet, and the way from a position to a spot on it."""
    lon, lat = [p[0] for p in points], [p[1] for p in points]
    x0, y1 = _mercator(min(lon), min(lat), 0)
    x1, y0 = _mercator(max(lon), max(lat), 0)
    f = min((w - 110) / max(x1 - x0, 1e-9), (h - 90) / max(y1 - y0, 1e-9))         # px of the sheet to one of zoom 0
    f = min(f, 2 ** 13)
    ox, oy = (x0 + x1) / 2 - w / 2 / f, (y0 + y1) / 2 - h / 2 / f

    def at(x: float, y: float) -> tuple[float, float]:
        a, b = _mercator(x, y, 0)
        return round((a - ox) * f, 1), round((b - oy) * f, 1)
    return f, ox, oy, at


def _middle(line: list[tuple[float, float]], share: float = 0.5) -> tuple[float, float]:
    steps = [math.dist(a, b) for a, b in itertools.pairwise(line)]
    left = sum(steps) * share
    for (a, b), m in zip(itertools.pairwise(line), steps, strict=True):
        if left <= m and m:
            return a[0] + (b[0] - a[0]) * left / m, a[1] + (b[1] - a[1]) * left / m
        left -= m
    return line[-1]


def drawn(found: dict, w: int, h: int) -> tuple[str, set[tuple[str, str]]]:
    """The map as HTML, and the kinds of huts on it, for the legend."""
    own = [s for s in found["stretches"] if s["own"]]
    f, ox, oy, at = _frame([p for s in own for p in s["coords"]], w, h)
    z = max(0, min(15, math.ceil(math.log2(f))))
    side = 256 * f / 2 ** z
    tiles = []
    for col in range(math.floor(ox * f / side), math.floor((ox * f + w) / side) + 1):
        for row in range(math.floor(oy * f / side), math.floor((oy * f + h) / side) + 1):
            tiles.append(f'<img src="{TILES}/{z}/{row}/{col}.png" alt="" style="left:{col * side - ox * f:.1f}px;'
                         f'top:{row * side - oy * f:.1f}px;width:{side + .6:.1f}px;height:{side + .6:.1f}px">')

    def seen(x: float, y: float) -> bool:
        return 0 <= x <= w and 0 <= y <= h
    lines: dict[str, list[str]] = {"round": [], "casing": [], "own": []}
    laid = []
    for s in found["stretches"]:
        line = [at(*p) for p in s["coords"]]
        if not any(seen(*p) for p in line):
            continue
        d = "M" + "L".join(f"{x} {y}" for x, y in line)
        colour = GREY if s["shut"] else RED if s["dnt"] else BLUE
        dash = ' stroke-dasharray="7 5"' if s["shut"] else ""
        if s["own"]:
            laid.append(line)
            lines["casing"].append(f'<path class="casing" d="{d}"/>')
            lines["own"].append(f'<path class="own" d="{d}" stroke="{colour}"{dash}/>')
        else:
            lines["round"].append(f'<path class="round" d="{d}" stroke="{colour}"{dash}/>')
    room, marks, kinds = Room(w, h), [], set()
    points = [p for line in laid for p in line]
    near = NEAR_M / 111320 / math.cos(math.radians(own[0]["coords"][0][1])) * 256 / 360 * f
    shown = []
    for hut in found["huts"]:
        x, y = at(hut["lon"], hut["lat"])
        if seen(x, y) and (hut["on_route"] or hut["whose"] == "dnt" or any(math.dist((x, y), p) < near for p in points)):
            shown.append((hut, x, y))
    # The symbols first: no name covers one. Two huts at one spot are one symbol, the one the route comes to.
    shown.sort(key=lambda s: (not s[0]["on_route"], s[0]["whose"] != "dnt", s[0]["name"]))
    stand = []
    for hut, x, y in shown:
        size = 21 if hut["on_route"] else 15
        if any(math.dist((x, y), (b, c)) < 13 for _, b, c, _ in stand):
            continue
        stand.append((hut, x, y, size))
        if hut["kind"]:
            kinds.add((hut["kind"], hut["whose"]))
            marks.append(symbol(hut["kind"], hut["whose"], x, y, size))
            room.take((x - size / 2, y - size / 2, x + size / 2, y + size / 2))
        else:
            marks.append(f'<circle class="spot" cx="{x}" cy="{y}" r="3.5"/>')
            room.take((x - 4, y - 4, x + 4, y + 4))
    for hut, x, y, size in stand:
        if hut["on_route"] and (put := room.name(x, y, hut["name"], 13, size / 2 + 3)):
            marks.append(f'<text class="hut" x="{put[0]:.1f}" y="{put[1]:.1f}" text-anchor="{put[2]}">{e(hut["name"])}</text>')
    for s in sorted(found["sections"], key=lambda s: -s["metres"]):
        if s["metres"] < SHORT_M:
            continue
        line, said = [at(*p) for p in s["coords"]], num(s["metres"] / 1000, 0 if s["metres"] >= 9950 else 1)
        half = len(said) * 3.6 + 4
        for share in (.5, .4, .6, .3, .7):
            x, y = _middle(line, share)
            box = (x - half, y - 7.5, x + half, y + 7.5)
            if room.free(box):
                room.take(box)
                marks.append(f'<rect class="km" x="{x - half:.1f}" y="{y - 7.5:.1f}" width="{2 * half:.1f}" height="15" rx="4"/>'
                             f'<text class="km" x="{x:.1f}" y="{y + 4:.1f}">{said}</text>')
                break
    for hut, x, y, size in stand:
        if not hut["on_route"] and (put := room.name(x, y, hut["name"], 10.5, size / 2 + 2)):
            marks.append(f'<text class="hut far" x="{put[0]:.1f}" y="{put[1]:.1f}" text-anchor="{put[2]}">{e(hut["name"])}</text>')
    lat = own[0]["coords"][0][1]
    per_px = 40075016.7 * math.cos(math.radians(lat)) / 256 / f
    bar = next(m for m in (1000, 2000, 5000, 10000, 20000, 50000) if m / per_px >= 90 or m == 50000)
    long, y = bar / per_px, h - 16
    scale = (f'<g class="scale"><rect x="8" y="{y - 16}" width="{long + 20:.0f}" height="25" rx="3"/><path d="M18 {y}h{long:.0f}M18 {y - 5}v5M{18 + long:.0f} {y - 5}v5"/>'
             f'<text x="{18 + long / 2:.0f}" y="{y - 4}">{bar // 1000} km</text></g>')
    return (f'<div class="map" style="width:{w}px;height:{h}px"><div class="under">{"".join(tiles)}</div>'
            f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">{"".join(lines["round"])}{"".join(lines["casing"])}{"".join(lines["own"])}'
            f'{"".join(marks)}{scale}</svg><div class="credit">© Kartverket</div></div>'), kinds


def render(found: dict, paper: str = "A3") -> str:
    """The sheet as a page to print: lying or standing as the area is, with its legend at the top."""
    long, short = PAPERS[paper]
    points = [p for s in found["stretches"] if s["own"] for p in s["coords"]]
    x0, y1 = _mercator(min(p[0] for p in points), min(p[1] for p in points), 8)
    x1, y0 = _mercator(max(p[0] for p in points), max(p[1] for p in points), 8)
    lying = x1 - x0 >= y1 - y0
    wide, high = ((long, short) if lying else (short, long))
    w = int((wide - 2 * MARGIN_MM) * PX_MM)
    h = int((high - 2 * MARGIN_MM) * PX_MM) - HEAD_PX - 4
    body, kinds = drawn(found, w, h)
    on = found["on"]
    order = list(KIND)
    legend = "".join(f'<span><svg width="17" height="17" viewBox="-1 -1 26 26">{symbol(k, who, 12, 12)}</svg>{e(tx(KIND[k]))}'
                     f'{"" if who in ("dnt", "unknown") else ", " + e(tx("not DNT"))}</span>'
                     for k, who in sorted({(k, "private" if who == "statskog" else who) for k, who in kinds},
                                          key=lambda x: (x[1] != "dnt", order.index(x[0]))))
    own = [s for s in found["stretches"] if s["own"]]
    lines = [(RED, "", tx("Staked by DNT, with km"))] if any(s["dnt"] for s in own) else []
    if any(not s["dnt"] for s in found["stretches"]):
        lines.append((BLUE, "", tx("Staked by others")))
    if any(s["shut"] for s in found["stretches"]):
        lines.append((GREY, "dashed", tx("Not open on the day")))
    legend = "".join(f'<span><i style="border-top:4px {how or "solid"} {c}"></i>{e(said)}</span>' for c, how, said in lines) + legend
    when = tx("on {0}", day(on)) if on else tx("the winter {0}", winter.winter_of(dt.date.today()))
    note = tx("When the routes are staked and the huts are open is said on UT.no. Printed {0}.", day(dt.date.today()))
    if found["unsaid"]:
        note = tx("For {0} of the routes no days are said: they are drawn as open.", found["unsaid"]) + " " + note
    papers = "".join(f'<option{" selected" if p == paper else ""}>{p}</option>' for p in PAPERS)
    form = (f'<form class="tools"><label>{e(tx("Paper"))} <select name="paper">{papers}</select></label> '
            f'<label>{e(tx("On the day"))} <input type="date" name="on" value="{on or ""}"></label> '
            f'<input type="hidden" name="lang" value="{language()}"><button>{e(tx("Show it"))}</button> '
            f'<button type="button" data-print class="main">{e(tx("Print, or save as PDF"))}</button></form>')
    title = tx("Staked winter routes in {0}", found["name"])
    return (_PAGE.replace("{LANG}", language()).replace("{TITLE}", e(title)).replace("{SIZE}", f"{wide}mm {high}mm")
            .replace("{MARGIN}", f"{MARGIN_MM}mm").replace("{WIDTH}", str(w)).replace("{HEAD}", str(HEAD_PX))
            .replace("{BODY}", form + f'<div class="sheet"><header>{STONE}<div class="name"><h1>{e(title)}</h1><div>{e(when)}: '
                     f'{e(tx("{0} routes, {1} km", found["routes"], num(found["metres"] / 1000, 0)))}</div></div>'
                     f'<div class="legend">{legend}<div class="note">{e(note)}</div></div></header>{body}</div>'))


_PAGE = """<!doctype html>
<html lang="{LANG}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{TITLE}</title>
<link rel="stylesheet" href="/static/vendor/barlow-1/barlow.css">
<style>
@page { size: {SIZE}; margin: {MARGIN}; }
* { box-sizing: border-box; }
body { margin: 0; background: #eceff1; color: #16242e; font: 14px/1.35 "Barlow", "Helvetica Neue", Arial, sans-serif; }
.tools { width: {WIDTH}px; margin: 12px auto; display: flex; gap: 12px; align-items: center; justify-content: flex-end; }
.tools button, .tools select, .tools input { font: inherit; padding: 5px 10px; border: 1px solid #b4bec6; border-radius: 4px; background: #fff; }
.tools button { cursor: pointer; font-weight: 600; } .tools .main { background: #7a1e2c; border-color: #7a1e2c; color: #fff; }
.sheet { width: {WIDTH}px; margin: 0 auto 20px; background: #fff; }
header { height: {HEAD}px; margin-bottom: 4px; display: flex; align-items: center; gap: 14px; padding: 4px 14px; background: #c8161d; color: #fff; overflow: hidden;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }
header > svg { flex: none; } header .name { flex: none; }
h1 { margin: 0; font: 700 25px/1.1 "Barlow Semi Condensed", "Arial Narrow", sans-serif; }
.legend { flex: 1; background: #fff; color: #16242e; border-radius: 4px; padding: 5px 10px; font-size: 12px; line-height: 1.5; max-height: 66px; overflow: hidden; }
.legend span { display: inline-block; margin-right: 12px; white-space: nowrap; } .legend svg { vertical-align: -4px; margin-right: 3px; }
.legend i { display: inline-block; width: 24px; margin-right: 5px; vertical-align: 3px; } .legend .note { color: #5a6872; font-size: 11px; }
.map { position: relative; overflow: hidden; border: 1px solid #b4bec6; }
.map .under { position: absolute; inset: 0; opacity: .55; } .map img { position: absolute; }
.map svg { position: absolute; left: 0; top: 0; font-family: "Barlow Semi Condensed", "Arial Narrow", sans-serif; }
.casing { fill: none; stroke: #fff; stroke-width: 7; stroke-linecap: round; stroke-linejoin: round; opacity: .9; }
.own { fill: none; stroke-width: 3.6; stroke-linecap: round; stroke-linejoin: round; }
.round { fill: none; stroke-width: 1.6; opacity: .55; stroke-linejoin: round; }
.spot { fill: #fff; stroke: #16242e; stroke-width: 1.8; }
text.hut { font-size: 13px; font-weight: 700; fill: #16242e; paint-order: stroke; stroke: #fff; stroke-width: 3.5px; stroke-linejoin: round; }
text.far { font-size: 10.5px; font-weight: 600; fill: #46545e; stroke-width: 3px; }
rect.km { fill: #fff; stroke: #d3161b; stroke-width: 1; } text.km { font-size: 12px; font-weight: 700; text-anchor: middle; fill: #16242e; }
.scale rect { fill: #fffd; } .scale path { stroke: #16242e; stroke-width: 1.5; fill: none; } .scale text { font-size: 11.5px; font-weight: 600; text-anchor: middle; }
.credit { position: absolute; right: 0; bottom: 0; background: #fffc; font-size: 11px; padding: 1px 5px; }
@media print { body { background: none; } .tools { display: none; } .sheet { margin: 0; } }
</style></head><body>{BODY}<script src="/static/print.js"></script></body></html>
"""
