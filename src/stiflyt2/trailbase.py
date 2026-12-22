"""DNT's trail base for others: the routes as they are here, every night, as a file to take in (the feature `trailbase`).

What UT.no and others are given, whatever Kartverket takes into Turrutebasen: DNT's routes of both seasons, the
stretches they run over, the places (huts, parking places) and their arrival points, and the notices to walkers in
force. Made every night as a GeoPackage, and from it as SQL that makes a schema of its own in PostGIS
(`dnt_trailbase`); the latest days are kept, with checksums. Where a bucket is set up, the days are kept there
(`trailbase/<day>/`) and only the newest day's files on the disk; an older day's are fetched from the bucket by a
link.

It is made for handing on, apart from the working database: no names of who changed what, no history, no owners
of the ground, no manual list, no e-mail addresses. A route that is not to be published and a sketch are left out;
one that nobody has said is done is in it, and says so (`checked`). Licence CC BY 4.0 (the route responsible's word,
2026-12-20), with the sources it is built on credited. What of a route lies abroad rests on OpenStreetMap, under the
ODbL: it is a layer of its own, `route_abroad`, and is not in the routes' lines.

Lines are in EPSG:25833 (UTM 33), as Turrutebasen's.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import logging
import shutil
import subprocess
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path

from stiflyt2 import filestore, seasons
from stiflyt2.domain import export, routes
from stiflyt2.features import feature
from stiflyt2.sql import rows as _rows

feature("trailbase", "download DNT's trail base every night: the routes, places, stretches and notices, as a "
        "GeoPackage and as SQL for PostGIS", "ask whoever runs Stiflyt")

VERSION = 1                 # of what the tables are and say; a change that breaks what a reader counts on is a new one
SRID = 25833
SCHEMA = "dnt_trailbase"
KEEP = 14                   # days of files kept
NAME = "dnt-trailbase"
LICENCE = "CC BY 4.0"
ATTRIBUTION = ("© Den Norske Turistforening (DNT), CC BY 4.0. Built on Kartverket's Turrutebasen, FKB-TraktorvegSti, "
               "place names and heights (CC BY 4.0), and Statens vegvesen's NVDB (NLOD).")
ABROAD_LICENCE = "ODbL 1.0: © OpenStreetMap contributors"
LAYERS = ("route", "route_abroad", "stretch", "place", "arrival_point", "notice", "about")
FILES = (f"{NAME}.gpkg", f"{NAME}.sql.gz", "about.json", "SHA256SUMS")
LARGE = (f"{NAME}.gpkg", f"{NAME}.sql.gz")       # with a bucket, only the newest day's are kept on the disk
PREFIX = "trailbase/"                           # what a day's files are called in the bucket: trailbase/<day>/<file>
log = logging.getLogger(__name__)


def _collection(features: list[dict], srid: int | None = SRID) -> dict:
    found = {"type": "FeatureCollection", "features": features}
    if srid:
        found["crs"] = {"type": "name", "properties": {"name": f"urn:ogc:def:crs:EPSG::{srid}"}}
    return found


def _routes(conn) -> list[dict]:
    """Every published route of both seasons, in use and discontinued, with what is said of it and its line in
    Norway. `checked` is whether a person has said it is done."""
    from stiflyt2.ops import winter

    found = []
    days = winter.this_winter(conn)          # when each winter route is staked and open this winter, as said here
    for season in seasons.SEASONS:
        for f in export.routes_geojson(conn, srid=SRID, season=season, sketches=False, in_norway_only=True)["features"]:
            p = f["properties"]
            p["checked"] = p.pop("checked_by_a_person")
            if season == seasons.WINTER:
                said = days.get(p["id"], {})
                p.update(winter=winter.winter_of(datetime.now(UTC).date()), staked_on=_day(said.get("staked_on")),
                         opens=_day(said.get("opens")), closes=_day(said.get("closes")))
            found.append(f)
    return found


def _day(d) -> str | None:
    return d.isoformat() if d else None


def _abroad(conn) -> list[dict]:
    """What of a route lies abroad, on OpenStreetMap's ways: a layer of its own, under the ODbL."""
    return [{"type": "Feature", "id": r["id"], "geometry": r["geometry"],
             "properties": {"route_id": r["id"], "code": r["code"], "season": r["season"], "licence": ABROAD_LICENCE}}
            for r in _rows(conn, f"""
        SELECT t.id::text, t.code, t.season,
               ST_AsGeoJSON(ST_Multi(ST_LineMerge(ST_Collect(v.geom ORDER BY l.seq))), 2)::json AS geometry
        FROM core.route t JOIN core.route_leg l ON l.route_id = t.id JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision v ON v.id = e.current_revision_id
        WHERE t.status = 'active' AND t.unpublished_why IS NULL AND t.sketch IS NULL AND {routes.abroad('v.geom')}
        GROUP BY t.id ORDER BY t.season, length(t.code), t.code""")]


def _stretches(conn) -> list[dict]:
    """Every stretch in Norway that a published route runs over: what kind of ground, marked and signed where that
    is known, who maintains it where it says so itself, and the routes on it. A stretch's id holds until it is
    divided or joined; a route's holds."""
    return [{"type": "Feature", "id": r["id"], "geometry": r.pop("geometry"), "properties": r} for r in _rows(conn, f"""
        SELECT e.id::text AS id, e.season, v.kind, v.marked, v.signed,
               array_to_string(v.maintainers, '; ') AS maintained_by,
               string_agg(DISTINCT t.code, ', ') AS routes, round(ST_Length(v.geom))::int AS length_m,
               ST_AsGeoJSON(v.geom, 2)::json AS geometry
        FROM core.edge e JOIN core.edge_revision v ON v.id = e.current_revision_id
        JOIN core.route_leg l ON l.edge_id = e.id
        JOIN core.route t ON t.id = l.route_id AND t.status = 'active' AND t.unpublished_why IS NULL AND t.sketch IS NULL
        WHERE e.status = 'active' AND NOT {routes.abroad('v.geom')}
        GROUP BY e.id, v.id ORDER BY e.id""")]


def _places(conn) -> tuple[list[dict], list[dict]]:
    """The places (huts, parking places, edges of glaciers and other places routes end at): where each is, with
    `checked` whether a person has looked; and the points where routes arrive at them."""
    places = [{"type": "Feature", "id": r["id"], "geometry": r.pop("geometry"), "properties": r} for r in _rows(conn, """
        SELECT p.id::text AS id, p.name, p.kind, p.reviewed AS checked,
               ST_AsGeoJSON(p.geom, 2)::json AS geometry
        FROM core.place p WHERE p.status = 'confirmed' ORDER BY p.name, p.id""")]
    points = [{"type": "Feature", "id": r["id"], "geometry": r.pop("geometry"), "properties": r} for r in _rows(conn, """
        SELECT n.id::text AS id, p.id::text AS place_id, p.name AS place, n.id = p.primary_node_id AS main,
               ST_AsGeoJSON(n.geom, 2)::json AS geometry
        FROM core.node n JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
        WHERE n.status = 'active' ORDER BY p.name, n.id""")]
    return places, points


def _notices(conn) -> list[dict]:
    """What walkers are told: a route closed, or a warning, in force or to come, with from and until, where it is
    (a spot, or parts of routes) and the routes it is on. Not the issues kept for the work on the routes."""
    try:
        from stiflyt2.ops import issues
    except ImportError:         # pragma: no cover - the feature is part of the tool
        return []
    found = []
    for e in issues.listing(conn):
        if not e["notice"] or not e["open"] or e["lapsed"] or e["adrift"]:
            continue
        lines = [ln for ln in e["lines"] if len(ln) > 1]
        geometry = ({"type": "MultiLineString", "coordinates": lines} if lines
                    else {"type": "Point", "coordinates": [e["lon"], e["lat"]]} if e["lon"] is not None else None)
        found.append({"type": "Feature", "id": e["id"], "geometry": geometry, "properties": {
            "id": e["id"], "kind": e["kind"], "text": e["text"], "about": e["about"], "in_force": e["active"],
            "valid_from": e["valid_from"].isoformat() if e["valid_from"] else None,
            "valid_until": e["valid_until"].isoformat() if e["valid_until"] else None,
            "routes": ", ".join(r["code"] for r in e["routes"] if r["code"])}})
    return found


def _about(made: datetime, counts: dict) -> list[dict]:
    """What the file is: one row, with no line."""
    return [{"type": "Feature", "geometry": None, "properties": {
        "name": "DNT's trail base", "version": VERSION, "made_at": made.isoformat(timespec="seconds"),
        "licence": LICENCE, "attribution": ATTRIBUTION, "route_abroad_licence": ABROAD_LICENCE, "srid": SRID,
        **{f"{layer}_count": n for layer, n in counts.items()}}}]


def _ogr(*args: str) -> None:
    done = subprocess.run(["ogr2ogr", *args], check=False, capture_output=True, text=True, timeout=1800)
    if done.returncode:
        raise RuntimeError(f"ogr2ogr {' '.join(args[:3])} failed: {done.stderr.strip()[-600:]}")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build(conn, out: Path, now: datetime | None = None) -> dict:
    """Make the day's files in `out/<day>/`: the GeoPackage, the SQL for PostGIS (gzipped), what is in them, and
    their checksums. `out/latest` is then that day; days beyond the latest KEEP are taken away."""
    made = now or datetime.now(UTC)
    day = made.date().isoformat()
    places, points = _places(conn)
    layers = {"route": _routes(conn), "route_abroad": _abroad(conn), "stretch": _stretches(conn), "place": places,
              "arrival_point": points, "notice": _notices(conn)}
    counts = {name: len(features) for name, features in layers.items()}
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as work:
        work = Path(work)
        gpkg, sql = work / f"{NAME}.gpkg", work / f"{NAME}.sql"
        for name, features in [*layers.items(), ("about", _about(made, counts))]:
            source = work / f"{name}.geojson"
            source.write_text(json.dumps(_collection(features, None if name in ("notice", "about") else SRID),
                                         ensure_ascii=False, default=str))
            kind = ["-nlt", {"about": "NONE", "place": "POINT", "arrival_point": "POINT", "notice": "GEOMETRY"}.get(name, "MULTILINESTRING")]
            srs = [] if name == "about" else ["-t_srs", f"EPSG:{SRID}"] if name == "notice" else ["-a_srs", f"EPSG:{SRID}"]
            _ogr("-f", "GPKG", *(["-update"] if gpkg.exists() else []), str(gpkg), str(source), "-nln", name,
                 "-lco", "FID=fid", "-lco", "GEOMETRY_NAME=geom", *kind, *srs)
        _ogr("-f", "PGDump", str(sql), str(gpkg), "-lco", f"SCHEMA={SCHEMA}", "-lco", "CREATE_SCHEMA=OFF",
             "-lco", "DROP_TABLE=IF_EXISTS", "-lco", "GEOMETRY_NAME=geom", "-lco", "FID=fid")
        # Loaded again the next day, it makes the tables anew: the schema is made once, by this, and kept.
        head = (f"-- DNT's trail base, {made.isoformat(timespec='seconds')}, version {VERSION}. {LICENCE}.\n"
                f"-- {ATTRIBUTION}\n-- The layer route_abroad: {ABROAD_LICENCE}.\n"
                f"CREATE SCHEMA IF NOT EXISTS {SCHEMA};\n")
        with sql.open("rb") as raw, gzip.open(work / f"{NAME}.sql.gz", "wb") as packed:
            packed.write(head.encode())
            shutil.copyfileobj(raw, packed)
        sql.unlink()
        for source in work.glob("*.geojson"):
            source.unlink()
        files = {p.name: {"bytes": p.stat().st_size, "sha256": _sha256(p)} for p in sorted(work.iterdir())}
        told = {"day": day, "made_at": made.isoformat(timespec="seconds"), "version": VERSION, "licence": LICENCE,
                "attribution": ATTRIBUTION, "schema": SCHEMA, "srid": SRID, "counts": counts, "files": files}
        (work / "about.json").write_text(json.dumps(told, ensure_ascii=False, indent=1))
        (work / "SHA256SUMS").write_text("".join(f"{f['sha256']}  {n}\n" for n, f in files.items()))
        target = out / day
        if target.exists():
            shutil.rmtree(target)
        work.rename(target)
        work.mkdir()            # for the context manager to take away
    latest = out / "latest"
    if latest.is_symlink() or latest.exists():
        latest.unlink()
    latest.symlink_to(day)
    for old in _days(out)[:-KEEP]:
        shutil.rmtree(old)
    told["bucket"] = _to_bucket(out, day)
    return told


def _days(out: Path) -> list[Path]:
    return sorted(d for d in out.iterdir() if d.is_dir() and not d.is_symlink() and _is_day(d.name))


def _to_bucket(out: Path, day: str) -> dict | None:
    """Put the day's files in the bucket, keep the newest KEEP days there, and on the disk the large files of the
    newest day only: what each day was (about.json, the checksums) stays. None where no bucket is set up. Where the
    bucket cannot be reached, everything stays on the disk, and it is said (`failed`)."""
    if filestore.bucket() is None:
        return None
    try:
        for f in sorted((out / day).iterdir()):
            filestore.put(f, f"{PREFIX}{day}/{f.name}")
        kept = sorted({n[len(PREFIX):].split("/")[0] for n in filestore.listing(PREFIX)})
        for old in kept[:-KEEP]:
            for named in filestore.listing(f"{PREFIX}{old}/"):
                filestore.remove(named)
    except filestore.Unreachable as err:
        log.warning("the trail base is not in the bucket: %s", err)
        return {"failed": str(err)}
    for d in _days(out):
        if d.name != day and d.name in kept:
            for big in LARGE:
                if (d / big).is_file():
                    (d / big).unlink()
    return {"days": len(kept[-KEEP:])}


def _is_day(name: str) -> bool:
    try:
        date.fromisoformat(name)
        return True
    except ValueError:
        return False


def available(out: Path) -> list[dict]:
    """The days there are files of, newest first, each with what is in them."""
    if not out.is_dir():
        return []
    found = []
    for d in sorted((d for d in out.iterdir() if d.is_dir() and not d.is_symlink() and _is_day(d.name)), reverse=True):
        about = d / "about.json"
        if about.is_file():
            found.append(json.loads(about.read_text()))
    return found


def day_of(out: Path, day: str) -> str | None:
    """The day `latest` is, or the day itself where it is one there are files of; None where there are none."""
    if day == "latest":
        found = available(out)
        return found[0]["day"] if found else None
    return day if _is_day(day) and (out / day / "about.json").is_file() else None


def file(out: Path, day: str, name: str) -> Path | None:
    """One of the files of a day (or of `latest`) on the disk; None where it is not there."""
    if name not in FILES or not (real := day_of(out, day)):
        return None
    path = out / real / name
    return path if path.is_file() else None


def link(out: Path, day: str, name: str) -> str | None:
    """An address in the bucket to fetch a file of a day from, where it is not on the disk; saved under the day's
    name. None where it is in no bucket."""
    if name not in FILES or not (real := day_of(out, day)):
        return None
    saved = f"{NAME}-{real}{''.join(Path(name).suffixes)}" if name in LARGE else name
    return filestore.link_to(f"{PREFIX}{real}/{name}", download_as=saved)
