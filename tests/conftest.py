"""Tests run against a throwaway database, never the working one: snapshots are
immutable, so fixture data loaded into a real database could not be removed.

Two optional settings, from the environment or .env, for clusters where the OS
user is not a superuser:

  STIFLYT2_TEST_TEMPLATE   create the test database from this template, which
                           already has the PostGIS extension
  STIFLYT2_TEST_ROLE_CONN  extra libpq parameters for logging in as a
                           stiflyt2_* role, e.g. host=127.0.0.1
"""
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import httpx
import pytest
from pydantic_settings import BaseSettings, SettingsConfigDict

HTTP_CLIENT = httpx.Client  # the real one, before any test replaces it with a canned server

TEST_DB = "stiflyt2_test"
ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"


class _Env(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="STIFLYT2_TEST_", env_file=ROOT / ".env", extra="ignore")

    template: str = ""
    role_conn: str = ""


_env = _Env()


def role_dsn(role: str) -> str:
    return f"dbname={TEST_DB} user={role} {_env.role_conn}".strip()


os.environ["STIFLYT2_IMPORT_DSN"] = role_dsn("stiflyt2_import")


def _run(*cmd, env=None):
    p = subprocess.run(cmd, check=False, capture_output=True, text=True, cwd=ROOT,
                       env={**os.environ, **(env or {})})
    if p.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed: {p.stderr.strip()[-1000:]}")


@pytest.fixture(scope="session", autouse=True)
def database(tmp_path_factory):
    _run("dropdb", "--if-exists", TEST_DB)
    _run("createdb", *(["-T", _env.template] if _env.template else []), TEST_DB)
    _run("psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-d", TEST_DB, "-f", "db/bootstrap.sql")
    for track in ("alembic", "domain"):
        _run(str(ROOT / ".venv/bin/alembic"), "-n", track, "upgrade", "head",
             env={"STIFLYT2_MIGRATE_URL": f"postgresql+psycopg:///{TEST_DB}"})
    from stiflyt2.config import settings
    settings.import_dsn = os.environ["STIFLYT2_IMPORT_DSN"]
    settings.api_dsn = role_dsn("stiflyt2_api")
    settings.editor = ""  # whatever the checkout's .env says; tests name their own
    # The same for sign-in: the tests run the service locally unless one of them says otherwise.
    settings.google_client_id = settings.google_client_secret = settings.session_secret = settings.public_url = ""
    settings.data_dir = tmp_path_factory.mktemp("raw")
    settings.photos_dir = tmp_path_factory.mktemp("photos")
    settings.tracks_dir = tmp_path_factory.mktemp("tracks")
    yield


@pytest.fixture
def small(monkeypatch):
    """Let the fixtures past the guard against implausibly small nationwide deliveries."""
    from dataclasses import replace

    from stiflyt2.importer.adapters import (
        admin,
        kulturminner,
        naturbase,
        reindrift,
        stedsnavn,
        turrutebasen,
    )

    for adapter in (turrutebasen, stedsnavn, kulturminner, reindrift):
        monkeypatch.setattr(adapter, "SPECS", [replace(s, min_rows=1) for s in adapter.SPECS])
    for adapter, name in ((admin, "KOMMUNER_SPECS"), (admin, "FYLKER_SPECS"), (naturbase, "VERN_SPECS"),
                          (naturbase, "VILLREIN_SPECS")):
        monkeypatch.setattr(adapter, name, [replace(s, min_rows=1) for s in getattr(adapter, name)])


class Nibio:
    """NIBIO's WFS of where reindeer are herded, answering with the fixture responses: whole, or (`short`) one that
    holds fewer features than it says."""

    def __init__(self, short=False):
        self.short = short

    def __call__(self, request: httpx.Request) -> httpx.Response:
        service = request.url.path.rsplit("/", 1)[-1]
        body = (FIXTURES / f"{service}.gml").read_bytes()
        if self.short:
            body = body.replace(b'numberReturned="2"', b'numberReturned="1"', 1)
        return httpx.Response(200, content=body)


def later_delivery(fixture: Path, tmp_path: Path, *statements: str) -> Path:
    """A copy of a fixture delivery with SQL edits applied to its geodatabase."""
    unpacked = tmp_path / "later"
    with zipfile.ZipFile(fixture) as z:
        z.extractall(unpacked)
    gdb = next(unpacked.glob("*.gdb"))
    for sql in statements:
        subprocess.run(["ogrinfo", "-q", str(gdb), "-dialect", "SQLite", "-sql", sql],
                       check=True, capture_output=True)
    return Path(shutil.make_archive(str(tmp_path / "later"), "zip", unpacked))


def deliver(tmp_path, features, *, key="fixture", scope="T", collect=False, may_lose=0, **kw):
    """Import a list of GeoJSON features as one delivery of a synthetic source."""
    import hashlib
    import json

    import psycopg

    from stiflyt2.config import settings
    from stiflyt2.importer import core

    path = tmp_path / "f.geojson"
    path.write_text(json.dumps({
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::25833"}},
        "features": features,
    }))
    table = f"fx_{key}"
    spec = [core.LayerSpec("line", table, "s.lokalid", "to_jsonb(s) - 'ogc_fid' - 'geom'",
                           collect=collect, may_lose=may_lose)]
    with psycopg.connect(settings.import_dsn) as conn:
        core.register_source(conn, key, key, "test", "test", "allowed")
    try:
        core.ogr_load(path, None, table)
        return core.ingest(core.Delivery(
            source_key=key, scope=scope,
            checksum=hashlib.sha256(path.read_bytes()).hexdigest(),
            artifact_path=path, transform_version="fx-1", layers=spec), **kw)
    finally:
        core.drop_staging([table])


def line(lokalid, name, coords):
    return {"type": "Feature", "properties": {"lokalid": lokalid, "name": name},
            "geometry": {"type": "LineString", "coordinates": coords}}


@pytest.fixture(scope="session")
def have_snapshot(database, tmp_path_factory):
    """A complete snapshot of a separate synthetic source, for guard tests."""
    return deliver(
        tmp_path_factory.mktemp("guard"),
        [line("g1", "G1", [[1e5, 68e5], [1e5 + 50, 68e5]]),
         line("g2", "G2", [[1e5 + 50, 68e5], [1e5 + 90, 68e5]])],
        key="guard",
    )


@pytest.fixture
def loaded(small, monkeypatch):
    """Every source has its base fixture as the active snapshot, and the index is built."""
    from test_fkb_wfs import BOX, Server
    from test_osm import BOX as OSM_BOX
    from test_osm import Geofabrik

    from stiflyt2.importer.adapters import (
        admin,
        fkb_wfs,
        kulturminner,
        naturbase,
        osm,
        reindrift,
        stedsnavn,
        teig,
        turrutebasen,
        vegnett,
    )
    from stiflyt2.index import build

    real, server = HTTP_CLIENT, Server()
    monkeypatch.setattr(fkb_wfs.httpx, "Client",
                        lambda **kw: real(transport=httpx.MockTransport(server), **kw))
    turrutebasen.run(FIXTURES / "turrutebasen.zip")
    stedsnavn.run(FIXTURES / "stedsnavn.zip")
    kulturminner.run(FIXTURES / "kulturminner.zip")
    teig.run("4644", FIXTURES / "teig.zip")
    vegnett.run("4644", FIXTURES / "vegnett.zip")
    fkb_wfs.run("index", BOX)
    geofabrik = Geofabrik()
    monkeypatch.setattr(osm.httpx, "Client",
                        lambda **kw: real(transport=httpx.MockTransport(geofabrik), **kw))
    monkeypatch.setattr(osm, "URL", Geofabrik.URL)
    osm.run("index", OSM_BOX)
    # Who manages the land (the feature `authorities`), round the test routes: tests/fixtures/build-authorities.sh.
    admin.kommuner(FIXTURES / "kommuner.zip")
    admin.fylker(FIXTURES / "fylker.zip")
    naturbase.vern(FIXTURES / "vern.zip")
    naturbase.villrein(FIXTURES / "villrein.zip")
    monkeypatch.setattr(reindrift.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(Nibio()), **kw))
    reindrift.run()
    build.build()


@pytest.fixture(autouse=True)
def nothing_kept():
    """Answers kept in memory by the service (`api/kept.py`) are not carried from one test to the next."""
    from stiflyt2.api import kept
    kept.forget()
    yield
    kept.forget()


def scripts_of(client, page: str) -> dict[str, str]:
    """A page's own scripts by address, as the browser would fetch them; what is written in the page itself under ''."""
    html = client.get(page).text
    found = {"": "\n".join(re.findall(r"<script>\n(.*?)</script>", html, re.DOTALL))}
    for src in re.findall(r'<script src="(/static/[^"]+)"', html):
        got = client.get(src)
        # Addressed by what is in it (the mark the pages give, or a library's version), the browser keeps it for good;
        # without (the field app), it asks about it every time.
        kept = "public, max-age=31536000, immutable" if src.startswith("/static/vendor/") or "?v=" in src else "no-cache"
        assert got.status_code == 200 and got.headers["cache-control"] == kept, src
        if src.startswith("/static/vendor/"):
            continue                # not the tool's own: what the tests read of the pages' scripts is ours
        found[src.split("?")[0]] = got.text
    return found
