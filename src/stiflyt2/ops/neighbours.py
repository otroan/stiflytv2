"""OpenStreetMap a little way into Sweden and Finland, for the planner to walk on over the border.

Routes of ours end at the border (Femundsmarka into Sweden, Nordland and
Troms into Sweden and Finland), and where they lead on to is over it. Norway's
extract stops at the border. From Geofabrik's extracts of the neighbours a
strip along Norway's outline is cut (`STRIP_KM` wide), and the network is
built from Norway's extract and the strips together (`walknet.build`):
the ways one may walk, the ferries, the huts, glaciers, water and rivers,
as from Norway's own. Ways and nodes on both sides of the border are the same
in OpenStreetMap, so the strips join Norway's network where its ways do.

Fetched when Norway's extract is new (weekly), not every night: the
neighbours' extracts are big (Sweden some 1.1 GB, Finland 0.8 GB). What comes
of them is a produced work under ODbL, as the rest of the network is.
"""
from __future__ import annotations

import logging
import math
import re
from pathlib import Path

log = logging.getLogger(__name__)

NEIGHBOURS = {"sweden": "https://download.geofabrik.de/europe/sweden-latest.osm.pbf",
              "finland": "https://download.geofabrik.de/europe/finland-latest.osm.pbf"}
OUTLINE = "https://download.geofabrik.de/europe/norway.poly"   # Norway as Geofabrik cuts its extract
STRIP_KM = 40           # how far over the border the network goes
CELL = (0.04, 0.02)     # the strip is told on a grid this fine, in degrees of longitude and latitude (some 2 km)
KEYS = ("highway", "route", "natural", "waterway", "tourism")      # what of a neighbour is read: the rest is not
STRIP = "strip-1"       # how a strip is cut: a strip cut otherwise is cut anew


def outline_wkt(poly: str) -> str:
    """Geofabrik's polygon file (the Osmosis format) as a MULTIPOLYGON in WKT, longitude and latitude.

    Each section is a ring; one whose name begins with ! is a hole in the ring before it.
    """
    polygons: list[list[str]] = []
    lines = [line.strip() for line in poly.splitlines()]
    i = 1                                   # the first line names the file
    while i < len(lines) and lines[i] != "END":
        name, ring = lines[i], []
        i += 1
        while i < len(lines) and lines[i] != "END":
            x, y = lines[i].split()[:2]
            ring.append(f"{float(x)} {float(y)}")
            i += 1
        i += 1
        if len(ring) < 3:
            continue
        if ring[0] != ring[-1]:
            ring.append(ring[0])
        text = "(" + ", ".join(ring) + ")"
        if name.startswith("!") and polygons:
            polygons[-1].append(text)
        else:
            polygons.append([text])
    if not polygons:
        raise ValueError("the outline has no ring")
    return "MULTIPOLYGON(" + ", ".join("(" + ", ".join(p) + ")" for p in polygons) + ")"


def cells(conn, outline: str, km: float = STRIP_KM) -> set[tuple[int, int]]:
    """The cells of `CELL` that lie within `km` of Norway's outline (WKT in longitude and latitude), as
    (column, row): floor(lon / CELL[0]), floor(lat / CELL[1])."""
    rows = conn.execute("""
        WITH strip AS (SELECT ST_Transform(ST_Buffer(ST_Transform(ST_GeomFromText(%(wkt)s, 4326), 25833), %(m)s), 4326) AS g),
             box AS (SELECT floor(ST_XMin(g) / %(w)s)::int AS c0, ceil(ST_XMax(g) / %(w)s)::int AS c1,
                            floor(ST_YMin(g) / %(h)s)::int AS r0, ceil(ST_YMax(g) / %(h)s)::int AS r1 FROM strip)
        SELECT c, r FROM box, strip, generate_series(box.c0, box.c1) c, generate_series(box.r0, box.r1) r
        WHERE ST_Intersects(strip.g, ST_MakeEnvelope(c * %(w)s, r * %(h)s, (c + 1) * %(w)s, (r + 1) * %(h)s, 4326))""",
        {"wkt": outline, "m": km * 1000, "w": CELL[0], "h": CELL[1]}).fetchall()
    return {(c, r) for c, r in rows}


def _inside(lon: float, lat: float, within: set[tuple[int, int]]) -> bool:
    return (math.floor(lon / CELL[0]), math.floor(lat / CELL[1])) in within


def strip(extract: Path, within: set[tuple[int, int]], dest: Path) -> dict:
    """Cut from a neighbour's extract what lies in the cells `within`: the ways with one of `KEYS` that have a
    node there, the nodes with one of them that lie there, and every node the ways need. Relations are left
    out (a lake put together from several ways is not there). Returns how many of each were kept."""
    import osmium

    ways = nodes = 0
    dest.unlink(missing_ok=True)
    with osmium.BackReferenceWriter(str(dest), ref_src=str(extract), overwrite=True) as out:
        for obj in osmium.FileProcessor(str(extract)).with_locations().with_filter(osmium.filter.KeyFilter(*KEYS)):
            if obj.is_node():
                if obj.location.valid() and _inside(obj.location.lon, obj.location.lat, within):
                    out.add_node(obj)
                    nodes += 1
            elif obj.is_way():
                refs = obj.nodes
                if any(r.location.valid() and _inside(r.location.lon, r.location.lat, within)
                       for r in (refs[0], refs[len(refs) // 2], refs[-1])):
                    out.add_way(obj)
                    ways += 1
    log.info("%s: %d ways and %d nodes over the border", extract.name, ways, nodes)
    return {"ways": ways, "nodes": nodes}


BORDER = "WFS:https://wfs.geonorge.no/skwms1/wfs.administrative_enheter"     # Kartverket's counties


def norway(work: Path) -> list[str]:
    """Norway's outline: Kartverket's counties (`BORDER`), each as GeoJSON in EPSG:25833. What lies outside is
    abroad. Raises where the service does not answer."""
    import json
    import subprocess

    dest = work / "counties.geojson"
    dest.unlink(missing_ok=True)
    subprocess.run(["ogr2ogr", "-f", "GeoJSON", str(dest), BORDER, "app:Fylke", "-t_srs", "EPSG:25833",
                    "-lco", "COORDINATE_PRECISION=1"], check=True, capture_output=True, timeout=600)
    found = [json.dumps(f["geometry"]) for f in json.loads(dest.read_text())["features"] if f.get("geometry")]
    dest.unlink()
    if not found:
        raise RuntimeError("Kartverket's counties came back empty")
    return found


def stamp(norway_md5: str, strips: dict[str, str]) -> str:
    """What a network built from Norway's extract and the strips of these neighbours' extracts (name -> their
    checksum) is said to be built from."""
    return "+".join([norway_md5, *(f"{name}:{md5}" for name, md5 in sorted(strips.items())), STRIP])


def norway_of(stamp_: str | None) -> str | None:
    """Of what a network is said to be built from, Norway's extract."""
    return re.split(r"\+", stamp_ or "", maxsplit=1)[0] or None
