"""The manual list: what a person is to look at in a route, said on the route itself. Put on and taken off in the
route editor, on the front page and by an assistant; drawn apart on the maps; settled when the route is said to be
done."""
import math

import psycopg
import pytest
from conftest import TEST_DB, role_dsn
from fastapi.testclient import TestClient
from test_mcp import call
from test_routes import mvt_features

from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import overview, routes
from stiflyt2.domain import undo as routes_undo
from stiflyt2.domain.places import Conflict, Invalid

AUTHOR = "Test Editor"
V1 = "/api/v1"
PAGE = {"X-Stiflyt-Through": "viewer"}


@pytest.fixture
def made(loaded):
    """bre18 made a route of ours for the test, and taken away after."""
    with psycopg.connect(role_dsn("stiflyt2_api"), autocommit=True) as conn:
        start = conn.execute("SELECT coalesce(max(txid), 0) FROM core.undo_log").fetchone()[0]
        with conn.transaction():
            route = str(routes.make(conn, conn.execute("SELECT id FROM source_index.route WHERE label = 'bre18'").fetchone()[0], AUTHOR))
        try:
            yield conn, route
        finally:
            while (latest := routes_undo.last(conn)) and latest["txid"] > start:
                with conn.transaction():
                    routes_undo.undo(conn, AUTHOR)


def _tile_says(conn, route: str) -> set[str]:
    """What the map's tiles say of the route's lines: the lists it is in."""
    lon, lat = conn.execute("""SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_PointOnSurface(ST_Collect(v.geom)), 4326) p
                               FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision v ON v.id = e.current_revision_id
                               WHERE l.route_id = %s) x""", (route,)).fetchone()
    z = 12
    x = int((lon + 180) / 360 * 2 ** z)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2 ** z)
    return {key for f in mvt_features(routes.tile(conn, z, x, y)) for key in ("ids", "manual_ids") if f"|{route}|" in f[key]}


def test_a_route_is_put_on_the_manual_list_and_settled_when_it_is_done(made):
    conn, route = made
    version = routes.detail(conn, route)["version"]
    with pytest.raises(Invalid, match="say what a person is to look at"):
        routes.to_manual(conn, route, version, AUTHOR, "  ")
    with pytest.raises(Conflict, match="not on the manual list"):
        routes.off_manual(conn, route, version, AUTHOR)
    with conn.transaction():
        routes.to_manual(conn, route, version, AUTHOR, "The book  names another hut:\n Høna, 4.7 km on.")
    told = routes.detail(conn, route)
    assert told["manual"] == "The book names another hut: Høna, 4.7 km on." and told["history"][0]["type"] == "route.manual"
    # In the area's list, and on the map in a list of its own besides the routes in use.
    assert next(r for r in overview.area(conn, "bre")["routes"] if r["id"] == route)["manual"] == told["manual"]
    assert _tile_says(conn, route) == {"ids", "manual_ids"}
    assert next(f for f in routes.collection(conn, area="bre")["features"] if any(r["id"] == route for r in f["properties"]["routes"]))["properties"]["manual"] is True
    # Said to be done, it is settled: off the list, and the history says so.
    with conn.transaction():
        routes.review(conn, route, told["version"], AUTHOR)
    done = routes.detail(conn, route)
    assert done["manual"] is None and [h["type"] for h in done["history"][:2]] == ["route.manual_off", "route.reviewed"]
    assert _tile_says(conn, route) == {"ids"}
    # Taken off by hand, and Undo puts it back.
    with conn.transaction():
        routes.to_manual(conn, route, done["version"], AUTHOR, "Ends 650 m from Storjorda")
    with conn.transaction():
        routes.off_manual(conn, route, routes.detail(conn, route)["version"], AUTHOR)
    assert routes.detail(conn, route)["manual"] is None
    with conn.transaction():
        routes_undo.undo(conn, AUTHOR)
    assert routes.detail(conn, route)["manual"] == "Ends 650 m from Storjorda"


def test_over_http_and_for_an_assistant(made, monkeypatch):
    _, route = made
    monkeypatch.setattr(settings, "editor", AUTHOR)
    with TestClient(create_app()) as client:
        version = client.get(f"{V1}/owned/routes/{route}", headers=PAGE).json()["version"]
        put = client.put(f"{V1}/owned/routes/{route}/manual", json={"version": version, "why": "Stops 4.4 km short of the hut"}, headers=PAGE)
        assert put.status_code == 200 and put.json()["manual"] == "Stops 4.4 km short of the hut"
        gone = client.delete(f"{V1}/owned/routes/{route}/manual", params={"version": put.json()["version"]}, headers=PAGE)
        assert gone.status_code == 200 and gone.json()["manual"] is None
        again = client.delete(f"{V1}/owned/routes/{route}/manual", params={"version": gone.json()["version"]}, headers={**PAGE, "X-Stiflyt-Lang": "nb"})
        assert again.status_code == 409 and "står ikke til manuell" in again.json()["detail"]
        said, refused = call(client, "manual", PAGE, route="bre18", why="Walked twice between the junctions")
        assert not refused and said["manual"] == "Walked twice between the junctions"
        said, refused = call(client, "manual", PAGE, route="bre18")
        assert not refused and said["manual"] is None


def test_a_reader_cannot_put_a_route_on_the_list(made, monkeypatch):
    _, route = made
    monkeypatch.setattr(settings, "editor", "")
    with psycopg.connect(dbname=TEST_DB, autocommit=True), TestClient(create_app()) as client:
        assert client.put(f"{V1}/owned/routes/{route}/manual", json={"version": 1, "why": "x"}, headers=PAGE).status_code in (401, 403)
