"""Kartverket's topographic map kept on the server for the field page: each tile fetched from Kartverket once and
handed to the phones from here, and an area's map listed for a phone to take along (`stiflyt2.field`).

DNT has an agreement with Kartverket that lets it keep the map, also the zoom levels from 12 in, where Kartverket's
own terms ask for one (those levels show data of the Geovekst cooperation). The pages on a computer take the map
from Kartverket straight; the field page takes it from here.

A tile is fetched the first time it is asked for and kept on the disk. After FRESH_DAYS it is fetched again when
asked for; if Kartverket does not answer then, the one kept is handed out. `stiflyt2 basemap fetch <area>` fetches
an area's map ahead, so that the first phone to take it need not wait for Kartverket.

An area's map is what a phone takes along: every tile of the levels up to WIDE_Z over the area's routes and
AROUND_M round them, and on the levels from there to MOST_Z the tiles within ALONG_M of a route. Off the routes the
coarser levels are there; along them, the map one walks by. The field page draws MOST_Z larger beyond it.
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import httpx

from stiflyt2.config import settings

LAYERS = {"topo": "https://cache.kartverket.no/v1/wmts/1.0.0/topo/default/webmercator/{z}/{y}/{x}.png"}
FRESH_DAYS = 60
LEAST_Z, WIDE_Z, MOST_Z = 5, 12, 15
AROUND_M, ALONG_M = 5000, 1000
# What a tile not yet kept is taken to weigh, by its level, in saying how much an area's map is: as Kartverket's were
# found to weigh in the mountains (2026-12-10). A level of which enough are kept goes by those.
GUESS_BYTES = {13: 77_000, 14: 69_000, 15: 44_000}
GUESS_COARSE = 110_000
WORLD = 20037508.342789244       # half the width of the world in web Mercator, in its metres


class NotFound(Exception):
    """No such tile: outside the map, or a level not kept."""


def path(layer: str, z: int, x: int, y: int) -> Path:
    return settings.basemap_dir / layer / str(z) / str(x) / f"{y}.png"


_client: httpx.Client | None = None
_lock = threading.Lock()


def _http() -> httpx.Client:
    global _client
    with _lock:
        if _client is None:
            _client = httpx.Client(headers={"User-Agent": settings.user_agent}, timeout=httpx.Timeout(20.0))
        return _client


def tile(layer: str, z: int, x: int, y: int) -> Path:
    """The tile on the disk: fetched from Kartverket when it is not kept, or kept for longer than FRESH_DAYS.

    Raises NotFound for a tile that is not on the map, and what httpx raises when Kartverket cannot be reached and
    nothing is kept.
    """
    if layer not in LAYERS or not (0 <= z <= MOST_Z and 0 <= x < 2 ** z and 0 <= y < 2 ** z):
        raise NotFound(layer)
    here = path(layer, z, x, y)
    if here.is_file() and time.time() - here.stat().st_mtime < FRESH_DAYS * 86400:
        return here
    try:
        r = _http().get(LAYERS[layer].format(z=z, x=x, y=y))
        if r.status_code == 404:
            raise NotFound(f"{layer}/{z}/{x}/{y}")
        r.raise_for_status()
        if not r.content.startswith(b"\x89PNG"):
            raise httpx.HTTPError("Kartverket answered with something that is not a map tile")
    except httpx.HTTPError:
        if here.is_file():
            return here
        raise
    here.parent.mkdir(parents=True, exist_ok=True)
    part = here.with_name(f"{y}.{os.getpid()}.{threading.get_ident()}.part")
    part.write_bytes(r.content)
    part.replace(here)
    return here


# Kartverket's tiles are PNG. To the phones they go as WebP: at this quality a fifth of the size, the thin lines and
# the names as sharp to the eye (looked at side by side, 2026-12-10). Made once from the PNG kept, and again when that
# is fetched anew.
WEBP_QUALITY = 85
WEBP_PART = 0.2                  # what a tile weighs as WebP, of what it weighs as PNG, where it is not made yet


def webp(layer: str, z: int, x: int, y: int) -> Path:
    """The tile as WebP on the disk, made from the PNG (fetched as `tile` fetches it) when it is not made or older."""
    from PIL import Image

    png = tile(layer, z, x, y)
    made = png.with_suffix(".webp")
    if made.is_file() and made.stat().st_mtime >= png.stat().st_mtime:
        return made
    with Image.open(png) as im:
        im.load()
        clear = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        part = made.with_name(f"{y}.{os.getpid()}.{threading.get_ident()}.webp.part")
        im.convert("RGBA" if clear else "RGB").save(part, "WEBP", quality=WEBP_QUALITY, method=4)
    part.replace(made)
    return made


def _span(z: int, xmin: float, ymin: float, xmax: float, ymax: float) -> tuple[range, range]:
    """The columns and rows of tiles of a level that a box in web Mercator covers."""
    size, last = 2 * WORLD / 2 ** z, 2 ** z - 1
    col = lambda v: min(last, max(0, int((v + WORLD) // size)))
    row = lambda v: min(last, max(0, int((WORLD - v) // size)))
    return range(col(xmin), col(xmax) + 1), range(row(ymax), row(ymin) + 1)


_listed: dict[str, tuple[float, list[tuple[int, int, int]]]] = {}
LISTED_S = 3600


def area_tiles(conn, area: str) -> list[tuple[int, int, int]]:
    """The tiles of an area's map, coarse to fine, as (z, x, y): see the top of this module. Empty for an area with
    no route in use. Worked out at most once an hour."""
    area = area.lower()
    kept = _listed.get(area)
    if kept and time.time() - kept[0] < LISTED_S:
        return kept[1]
    # Stretch by stretch, never the area's lines made one: a kilometre round all of an area's lines as one shape
    # is more than the database can hold (it took it down once, 2026-12-10). Each stretch's own band is small, the
    # tiles of all of them are put together, and the coarse box is the stretches' extent.
    lines = """SELECT v.geom AS g FROM (SELECT DISTINCT l.edge_id FROM core.route r JOIN core.route_leg l ON l.route_id = r.id
                                     WHERE r.status = 'active' AND r.discontinued_since IS NULL
                                       AND lower(left(r.code, 3)) = %(a)s) x
               JOIN core.edge e ON e.id = x.edge_id JOIN core.edge_revision v ON v.id = e.current_revision_id"""
    box = conn.execute(f"""SELECT ST_XMin(b), ST_YMin(b), ST_XMax(b), ST_YMax(b)
                           FROM (SELECT ST_Transform(ST_Expand(ST_SetSRID(ST_Extent(g)::geometry, 25833), %(around)s), 3857) AS b
                                 FROM ({lines}) l) x WHERE b IS NOT NULL""", {"a": area, "around": AROUND_M}).fetchone()
    found: list[tuple[int, int, int]] = []
    if box and box[0] is not None:
        for z in range(LEAST_Z, WIDE_Z + 1):
            cols, rows = _span(z, *box)
            found += [(z, x, y) for x in cols for y in rows]
        found += [tuple(t) for t in conn.execute(f"""
            WITH parts AS (SELECT ST_Subdivide(ST_Transform(ST_Buffer(ST_Simplify(g, 20), %(along)s, 2), 3857), 32) AS g
                           FROM ({lines}) l)
            SELECT DISTINCT z, x, y FROM parts p, generate_series(%(z0)s::int, %(z1)s::int) z,
              LATERAL (SELECT 2 * %(w)s / 2 ^ z AS size) s,
              LATERAL generate_series(floor((ST_XMin(p.g) + %(w)s) / s.size)::int, floor((ST_XMax(p.g) + %(w)s) / s.size)::int) x,
              LATERAL generate_series(floor((%(w)s - ST_YMax(p.g)) / s.size)::int, floor((%(w)s - ST_YMin(p.g)) / s.size)::int) y
            WHERE ST_Intersects(p.g, ST_TileEnvelope(z, x, y))
            ORDER BY z, x, y""", {"a": area, "along": ALONG_M, "w": WORLD, "z0": WIDE_Z + 1, "z1": MOST_Z})]
    _listed[area] = (time.time(), found)
    return found


def weight(layer: str, tiles: list[tuple[int, int, int]]) -> dict:
    """How much of an area's map is kept here, and about how much it weighs on a phone, as WebP."""
    kept, bytes_, by_level = 0, 0, {}
    for z, x, y in tiles:
        png = path(layer, z, x, y)
        level = by_level.setdefault(z, [0, 0, 0])            # tiles, kept as WebP, their bytes
        level[0] += 1
        made = png.with_suffix(".webp")
        if made.is_file():
            level[1] += 1
            level[2] += made.stat().st_size
        elif png.is_file():
            level[1] += 1
            level[2] += png.stat().st_size * WEBP_PART
    for z, (n, k, b) in by_level.items():
        kept += k
        guess = b / k if k >= 20 else GUESS_BYTES.get(z, GUESS_COARSE) * WEBP_PART
        bytes_ += b + (n - k) * guess
    return {"tiles": len(tiles), "kept": kept, "bytes": round(bytes_)}
