"""Who manages the land the routes cross: the municipalities and counties, the protected areas, reindeer herding and
the wild reindeer areas, from fixtures cut from the real deliveries round the test routes at Arentzbu in Breheimen
(tests/fixtures/build-authorities.sh). No reindeer are herded there: of that, a piece of a district and the licensed
area of a tame reindeer company, elsewhere."""
import httpx
import psycopg
import pytest
from conftest import HTTP_CLIENT, TEST_DB, Nibio, role_dsn
from fastapi.testclient import TestClient
from test_mcp import call, rpc

from stiflyt2 import access
from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import routes
from stiflyt2.domain import undo as routes_undo
from stiflyt2.domain.places import Invalid
from stiflyt2.importer import core, refresh
from stiflyt2.importer.adapters import admin, naturbase, reindrift
from stiflyt2.ops import authorities, routecard

AUTHOR = "Test Editor"
V1 = "/api/v1"
PAGE = {"X-Stiflyt-Through": "viewer"}


def nibio(monkeypatch, server):
    real = HTTP_CLIENT
    monkeypatch.setattr(reindrift.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(server), **kw))


@pytest.fixture
def managed(loaded):
    """The registers of who manage the land are imported with the rest, and indexed."""


@pytest.fixture
def route(managed):
    """bre18 made a route of ours for the test, and taken away after."""
    with psycopg.connect(role_dsn("stiflyt2_api"), autocommit=True) as conn:
        start = conn.execute("SELECT coalesce(max(txid), 0) FROM core.undo_log").fetchone()[0]
        with conn.transaction():
            made = str(routes.make(conn, conn.execute("SELECT id FROM source_index.route WHERE label = 'bre18'").fetchone()[0], AUTHOR))
        try:
            yield conn, made
        finally:
            while (latest := routes_undo.last(conn)) and latest["txid"] > start:
                with conn.transaction():
                    routes_undo.undo(conn, AUTHOR)


def test_the_registers_are_read_as_they_are_delivered(managed):
    with psycopg.connect(role_dsn("stiflyt2_api")) as conn:
        towns = dict(conn.execute("SELECT DISTINCT name, county FROM source_index.municipality").fetchall())
        assert towns == {"Luster": "Vestland", "Skjåk": "Innlandet - Sisdajve"}
        park = conn.execute("""SELECT DISTINCT name, kind, manager, manager_kind, regulation, factsheet FROM source_index.protected_area
                               WHERE id = 'VV00002830'""").fetchall()
        assert park == [("Breheimen nasjonalpark", "nasjonalpark", "Breheimen nasjonalparkstyre", "nasjonalparkstyre",
                         "https://lovdata.no/forskrift/2009-08-07-1064", "https://faktaark.naturbase.no/?id=VV00002830")]
        wild = conn.execute("SELECT DISTINCT area, board FROM source_index.wild_reindeer WHERE function = 'leveområde'").fetchall()
        assert wild == [("Reinheimen-Breheimen", "Reinheimen-Breheimen")]
        herding = conn.execute("SELECT DISTINCT kind, code, name FROM source_index.reindeer_herding ORDER BY 1").fetchall()
        assert herding == [("district", "WZ", "Skjomen"), ("licence", "ØA", "Lom Tamreinlag AS")]
        # Kept in pieces of a few hundred points, so that a route is held against the pieces it meets.
        assert conn.execute("SELECT max(ST_NPoints(geom)) FROM source_index.protected_area").fetchone()[0] <= 256


def test_who_manages_the_land_along_a_route_in_the_order_it_crosses_it(route):
    conn, made = route
    f = authorities.along(conn, made)
    assert f["route"]["code"] == "bre18" and f["not_loaded"] == [] and f["outside"] == []
    # The whole route is in a municipality, each span once, in order along it.
    assert [m["name"] for m in f["municipalities"]] and {m["name"] for m in f["municipalities"]} <= {"Luster", "Skjåk"}
    assert abs(sum(m["metres"] for m in f["municipalities"]) - f["metres"]) <= 2
    firsts = [m["spans"][0]["from_m"] for m in f["municipalities"]]
    assert firsts == sorted(firsts) and firsts[0] == 0
    assert f["counties"][0]["council"] in ("Vestland county municipality", "Innlandet county municipality")
    park = next(p for p in f["protected"] if p["id"] == "VV00002830")
    assert park["manager"] == "Breheimen nasjonalparkstyre" and park["manager_said"] == "national park board"
    assert park["kind_said"] == "national park" and park["metres"] > 0 and park["lines"]
    wild = f["wild_reindeer"][0]
    assert wild["area"] == "Reinheimen-Breheimen" and wild["board"] == "Reinheimen-Breheimen"
    assert all(0 <= s["from_m"] <= s["to_m"] <= f["metres"] for m in f["municipalities"] + f["protected"] for s in m["spans"])
    assert f["reindeer_herding"] == []


def test_a_part_of_a_route(route):
    conn, made = route
    f = authorities.along(conn, made, 1000, 3000)
    assert (f["from_m"], f["to_m"]) == (1000, 3000)
    assert abs(sum(m["metres"] for m in f["municipalities"]) - 2000) <= 2
    assert all(1000 <= s["from_m"] <= s["to_m"] <= 3000 for m in f["municipalities"] + f["protected"] for s in m["spans"])
    with pytest.raises(Invalid, match="say a part of it"):
        authorities.along(conn, made, 3000, 1000)
    with pytest.raises(Invalid, match="say a part of it"):
        authorities.along(conn, made, 0, f["metres"] + 1000)


def test_who_manages_the_land_at_a_spot(route):
    conn, _ = route
    lon, lat = conn.execute("""SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_PointOnSurface(geom), 4326) AS p
                               FROM source_index.reindeer_herding WHERE code = 'ØA' LIMIT 1) x""").fetchone()
    there = authorities.at(conn, lon, lat)
    assert [(h["name"], h["kind_said"]) for h in there["reindeer_herding"]] == [("Lom Tamreinlag AS", "licensed reindeer herding")]
    assert there["municipality"] is None            # Lom is not among the fixtures
    hut = conn.execute("""SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_PointOnSurface(geom), 4326) AS p
                          FROM source_index.protected_area WHERE id = 'VV00002830' LIMIT 1) x""").fetchone()
    there = authorities.at(conn, *hut)
    assert "Breheimen nasjonalpark" in [p["name"] for p in there["protected"]] and there["municipality"]["name"] in ("Luster", "Skjåk")


def test_an_areas_routes_and_who_manages_the_land_each_crosses(route):
    conn, made = route
    f = authorities.area(conn, "bre")
    mine = next(r for r in f["routes"] if r["id"] == made)
    assert mine["municipalities"] and "Reinheimen-Breheimen" in mine["wild_reindeer"]
    held = [h for h in f["authorities"] if "bre18" in h["routes"]]
    assert {h["about"] for h in held} >= {"municipalities", "wild_reindeer"}
    assert [h["about"] for h in f["authorities"]] == sorted((h["about"] for h in f["authorities"]),
                                                           key=["protected", "reindeer_herding", "wild_reindeer", "municipalities"].index)


def test_the_map_draws_the_areas(route):
    conn, _ = route
    assert authorities.tile(conn, 5, 17, 8) == b""             # too far out
    # The tile with Arentzbu at zoom 10.
    lon, lat = conn.execute("SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_PointOnSurface(geom), 4326) AS p "
                            "FROM source_index.protected_area WHERE id = 'VV00002830' LIMIT 1) x").fetchone()
    import math
    n = 2 ** 10
    x, y = int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    body = authorities.tile(conn, 10, x, y)
    assert b"protected" in body and b"wild" in body


def test_a_route_card_says_who_manages_the_land(route):
    conn, made = route
    card = routecard.gather(conn, made, ["authorities"])
    page = routecard.render(card)
    assert "Who manages the land" in page and "Breheimen nasjonalparkstyre" in page and "Reinheimen-Breheimen" in page
    # Only for one who has the feature.
    assert "authorities" not in routecard.chosen("authorities", lambda feature: feature != "authorities")


def test_a_response_that_does_not_hold_every_feature_is_refused(loaded, monkeypatch):
    nibio(monkeypatch, Nibio(short=True))
    with pytest.raises(core.ImportRejected, match="holds 1 of 2 features"):
        reindrift.run()


def test_the_registers_are_brought_up_to_date_each_night(managed, monkeypatch):
    with psycopg.connect(settings.import_dsn) as conn:
        active = dict(conn.execute("SELECT source_key, snapshot_id::text FROM import_control.active_snapshot").fetchall())
    asked = []
    for (module, name), key in zip(((admin, "kommuner"), (admin, "fylker"), (naturbase, "vern"), (naturbase, "villrein"),
                                    (reindrift, "run")), ("kommuner", "fylker", "vern", "villrein", "reindrift"), strict=True):
        monkeypatch.setattr(module, name, lambda *a, _n=name, _k=key, **k: asked.append(_n) or core.Result(active[_k], True, {}, {}))
    checks = {c.source_key: c.outcome for key in ("kommuner", "fylker", "vern", "villrein", "reindrift") for c in refresh.run(key)}
    assert checks == dict.fromkeys(("fylker", "kommuner", "reindrift", "vern", "villrein"), "unchanged")
    assert sorted(asked) == ["fylker", "kommuner", "run", "vern", "villrein"]


def test_over_http_and_for_an_assistant(route, monkeypatch):
    _, made = route
    monkeypatch.setattr(settings, "editor", AUTHOR)
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner, TestClient(create_app()) as client:
        owner.execute("SET ROLE stiflyt2_owner")
        try:
            # Given to nobody until it is said: then for everybody let in, as public registers hold nobody's personal data.
            assert "authorities" not in client.get(f"{V1}/auth/me").json()["features"]
            assert client.get(f"{V1}/authorities/along", params={"route": made}, headers=PAGE).status_code == 403
            access.set_state(owner, "authorities", "all", "test")
            assert "authorities" in client.get(f"{V1}/auth/me").json()["features"]
            along = client.get(f"{V1}/authorities/along", params={"route": made}, headers=PAGE).json()
            assert along["route"]["code"] == "bre18" and along["protected"]
            part = client.get(f"{V1}/authorities/along", params={"route": made, "from_m": 500, "to_m": 400}, headers=PAGE)
            assert part.status_code == 422
            nb = client.get(f"{V1}/authorities/along", params={"route": made}, headers={**PAGE, "X-Stiflyt-Lang": "nb"}).json()
            assert next(p for p in nb["protected"] if p["id"] == "VV00002830")["manager_said"] == "nasjonalparkstyre"
            area = client.get(f"{V1}/authorities/area", params={"area": "bre"}, headers=PAGE).json()
            assert any(r["code"] == "bre18" for r in area["routes"])
            said, refused = call(client, "route_authorities", PAGE, route="bre18", from_km=0, to_km=1)
            assert not refused and said["to_m"] == 1000 and "lines" not in str(said)
            said, refused = call(client, "authorities_at", PAGE, at=[along["protected"][0]["lines"][0][0][0], along["protected"][0]["lines"][0][0][1]])
            assert not refused and said["protected"]
            said, refused = call(client, "authorities_at", PAGE)
            assert refused and "say a place or a spot" in said
            said, refused = call(client, "area_authorities", PAGE, area="bre")
            assert not refused and said["authorities"]
            # Switched off, it is gone: the endpoints, and the tools.
            access.set_state(owner, "authorities", "off", "test")
            assert client.get(f"{V1}/authorities/along", params={"route": made}, headers=PAGE).status_code == 403
            assert "route_authorities" not in {t["name"] for t in rpc(client, "tools/list", None, PAGE)["result"]["tools"]}
        finally:
            owner.execute("DELETE FROM access.feature WHERE key = 'authorities'")
