"""The area map: an area's summer routes on one sheet, to print, drawn as the area maps of «Til fots i Norge» (2005) were
(asked for 2026-12-29).

The routes in red with their numbers beside them, without the area's letters: marked ones a whole line, those not
marked a dashed one; the routes of the areas round it thinner, with no numbers. DNT's huts red and others' blue, by
what kind they are; roads with their numbers, railways, and the names of fjords, lakes, glaciers, summits and towns. Under it the
ground made here (`ground.py`), or Kartverket's map in colour where that is not prepared or is asked for.

It is drawn as the staking map is (`stakingmap.py`), and shares with it the sheet, the symbols and the way names are
put where they cover nothing.
"""
from __future__ import annotations

import base64
import datetime as dt
import html
import math
import re

from stiflyt2.domain import area_names
from stiflyt2.ops import areas as areas_of
from stiflyt2.ops import ground
from stiflyt2.ops import stakingmap as sheet
from stiflyt2.ops.routecard import STONE, _mercator
from stiflyt2.refusals import NotFound
from stiflyt2.say import day, language, num, tx
from stiflyt2.sql import rows as _rows

TILES = "https://cache.kartverket.no/v1/wmts/1.0.0/topo/default/webmercator"
PAPERS = {**sheet.PAPERS, "book": (230, 195)}       # the book's: over two pages facing each other
MARGIN = {"book": 0}
ROUTE = "#b3201a"
FINER = {"A4": 2.0, "book": 2.0, "A3": 1.8, "A2": 1.4, "A1": 1.0}       # points of the ground to one of the page
AGAIN_M = 25_000        # a route this long has its number once more
# Names of the map data, by what they name: the largest of each kind first, no smaller than this in N250's own size.
NAMES = {"fjord": ("water", 6.75), "innsjø": ("water", 7.5), "vann": ("water", 7.5), "isbre": ("ice", 7.5), "by": ("town", 0),
         "tettsted": ("town", 7), "tettbebyggelse": ("town", 7), "fjell": ("hill", 8.5), "topp": ("hill", 8.5), "fjellområde": ("range", 8.5)}
FIRST = {"innsjø": 7.5, "fjord": 8, "fjellområde": 9.5, "tettsted": 8.5, "by": 0}     # these come before the numbers
e = html.escape


def gather(conn, area: str) -> dict:
    """The area's summer routes in use, those round it, and the huts."""
    area = area.lower()
    added = areas_of.added_to(conn, area)
    routes = {r["id"]: r for r in _rows(conn, """
        SELECT r.id::text AS id, r.code, lower(left(r.code, 3)) = %(area)s OR r.id = ANY(%(added)s::uuid[]) AS own
        FROM core.route r WHERE r.status = 'active' AND r.season = 'summer' AND r.discontinued_since IS NULL
          AND r.unpublished_why IS NULL AND r.sketch IS NULL""", {"area": area, "added": added})}
    if not any(r["own"] for r in routes.values()):
        raise NotFound(tx("{0} has no routes in use", area))
    near = _rows(conn, """
        WITH own AS (SELECT ST_Expand(ST_Extent(v.geom)::geometry, 40000) AS box FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
                     JOIN core.edge_revision v ON v.id = e.current_revision_id WHERE l.route_id = ANY(%(own)s::uuid[]))
        SELECT e.id::text AS id, v.a_node::text AS a, v.b_node::text AS b, v.length_m AS metres, v.kind, v.marked,
               array_agg(DISTINCT l.route_id::text) AS routes,
               ST_AsGeoJSON(ST_Transform(ST_SimplifyPreserveTopology(v.geom, 12), 4326), 5)::json->'coordinates' AS coords
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision v ON v.id = e.current_revision_id, own
        WHERE l.route_id = ANY(%(all)s::uuid[]) AND v.geom && ST_SetSRID(own.box, 25833) GROUP BY e.id, v.id""",
        {"own": [i for i, r in routes.items() if r["own"]], "all": list(routes)})
    for s in near:
        s["own"] = any(routes[r]["own"] for r in s["routes"])
    places = {n: p for n, p in conn.execute("""
        SELECT n.id::text, p.id::text FROM core.node n JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
        WHERE n.id::text = ANY(%s)""", ([n for s in near for n in (s["a"], s["b"])],))}
    own = [s for s in near if s["own"]]
    return {"area": area, "name": area_names.name(area) or area.upper(), "stretches": near,
            "sections": sheet.sections(own, set(places)), "codes": {i: r["code"] for i, r in routes.items() if r["own"]},
            "huts": sheet._huts(conn, {places[n] for s in own for n in (s["a"], s["b"]) if n in places}, None),
            "routes": sum(r["own"] for r in routes.values()), "metres": sum(s["metres"] for s in own if s["kind"] != "water")}


def number(code: str, area: str) -> str:
    """A route's number as the map has it: without the letters of the area it is of (one from another keeps them), and
    without the mark of a piece."""
    code = code.split("/")[0]
    return code[3:] if code.lower().startswith(area) else code


def numbers(sections: list[dict], codes: dict[str, str], area: str, put) -> list[str]:
    """Say the numbers along the sections, so that every route has its number, and a long one has it again: the longest
    sections first. Where several run together their numbers stand together, the lowest first. `put` puts a number by
    a section and says whether there was room; where there was none another section is tried. Returns the numbers there
    was no room for anywhere."""
    metres: dict[str, float] = {}
    for s in sections:
        for r in s["routes"]:
            metres[r] = metres.get(r, 0) + s["metres"]
    wants = {r: 1 + int(m // AGAIN_M) for r, m in metres.items() if r in codes}
    lacking = set(wants)

    def low(n: str) -> tuple[int, str]:
        return int((re.search(r"\d+", n) or [0])[0]), n
    # A section of one route or two says best which they are: those of many come after, the longest of each first.
    for s in sorted(sections, key=lambda s: (len([r for r in s["routes"] if r in codes]) > 2, -s["metres"])):
        mine = [r for r in s["routes"] if r in codes]
        if not any(wants[r] > 0 for r in mine):
            continue
        if put(s, " ".join(sorted({number(codes[r], area) for r in mine}, key=low))):
            for r in mine:
                wants[r] -= 1
                lacking.discard(r)
    return sorted({number(codes[r], area) for r in lacking}, key=low)


def _beside(room: sheet.Room, line: list, text: str, size: float) -> tuple[float, float] | None:
    """Where a number goes beside a line: near its middle, to one side of it or the other."""
    w, h = len(text) * size * .52 + 3, size
    for share in (.5, .42, .58, .34, .66, .26, .74, .18, .82):
        x, y = sheet._middle(line, share)
        x2, y2 = sheet._middle(line, min(1, share + .03))
        long = math.hypot(x2 - x, y2 - y) or 1
        across = (-(y2 - y) / long, (x2 - x) / long)
        for side in (1, -1):
            off = 4 + abs(across[0]) * w / 2 + abs(across[1]) * h / 2
            cx, cy = x + side * across[0] * off, y + side * across[1] * off
            box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            if room.free(box):
                room.take(box)
                return cx, cy + size * .35
    return None


def drawn(found: dict, w: int, h: int, paper: str, relief: bool) -> tuple[str, set[tuple[str, str]], list[str]]:
    """The map as HTML, the kinds of huts on it, and the route numbers there was no room for."""
    own = [s for s in found["stretches"] if s["own"]]
    f, ox, oy, at = sheet._frame([p for s in own for p in s["coords"]], w, h)
    per = 2 * ground.EARTH / 256 / f            # web mercator's metres to a point of the page

    def merc(x: float, y: float) -> tuple[float, float]:
        return (x + ox * f) * per - ground.EARTH, ground.EARTH - (y + oy * f) * per

    def back(mx: float, my: float) -> tuple[float, float]:
        return (mx + ground.EARTH) / per - ox * f, (ground.EARTH - my) / per - oy * f
    west, north = merc(0, 0)
    east, south = merc(w, h)
    box = (west, south, east, north)
    under, over = "", {"road": [], "rail": [], "name": []}
    if relief:
        kept = ground.picture(box, round(w * FINER[paper]), round(h * FINER[paper]))
        under = f'<img src="data:image/jpeg;base64,{base64.b64encode(kept.read_bytes()).decode()}" alt="" style="left:0;top:0;width:{w}px;height:{h}px">'
        over = {k: ground.features(k, box, per * .8 if k != "name" else 0) for k in over}
    else:
        z = max(0, min(15, math.ceil(math.log2(f))))
        side = 256 * f / 2 ** z
        for col in range(math.floor(ox * f / side), math.floor((ox * f + w) / side) + 1):
            for row in range(math.floor(oy * f / side), math.floor((oy * f + h) / side) + 1):
                under += (f'<img class="pale" src="{TILES}/{z}/{row}/{col}.png" alt="" style="left:{col * side - ox * f:.1f}px;'
                          f'top:{row * side - oy * f:.1f}px;width:{side + .6:.1f}px;height:{side + .6:.1f}px">')

    def path(line) -> str:
        return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in line)

    def parts(g: dict) -> list[list[tuple[float, float]]]:
        lines = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
        return [[back(p[0], p[1]) for p in line] for line in lines]

    def seen(x: float, y: float) -> bool:
        return 0 <= x <= w and 0 <= y <= h
    ways = "".join(f'<path class="rail" d="{path(p)}"/><path class="ties" d="{path(p)}"/>' for r in over["rail"] if r["properties"].get("medium") != "U" for p in parts(r["geometry"]))
    main, small, longest = [], [], {}
    for r in over["road"]:
        p = r["properties"]
        for line in parts(r["geometry"]):
            tunnel = ' stroke-dasharray="3 3"' if p.get("medium") == "U" else ""
            (small if p["kind"] == "F" else main).append(f'<path class="{"small" if p["kind"] == "F" else "main"}" d="{path(line)}"{tunnel}/>')
            if p.get("number") and p["number"] < 1000:
                longest.setdefault((p["kind"], p["number"]), []).append(line)
    ways += "".join(small + main)
    lines: dict[str, list[str]] = {"round": [], "casing": [], "own": []}
    for s in found["stretches"]:
        line = [at(*p) for p in s["coords"]]
        if not any(seen(*p) for p in line):
            continue
        kind = "boat" if s["kind"] == "water" else "bare" if s["marked"] is False or s["kind"] == "glacier" else ""
        lines["own" if s["own"] else "round"].append(f'<path class="{"own" if s["own"] else "round"} {kind}" d="{path(line)}"/>')
        if s["own"] and not kind:
            lines["casing"].append(f'<path class="casing" d="{path(line)}"/>')
    room, marks, kinds, stand = sheet.Room(w, h), [], set(), []
    lat = own[0]["coords"][0][1]
    ground_m = per * math.cos(math.radians(lat))
    bar = next(m for m in (1000, 2000, 5000, 10000, 20000, 50000) if m / ground_m >= 80 or m == 50000)
    long, y = bar / ground_m, h - 14
    scale = (f'<g class="scale"><rect x="8" y="{y - 16}" width="{long + 20:.0f}" height="25" rx="3"/><path d="M18 {y}h{long:.0f}M18 {y - 5}v5M{18 + long:.0f} {y - 5}v5"/>'
             f'<text x="{18 + long / 2:.0f}" y="{y - 4}">{bar // 1000} km</text></g>')
    room.take((8, y - 16, 28 + long, h))
    room.take((w - 90, h - 18, w, h))
    points = [at(*p) for s in own for p in s["coords"]]
    near = sheet.NEAR_M / per
    huts = []
    for hut in found["huts"]:
        x, y = at(hut["lon"], hut["lat"])
        if seen(x, y) and (hut["on_route"] or hut["whose"] == "dnt" or any(abs(p[0] - x) < near and abs(p[1] - y) < near for p in points)):
            huts.append((hut, x, y))
    huts.sort(key=lambda s: (not s[0]["on_route"], s[0]["whose"] != "dnt", s[0]["name"]))
    small_sheet = paper in ("A4", "book")
    for hut, x, y in huts:
        size = (17 if small_sheet else 21) if hut["on_route"] else (12 if small_sheet else 15)
        if any(math.dist((x, y), (b, c)) < size * .6 for _, b, c, _ in stand):
            continue
        stand.append((hut, x, y, size))
        if hut["kind"]:
            kinds.add((hut["kind"], hut["whose"]))
            marks.append(sheet.symbol(hut["kind"], hut["whose"], x, y, size))
        else:
            marks.append(f'<circle class="spot" cx="{x}" cy="{y}" r="3"/>')
        half = size / 2 if hut["kind"] else 3.5
        room.take((x - half, y - half, x + half, y + half))
    letter, digit = (10.5, 10) if small_sheet else (13, 12)

    def write(hut, x, y, size, text, css) -> None:
        if put := room.name(x, y, hut["name"], text, size / 2 + 2):
            marks.append(f'<text class="{css}" style="font-size:{text}px" x="{put[0]:.1f}" y="{put[1]:.1f}" text-anchor="{put[2]}">{e(hut["name"])}</text>')
    for hut, x, y, size in stand:
        if hut["on_route"] and hut["kind"]:
            write(hut, x, y, size, letter, "hut")
    named: set[str] = set()

    def names(first: bool) -> None:
        """The names of the map itself: the largest first, turned as Kartverket has them, moved a little where there is
        no room for them on their spot."""
        for n in sorted(over["name"], key=lambda n: (-(n["properties"]["size"] or 0), n["properties"]["name"])):
            p, (x, y) = n["properties"], back(*n["geometry"]["coordinates"][:2])
            css, least = NAMES.get(p["kind"], (None, 0))
            big = p["size"] or 0
            if not css or big < least or not seen(x, y) or p["name"] in named or first != (big >= FIRST.get(p["kind"], 99)):
                continue
            size, apart = min(17, big * (1.35 if small_sheet else 1.6)), 2.2 if css == "range" else 1 if css == "water" else 0
            # N250 is drawn on a grid that is turned here: what lies level there does not on this sheet.
            lon = (merc(x, y)[0]) / ground.EARTH * 180
            turn = -((p.get("angle") or 0) - (lon - 15) * math.sin(math.radians(own[0]["coords"][0][1])))
            turn = 0 if abs(turn) < 4 or css == "town" else max(-60.0, min(60.0, turn))
            half, tall = len(p["name"]) * (size * .25 + apart / 2) + 2, size * .55
            wide = abs(half * math.cos(math.radians(turn))) + abs(tall * math.sin(math.radians(turn)))
            high = abs(half * math.sin(math.radians(turn))) + abs(tall * math.cos(math.radians(turn)))
            for dx, dy in ((0, 0), (0, 16), (0, -16), (40, 0), (-40, 0), (0, 30), (0, -30), (75, 0), (-75, 0)):
                box = (x + dx - wide, y + dy - high, x + dx + wide, y + dy + high)
                if room.free(box):
                    room.take(box)
                    named.add(p["name"])
                    text = p["name"].upper() if css == "range" else p["name"]
                    marks.append(f'<text class="map {css}" style="font-size:{size:.1f}px;letter-spacing:{apart}px" '
                                 f'transform="translate({x + dx:.1f} {y + dy + size * .34:.1f}) rotate({turn:.0f})">{e(text)}</text>')
                    break
    names(True)

    def put_number(s: dict, said: str) -> bool:
        spot = _beside(room, [at(*p) for p in s["coords"]], said, digit)
        if spot:
            marks.append(f'<text class="number" style="font-size:{digit}px" x="{spot[0]:.1f}" y="{spot[1]:.1f}">{e(said)}</text>')
        return bool(spot)
    lacking = numbers(found["sections"], found["codes"], found["area"], put_number)
    names(False)
    for hut, x, y, size in stand:
        if not (hut["on_route"] and hut["kind"]):
            write(hut, x, y, size, letter - 2, "hut far")
    for (kind, nr), found_lines in sorted(longest.items(), key=lambda r: (r[0][0] == "F", r[0][1])):
        said = f"E{nr}" if kind == "E" else str(nr)
        spots = sorted((sheet._middle(x) for x in found_lines if len(x) > 1), key=lambda p: math.dist(p, (w / 2, h / 2)))
        half, placed = len(said) * 3 + 3.5, []
        for x, y in spots:
            box_ = (x - half, y - 6.5, x + half, y + 6.5)
            if len(placed) < 3 and all(math.dist((x, y), q) > 260 for q in placed) and room.free(box_):
                room.take(box_)
                placed.append((x, y))
                marks.append(f'<g class="shield"><rect x="{x - half:.1f}" y="{y - 6.5:.1f}" width="{2 * half:.1f}" height="13" rx="2"/><text x="{x:.1f}" y="{y + 3.5:.1f}">{said}</text></g>')
    return (f'<div class="map" style="width:{w}px;height:{h}px">{under}<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">{ways}'
            f'{"".join(lines["round"])}{"".join(lines["casing"])}{"".join(lines["own"])}{"".join(marks)}{scale}</svg><div class="credit">© Kartverket</div></div>'), kinds, lacking


def render(found: dict, paper: str = "A3", under: str = "relief") -> str:
    """The sheet as a page to print."""
    long, short = PAPERS[paper]
    points = [p for s in found["stretches"] if s["own"] for p in s["coords"]]
    x0, y1 = _mercator(min(p[0] for p in points), min(p[1] for p in points), 8)
    x1, y0 = _mercator(max(p[0] for p in points), max(p[1] for p in points), 8)
    lying = x1 - x0 >= y1 - y0 or paper == "book"
    wide, high = (long, short) if lying else (short, long)
    margin = MARGIN.get(paper, sheet.MARGIN_MM)
    w, head = int((wide - 2 * margin) * sheet.PX_MM), 0 if paper == "book" else sheet.HEAD_PX + 4
    h = int((high - 2 * margin) * sheet.PX_MM) - head - 1
    relief = under == "relief" and ground.there()
    body, kinds, lacking = drawn(found, w, h, paper, relief)
    own = [s for s in found["stretches"] if s["own"]]
    keys = [f'<span><svg width="26" height="8"><path class="own {how}" d="M1 4H25"/></svg>{e(said)}</span>' for how, said, on in (
        ("", tx("Marked route, with its number"), True), ("bare", tx("Not marked"), any(s["marked"] is False or s["kind"] == "glacier" for s in own)),
        ("boat", tx("Boat"), any(s["kind"] == "water" for s in own))) if on]
    order = list(sheet.KIND)
    keys += [f'<span><svg width="17" height="17" viewBox="-1 -1 26 26">{sheet.symbol(k, who, 12, 12)}</svg>{e(tx(sheet.KIND[k]))}'
             f'{"" if who in ("dnt", "unknown") else ", " + e(tx("not DNT"))}</span>'
             for k, who in sorted({(k, "private" if who == "statskog" else who) for k, who in kinds}, key=lambda x: (x[1] != "dnt", order.index(x[0])))]
    if relief:
        keys.append(f'<span><i class="park"></i>{e(tx("National park"))}</span>')
    title = tx("The routes in {0}", found["name"])

    def choose(name: str, all_: list[tuple[str, str]], chosen: str) -> str:
        return (f'<select name="{name}">' + "".join(f'<option value="{v}"{" selected" if v == chosen else ""}>{e(said)}</option>' for v, said in all_)
                + "</select>")
    form = (f'<form class="tools"><label>{e(tx("Paper"))} {choose("paper", [(p, tx("Two pages of the book") if p == "book" else p) for p in PAPERS], paper)}</label> '
            f'<label>{e(tx("Under it"))} {choose("under", [("relief", tx("Shaded relief, as in the book")), ("topo", tx("Kartverket’s map"))], "relief" if relief else "topo")}</label> '
            f'<input type="hidden" name="lang" value="{language()}"><button>{e(tx("Show it"))}</button> '
            f'<button type="button" data-print class="main">{e(tx("Print, or save as PDF"))}</button></form>')
    if lacking:         # said on the screen, not on the paper
        form += f'<p class="tools lacking">{e(tx("There was no room for these route numbers: {0}. A larger paper has more.", ", ".join(lacking)))}</p>'
    note = tx("Printed {0}.", day(dt.date.today()))
    header = "" if paper == "book" else (
        f'<header>{STONE}<div class="name"><h1>{e(title)}</h1><div>{e(tx("{0} routes, {1} km", found["routes"], num(found["metres"] / 1000, 0)))}</div></div>'
        f'<div class="legend">{"".join(keys)} <span class="note">{e(note)}</span></div></header>')
    return (sheet._PAGE.replace("{LANG}", language()).replace("{TITLE}", e(title)).replace("{SIZE}", f"{wide}mm {high}mm")
            .replace("{MARGIN}", f"{margin}mm").replace("{WIDTH}", str(w)).replace("{HEAD}", str(sheet.HEAD_PX))
            .replace("</style>", _STYLE + "</style>").replace("{BODY}", form + f'<div class="sheet {paper}">{header}{body}</div>'))


_STYLE = """
.map { border: 0; } .map img { -webkit-print-color-adjust: exact; print-color-adjust: exact; } .map img.pale { opacity: .7; }
.casing { stroke-width: 4.6; opacity: .55; }
.own { stroke: #b3201a; stroke-width: 2.3; } .round { stroke: #b3201a; stroke-width: 1.3; opacity: .6; }
.bare { stroke-dasharray: 6 4; } .boat { stroke-dasharray: 1.5 4; }
.main { fill: none; stroke: #3b3b3b; stroke-width: 1.9; } .small { fill: none; stroke: #4d4d4d; stroke-width: 1; }
.rail { fill: none; stroke: #222; stroke-width: 1.6; } .ties { fill: none; stroke: #fff; stroke-width: .8; stroke-dasharray: 5 5; }
text.hut { stroke-width: 2.6px; stroke: #fffc; } text.far { fill: #33414a; }
text.number { fill: #a01410; font-weight: 700; text-anchor: middle; paint-order: stroke; stroke: #fffd; stroke-width: 2.6px; stroke-linejoin: round; }
text.map { position: static; overflow: visible; text-anchor: middle; paint-order: stroke; stroke-linejoin: round; stroke: #fff9; stroke-width: 2px; }
text.water { fill: #2a6a9c; font-style: italic; font-weight: 500; } text.ice { fill: #3d7fae; font-style: italic; font-weight: 500; }
text.range { fill: #6b4a2b; font-weight: 600; opacity: .85; }
text.town { fill: #1c1c1c; font-weight: 700; } text.hill { fill: #55483a; font-weight: 500; }
.shield rect { fill: #fff; stroke: #333; stroke-width: .9; } .shield text { font-size: 9.5px; font-weight: 600; text-anchor: middle; fill: #222; }
.lacking { color: #a12020; justify-content: flex-start; }
.legend i.park { height: 12px; width: 18px; background: #ecd58c; border: 1px solid #c9b169; vertical-align: -1px; } .legend span.note { white-space: normal; }
"""


def style() -> str:
    """The styles of the map alone, for a page that has it among other things."""
    whole = sheet._PAGE[sheet._PAGE.index("<style>") + 7:sheet._PAGE.index("</style>")]
    return whole[whole.index("* {"):].replace("{WIDTH}", "870").replace("{HEAD}", "74") + _STYLE
