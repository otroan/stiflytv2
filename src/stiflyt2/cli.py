"""Command line entry point: `stiflyt2 import ...`, `stiflyt2 sources ...`."""
from __future__ import annotations

import json
import warnings
from pathlib import Path
from typing import Annotated

import authlib.deprecate  # noqa: F401  (read before the rule below: it puts a rule of its own first when it is read)
import psycopg
import typer

from stiflyt2.config import settings
from stiflyt2.importer import core

# The library the service signs people in with says, every time it is read, that another one it uses has a
# successor. That is for whoever keeps the service (docs/TODO.md, "The libraries"), not for one who runs a command.
warnings.filterwarnings("ignore", message="The httpx module is deprecated")

app = typer.Typer(no_args_is_help=True, help="Stiflyt v2")
imp = typer.Typer(no_args_is_help=True, help="Import source datasets as immutable snapshots")
src = typer.Typer(no_args_is_help=True, help="Inspect imported sources")
idx = typer.Typer(no_args_is_help=True, help="The rebuildable search and map index")
placenames = typer.Typer(no_args_is_help=True, help="Place names (Stedsnavn)")
places = typer.Typer(no_args_is_help=True, help="Owned places: where routes start and end")
routes = typer.Typer(no_args_is_help=True, help="Route candidates from Turrutebasen")
overlay_app = typer.Typer(no_args_is_help=True, help="Everything that is yours, as a whole: copy, remove, put back")
app.add_typer(imp, name="import")
app.add_typer(src, name="sources")
app.add_typer(idx, name="index")
app.add_typer(placenames, name="placenames")
app.add_typer(places, name="places")
app.add_typer(routes, name="routes")
feedback_app = typer.Typer(help="What the tool refused, what failed, and what people say is missing")
app.add_typer(overlay_app, name="overlay")
access_app = typer.Typer(no_args_is_help=True, help="Who may use the tool, as what, and the tokens programs act with")
app.add_typer(feedback_app, name="feedback")
app.add_typer(access_app, name="access")
height_app = typer.Typer(help="How high the ground is along the routes, from Kartverket's height service")
app.add_typer(height_app, name="height")
planner_app = typer.Typer(help="The route planner's network: every way in Norway one may walk")
app.add_typer(planner_app, name="planner")
terrain_app = typer.Typer(help="How high the ground is anywhere in Norway, from Kartverket's height model at 50 m")
app.add_typer(terrain_app, name="terrain")
tracks_app = typer.Typer(help="GPX tracks walked on the routes")
app.add_typer(tracks_app, name="tracks")
basemap_app = typer.Typer(no_args_is_help=True, help="Kartverket's map kept on the server for the field page")
app.add_typer(basemap_app, name="basemap")
trailbase_app = typer.Typer(no_args_is_help=True, help="DNT's trail base for others: the nightly files")
app.add_typer(trailbase_app, name="trailbase")
areamap_app = typer.Typer(no_args_is_help=True, help="The area maps to print: the ground they are drawn on")
app.add_typer(areamap_app, name="areamap")
utno_app = typer.Typer(no_args_is_help=True, help="Route descriptions from UT.no, many at once")
app.add_typer(utno_app, name="utno")
huts_app = typer.Typer(no_args_is_help=True, help="The huts, as UT.no says them")
app.add_typer(huts_app, name="huts")
networks_app = typer.Typer(no_args_is_help=True, help="The trail networks near the towns")
app.add_typer(networks_app, name="networks")
digest_app = typer.Typer(no_args_is_help=True, help="The morning e-mail: what is new on the routes of one's areas")
app.add_typer(digest_app, name="digest")
signs_app = typer.Typer(no_args_is_help=True, help="Sign posts and what hangs on them")
app.add_typer(signs_app, name="signs")

File = Annotated[Path | None, typer.Option(help="Use a local copy of the delivery")]


def _report(r: core.Result) -> None:
    if r.reused:
        typer.echo(f"unchanged: delivery already imported as snapshot {r.snapshot_id}")
    else:
        typer.echo(f"snapshot {r.snapshot_id}")
        typer.echo(f"  rows: {json.dumps(r.counts)}")
        typer.echo(f"  diff: {json.dumps(r.diff)}")


def _run(fn, *args) -> None:
    try:
        _report(fn(*args))
    except core.ImportRejected as e:
        typer.echo(f"rejected, nothing activated: {e}", err=True)
        raise typer.Exit(1) from e


@imp.command()
def turrutebasen(file: File = None) -> None:
    """Turrutebasen, nationwide."""
    from stiflyt2.importer.adapters import turrutebasen as a
    _run(a.run, file)


@imp.command()
def stedsnavn(file: File = None) -> None:
    """Stedsnavn (SSR), nationwide."""
    from stiflyt2.importer.adapters import stedsnavn as a
    _run(a.run, file)


@imp.command()
def kulturminner(file: File = None) -> None:
    """Kulturminner (Riksantikvaren), nationwide."""
    from stiflyt2.importer.adapters import kulturminner as a
    _run(a.run, file)


@imp.command()
def authorities(
    only: Annotated[str | None, typer.Option(help="Only this one: kommuner, fylker, vern, villrein or reindrift")] = None,
) -> None:
    """Who manages the land, nationwide: the municipalities and counties (Kartverket), the protected areas and the
    wild reindeer areas (Miljødirektoratet), and where reindeer are herded (Landbruksdirektoratet)."""
    from stiflyt2.importer.adapters import admin, naturbase, reindrift

    sources = {"kommuner": admin.kommuner, "fylker": admin.fylker, "vern": naturbase.vern,
               "villrein": naturbase.villrein, "reindrift": reindrift.run}
    if only and only not in sources:
        typer.echo(f"one of: {', '.join(sources)}", err=True)
        raise typer.Exit(2)
    for key, run in sources.items():
        if only in (None, key):
            typer.echo(f"{key}:")
            _run(run)


@imp.command()
def teig(
    kommune: Annotated[str, typer.Argument(help="Municipality number, e.g. 4644")],
    file: File = None,
) -> None:
    """Property parcels (Matrikkelen Eiendomskart Teig) for one municipality."""
    from stiflyt2.importer.adapters import teig as a
    _run(a.run, kommune, file)


@imp.command()
def vegnett(
    kommune: Annotated[str, typer.Argument(help="Municipality number, e.g. 3434")],
    file: File = None,
) -> None:
    """The road network (NVDB Vegnett Pluss) for one municipality."""
    from stiflyt2.importer.adapters import vegnett as a
    _run(a.run, kommune, file)


@imp.command("fkb-wfs")
def fkb_wfs(
    name: Annotated[str, typer.Argument(help="Scope name, e.g. bre")],
    bbox: Annotated[str, typer.Argument(help="minx,miny,maxx,maxy in EPSG:25833")],
) -> None:
    """Paths and tractor roads from the open WFS, for a bounding box."""
    from stiflyt2.importer.adapters import fkb_wfs as a
    parts = tuple(int(float(v)) for v in bbox.split(","))
    if len(parts) != 4 or parts[0] >= parts[2] or parts[1] >= parts[3]:
        raise typer.BadParameter("bbox must be minx,miny,maxx,maxy")
    _run(a.run, name, parts)


@imp.command()
def osm(
    name: Annotated[str, typer.Argument(help="Scope name, e.g. jot")],
    bbox: Annotated[str, typer.Argument(help="minx,miny,maxx,maxy in EPSG:25833")],
) -> None:
    """OpenStreetMap paths, tracks and roads for a bounding box (ODbL: to look at, not to copy from)."""
    from stiflyt2.importer.adapters import osm as a
    parts = tuple(int(float(v)) for v in bbox.split(","))
    if len(parts) != 4 or parts[0] >= parts[2] or parts[1] >= parts[3]:
        raise typer.BadParameter("bbox must be minx,miny,maxx,maxy")
    _run(a.run, name, parts)


@imp.command()
def area(
    prefix: Annotated[str, typer.Argument(help="Area prefix, e.g. ron")],
    everything: Annotated[bool, typer.Option("--all", help="Fetch again what is already there too")] = False,
) -> None:
    """The map data an area needs: mapped paths, roads and properties for its municipalities, and OpenStreetMap.

    The area is where Turrutebasen's routes with that prefix lie, with 2 km to
    spare: one box, or several (area-1, area-2, ...) where its routes lie apart.
    What is already fetched for it is left alone unless --all is given.
    """
    import fcntl

    from stiflyt2.domain import mapdata
    from stiflyt2.importer.adapters import fkb_wfs, teig, vegnett
    from stiflyt2.importer.adapters import osm as osm_adapter
    from stiflyt2.index import build as index

    # Not while the nightly refresh runs: both fetch Geofabrik's extract to the same file (deploy/refresh-nightly.sh
    # holds the same lock).
    held = (settings.data_dir.parent / "log" / "refresh.lock")
    held.parent.mkdir(parents=True, exist_ok=True)
    lock = held.open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        typer.echo("the nightly refresh is running: try again when it is done", err=True)
        raise typer.Exit(1) from None

    with psycopg.connect(settings.import_dsn) as conn:
        parts, have = mapdata.boxes(conn, prefix), mapdata.status(conn, prefix)
        named = [(prefix.lower(), parts[0])] if len(parts) == 1 else [
            (f"{prefix.lower()}-{n}", b) for n, b in enumerate(parts, 1)]
        need = {kind: [(name, b) for name, b in named
                       if everything or mapdata.covered(conn, prefix, b, table) < 0.999]
                for kind, table in (("paths", "path_box"), ("osm", "osm_box"))}
    if not parts:
        raise typer.BadParameter(f"Turrutebasen has no routes with the prefix {prefix}")
    typer.echo(f"{prefix}: {len(parts)} {'box' if len(parts) == 1 else 'boxes'} "
               f"({sum((b[2] - b[0]) * (b[3] - b[1]) for b in parts) / 1e6:.0f} km²), "
               f"{len(have['roads']['municipalities'])} municipalities")
    refused = 0

    def fetch(what: str, fn, *args) -> None:
        nonlocal refused
        typer.echo(what)
        try:
            _run(fn, *args)
        except typer.Exit:      # one source refused is no reason to leave the others unfetched
            refused += 1

    for name, b in need["paths"]:
        fetch(f"mapped paths ({name}):", fkb_wfs.run, name, b)
    for m in have["roads"]["municipalities"]:
        if everything or not m["loaded"]:
            fetch(f"roads for {m['name']} ({m['no']}):", vegnett.run, m["no"])
    for m in have["properties"]["municipalities"]:
        if everything or not m["loaded"]:
            fetch(f"property map for {m['name']} ({m['no']}):", teig.run, m["no"])
    for name, b in need["osm"]:
        fetch(f"OpenStreetMap ({name}):", osm_adapter.run, name, b)
    for b in index.build():
        typer.echo(f"index: rebuilt {b.source} in {b.seconds:.0f} s")
    if refused:
        raise typer.Exit(1)


@app.command()
def refresh(
    source: Annotated[str | None, typer.Option(help="Only this source")] = None,
) -> None:
    """Check every imported source and scope for a new delivery, and import what changed.

    Afterwards the original files of all but the newest snapshots are removed
    (STIFLYT2_KEEP_ARTIFACTS, default 14 per source and scope; 0 keeps all).
    """
    from stiflyt2.importer import refresh as r

    checks = r.run(source)
    for c in checks:
        snap = c.snapshot_id[:8] if c.snapshot_id else ""
        typer.echo(f"{c.source_key:<14} {c.scope:<14} {c.outcome:<10} {snap}  {c.detail}")
    pruned = r.prune(settings.keep_artifacts, source)
    if pruned:
        typer.echo(f"removed the original files of {pruned} older snapshots")
    _build_index()
    if any(c.outcome in ("rejected", "unreached", "error") for c in checks):
        raise typer.Exit(1)


files_app = typer.Typer(no_args_is_help=True, help="The files people add (photos, GPX tracks): on this disk, and "
                                                   "in the bucket where one is set up (the settings s3_*)")
app.add_typer(files_app, name="files")


def _size(n: int) -> str:
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB" if n >= 1e6 else f"{n / 1e3:.0f} kB"


def _kept_files() -> list[Path]:
    """The files of every photo, track and book that the database says is kept."""
    from stiflyt2.ops import books, photos, tracks

    with psycopg.connect(settings.api_dsn) as conn:
        return photos.files(conn) + tracks.files(conn) + books.files(conn)


def _bucket_or_exit():
    from stiflyt2 import filestore

    if filestore.bucket() is None:
        typer.echo("no bucket is set up (STIFLYT2_S3_ENDPOINT, STIFLYT2_S3_BUCKET and its key): the files are on this disk only")
        raise typer.Exit(0)
    return filestore


@files_app.command("status")
def files_status() -> None:
    """How much is on this disk and in the bucket, by what it is, and what waits to be pushed."""
    from stiflyt2 import filestore

    try:
        found = filestore.status()
    except filestore.Unreachable as err:
        typer.echo(str(err), err=True)
        raise typer.Exit(1) from err
    typer.echo(f"bucket: {found['bucket'] or 'none set up'}")
    for what in sorted(set(found["disk"]) | set(found["in_bucket"] or {})):
        disk, there = found["disk"].get(what, {"files": 0, "bytes": 0}), (found["in_bucket"] or {}).get(what)
        typer.echo(f"  {what:<18} on disk {disk['files']:>6} files {_size(disk['bytes']):>8}"
                   + (f"   in the bucket {there['files']:>6} files {_size(there['bytes']):>8}" if there else ""))
    if found["bucket"]:
        typer.echo(f"{len(found['waiting'])} files on disk are not in the bucket yet" if found["waiting"] else "everything on disk is in the bucket")


@files_app.command("try")
def files_try() -> None:
    """Try the bucket as it is set up: put a small file there, fetch it by a link, see that it is private, and take
    it away again. Run this once when the bucket and its key have been put in .env."""
    from stiflyt2 import filestore

    try:
        for said in filestore.try_out():
            typer.echo(said)
    except filestore.Unreachable as err:
        typer.echo(str(err), err=True)
        raise typer.Exit(1) from err
    typer.echo("the bucket works")


@files_app.command("push")
def files_push() -> None:
    """Put in the bucket every file on this disk that it lacks, then take off the disk what need not be on it."""
    filestore = _bucket_or_exit()
    try:
        told = filestore.push()
    except filestore.Unreachable as err:
        typer.echo(str(err), err=True)
        raise typer.Exit(1) from err
    typer.echo(f"pushed {told['pushed']} files ({_size(told['bytes'])}); off the disk: {told['moved']} originals "
               f"({_size(told['moved_bytes'])}), {told['dropped']} copies to show ({_size(told['dropped_bytes'])})")
    for failed in told["failed"]:
        typer.echo(failed, err=True)
    if told["failed"]:
        raise typer.Exit(1)


@files_app.command("check")
def files_check() -> None:
    """Whether every photo and track the database says is kept has its files: in the bucket, or with no bucket on
    this disk. Exits 1 where one is in neither, or waits to be pushed."""
    from stiflyt2 import filestore

    try:
        found = filestore.check(_kept_files())
    except filestore.Unreachable as err:
        typer.echo(str(err), err=True)
        raise typer.Exit(1) from err
    where = "in the bucket" if found["bucket"] else "on this disk (no bucket is set up)"
    typer.echo(f"{found['kept']} of {found['expected']} files are {where}")
    for name, what in (("waiting", "on disk and not in the bucket yet"), ("lost", "NEITHER on disk NOR in the bucket")):
        if found[name]:
            typer.echo(f"{len(found[name])} are {what}: {', '.join(found[name][:5])}{' …' if len(found[name]) > 5 else ''}", err=True)
    if found["waiting"] or found["lost"]:
        raise typer.Exit(1)


@files_app.command("nightly")
def files_nightly(backups: Annotated[Path, typer.Option(help="Where the nightly copies of the database are")] = Path("var/backup")) -> None:
    """What is done every night where a bucket is set up: push what the bucket lacks, tidy the disk, put the newest
    copies of the database there too, and check that every photo and track that is kept is in the bucket. Exits 1
    where something is not as it should be."""
    filestore = _bucket_or_exit()
    wrong = []
    try:
        told = filestore.push()
        typer.echo(f"pushed {told['pushed']} files ({_size(told['bytes'])}); off the disk: {told['moved']} originals, "
                   f"{told['dropped']} copies to show")
        wrong += told["failed"]
        for kind in ("overlay", "tool"):
            for newest in sorted(backups.glob(f"{kind}-*.dump"))[-1:]:
                copied = filestore.backup(newest)
                typer.echo(f"copy {copied['copied']} ({_size(copied['bytes'])}) is in the bucket")
        found = filestore.check(_kept_files())
        typer.echo(f"{found['kept']} of {found['expected']} files of photos and tracks are in the bucket")
        if found["waiting"]:
            wrong.append(f"{len(found['waiting'])} files are on disk and not in the bucket yet, first {found['waiting'][0]}")
        if found["lost"]:
            wrong.append(f"{len(found['lost'])} files are neither on disk nor in the bucket, first {found['lost'][0]}")
    except filestore.Unreachable as err:
        wrong.append(str(err))
    for w in wrong:
        typer.echo(w, err=True)
    if wrong:
        raise typer.Exit(1)


@files_app.command("fetch-copies")
def files_fetch_copies(to: Annotated[Path, typer.Option(help="Where to put them")],
                       day: Annotated[bool, typer.Option("--day", help="The newest copies of the day, not the night's")] = False) -> None:
    """Fetch the newest copy of what is yours and of what is kept beside it from the bucket: for putting back, or a
    drill of it on a database of its own. Says where they are."""
    filestore = _bucket_or_exit()
    prefix = f"{filestore.BACKUPS}{'day/' if day else ''}"
    to.mkdir(parents=True, exist_ok=True)
    s3 = filestore.bucket()
    for kind in ("overlay", "tool"):
        newest = sorted(n for n in filestore.listing(f"{prefix}{kind}-") if "/" not in n[len(prefix):])[-1:]
        if not newest:
            typer.echo(f"the bucket has no {kind} copy under {prefix}", err=True)
            raise typer.Exit(1)
        target = to / newest[0].rsplit("/", 1)[-1]
        s3.download_file(settings.s3_bucket, filestore._key(newest[0]), str(target))
        typer.echo(str(target))


DAY_COPIES = 8          # copies of the day kept in the bucket: a day's worth, one every three hours


@files_app.command("copy-now")
def files_copy_now(to: Annotated[Path, typer.Option(help="Where the copies of the day are kept on the disk")] = Path("var/backup/day")) -> None:
    """A copy of what is yours, and of what is kept beside it, now: between the nightly copies, so that a day's work
    is not lost with the disk (from cron every three hours). The newest two stay on the disk, the newest eight in the
    bucket (backups/day/). Exits 1, and says so with the feedback, where the copy or the bucket failed."""
    from stiflyt2 import feedback, filestore, overlay

    try:
        made = [overlay.backup(to), overlay.backup_beside(to)]
        overlay.prune(to, 2)
        if filestore.bucket() is not None:
            for file in made:
                copied = filestore.backup(file, DAY_COPIES, f"{filestore.BACKUPS}day/")
                typer.echo(f"copy {copied['copied']} ({_size(copied['bytes'])}) is in the bucket")
        else:
            typer.echo(f"copies written to {to}; no bucket is set up")
    except (overlay.Failed, filestore.Unreachable) as err:
        typer.echo(str(err), err=True)
        with psycopg.connect(settings.api_dsn, autocommit=True) as conn:
            feedback.record(conn, "failed", "job", "copy of the day", str(err)[-500:])
        raise typer.Exit(1) from err


@app.command("health")
def health_now(
    alert: Annotated[bool, typer.Option(help="Also send it, where a way to send is set up (STIFLYT2_ALERT_*); "
                                              "the same at most once in 20 hours")] = False,
    trial: Annotated[bool, typer.Option("--trial", help="Send a trial by the ways set up, and nothing else")] = False,
) -> None:
    """What the page warns of now: a nightly check or copy that did not run or went wrong.

    Run after the nightly jobs with --alert, so that it is known without opening the page.
    """
    from stiflyt2 import feedback, health

    if trial:
        ways = health.send("A trial of the warnings. When a nightly job of Stiflyt v2 fails or does not run, "
                           "it is told here." + (f"\n\n{settings.public_url}" if settings.public_url else ""),
                           "Stiflyt v2: a trial of the warnings")
        typer.echo(f"sent to {', '.join(ways)}" if ways else
                   "no way to send is set up (STIFLYT2_ALERT_TO with STIFLYT2_SMTP_HOST, or STIFLYT2_ALERT_URL)")
        return

    with psycopg.connect(settings.api_dsn) as conn:
        warnings = health.status(conn, Path("var/backup"))["warnings"]
    for w in warnings:
        typer.echo(w)
    if not warnings:
        typer.echo("nothing to warn of")
    if alert:
        try:
            typer.echo(health.alert(warnings, Path("var/run/alerted.json")))
        except Exception as e:  # said in the page instead
            typer.echo(f"could not send: {type(e).__name__}: {e}", err=True)
            with psycopg.connect(settings.api_dsn, autocommit=True) as conn:
                feedback.record(conn, "failed", "job", "nightly alert", f"could not send: {type(e).__name__}: {e}")
            raise typer.Exit(1) from e


def _build_index(*, force: bool = False, source: str | None = None) -> None:
    from stiflyt2.index import build

    for b in build.build(force=force, only=source):
        typer.echo(f"index: rebuilt {b.source} in {b.seconds:.0f} s  {json.dumps(b.rows)}")


@idx.command("build")
def index_build(
    force: Annotated[bool, typer.Option(help="Rebuild even what is current")] = False,
    source: Annotated[str | None, typer.Option(help="Only this source")] = None,
) -> None:
    """Rebuild the index tables of every source whose active snapshot has changed."""
    _build_index(force=force, source=source)


@idx.command("status")
def index_status() -> None:
    """Per source: whether its index tables match the active snapshot."""
    from stiflyt2.index import build

    for source, state, built_at, seconds, rows in build.status():
        took = f"{seconds:.0f} s" if seconds is not None else ""
        typer.echo(f"{source:<14} {state:<13} {built_at or ''!s:<20} {took:<6} {json.dumps(rows)}")


@places.command("make")
def places_make(
    area: Annotated[str | None, typer.Option(help="Only where routes of this area end, e.g. jot")] = None,
) -> None:
    """Make a place of every proposed hut and parking place that is not one yet.

    The places are marked as not reviewed and follow their proposals until a
    person reviews or changes them. Runs as the API role, like every change to
    owned data.
    """
    from stiflyt2.domain import places as domain

    with psycopg.connect(settings.api_dsn) as conn:
        done = domain.make_default(conn, area)
    typer.echo(", ".join(f"{n} {what}" for what, n in done.items() if n) or "nothing to do")


@placenames.command("search")
def places_search(
    text: str,
    near: Annotated[str | None, typer.Option(help="east,north in EPSG:25833")] = None,
    limit: int = 15,
) -> None:
    """Find places by name. Misspellings and historical spellings are found too."""
    from stiflyt2.index import query

    point = tuple(float(v) for v in near.split(",")) if near else None
    with psycopg.connect(settings.import_dsn) as conn:
        found = query.search_places(conn, text, limit=limit, near=point)
    for r in found:
        where = ", ".join(v for v in (r["municipality"], r["county"]) if v)
        far = f"  {r['distance_m'] / 1000:.1f} km" if r["distance_m"] is not None else ""
        typer.echo(f"{r['name']:<32} {r['type'] or '':<18} {where:<34} "
                   f"{r['east']:.0f},{r['north']:.0f}{far}")


@routes.command("make")
def routes_make(area: Annotated[str, typer.Argument(help="Area prefix, e.g. jot")]) -> None:
    """Make every clean route candidate of an area yours: one connected line with two ends.

    They are marked as not reviewed. Candidates in pieces or with extra ends
    are left for a person.
    """
    from stiflyt2.domain import routes as domain

    with psycopg.connect(settings.api_dsn) as conn:
        done = domain.make_default(conn, area)
    typer.echo(", ".join(f"{n} {what}" for what, n in done.items() if n) or "nothing to do")


@app.command("report")
def area_report(
    area: Annotated[str | None, typer.Argument(help="Area prefix, e.g. jot. Left out: every area side by side")] = None,
    maintainer: Annotated[str | None, typer.Option(
        help="With no area: only the ground this maintainer looks after, e.g. 'DNT | DNT Oslo og omegn'")] = None,
    as_json: Annotated[bool, typer.Option("--json", help="As JSON")] = False,
    season: Annotated[str, typer.Option(help="summer, or winter: DNT's winter routes")] = "summer",
) -> None:
    """Where an area stands: routes, lengths, maintainers, the network, and what is left to do.

    Without an area: every area side by side, with the kilometres of ground
    its routes cover and how much of that is marked, shared stretches counted
    once. For Turrutebasen as it is, and for what is yours.
    """
    import json

    from stiflyt2.domain import report

    with psycopg.connect(settings.api_dsn) as conn:
        if area is None:
            found = report.areas(conn, maintainer, season=season)
            typer.echo(json.dumps(found, ensure_ascii=False, indent=1) if as_json else report.areas_as_text(found))
            return
        found = report.report(conn, area, season=season)
    typer.echo(json.dumps(found, ensure_ascii=False, indent=1, default=str) if as_json else report.as_text(found))


Backups = Annotated[Path, typer.Option("--to", help="Where copies of the overlay are kept")]
Named = Annotated[str, typer.Option("--database", help="The name of the database, to say that this one is meant")]


def _overlay(what: str, named: str, sure: bool, beside: bool = False) -> None:
    """Say what is about to be replaced, and go on only when the database is named and it is confirmed."""
    from stiflyt2 import overlay

    whole = "what is kept beside the overlay" if beside else "the overlay"
    if named != overlay.database():
        raise typer.BadParameter(f"this would {what} {whole} of the database {overlay.database()}: "
                                 f"name it with --database to go on")
    holds = overlay.holds(beside)
    typer.echo(f"{whole.capitalize()} of {named} holds " + ", ".join(f"{n} {name}" for name, n in holds.items()) + ".")
    if not sure:
        typer.confirm(f"A copy is written first. {what.capitalize()} it?", abort=True)


@overlay_app.command("backup")
def overlay_backup(
    to: Backups = Path("var/backup"),
    keep: Annotated[int, typer.Option(help="Keep this many of the newest copies and remove older ones. 0 keeps all")] = 0,
) -> None:
    """Write a copy of everything that is yours (places, routes, the history) to a file.

    And beside it, a copy of who may use the tool and of the feedback kept.
    """
    from stiflyt2 import overlay

    try:
        typer.echo(f"copy written to {overlay.backup(to)}")
        typer.echo(f"and of who uses the tool and the feedback, to {overlay.backup_beside(to)}")
        gone = overlay.prune(to, keep)
        if gone:
            typer.echo(f"{len(gone)} older copies removed")
    except overlay.Failed as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e


@overlay_app.command("reset")
def overlay_reset(database: Named, to: Backups = Path("var/backup"),
                  yes: Annotated[bool, typer.Option("--yes", help="Do not ask")] = False) -> None:
    """Remove everything that is yours and start from nothing. The imported sources are left as they are.

    A copy is written first; `overlay restore` puts it back. Afterwards the
    places and routes of an area are made again with `places make` and
    `routes make`.
    """
    from stiflyt2 import overlay

    _overlay("remove", database, yes)
    try:
        kept = overlay.reset(to)
    except overlay.Failed as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    typer.echo(f"the overlay is empty. What was there is kept in {kept}")
    typer.echo("restart the viewer: deploy/viewer.sh restart")


@overlay_app.command("restore")
def overlay_restore(file: Path, database: Named, to: Backups = Path("var/backup"),
                    yes: Annotated[bool, typer.Option("--yes", help="Do not ask")] = False) -> None:
    """Put a copy back, in place of what is there now: of the overlay, or of what is kept beside it.

    Which it is, the file says: an `overlay-…` copy (overlay.dump off the server) is places, routes and their
    history; a `tool-…` copy (tool.dump) is who may use the tool, the feedback, and operations (signs,
    issues, reports, photos as records). Put back both copies of the same night: operations hang on the
    routes by their ids.
    """
    from stiflyt2 import overlay

    try:
        beside = overlay.kind_of(file) == "tool"
    except overlay.Failed as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    _overlay("replace", database, yes, beside)
    try:
        if beside:
            kept, empty = overlay.restore_beside(file, to)
        else:
            kept, empty = overlay.restore(file, to), []
    except overlay.Failed as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    holds = overlay.holds(beside)
    typer.echo(f"put back from {file}: " + ", ".join(f"{n} {name}" for name, n in holds.items()))
    if empty:
        typer.echo(f"the copy has nothing of {', '.join(empty)}: left empty")
    typer.echo(f"what was there before is kept in {kept}")
    typer.echo("restart the viewer: deploy/viewer.sh restart")


def _when(at) -> str:
    return f"{at.astimezone():%Y-%m-%d %H:%M}"


@feedback_app.callback(invoke_without_command=True)
def feedback_list(
    ctx: typer.Context,
    everything: Annotated[bool, typer.Option("--all", help="Also what has been looked at")] = False,
) -> None:
    """What has come in and nobody has looked at yet: a person's words first, then by how often.

    Entries that say the same, numbers and ids aside, are one line, named by
    the number of the latest. `feedback show N` gives them in full.
    """
    if ctx.invoked_subcommand:
        return
    from stiflyt2 import feedback

    with psycopg.connect(settings.api_dsn) as conn:
        groups, undone = feedback.grouped(conn, everything), feedback.taken_back(conn)
    kind = None
    for g in groups:
        if g["kind"] != kind:
            kind = g["kind"]
            typer.echo(f"\n{kind}")
        about = ", ".join(f"{a['called'] or a['type']}" + (f" ×{a['times']}" if a["times"] > 1 else "")
                          for a in g["about"][:6])
        state = f"  fixed in {g['fixed_in']}" if g["fixed_in"] else "" if g["unseen"] else "  seen"
        people = f"{g['people']} people, " if g["people"] > 1 else ""
        typer.echo(f"  #{g['id']:<5} ×{g['times']:<3} {people}latest {_when(g['latest'])}  "
                   f"{'/'.join(g['through'])}  {g['what']}{state}")
        typer.echo(f"         {g['message']}" + (f"   [{about}]" if about else ""))
    if not groups:
        typer.echo("nothing has come in" if everything else "nothing new has come in")
    if undone:
        typer.echo(f"\ntaken back within {feedback.SOON_S // 60} minutes, the last 14 days")
        for u in undone:
            typer.echo(f"  {_when(u['at'])}  {u['who'] or '?'}: {u['what']}  (after {u['after_s']} s)")


@feedback_app.command("show")
def feedback_show(number: Annotated[int, typer.Argument(help="The number of an entry")]) -> None:
    """Every entry that says the same as this one, with what was asked."""
    from stiflyt2 import feedback

    with psycopg.connect(settings.api_dsn) as conn:
        try:
            found = feedback.entries(conn, number)
        except feedback.NotFound as e:
            typer.echo(str(e), err=True)
            raise typer.Exit(1) from e
    for e in found:
        about = f"  {e['about_type']} {e['about'] or ''} {e['about_id']}" if e["about_id"] else ""
        state = f"  fixed in {e['fixed_in']}" if e["fixed_in"] else "  seen" if e["seen_at"] else ""
        typer.echo(f"#{e['id']}  {_when(e['at'])}  {e['kind']}  {e['who'] or '?'} through {e['through']}  "
                   f"{e['what']}" + (f" -> {e['status']}" if e["status"] else "") + state)
        typer.echo(f"  {e['message']}{about}")
        if e["arguments"]:
            typer.echo(f"  asked with: {json.dumps(e['arguments'], ensure_ascii=False)}")
        if e["trace"]:
            typer.echo("  " + e["trace"].rstrip().replace("\n", "\n  "))


def _marked(number: int, commit: str | None) -> None:
    from stiflyt2 import feedback

    with psycopg.connect(settings.api_dsn) as conn:
        try:
            n = feedback.mark(conn, number, commit)
        except feedback.NotFound as e:
            typer.echo(str(e), err=True)
            raise typer.Exit(1) from e
    typer.echo(f"{n} marked" if n else "they were marked already")


@feedback_app.command("failed")
def feedback_failed(what: Annotated[str, typer.Argument(help="The job, e.g. 'nightly backup'")],
                    message: Annotated[str, typer.Argument(help="What went wrong")]) -> None:
    """Keep a note that a job failed, for whoever looks after the tool. Called by the nightly scripts."""
    from stiflyt2 import feedback

    with psycopg.connect(settings.api_dsn) as conn:
        number = feedback.record(conn, "failed", "job", what, message)
    typer.echo(f"kept as #{number}")


@feedback_app.command("seen")
def feedback_seen(number: Annotated[int, typer.Argument(help="The number of an entry")]) -> None:
    """Say that an entry, and every one that says the same, has been looked at."""
    _marked(number, None)


@feedback_app.command("fixed")
def feedback_fixed(number: Annotated[int, typer.Argument(help="The number of an entry")],
                   commit: Annotated[str, typer.Argument(help="The commit that put it right")]) -> None:
    """Say that what an entry tells of has been put right, and in what commit."""
    _marked(number, commit)


def _as_owner():
    """A connection as the database's owner: who is listed is not for the service itself to change."""
    import os

    from stiflyt2 import overlay

    conn = psycopg.connect(dbname=overlay.database())
    conn.execute(f"SET ROLE {overlay.OWNER}")
    conn.execute("SELECT set_config('application_name', %s, false)", (f"stiflyt2 access ({os.environ.get('USER', '?')})",))
    return conn


def _access(what) -> None:
    from stiflyt2 import access

    try:
        with _as_owner() as conn:
            what(conn)
    except access.Refused as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e


@access_app.command("list")
def access_list() -> None:
    """Everybody who may use the tool: their role, when they were last here, and their tokens."""
    from stiflyt2 import access

    def show(conn) -> None:
        from stiflyt2 import oauth

        found, connected = access.people(conn), oauth.connections(conn)
        for p in found:
            last = f"last here {_when(p['last_seen_at'])}" if p["last_seen_at"] else "not been here yet"
            own = "".join(f" {'+' if f['given'] else '-'}{f['feature']}" for f in p["own"])
            typer.echo(f"{p['name']:<24} {p['role'] + own:<16} {p['email']:<34} {last}")
            if p["may_areas"] or p["may_maintainers"]:
                typer.echo("    may change only the routes" + (f" in {', '.join(p['may_areas'])}" if p["may_areas"] else "")
                           + (f" maintained by {'; '.join(p['may_maintainers'])}" if p["may_maintainers"] else ""))
            for t in p["tokens"]:
                typer.echo(f"    token {t['id']} ({t['through']}): {t['label']}"
                           + (f", last used {t['last_used_at'][:16].replace('T', ' ')}" if t["last_used_at"] else ", not used yet"))
            # The assistants the person has let in by signing in: withdrawn with `access disconnect`.
            for g in (g for g in connected if g["email"] == p["email"]):
                typer.echo(f"    connection {g['id']}: {g['client_name']}{' (practice)' if g['resource'] != '/mcp' else ''}, "
                           f"since {g['created_at']:%Y-%m-%d}"
                           + (f", last used {g['last_used_at']:%Y-%m-%d %H:%M}" if g["last_used_at"] else ", not used yet"))
        if not found:
            typer.echo("nobody is listed")

    _access(show)


@access_app.command("add")
def access_add(
    email: Annotated[str, typer.Argument(help="The address the person signs in to Google with")],
    name: Annotated[str, typer.Argument(help="The name their changes are recorded under")],
    role: Annotated[str, typer.Option(help="reader looks; operations changes signs and work, not routes; editor, the route responsible, changes both; or a role of your own making (`access roles`)")] = "reader",
) -> None:
    """List a person, or change the name or role of one who is listed."""
    import os

    from stiflyt2 import access

    _access(lambda conn: access.add(conn, email, name, role, os.environ.get("USER", "?")))
    typer.echo(f"{name} <{email.strip().lower()}> may sign in, as {role}")


@access_app.command("roles")
def access_roles() -> None:
    """The roles there are: what each is a bundle of, and how many people hold it."""
    from stiflyt2 import access

    def show(conn) -> None:
        for r in access.roles(conn):
            typer.echo(f"{r['name']:<16} {', '.join(r['features']) or 'looks only':<32} {r['people']} "
                       f"{'person' if r['people'] == 1 else 'people'}" + (f"   {r['about']}" if r["about"] else ""))

    _access(show)


@access_app.command("role")
def access_role(
    name: Annotated[str, typer.Argument(help="The role: one there is, to change it, or a new name")],
    features: Annotated[str, typer.Option(help="What it is a bundle of, with commas between: see `access features`. Empty: looks only")] = "",
    about: Annotated[str | None, typer.Option(help="What the role is for, in a sentence")] = None,
    drop: Annotated[bool, typer.Option("--drop", help="Take the role away. Nobody may hold it")] = False,
) -> None:
    """Make a role, change what a role is a bundle of, or take one away. Those who hold it follow within half a minute."""
    from stiflyt2 import access

    if drop:
        _access(lambda conn: access.drop_role(conn, name))
        typer.echo(f"the role {name} is gone")
        return
    wanted = [f.strip() for f in features.split(",") if f.strip()]
    _access(lambda conn: access.set_role(conn, name, wanted, about))
    typer.echo(f"{name}: {', '.join(sorted(wanted)) or 'looks only'}")


@access_app.command("features")
def access_features() -> None:
    """Every feature: how it stands, which roles have it, and who is given or denied it by name."""
    from stiflyt2 import access

    def show(conn) -> None:
        for f in access.features(conn):
            typer.echo(f"{f['key']:<12} {f['state']:<6} to {f['title']}")
            typer.echo(f"    roles: {', '.join(f['roles']) or 'none'}"
                       + (f"; given to {', '.join(f['given'])}" if f["given"] else "")
                       + (f"; denied {', '.join(f['denied'])}" if f["denied"] else ""))

    _access(show)


@access_app.command("feature")
def access_feature(
    key: Annotated[str, typer.Argument(help="The feature, from `access features`")],
    state: Annotated[str, typer.Argument(help="off: for nobody. given: for those whose role or own list has it. all: for everybody who is let in")],
) -> None:
    """Say how a feature stands as a whole."""
    import os

    from stiflyt2 import access

    _access(lambda conn: access.set_state(conn, key, state, os.environ.get("USER", "?")))
    typer.echo(f"{key} is {state}")


@access_app.command("limit")
def access_limit(
    email: str,
    areas: Annotated[str | None, typer.Option(help="The areas, by their letters with commas between: bre,jot")] = None,
    maintainer: Annotated[list[str] | None, typer.Option(help="An association, as routes name it ('DNT | DNT Oslo og "
                                                                 "omegn'): only its routes. Given more than once, any of them")] = None,
    none: Annotated[bool, typer.Option("--none", help="Take the limit away: the person may change everything")] = False,
) -> None:
    """Limit what one person may change to some areas, to the routes of some associations, or both. Looking is not
    limited. Each change they make is checked as it is kept; one that reaches anything else is refused."""
    from stiflyt2 import access

    if none == bool(areas or maintainer):
        typer.echo("give --areas, --maintainer or both; or --none", err=True)
        raise typer.Exit(2)
    unnamed: list[str] = []
    _access(lambda conn: unnamed.extend(access.limit(conn, email, areas.split(",") if areas else None, maintainer or None)))
    typer.echo(f"{email} may change everything" if none else
               f"{email} may change only the routes" + (f" in {areas}" if areas else "")
               + (f" maintained by {'; '.join(maintainer)}" if maintainer else ""))
    for m in unnamed:
        typer.echo(f"no route names {m} yet, however it is spelt: see `stiflyt2 access associations`", err=True)


@access_app.command("associations")
def access_associations() -> None:
    """The associations the routes name as maintaining them, each however the routes spell it: its routes by area,
    and who may change only its routes. Last, the routes that name nobody, which are anybody's in their area."""
    from stiflyt2 import access

    def show(conn) -> None:
        for a in access.associations(conn):
            total = sum(a["areas"].values())
            where = ", ".join(f"{k} {n}" for k, n in a["areas"].items())
            typer.echo(f"{a['association'] or 'Naming nobody'}: {total} {'route' if total == 1 else 'routes'} ({where})")
            if len(a["spellings"]) > 1:
                typer.echo("    spelt " + ", ".join(f"\"{s['name']}\" ({s['routes']})" for s in a["spellings"]))
            for p in a["people"]:
                typer.echo(f"    may change only its routes: {p['name']}" + (f" (in {', '.join(p['areas'])})" if p["areas"] else ""))

    _access(show)


@access_app.command("give")
def access_give(email: str, feature: str) -> None:
    """Give one person a feature, whatever their role says."""
    import os

    from stiflyt2 import access

    _access(lambda conn: access.grant(conn, email, feature, True, os.environ.get("USER", "?")))
    typer.echo(f"{email} has {feature}")


@access_app.command("deny")
def access_deny(email: str, feature: str) -> None:
    """Deny one person a feature, though their role has it."""
    import os

    from stiflyt2 import access

    _access(lambda conn: access.grant(conn, email, feature, False, os.environ.get("USER", "?")))
    typer.echo(f"{email} does not have {feature}")


@access_app.command("as-role")
def access_as_role(email: str, feature: str) -> None:
    """Leave a feature to the person's role again: neither given nor denied by name."""
    from stiflyt2 import access

    _access(lambda conn: access.grant(conn, email, feature, None, "?"))
    typer.echo(f"{feature} follows the role of {email} again")


@access_app.command("why")
def access_why(email: str) -> None:
    """For one person: every feature, whether they have it, and what decided that."""
    from stiflyt2 import access

    def show(conn) -> None:
        for f in access.why(conn, email):
            typer.echo(f"{'has ' if f['has'] else 'lacks'} {f['feature']:<12} {f['because']}")

    _access(show)


@access_app.command("remove")
def access_remove(email: str) -> None:
    """Take a person off the list. They are shut out within half a minute; what they changed stays."""
    from stiflyt2 import access

    _access(lambda conn: access.remove(conn, email))
    typer.echo(f"{email} is off the list")


@access_app.command("token")
def access_token(
    email: Annotated[str, typer.Argument(help="The person the token acts as")],
    label: Annotated[str, typer.Argument(help="What it is for, e.g. 'Claude Code on the laptop'")],
    through: Annotated[str, typer.Option(help="mcp for an assistant, api for a script")] = "mcp",
) -> None:
    """Make a token a program acts as a person with. It is shown once: keep it where the program reads it."""
    from stiflyt2 import access

    made = []
    _access(lambda conn: made.append(access.new_token(conn, email, through, label)))
    typer.echo(made[0])


@access_app.command("revoke")
def access_revoke(token: Annotated[int, typer.Argument(help="The number of the token, from `access list`")]) -> None:
    """Withdraw a token."""
    from stiflyt2 import access

    _access(lambda conn: access.revoke(conn, token))
    typer.echo(f"token {token} is withdrawn")


@access_app.command("disconnect")
def access_disconnect(connection: Annotated[int, typer.Argument(help="The number of the connection, from `access list`")]) -> None:
    """Withdraw an assistant that a person has let in by signing in. The person can let it in again."""
    from stiflyt2 import oauth

    _access(lambda conn: oauth.disconnect(conn, connection))
    typer.echo(f"connection {connection} is withdrawn")


@height_app.callback(invoke_without_command=True)
def height_state(ctx: typer.Context) -> None:
    """How much of what is walked has heights."""
    if ctx.invoked_subcommand:
        return
    from stiflyt2 import height

    with psycopg.connect(settings.api_dsn) as conn:
        found = height.state(conn)
    typer.echo(f"{found['stretches'] - found['without']} of {found['stretches']} stretches have heights"
               + (f"; {found['without_m'] / 1000:.1f} of {found['metres'] / 1000:.1f} km wait. "
                  "`stiflyt2 height fill` asks for them." if found["without"] else "."))


@height_app.command("fill")
def height_fill(
    area: Annotated[str | None, typer.Argument(help="Area prefix, e.g. jot. Left out: everything")] = None,
    again: Annotated[bool, typer.Option("--again", help="Also the stretches that have heights")] = False,
) -> None:
    """Ask Kartverket's height service about every stretch that has no heights yet, and keep the answers.

    A stretch is asked about once; after that only when its line has been
    moved. Can be stopped and run again: what has been answered is kept.
    """
    from stiflyt2 import height, seasons

    with psycopg.connect(settings.api_dsn, autocommit=True) as conn:
        # The routes of both seasons need their heights.
        todo = (height.lacking(conn, again=again) if area is None else
                [line for season in seasons.SEASONS for line in height.lacking(conn, area=area, again=again, season=season)])
        if not todo:
            typer.echo("Every stretch has heights.")
            return
        typer.echo(f"{len(todo)} stretches, {sum(len(t['points']) for t in todo)} points to ask about.")
        went = height.fill(todo, lambda got: height.keep(conn, got),
                           each=lambda n, of: n % 50 == 0 and typer.echo(f"  {n} of {of}"))
    typer.echo(f"Kept heights for {went['lines']} stretches.")
    if went["stopped"]:
        typer.echo(f"Stopped with {went['left']} left: {went['stopped']}", err=True)
        raise typer.Exit(1)


@app.command("checks")
def odd_things(area: Annotated[str, typer.Argument(help="Area prefix, e.g. jot")]) -> None:
    """The odd things of an area, each a place to look: one line under two numbers, a route of a few metres,
    a number that looks misspelt, a maintainer that is none, a line that goes out and back, ice not said to be ice."""
    from stiflyt2.domain import lookup as look

    with psycopg.connect(settings.api_dsn) as conn:
        found = look.checks(conn, area)
    for f in found["checks"]:
        at = f"   ({f['lat']:.5f}, {f['lon']:.5f})" if f["lat"] is not None else ""
        typer.echo(f"{f['kind']:<13} {f['text']}{at}")
    if not found["checks"]:
        typer.echo("nothing odd was found")


@app.command("turrutebasen")
def numbered(code: Annotated[str, typer.Argument(help="A route number, e.g. jot48")]) -> None:
    """Everything in the loaded Turrutebasen that carries a route number, segment by segment."""
    from stiflyt2.domain import lookup as look
    from stiflyt2.refusals import NotFound

    with psycopg.connect(settings.api_dsn) as conn:
        try:
            found = look.turrutebasen(conn, code)
        except NotFound as e:
            typer.echo(str(e), err=True)
            raise typer.Exit(1) from e
    for c in found["candidates"]:
        state = f"yours as {c['yours']['code']}" if c["yours"] else "set aside" if c["set_aside"] else "not yours"
        typer.echo(f"{c['label']}  {c['length_m'] / 1000:.1f} km in {c['segments']} segments, {c['shape']}  "
                   f"{'; '.join(c['maintainers'])}  ({state})")
    for s in found["segments"]:
        by = f"by {s['by_name']} ({s['by_type']}, {s['by_m']} m)" if s["by_name"] else ""
        yours = "yours: " + ", ".join(y["code"] for y in s["yours"]) if s["yours"] else "not in a route of yours"
        typer.echo(f"  {s['id']}  {s['length_m']:>6} m  {', '.join(s['codes']):<24} "
                   f"{s['follows'] or s['rutefolger'] or '?':<12} {'marked' if s['marked'] else 'unmarked':<9}"
                   f"{'; '.join(s['maintainers']):<28} {yours}  {by}")


@app.command("lookup")
def lookup(text: Annotated[str, typer.Argument(help="A code or a name, also one no longer used")]) -> None:
    """Find a route or a place by what it is called, or was called before."""
    from stiflyt2.domain import identity

    with psycopg.connect(settings.api_dsn) as conn:
        found = identity.lookup(conn, text)
    for f in found:
        was = "" if f["known_as"] == "now" else f"  (earlier {f['kind']}: {f['matched']})"
        typer.echo(f"{f['type']:<6} {f['label']:<24} {f['name'] if f['type'] == 'route' and f['name'] else '':<40} "
                   f"{f['id']}{was}")
    if not found:
        typer.echo("nothing is or was called that")


@app.command("corrections")
def to_turrutebasen(
    area: Annotated[str | None, typer.Argument(help="Area prefix, e.g. jot. All areas when left out")] = None,
    geojson: Annotated[Path | None, typer.Option(help="Also write the corrections to this GeoJSON file")] = None,
    srid: Annotated[int, typer.Option(help="Coordinates of the file: 4326 or 25833")] = 4326,
    season: Annotated[str, typer.Option(help="summer (the foot routes), or winter (DNT's winter routes, among the "
                                             "ski trails)")] = "summer",
) -> None:
    """What to ask Kartverket to change in Turrutebasen: what is yours against the loaded Turrutebasen.

    Each change names the segment by Turrutebasen's own id (lokalid), in the layer of the season: the summer's
    routes in the foot routes (fotrute), the winter's in the ski trails (skiloype).
    """
    import json

    from stiflyt2 import seasons
    from stiflyt2.domain import corrections

    layer = seasons.CANDIDATES[seasons.known(season)].layer
    with psycopg.connect(settings.api_dsn) as conn:
        found = corrections.corrections(conn, area, srid, season=season)
    if geojson:
        geojson.write_text(json.dumps(corrections.as_geojson(found, srid, layer=layer), ensure_ascii=False))
    typer.echo(corrections.as_text(found, layer=layer))


@routes.command("export")
def routes_export(
    file: Annotated[Path, typer.Argument(help="The GeoJSON file to write")],
    area: Annotated[str | None, typer.Option(help="Area prefix, e.g. jot. All areas when left out")] = None,
    changed: Annotated[bool, typer.Option("--changed", help="Only routes that differ from Turrutebasen")] = False,
    srid: Annotated[int, typer.Option(help="Coordinates of the file: 4326 or 25833")] = 4326,
    discontinued: Annotated[bool | None, typer.Option(
        "--discontinued/--in-use", help="Only the discontinued routes, or only those in use. Both when left out")] = None,
) -> None:
    """Your routes as they are now, one line per route, with what has changed from Turrutebasen."""
    import json

    from stiflyt2.domain import export

    with psycopg.connect(settings.api_dsn) as conn:
        found = export.routes_geojson(conn, area, changed, srid, discontinued)
    file.write_text(json.dumps(found, ensure_ascii=False))
    differ = sum(f["properties"]["changed"] for f in found["features"])
    gone = sum(f["properties"]["state"] == "discontinued" for f in found["features"])
    typer.echo(f"{len(found['features'])} routes written to {file}: {differ} to act on, of them {gone} discontinued")


@routes.command("fill-metadata")
def routes_fill_metadata() -> None:
    """Give routes that say nothing about who maintains them what Turrutebasen has for them."""
    from stiflyt2.domain import routes as domain

    with psycopg.connect(settings.api_dsn) as conn:
        typer.echo(f"{domain.fill_metadata(conn)} routes filled")


@routes.command("search")
def routes_search(text: str, limit: int = 30) -> None:
    """Find route candidates by code prefix (bre, bre18) or by part of the name."""
    from stiflyt2.index import query

    with psycopg.connect(settings.import_dsn) as conn:
        found = query.search_routes(conn, text, limit=limit)
    for r in found:
        typer.echo(f"{r['label']:<12} {r['name'] or '':<42} {r['length_km']:>7} km "
                   f"{r['segment_count']:>4} seg  {r['shape'] or '':<9} {r['maintainer']}")


@src.command("list")
def list_sources() -> None:
    """Active snapshot per source and scope, and the latest refresh check."""
    with psycopg.connect(settings.import_dsn) as conn:
        rows = conn.execute(
            """SELECT s.source_key, s.scope, s.fetched_at::timestamp(0), s.source_updated_at::date,
                      s.counts::text, left(s.id::text, 8),
                      coalesce(c.finished_at::timestamp(0)::text || ' ' || c.outcome, 'never')
               FROM import_control.active_snapshot a
               JOIN source_raw.snapshot s ON s.id = a.snapshot_id
               LEFT JOIN LATERAL (
                   SELECT finished_at, outcome FROM import_control.check_log l
                   WHERE l.source_key = a.source_key AND l.scope = a.scope
                   ORDER BY finished_at DESC LIMIT 1) c ON true
               ORDER BY 1, 2"""
        ).fetchall()
    for r in rows:
        typer.echo(f"{r[0]:<14} {r[1]:<14} fetched {r[2]}  source date {r[3]}  {r[5]}  "
                   f"checked {r[6]}  {r[4]}")


@src.command()
def verify(
    source: Annotated[str | None, typer.Option(help="Only this source")] = None,
) -> None:
    """Check every kept original file against the checksum stored with its snapshot."""
    from stiflyt2.importer import delivery
    from stiflyt2.importer.adapters import fkb_wfs

    with psycopg.connect(settings.import_dsn) as conn:
        rows = conn.execute(
            """SELECT left(s.id::text, 8), s.source_key, s.scope, s.checksum, s.artifact_path,
                      s.manifest, p.pruned_at::date
               FROM source_raw.snapshot s
               LEFT JOIN import_control.pruned_artifact p ON p.snapshot_id = s.id
               WHERE s.state = 'complete' AND (%s::text IS NULL OR s.source_key = %s)
               ORDER BY s.fetched_at""",
            (source, source),
        ).fetchall()
    failed = False
    for snap, source_key, scope, checksum, artifact, manifest, pruned in rows:
        path = Path(artifact)
        if pruned:
            status = f"file removed by retention {pruned}"
        elif not path.exists():
            status = "MISSING"
        elif path.is_file():
            status = "ok" if delivery.sha256(path) == checksum else "CHANGED"
        elif "files" not in manifest:
            status = "not checkable (made before file order was recorded)"
        else:
            files = [path / name for name in manifest["files"]]
            same = (all(f.exists() for f in files)
                    and fkb_wfs.checksum(path / manifest["schema"], files) == checksum)
            status = "ok" if same else "CHANGED"
        failed = failed or status in ("MISSING", "CHANGED")
        typer.echo(f"{source_key:<14} {scope:<14} {snap}  {status}  {artifact}")
    if failed:
        raise typer.Exit(1)


@src.command()
def history(source: str) -> None:
    """Every snapshot of a source, with what changed."""
    with psycopg.connect(settings.import_dsn) as conn:
        rows = conn.execute(
            """SELECT s.fetched_at::timestamp(0), s.scope, s.state, left(s.id::text, 8),
                      coalesce(d.counts::text, ''), coalesce(left(s.error, 100), '')
               FROM source_raw.snapshot s
               LEFT JOIN import_control.diff d ON d.to_snapshot = s.id
               WHERE s.source_key = %s ORDER BY s.fetched_at""",
            (source,),
        ).fetchall()
    for r in rows:
        typer.echo(f"{r[0]}  {r[1]:<10} {r[2]:<9} {r[3]}  {r[4]} {r[5]}")


@planner_app.callback(invoke_without_command=True)
def planner_state(ctx: typer.Context) -> None:
    """What the planner's network was built from, and what is in it."""
    if ctx.invoked_subcommand:
        return
    from stiflyt2.ops import walknet

    with psycopg.connect(settings.api_dsn) as conn:
        found = walknet.built(conn)
    if found is None:
        typer.echo("The network has not been built. `stiflyt2 planner build` builds it.")
        return
    typer.echo(f"Built {found['built_at']:%Y-%m-%d %H:%M} in {found['took_s'] / 60:.0f} min, from the extract of "
               f"{found['extract_at']:%Y-%m-%d} ({found['extract_md5'][:8]}): {json.dumps(found['counts'])}")


@planner_app.command("build")
def planner_build(
    if_new: Annotated[bool, typer.Option("--if-new", help="Only if the extract is newer than the network")] = False,
) -> None:
    """Build the network from OpenStreetMap's extract of Norway, and put it in place of the one in use.

    The extract is the one kept for the import of OpenStreetMap, fetched if there is none. With it, a strip
    of Sweden and Finland along the border (`ops/neighbours.py`), from their extracts, fetched when Norway's
    is new. Takes a while (some half hour, more when the neighbours are fetched), and leaves the network in
    use as it is until the new one is done.
    """
    import logging
    import os
    from datetime import UTC, datetime

    import httpx

    from stiflyt2 import overlay
    from stiflyt2.importer import core as importer
    from stiflyt2.importer.adapters import osm
    from stiflyt2.ops import neighbours, walknet

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    client = httpx.Client(headers={"User-Agent": settings.user_agent}, follow_redirects=True,
                          timeout=httpx.Timeout(60.0, read=300.0))
    kept = sorted(osm._folder().glob("*-norway-latest.osm.pbf")) if osm._folder().is_dir() else []
    if kept:
        extract, md5 = kept[-1], kept[-1].name.split("-", 1)[0]
    else:
        extract, md5 = osm.download(client)
    with client, psycopg.connect(dbname=overlay.database()) as conn:
        conn.execute(f"SET ROLE {overlay.OWNER}")
        conn.execute("SELECT set_config('application_name', %s, false)",
                     (f"stiflyt2 planner build ({os.environ.get('USER', '?')})",))
        before = walknet.built(conn)
        said = before["extract_md5"] if before else None
        if (if_new and neighbours.norway_of(said) == md5
                and all(f"+{name}:" in said for name in neighbours.NEIGHBOURS) and said.endswith(neighbours.STRIP)):
            typer.echo(f"The network is built from this extract ({md5[:8]}) already.")
            return
        # The neighbours over the border: a strip of each, cut once from each extract of theirs.
        files, strips = [extract], {}
        try:
            outline = client.get(neighbours.OUTLINE)
            outline.raise_for_status()
            within = neighbours.cells(conn, neighbours.outline_wkt(outline.text))
        except httpx.HTTPError as e:
            typer.echo(f"Norway's outline was not fetched ({type(e).__name__}): built without the neighbours", err=True)
            within = None
        for name, url in neighbours.NEIGHBOURS.items() if within else ():
            try:
                theirs, their_md5 = osm.download(client, url)
            except importer.NotReached as e:
                typer.echo(f"{name}: {e}: built without it", err=True)
                continue
            cut = theirs.with_name(f"{their_md5}-{neighbours.STRIP}-{name}-strip.osm.pbf")
            if not cut.is_file():
                for old in theirs.parent.glob(f"*-{name}-strip.osm.pbf"):
                    old.unlink()
                neighbours.strip(theirs, within, cut)
            files.append(cut)
            strips[name] = their_md5
        # Norway's outline, to tell what lies abroad: kept as it was if Kartverket does not answer.
        try:
            import subprocess
            import tempfile

            with tempfile.TemporaryDirectory(dir=extract.parent) as work:
                border = neighbours.norway(Path(work))
        except (subprocess.SubprocessError, OSError, RuntimeError) as e:
            typer.echo(f"Norway's outline was not fetched ({type(e).__name__}): the one there is is kept", err=True)
            border = None
        made = datetime.fromtimestamp(extract.stat().st_mtime, UTC)
        counts = walknet.build(conn, files, neighbours.stamp(md5, strips), made, border)
    typer.echo(json.dumps(counts))


@terrain_app.callback(invoke_without_command=True)
def terrain_state(ctx: typer.Context) -> None:
    """How many of the height model's tiles are here."""
    if ctx.invoked_subcommand:
        return
    from stiflyt2 import terrain

    here = [p for p in terrain.folder().glob("*.tif") if p.stem in terrain.TILES] if terrain.folder().is_dir() else []
    typer.echo(f"{len(here)} of {len(terrain.TILES)} tiles, {sum(p.stat().st_size for p in here) / 1e6:.0f} MB, in "
               f"{terrain.folder()}" + ("" if terrain.ready() else ". `stiflyt2 terrain fetch` fetches the rest."))


@terrain_app.command("fetch")
def terrain_fetch(again: Annotated[bool, typer.Option("--again", help="Also the tiles that are here")] = False) -> None:
    """Fetch the national height model at 50 m, in tiles of 100 km, from Kartverket (some 750 MB, a quarter of an
    hour). Only the tiles not here yet; can be stopped and run again."""
    from stiflyt2 import terrain

    try:
        typer.echo(json.dumps(terrain.fetch(again, said=typer.echo)))
    except terrain.Unavailable as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e


@signs_app.command("remember-arrows")
def signs_remember_arrows() -> None:
    """For every placed post that has none remembered: remember which way its signs point now, so that a sign says
    when a mended route turns its arrow. For the posts placed before that was kept; changes nothing else."""
    from stiflyt2.ops import signs

    with psycopg.connect(settings.api_dsn) as conn:
        typer.echo(json.dumps({"posts": signs.remember_arrows(conn)}))


@tracks_app.callback(invoke_without_command=True)
def tracks_state(ctx: typer.Context) -> None:
    """How many tracks there are, by area."""
    if ctx.invoked_subcommand:
        return
    with psycopg.connect(settings.api_dsn) as conn:
        rows = conn.execute("SELECT coalesce(area, '-'), count(*) FROM ops.track GROUP BY 1 ORDER BY 1").fetchall()
    typer.echo(", ".join(f"{a} {n}" for a, n in rows) or "No tracks.")


@tracks_app.command("take-in")
def tracks_take_in(
    files: Annotated[list[Path], typer.Argument(help="GPX files, or v1's tracks exported as CSV (id, area_code, name, "
                                                     "…, wkt in EPSG:25833)")],
    by: Annotated[str, typer.Option("--by", help="The name they are added under")],
    area: Annotated[str | None, typer.Option("--area", help="The area of those that are near no route")] = None,
    only_along_routes: Annotated[bool, typer.Option("--only-along-routes", help="Keep a GPX file only where it "
                                 "follows a route of the areas here for half a kilometre or more")] = False,
) -> None:
    """Take tracks in: GPX files as they are, or v1's tracks (lines alone) from a CSV export of its table. A file
    taken in before is the track already kept. Prints counts only."""
    import csv
    import sys

    from stiflyt2.api.auth import Author
    from stiflyt2.ops import tracks, undo
    from stiflyt2.refusals import Invalid

    author = Author(by, "api")
    told = {"added": 0, "again": 0, "refused": 0} | ({"not_along": 0} if only_along_routes else {})
    csv.field_size_limit(sys.maxsize)
    with psycopg.connect(settings.api_dsn, autocommit=True) as conn:
        along = tracks.areas_here(conn) if only_along_routes else None
        for f in files:
            if f.suffix.lower() == ".csv":
                with f.open(newline="", encoding="utf-8") as rows:
                    work = [(r["wkt"], r.get("name"), (r.get("area_code") or area or "").lower() or None, f"v1:{r['id']}", None)
                            for r in csv.DictReader(rows)]
            else:
                work = [(None, None, area, "file", f)]
            for wkt, name, where, origin, gpx in work:
                try:
                    with conn.transaction():        # saved as it is made, as one dropped in the page is: it is to stay
                        made = undo.kept_as_made(conn, author, lambda wkt=wkt, name=name, where=where, origin=origin, gpx=gpx: (
                            tracks.add_line(conn, author, wkt, name=name, area=where, origin=origin) if wkt else
                            tracks.add(conn, author, gpx.read_bytes(), area=where, origin=origin, filename=gpx.name,
                                       only_along=along)))
                    told["not_along" if made.get("kept") is False else "again" if made.get("again") else "added"] += 1
                except Invalid as e:
                    told["refused"] += 1
                    typer.echo(f"{gpx.name if gpx else origin}: {e}", err=True)
    typer.echo(json.dumps(told))


@tracks_app.command("garmin-sign-in")
def tracks_garmin_sign_in(
    by: Annotated[str, typer.Option("--by", help="Whose Garmin Connect this is: the name their tracks are added under")],
) -> None:
    """Sign in at Garmin Connect, once, so that `tracks from-garmin` can fetch this person's tracks. Asks for the
    e-mail address, the password (not kept) and the one-time code where Garmin wants one; what Garmin gives in
    return is kept on this disk, and is as good as the password for as long as Garmin takes it."""
    from stiflyt2 import garmin

    email = typer.prompt("E-mail address at Garmin Connect")
    password = typer.prompt("Password (not kept)", hide_input=True)
    try:
        garmin.sign_in(by, email, password, lambda: typer.prompt("The one-time code Garmin sent"))
    except garmin.Unavailable as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    typer.echo(f"Signed in. What Garmin gave is kept in {garmin.kept_at(by)}.")


@tracks_app.command("from-garmin")
def tracks_from_garmin(
    by: Annotated[str, typer.Option("--by", help="Whose Garmin Connect to fetch from: the name the tracks are added under")],
    also: Annotated[str | None, typer.Option("--also", help="Further areas whose routes of DNT's count, by their "
                                             "three letters with commas between, e.g. tnm,dov")] = None,
    since: Annotated[str | None, typer.Option("--since", help="Only activities from this day on, e.g. 2020-01-01")] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Go through the list and say how many would be fetched; "
                                          "fetch and keep nothing")] = False,
    again: Annotated[bool, typer.Option("--again", help="Look anew at what has been looked at before")] = False,
    listed: Annotated[bool, typer.Option("--list", help="Name each track that was kept, at the end")] = False,
    quiet: Annotated[bool, typer.Option("--quiet", help="Say nothing as it goes: only what it came to")] = False,
) -> None:
    """Fetch a person's tracks from Garmin Connect: of all their activities, those that began within reach of a
    route of the areas here are fetched as GPX, and those that follow a route for half a kilometre or more are
    kept. The rest is not kept, and nothing is fetched twice. Says how far it has come as it goes, a line for
    each activity fetched. The person signs in first: `tracks garmin-sign-in`."""
    import re

    from stiflyt2 import garmin
    from stiflyt2.api.auth import Author
    from stiflyt2.ops import tracks

    if also and not re.fullmatch(r"[A-Za-z]{3}(,[A-Za-z]{3})*", also):
        raise typer.BadParameter("areas are named by their three letters, with commas between: tnm,dov", param_hint="--also")
    if since and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", since):
        raise typer.BadParameter("a day is written 2020-01-01", param_hint="--since")
    say = (lambda line: None) if quiet else (lambda line: typer.echo(line, err=True))
    try:
        asked = garmin.client(by)
        say("Reading the list of activities at Garmin Connect …")
        with psycopg.connect(settings.api_dsn, autocommit=True) as conn:
            areas = sorted({*tracks.areas_here(conn), *(also.lower().split(",") if also else ())})
            told = garmin.fetch(conn, asked, Author(by, "api"), areas=areas, since=since, dry_run=dry_run, again=again,
                                said=say)
    except garmin.Unavailable as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    kept = told.pop("kept")
    if listed:
        for t in kept:
            typer.echo(f"{t['day']}  {t['km']:6.1f} km  {t['area'] or '-'}  {', '.join(t['routes'])}  {t['name']}")
    typer.echo(json.dumps({"areas": areas, **told}, ensure_ascii=False))
    if told["stopped"]:
        raise typer.Exit(1)


@tracks_app.command("check")
def tracks_check() -> None:
    """Check the tracks with times and heights that have not been checked against Kartverket's height model and
    Naismith's rule (asks the height service, some seconds a track). Prints counts only."""
    from stiflyt2 import height
    from stiflyt2.ops import tracks
    from stiflyt2.refusals import Invalid

    told = {"checked": 0, "not": 0}
    with psycopg.connect(settings.api_dsn) as conn, height.client() as http:
        for track in tracks.unchecked(conn):
            try:
                found = tracks.check(conn, track, http)
                with conn.transaction():
                    tracks.keep_check(conn, track, found)
                told["checked"] += 1
            except (Invalid, height.Unavailable) as e:
                told["not"] += 1
                typer.echo(f"{track}: {e}", err=True)
    typer.echo(json.dumps(told))


@tracks_app.command("clean-again")
def tracks_clean_again(every: Annotated[bool, typer.Option("--every", help="All of them, not only those whose "
                                                                           "cleaned line is missing")] = False) -> None:
    """Clean the tracks anew: those whose cleaned line is missing (after a copy is put back: the nightly copy leaves
    them out), or every one (after the cleaning has changed)."""
    from stiflyt2.ops import tracks

    with psycopg.connect(settings.api_dsn) as conn:
        typer.echo(json.dumps(tracks.clean_again(conn, every)))


@basemap_app.command("fetch")
def basemap_fetch(area: Annotated[str, typer.Argument(help="The area's three letters, e.g. jot")],
                  at_once: Annotated[int, typer.Option(help="Tiles asked of Kartverket at a time")] = 4) -> None:
    """Fetch an area's map ahead, as a phone takes it along: the tiles not kept, or kept too long, made WebP too.
    Says how far it has come every thousand tiles."""
    from concurrent.futures import ThreadPoolExecutor

    import httpx

    from stiflyt2 import basemap

    with psycopg.connect(settings.api_dsn) as conn:
        tiles = basemap.area_tiles(conn, area)
    typer.echo(f"{area}: {len(tiles)} tiles, about {basemap.weight('topo', tiles)['bytes'] / 1e6:.0f} MB")
    told = {"kept": 0, "none": 0, "failed": 0}

    def one(t):
        try:
            basemap.webp("topo", *t)
            return "kept"
        except basemap.NotFound:
            return "none"
        except httpx.HTTPError:
            return "failed"

    with ThreadPoolExecutor(max(1, min(at_once, 8))) as pool:
        for n, said in enumerate(pool.map(one, tiles), 1):
            told[said] += 1
            if n % 1000 == 0:
                typer.echo(f"  {n} of {len(tiles)}")
    weighs = basemap.weight("topo", tiles)
    typer.echo(json.dumps({"area": area, **told, "bytes": weighs["bytes"]}))


if __name__ == "__main__":
    app()


@trailbase_app.command("build")
def trailbase_build(
    to: Annotated[Path | None, typer.Option(help="Where the days' files are kept (settings.trailbase_dir)")] = None,
) -> None:
    """Make today's files of DNT's trail base: a GeoPackage, and SQL for PostGIS, with checksums. The nightly job."""
    from stiflyt2 import trailbase

    with psycopg.connect(settings.api_dsn) as conn:
        conn.execute("SET statement_timeout = 0")
        told = trailbase.build(conn, to or settings.trailbase_dir)
    typer.echo(f"{told['day']}: " + ", ".join(f"{n} {k}" for k, n in told["counts"].items()))
    for name, f in told["files"].items():
        typer.echo(f"  {name}  {f['bytes'] / 1e6:.1f} MB  {f['sha256'][:16]}…")
    kept = told.get("bucket")
    if kept and kept.get("failed"):
        typer.echo(f"not in the bucket: {kept['failed']}", err=True)
        raise typer.Exit(1)
    typer.echo(f"in the bucket: the newest {kept['days']} days" if kept else "no bucket is set up: the days are on this disk")


@trailbase_app.command("list")
def trailbase_list(
    to: Annotated[Path | None, typer.Option(help="Where the days' files are kept (settings.trailbase_dir)")] = None,
) -> None:
    """The days there are files of, newest first."""
    from stiflyt2 import trailbase

    for day in trailbase.available(to or settings.trailbase_dir):
        typer.echo(f"{day['day']}  " + ", ".join(f"{n} {k}" for k, n in day["counts"].items()))


@areamap_app.command("ground")
def areamap_ground(file: File = None) -> None:
    """Fetch N250 from Kartverket (some 300 MB) and keep what the area maps draw of it. The height model is fetched
    with `stiflyt2 terrain`. Run again for a newer one: the pictures made before are made anew as asked for."""
    from stiflyt2.importer import geonorge
    from stiflyt2.ops import ground

    if file is None:
        name, url = geonorge.order(ground.N250, geonorge.NATIONWIDE, "25833", "FGDB")
        file = geonorge.download(url, settings.data_dir / "n250", name).path
    kept = ground.prepare(file)
    typer.echo(f"{kept}  {kept.stat().st_size / 1e6:.0f} MB")


@utno_app.command("read")
def utno_read(numbers: Annotated[Path, typer.Argument(help="The numbers of the pages, as JSON")],
              to: Annotated[Path, typer.Argument(help="Where the pages read are kept, a line of JSON each; those there are not read again")]) -> None:
    """Read route pages on UT.no, one at a time and more than a second apart. Writes nothing in the database."""
    import time

    from stiflyt2 import utno

    have = {json.loads(line)["number"] for line in to.open()} if to.exists() else set()
    bad = 0
    with utno.client() as http, to.open("a") as out:
        for n in [n for n in json.loads(numbers.read_text()) if n not in have]:
            try:
                page = utno.fetch(n, http)
            except utno.NotFound:
                page = {"number": n, "gone": True}
            except utno.Unavailable as e:
                typer.echo(f"{n}: {e}")
                bad += 1
                if bad >= 10:
                    raise typer.Exit(1) from e
                time.sleep(20)
                continue
            bad = 0
            out.write(json.dumps(page, ensure_ascii=False) + "\n")
            out.flush()
            time.sleep(0.5)


@utno_app.command("take")
def utno_take(pages: Annotated[Path, typer.Argument(help="The pages read (`utno read`)")],
              lines: Annotated[Path, typer.Argument(help="UT.no's file of routes (routes-merged-v5.pmtiles)")],
              really: Annotated[bool, typer.Option("--really", help="Take the texts; without, only say what would be done")] = False) -> None:
    """Take descriptions from UT.no for the routes that have none, where the page has the route's code and its line."""
    from stiflyt2.domain import utnotexts

    read = [json.loads(line) for line in pages.open()]
    with psycopg.connect(settings.api_dsn) as conn:
        conn.execute("SET statement_timeout = 0")
        told = utnotexts.match(conn, read, utnotexts.same_lines(conn, lines))
        typer.echo(f"{len(read)} pages; {told['routes']} routes, {told['described']} with a text: {len(told['sure'])} to take, "
                   f"{len({r['code'] for r, _, _ in told['nearly']})} to look at, {len(told['lacking'])} with no page")
        for r, p, why in told["nearly"]:
            typer.echo(f"look  {r['code']:8} {r['first']} – {r['last']}  |  {p['number']} {p['code'] or '-'} {p['from']} – {p['to']}  ({why})")
        typer.echo("none  " + ", ".join(r["code"] for r in told["lacking"]))
        if really:
            for code, why in utnotexts.take(conn, told["sure"]):
                typer.echo(f"refused  {code}: {why}")
            conn.commit()
            typer.echo("taken")


@huts_app.command("fetch")
def huts_fetch(
    pages: Annotated[int, typer.Option(help="The most hut pages to read now, the ones read longest ago first")] = 40,
) -> None:
    """Read UT.no's list of huts, and the pages of DNT's huts and ours that were not read the last month."""
    from stiflyt2 import huts as utno_huts
    from stiflyt2.ops import huts

    with psycopg.connect(settings.api_dsn, autocommit=True) as conn:
        try:
            told = huts.fetch(conn, pages=pages, say=typer.echo)
        except utno_huts.Unavailable as e:
            typer.echo(str(e))
            raise typer.Exit(1) from e
    typer.echo(f"{told['listed']} huts on the list, {told['gone']} gone from it; {told['read']} pages read, "
               f"{told['failed']} not, {told['left']} left to read")


@networks_app.command("keep")
def networks_keep(
    name: Annotated[str, typer.Argument(help="What the network is called, e.g. Lillomarka")],
    boundary: Annotated[Path, typer.Argument(help="Its boundary: a GeoJSON file with one polygon")],
    association: Annotated[str, typer.Option(help="Who looks after it, as on DNT's list of its associations")],
    author: Annotated[str, typer.Option(help="Whose word it is")] = "",
) -> None:
    """Make a trail network, or draw the boundary of the one with that name anew; and say what is in it."""
    from stiflyt2.ops import networks
    from stiflyt2.refusals import Invalid

    with psycopg.connect(settings.api_dsn) as conn:
        try:
            made = networks.keep(conn, author or settings.editor or "Stiflyt", name, association, json.loads(boundary.read_text()))
        except Invalid as e:
            typer.echo(str(e), err=True)
            raise typer.Exit(1) from e
        facts = networks.network(conn, made)["facts"]
    typer.echo(f"{name}: {facts['length_m'] / 1000:.1f} km, {facts['stretches']} stretches, {facts['junctions']} junctions, "
               f"{facts['ends']} ends, in {facts['parts']} parts ({facts['segments']} segments of Turrutebasen's)")


@networks_app.command("signs")
def networks_signs(
    file: Annotated[Path, typer.Argument(help="An export of DNT Oslo's sign database, saved as CSV")],
    author: Annotated[str, typer.Option(help="Whose word it is")] = "",
) -> None:
    """Read the signs that hang near the towns from an export of the sign database, in place of those read before. Leave
    the columns with people's names and notes out of the file before it is put on a server."""
    from stiflyt2.ops import hungsigns
    from stiflyt2.refusals import Invalid

    with psycopg.connect(settings.api_dsn) as conn:
        try:
            told = hungsigns.take(conn, author or settings.editor or "Stiflyt", hungsigns.read(file))
        except Invalid as e:
            typer.echo(str(e), err=True)
            raise typer.Exit(1) from e
    typer.echo(f"{told['signs']} signs read, {told['nowhere']} of them without a place; {told['gone']} gone since the last time")


@digest_app.command("send")
def digest_send(
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Say what would be sent; send nothing, move nothing on")] = False,
) -> None:
    """Send each who has the morning e-mail on what there is to tell them. The nightly job, after the refresh."""
    from stiflyt2 import digest

    with psycopg.connect(settings.api_dsn) as conn:
        for line in digest.run(conn, dry=dry_run):
            typer.echo(line)


@digest_app.command("on")
def digest_on(email: Annotated[str, typer.Argument(help="Who: the address they sign in with")]) -> None:
    """Switch the morning e-mail on for someone (each can do so in the menu of the pages)."""
    _digest_switch(email, True)


@digest_app.command("off")
def digest_off(email: Annotated[str, typer.Argument(help="Who: the address they sign in with")]) -> None:
    """Switch the morning e-mail off for someone."""
    _digest_switch(email, False)


def _digest_switch(email: str, on: bool) -> None:
    from stiflyt2 import access

    with psycopg.connect(settings.api_dsn) as conn:
        who = access.person(conn, email)
        if not who:
            raise typer.BadParameter(f"{email} is not listed")
        mine = access.set_digest(conn, who, on)
    typer.echo(f"{who.name}: the morning e-mail is {'on' if mine['digest'] else 'off'}"
               + (f", of {', '.join(mine['areas'])}" if mine["areas"] else ", and no areas are chosen yet: nothing will come"
                  if mine["digest"] else ""))


@digest_app.command("show")
def digest_show(email: Annotated[str, typer.Argument(help="Who: the address they sign in with")]) -> None:
    """What someone's next morning e-mail would say, were it made now."""
    from stiflyt2 import access, digest

    with psycopg.connect(settings.api_dsn) as conn:
        who = access.person(conn, email)
        if not who:
            raise typer.BadParameter(f"{email} is not listed")
        told = digest.preview(conn, who)
    typer.echo(f"{'on' if told['on'] else 'off'}; areas {', '.join(told['areas']) or 'none'}; since {told['since']:%Y-%m-%d %H:%M}")
    typer.echo(f"\n{told['subject']}\n\n{told['text']}" if told["subject"] else "nothing to tell")


@app.command("heartbeat")
def heartbeat(
    job: Annotated[str, typer.Argument(help="Which job it is: nightly-copy, refresh, viewer")],
    failed: Annotated[bool, typer.Option("--failed", help="The job failed")] = False,
) -> None:
    """Tell a service outside that a job has run (settings.heartbeat_url): when the heartbeats stop coming, or say
    failed, that service tells somebody. Does nothing where no address is set; never fails the job itself."""
    import httpx

    if not settings.heartbeat_url:
        return
    at = f"{settings.heartbeat_url.rstrip('/')}/{job}" + ("/fail" if failed else "")
    for _ in range(3):
        try:
            httpx.get(at, timeout=10)
            return
        except httpx.HTTPError:
            continue
    typer.echo(f"the heartbeat for {job} did not go through", err=True)
