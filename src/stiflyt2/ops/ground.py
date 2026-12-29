"""The ground of an area map, as the guidebook had it: shaded relief in soft colours, woods green, ice pale, the
national parks yellow, lakes and fjords blue; and what is drawn over it (roads, railways, names).

Made here from Kartverket's open data: the height model at 50 m (`terrain.py` keeps it) and N250, the map data for
1:250,000, of which `prepare` keeps what is drawn in a GeoPackage beside the download. A picture is made for the piece
of the map asked for and kept, so that the next one who prints it does not wait. GDAL reads and turns the data; the
light is worked out here.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import tempfile
from functools import cache
from pathlib import Path

from stiflyt2 import terrain
from stiflyt2.config import settings
from stiflyt2.refusals import Unavailable
from stiflyt2.say import tx

N250 = "442cae64-b447-478d-b384-545bc1d9ab48"       # N250 Kartdata at Geonorge
MADE = 1                # raise when the picture is made in another way: the ones kept are of no use then
EARTH = 20037508.342789244
_AREAS = "N250_Arealdekke_omrade"
_LAYERS = {
    "water": f"SELECT objtype AS kind, SHAPE FROM {_AREAS} WHERE objtype IN ('Innsjø', 'InnsjøRegulert', 'Havflate', 'Elv')",
    "ice": f"SELECT objtype AS kind, SHAPE FROM {_AREAS} WHERE objtype = 'SnøIsbre'",
    "wood": f"SELECT objtype AS kind, SHAPE FROM {_AREAS} WHERE objtype = 'Skog'",
    "town": f"SELECT objtype AS kind, SHAPE FROM {_AREAS} WHERE objtype IN ('Tettbebyggelse', 'BymessigBebyggelse')",
    "park": "SELECT navn AS name, SHAPE FROM \"N250_Restriksjonsområder_omrade\" WHERE verneform = 'NP'",
    "road": "SELECT vegkategori AS kind, vegnummer AS number, medium, SHAPE FROM N250_Samferdsel_senterlinje "
            "WHERE vegkategori IN ('E', 'R', 'F') AND typeveg = 'enkelBilveg'",
    "rail": "SELECT medium, SHAPE FROM N250_Samferdsel_senterlinje WHERE objtype = 'Bane'",
    # A name written in pieces (Hurr-, ungane) is one, in the middle of them.
    "name": "SELECT fulltekst AS name, navneobjekttype AS kind, max(FontSize) AS size, avg(Angle) AS angle, ST_Centroid(ST_Collect(SHAPE)) AS SHAPE "
            "FROM N250_Stedsnavn_tekstplassering WHERE navneobjekttype IN ('fjord', 'innsjø', 'vann', 'isbre', 'fjell', 'topp', 'fjellområde', "
            "'tettsted', 'tettbebyggelse', 'by') AND length(fulltekst) > 2 GROUP BY fulltekst, navneobjekttype, stedsnummer",
}


def _folder() -> Path:
    return settings.data_dir / "n250"


def _kept() -> Path:
    return _folder() / "map.gpkg"


def there() -> bool:
    """Whether the ground can be made here: N250 is prepared, and the height model is kept."""
    return _kept().exists() and any(terrain.folder().glob("*.tif"))


def _run(*command: str) -> None:
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    if done.returncode:
        raise Unavailable(tx("the ground of the map could not be made: {0}", done.stderr.strip()[-300:]))


def prepare(source: Path) -> Path:
    """What is drawn of N250 (the zipped geodatabase as delivered), as a GeoPackage: small, and found by where it is."""
    made = _kept().with_suffix(".new.gpkg")
    made.unlink(missing_ok=True)
    inside = f"/vsizip/{source}/{source.stem}.gdb"
    for layer, sql in _LAYERS.items():
        _run("ogr2ogr", "-f", "GPKG", *(["-update"] if made.exists() else []), str(made), inside, "-dialect", "SQLite",
             "-sql", sql, "-nln", layer, "-nlt", "PROMOTE_TO_MULTI" if layer != "name" else "POINT", "-t_srs", "EPSG:3857")
    made.replace(_kept())
    return _kept()


def features(layer: str, box: tuple[float, float, float, float], coarse_m: float = 0, where: str | None = None) -> list[dict]:
    """What a layer has within a box (web mercator), as GeoJSON features in web mercator, no finer than asked for."""
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "f.json"
        _run("ogr2ogr", "-f", "GeoJSON", str(out), str(_kept()), layer, "-spat", *(str(v) for v in box),
             *(["-simplify", str(coarse_m)] if coarse_m else []), *(["-where", where] if where else []),
             "-lco", "COORDINATE_PRECISION=0")
        return [f for f in json.loads(out.read_text())["features"] if f["geometry"]]


@cache
def _model() -> Path:
    """The height model's sheets as one, listed in a file made once."""
    listed = _folder() / "heights.vrt"
    if not listed.exists():
        _run("gdalbuildvrt", "-q", str(listed), *sorted(str(p) for p in terrain.folder().glob("*.tif")))
    return listed


def picture(box: tuple[float, float, float, float], wide: int, high: int) -> Path:
    """The ground within a box (web mercator: west, south, east, north), as a JPEG of this many points, kept."""
    named = hashlib.sha256(f"{MADE}|{[round(v) for v in box]}|{wide}|{high}|{_kept().stat().st_mtime_ns}".encode()).hexdigest()[:24]
    out = _folder() / "ground" / f"{named}.jpg"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    made = out.with_suffix(".part")
    _paint(box, wide, high).save(made, "JPEG", quality=86, optimize=True)
    made.replace(out)
    return out


def _surfaces(g: dict) -> list:
    """The polygons of a geometry, each its rings. Simplified, a surface can come with bits of line beside it."""
    if g["type"] == "GeometryCollection":
        return [p for part in g["geometries"] for p in _surfaces(part)]
    return g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]] if g["type"] == "Polygon" else []


def _smoothed(z, reach: int):
    """Each point the mean of those within `reach` of it, three times over: as good as a bell curve, and quick."""
    import numpy as np

    for _ in range(3):
        for axis in (0, 1):
            wide = np.concatenate([np.repeat(z.take([0], axis), reach + 1, axis), z, np.repeat(z.take([-1], axis), reach, axis)], axis)
            total = np.cumsum(wide, axis)
            n = z.shape[axis]
            z = (total.take(range(2 * reach + 1, 2 * reach + 1 + n), axis) - total.take(range(n), axis)) / (2 * reach + 1)
    return z


def _paint(box, wide: int, high: int):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter

    west, south, east, north = box
    with tempfile.TemporaryDirectory() as folder:
        raw = Path(folder) / "h.bin"
        _run("gdalwarp", "-q", "-of", "ENVI", "-ot", "Float32", "-t_srs", "EPSG:3857", "-te", *(str(v) for v in box), "-ts", str(wide),
             str(high), "-r", "cubicspline", "-dstnodata", "0", str(_model()), str(raw))
        z = np.fromfile(raw, dtype="<f4").reshape(high, wide)
    z = np.nan_to_num(np.clip(z, 0, 2500))
    lat = math.degrees(2 * math.atan(math.exp((south + north) / 2 / 6378137)) - math.pi / 2)
    metres = (east - west) / wide * math.cos(math.radians(lat))
    # Smoothed to what the scale can carry, and lit mostly from the north-west, a little from the other sides.
    s = _smoothed(z.astype("float64"), max(1, round(75 / metres)))
    dy, dx = np.gradient(s, metres)
    steep = 2.6
    nz = 1 / np.sqrt(1 + (steep * dx) ** 2 + (steep * dy) ** 2)
    light = np.zeros_like(s)
    for turn, much in ((315, .62), (270, .16), (0, .12), (45, .10)):
        a, h = math.radians(turn), math.radians(42)
        light += much * np.clip((-steep * dx * math.sin(a) + steep * dy * math.cos(a)) * math.cos(h) * nz + math.sin(h) * nz, 0, 1)
    light = light / math.sin(math.radians(42))

    def ramp(stops):
        at = [x for x, _ in stops]
        return np.stack([np.interp(s, at, [c[i] for _, c in stops]) for i in range(3)], -1)
    ground = ramp([(0, (206, 222, 190)), (500, (216, 226, 200)), (900, (229, 228, 210)), (1300, (228, 221, 205)), (1700, (221, 213, 204)), (2300, (236, 233, 230))])

    def mask(layer: str, blur: float = 0, where=None):
        over = 2
        im = Image.new("L", (wide * over, high * over), 0)
        draw = ImageDraw.Draw(im)
        fx, fy = wide * over / (east - west), high * over / (north - south)
        for f in features(layer, box, metres * .4, where):
            for part in _surfaces(f["geometry"]):
                for i, ring in enumerate(part):          # the first is the edge, the others are holes in it
                    if len(ring) > 2:
                        draw.polygon([((x - west) * fx, (north - y) * fy) for x, y, *_ in ring], fill=0 if i else 255)
        im = im.resize((wide, high), Image.LANCZOS)
        return np.asarray(im.filter(ImageFilter.GaussianBlur(blur)) if blur else im, dtype="float32")[..., None] / 255

    def lay(under, colour, share):
        return under * (1 - share) + np.array(colour, dtype="float32") * share
    ground = lay(ground, (178, 208, 160), mask("wood", 1.5) * .55)
    ground = lay(ground, (238, 214, 132), mask("park", .8) * .5)
    ground = lay(ground, (222, 190, 168), mask("town") * .8)
    shade = np.clip(.6 + .42 * light, .5, 1.1)[..., None]
    ground = ground * shade
    ice, water = mask("ice", .6), mask("water")
    ground = lay(ground, (0, 0, 0), 0) * (1 - ice) + np.array((226, 238, 246), dtype="float32") * (.72 + .28 * np.clip(shade, .5, 1.1)) * ice
    ground = lay(ground, (166, 203, 230), water)
    edge = np.clip(water * (1 - water) * 4, 0, 1)
    ground = lay(ground, (96, 146, 188), edge * .75)
    return Image.fromarray(np.clip(ground, 0, 255).astype("uint8"), "RGB")
