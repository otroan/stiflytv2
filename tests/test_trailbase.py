"""DNT's trail base for others: the routes, stretches, places and notices made every night as a GeoPackage and as SQL
that makes a schema of its own in PostGIS. Made apart from the working database: nobody's name, no history."""
import gzip
import json
import sqlite3
import subprocess
from datetime import UTC, datetime

import psycopg
import pytest
from conftest import TEST_DB, role_dsn
from fastapi.testclient import TestClient

from stiflyt2 import access, trailbase
from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import places, routes
from stiflyt2.domain import undo as routes_undo

AUTHOR = "Test Editor"
V1 = "/api/v1"
PAGE = {"X-Stiflyt-Through": "viewer"}


@pytest.fixture
def made(loaded):
    """bre18 made a route of ours with a place at an end, and taken away after."""
    with psycopg.connect(role_dsn("stiflyt2_api"), autocommit=True) as conn:
        start = conn.execute("SELECT coalesce(max(txid), 0) FROM core.undo_log").fetchone()[0]
        with conn.transaction():
            route = str(routes.make(conn, conn.execute("SELECT id FROM source_index.route WHERE label = 'bre18'").fetchone()[0], AUTHOR))
            end = routes.detail(conn, route)["ends"][0]
            if not end["place"]:
                places.at_node(conn, str(end["id"]), AUTHOR, "Trailbase Hut")
        try:
            yield conn, route
        finally:
            while (latest := routes_undo.last(conn)) and latest["txid"] > start:
                with conn.transaction():
                    routes_undo.undo(conn, AUTHOR)


def test_the_days_files_are_made_and_what_is_in_them_is_said(made, tmp_path):
    conn, route = made
    told = trailbase.build(conn, tmp_path, datetime(2026, 12, 20, 2, 0, tzinfo=UTC))
    day = tmp_path / "2026-12-20"
    assert told["day"] == "2026-12-20" and (tmp_path / "latest").resolve() == day.resolve()
    assert set(told["files"]) == {"dnt-trailbase.gpkg", "dnt-trailbase.sql.gz"}
    assert told["counts"]["route"] >= 1 and told["counts"]["stretch"] >= 1 and told["counts"]["place"] >= 1
    assert json.loads((day / "about.json").read_text())["licence"] == "CC BY 4.0"
    sums = (day / "SHA256SUMS").read_text()
    assert f"{told['files']['dnt-trailbase.gpkg']['sha256']}  dnt-trailbase.gpkg" in sums

    # The GeoPackage: a layer each, in UTM 33, and the route as it is here, with whether a person has said it is done.
    db = sqlite3.connect(day / "dnt-trailbase.gpkg")
    layers = {name: srs for name, srs in db.execute("SELECT table_name, srs_id FROM gpkg_contents")}
    kinds = dict(db.execute("SELECT table_name, geometry_type_name FROM gpkg_geometry_columns"))
    assert kinds["route"] == "MULTILINESTRING" and kinds["stretch"] == "MULTILINESTRING" and kinds["place"] == "POINT"
    assert {"route", "stretch", "place", "arrival_point", "about"} <= set(layers) and layers["route"] == 25833
    columns = [c[1] for c in db.execute("PRAGMA table_info(route)")]
    assert {"code", "season", "checked", "on_foot_m", "maintained_by", "geom"} <= set(columns)
    assert not {"made_by", "updated_by", "author", "manual", "history"} & set(columns)
    row = dict(zip(["code", "season", "checked"], db.execute("SELECT code, season, checked FROM route WHERE id = ?", (route,)).fetchone()))
    assert row == {"code": "bre18", "season": "summer", "checked": 0}
    assert db.execute("SELECT licence FROM about").fetchone()[0] == "CC BY 4.0"
    assert AUTHOR.encode() not in (day / "dnt-trailbase.gpkg").read_bytes()          # nobody's name

    # The SQL makes a schema of its own in PostGIS, and holds the same.
    sql = gzip.decompress((day / "dnt-trailbase.sql.gz").read_bytes()).decode()
    assert "CREATE SCHEMA IF NOT EXISTS dnt_trailbase;" in sql and '"dnt_trailbase"."route"' in sql and "CC BY 4.0" in sql.splitlines()[0]
    try:
        loaded = subprocess.run(["psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-d", TEST_DB, "-f", "-"],
                                check=False, input=sql, capture_output=True, text=True, timeout=300)
        assert loaded.returncode == 0, loaded.stderr[-500:]
        again = subprocess.run(["psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-d", TEST_DB, "-f", "-"],
                               check=False, input=sql, capture_output=True, text=True, timeout=300)
        assert again.returncode == 0, again.stderr[-500:]          # the next day's file, loaded over it
        with psycopg.connect(dbname=TEST_DB) as owner:
            assert owner.execute("SELECT code, ST_SRID(geom) FROM dnt_trailbase.route WHERE id = %s", (route,)).fetchone() == ("bre18", 25833)
    finally:
        with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner:
            owner.execute("DROP SCHEMA IF EXISTS dnt_trailbase CASCADE")

    # The latest days are kept, and no more.
    for d in range(1, trailbase.KEEP + 3):
        (tmp_path / f"2026-11-{d:02d}").mkdir()
    trailbase.build(conn, tmp_path, datetime(2026, 12, 21, 2, 0, tzinfo=UTC))
    days = sorted(p.name for p in tmp_path.iterdir() if p.is_dir() and not p.is_symlink())
    assert len(days) == trailbase.KEEP and days[-1] == "2026-12-21" and "2026-12-20" in days
    assert [d["day"] for d in trailbase.available(tmp_path)][:2] == ["2026-12-21", "2026-12-20"]


def test_over_http_for_those_given_it(made, tmp_path, monkeypatch):
    conn, _ = made
    trailbase.build(conn, tmp_path, datetime(2026, 12, 20, 2, 0, tzinfo=UTC))
    monkeypatch.setattr(settings, "editor", AUTHOR)
    monkeypatch.setattr(settings, "trailbase_dir", tmp_path)
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner, TestClient(create_app()) as client:
        owner.execute("SET ROLE stiflyt2_owner")
        try:
            assert client.get(f"{V1}/trailbase", headers=PAGE).status_code == 403     # given to nobody until it is said
            access.set_state(owner, "trailbase", "all", "test")
            listed = client.get(f"{V1}/trailbase", headers=PAGE).json()
            assert listed["latest"]["day"] == "2026-12-20" and listed["latest"]["licence"] == "CC BY 4.0"
            got = client.get(f"{V1}/trailbase/latest/dnt-trailbase.gpkg", headers=PAGE)
            assert got.status_code == 200 and got.content[:16] == b"SQLite format 3\x00"
            assert "dnt-trailbase-2026-12-20.gpkg" in got.headers["content-disposition"]
            assert client.get(f"{V1}/trailbase/2026-12-20/SHA256SUMS", headers=PAGE).status_code == 200
            assert client.get(f"{V1}/trailbase/latest/..%2F..%2F.env", headers=PAGE).status_code == 404
            assert client.get(f"{V1}/trailbase/2026-12-19/dnt-trailbase.gpkg", headers=PAGE).status_code == 404
        finally:
            owner.execute("DELETE FROM access.feature WHERE key = 'trailbase'")


@pytest.fixture
def bucket(monkeypatch):
    """A bucket set up, on this machine."""
    from fake_s3 import FakeBucket

    fake = FakeBucket()
    for name, value in (("s3_endpoint", fake.endpoint), ("s3_bucket", "stiflyt-test"), ("s3_access_key", "a-key"),
                        ("s3_secret_key", "its-secret"), ("s3_region", "hel1"), ("s3_addressing", "path"), ("s3_prefix", "")):
        monkeypatch.setattr(settings, name, value)
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "AWS_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    yield fake
    fake.close()


def test_with_a_bucket_the_days_are_kept_there_and_the_newest_on_the_disk(made, tmp_path, bucket, monkeypatch):
    import httpx

    conn, _ = made
    first = trailbase.build(conn, tmp_path, datetime(2026, 12, 20, 2, 0, tzinfo=UTC))
    assert first["bucket"] == {"days": 1}
    kept = bucket.objects["stiflyt-test"]
    assert {n for n in kept if n.startswith("trailbase/2026-12-20/")} == {f"trailbase/2026-12-20/{f}" for f in trailbase.FILES}
    second = trailbase.build(conn, tmp_path, datetime(2026, 12, 21, 2, 0, tzinfo=UTC))
    assert second["bucket"] == {"days": 2}
    # On the disk the newest day's files, and of the day before only what it was.
    assert (tmp_path / "2026-12-21" / "dnt-trailbase.gpkg").is_file()
    assert not (tmp_path / "2026-12-20" / "dnt-trailbase.gpkg").exists() and (tmp_path / "2026-12-20" / "about.json").is_file()
    assert [d["day"] for d in trailbase.available(tmp_path)] == ["2026-12-21", "2026-12-20"]

    monkeypatch.setattr(settings, "editor", AUTHOR)
    monkeypatch.setattr(settings, "trailbase_dir", tmp_path)
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner, TestClient(create_app()) as client:
        owner.execute("SET ROLE stiflyt2_owner")
        try:
            access.set_state(owner, "trailbase", "all", "test")
            assert client.get(f"{V1}/trailbase/latest/dnt-trailbase.gpkg", headers=PAGE).status_code == 200
            older = client.get(f"{V1}/trailbase/2026-12-20/dnt-trailbase.gpkg", headers=PAGE, follow_redirects=False)
            assert older.status_code == 307 and older.headers["location"].startswith(bucket.endpoint)
            got = httpx.get(older.headers["location"])
            assert got.status_code == 200 and got.content[:16] == b"SQLite format 3\x00"
        finally:
            owner.execute("DELETE FROM access.feature WHERE key = 'trailbase'")
