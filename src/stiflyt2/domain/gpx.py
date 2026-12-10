"""A route as GPX: for a navigation app on a phone or a GPS, from the pages or the field page.

The route's line in the order it is walked (its stretches by their order, each turned the way it is walked), as a
track. Where the heights of all of it are known, the track is the height profile's points (some metres apart), each
with its height; else the stretches' own points, with no height. A boat leg is not walked: the track breaks there,
as it does between the pieces of a route in pieces. The places the route passes are waypoints. Its name, length,
climb, grading and who maintains it are said in the file's description, in the language asked for.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from xml.sax.saxutils import escape, quoteattr

from stiflyt2 import height
from stiflyt2.config import settings
from stiflyt2.domain import routes
from stiflyt2.say import tx

GAP_M = 30          # two points further apart than this, one after the other, are in two segments


def _segments_from_legs(conn, route_id: str) -> list[list[tuple[float, float, float | None]]]:
    """The route's stretches in their order, each the way it is walked, joined where one ends where the next begins."""
    segments: list[list[tuple[float, float, float | None]]] = []
    for kind, line in conn.execute("""
            SELECT v.kind, ST_AsGeoJSON(ST_Transform(CASE WHEN l.reversed THEN ST_Reverse(v.geom) ELSE v.geom END, 4326), 6)::json
            FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision v ON v.id = e.current_revision_id
            WHERE l.route_id = %s ORDER BY l.seq""", (route_id,)).fetchall():
        line = json.loads(line) if isinstance(line, str) else line
        if kind == "water":
            if segments and segments[-1]:
                segments.append([])
            continue
        points = [(c[0], c[1], None) for c in line["coordinates"]]
        last = segments[-1][-1] if segments and segments[-1] else None
        if last and _metres(last, points[0]) <= GAP_M:
            segments[-1].extend(points[1:])
        elif segments and not segments[-1]:
            segments[-1].extend(points)
        else:
            segments.append(points)
    return [s for s in segments if len(s) > 1]


def _metres(a, b) -> float:
    from math import cos, hypot, radians
    return hypot((a[0] - b[0]) * 111320 * cos(radians((a[1] + b[1]) / 2)), (a[1] - b[1]) * 110574)


def _segments_from_profile(samples: list[list]) -> list[list[tuple[float, float, float | None]]]:
    """The height profile's points, a segment for each unbroken part (a point with no height is a break)."""
    segments: list[list[tuple[float, float, float | None]]] = [[]]
    for s in samples:
        if s[1] is None or s[3] is None:
            if segments[-1]:
                segments.append([])
            continue
        point = (s[3], s[4], s[1])
        if segments[-1] and _metres(segments[-1][-1], point) > GAP_M * 4:
            segments.append([])
        segments[-1].append(point)
    return [s for s in segments if len(s) > 1]


def _places(conn, route_id: str) -> list[tuple[str, float, float]]:
    """The places the route passes, in the order it passes them, each once: where the place itself is (a hut may
    lie a little off the route, and a place has several points routes arrive at)."""
    found: list[tuple[str, float, float]] = []
    for name, lon, lat in conn.execute("""
            SELECT p.name, ST_X(ST_Transform(coalesce(p.geom, n.geom), 4326)), ST_Y(ST_Transform(coalesce(p.geom, n.geom), 4326))
            FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision v ON v.id = e.current_revision_id,
                 LATERAL (VALUES (1, CASE WHEN l.reversed THEN v.b_node ELSE v.a_node END),
                                 (2, CASE WHEN l.reversed THEN v.a_node ELSE v.b_node END)) AS x(i, node)
            JOIN core.node n ON n.id = x.node JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
            WHERE l.route_id = %s ORDER BY l.seq, x.i""", (route_id,)).fetchall():
        if not any(f[0] == name for f in found):
            found.append((name, lon, lat))
    return found


def filename(route: dict) -> str:
    """A file name for the route: its code and name, plain."""
    said = f"{route['code']} {route.get('name') or route.get('generated_name') or ''}".strip()
    plain = re.sub(r"[^\w\-]+", "-", said.replace("æ", "ae").replace("ø", "o").replace("å", "a")
                   .replace("Æ", "Ae").replace("Ø", "O").replace("Å", "A"), flags=re.ASCII).strip("-")
    return f"{plain or 'route'}.gpx"


def route_gpx(conn, route_id: str) -> tuple[str, str]:
    """The route as GPX, and a file name for it."""
    route = routes.detail(conn, route_id)
    heights = height.of_route(conn, route_id, samples=True)
    whole = heights.get("there") is not None and heights.get("samples")
    segments = _segments_from_profile(heights["samples"]) if whole else _segments_from_legs(conn, route_id)
    name = f"{route['code']} {route.get('name') or route.get('generated_name') or ''}".strip()
    grades = {"G": tx("green"), "B": tx("blue"), "R": tx("red"), "S": tx("black")}
    said = [f"{route['length']['on_foot_m'] / 1000:.1f} km"]
    if whole:
        said.append(tx("{0} m up and {1} m down", heights["up_m"], heights["down_m"]))
    if route.get("grading") in grades:
        said.append(tx("graded {0}", grades[route["grading"]]))
    if route.get("maintainers"):
        said.append(tx("maintained by {0}", ", ".join(m["name"] for m in route["maintainers"])))
    desc = f"{', '.join(said)}. {tx('Route: DNT. Map and heights: © Kartverket.')}"
    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           ('<gpx version="1.1" creator="Stiflyt" xmlns="http://www.topografix.com/GPX/1/1" '
           'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
           'xsi:schemaLocation="http://www.topografix.com/GPX/1/1 http://www.topografix.com/GPX/1/1/gpx.xsd">'),
           f"  <metadata><name>{escape(name)}</name><desc>{escape(desc)}</desc><author><name>DNT</name></author>"
           + (f"<link href={quoteattr(settings.public_url)}><text>Stiflyt</text></link>" if settings.public_url else "")
           + f"<time>{now}</time></metadata>"]
    for place, lon, lat in _places(conn, route_id):
        out.append(f'  <wpt lat="{lat:.6f}" lon="{lon:.6f}"><name>{escape(place)}</name></wpt>')
    out.append(f"  <trk><name>{escape(name)}</name><desc>{escape(desc)}</desc>")
    for segment in segments:
        out.append("    <trkseg>")
        out.extend(f'      <trkpt lat="{lat:.6f}" lon="{lon:.6f}">' + (f"<ele>{z:.1f}</ele>" if z is not None else "") + "</trkpt>"
                   for lon, lat, z in segment)
        out.append("    </trkseg>")
    out += ["  </trk>", "</gpx>", ""]
    return "\n".join(out), filename(route)
