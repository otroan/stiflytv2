"""The search on the front page: a route of ours by its code, its name, or a place it passes. And the route editor's:
every route of ours, in use or not."""
import psycopg
import pytest
from conftest import role_dsn
from fastapi.testclient import TestClient

from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import places, routes, search

AUTHOR = "Test Editor"


@pytest.fixture
def conn(loaded):
    """A connection as the API role. Nothing a test does here is committed."""
    with psycopg.connect(role_dsn("stiflyt2_api")) as c:
        yield c
        c.rollback()


def candidate(conn, label):
    return conn.execute("SELECT id FROM source_index.route WHERE label = %s", (label,)).fetchone()[0]


def test_a_route_is_found_by_its_code_its_name_or_a_place_it_passes(conn):
    a = routes.make(conn, candidate(conn, "bre18"), AUTHOR)             # Arentzbu – Sprongdalshytta
    routes.make(conn, candidate(conn, "bre19"), AUTHOR)
    for hut in ("place:799507", "place:27269"):
        places.adopt(conn, hut, AUTHOR)
    got = search.routes(conn, "bre1")
    assert [r["code"] for r in got][:2] == ["bre18", "bre19"] and got[0]["area"] == "bre"
    assert search.routes(conn, "BRE19")[0]["code"] == "bre19"           # the code itself first
    # By a place it passes, and by the name its ends give it.
    passing = search.routes(conn, "sprongdal")
    assert passing[0]["code"] == "bre18" and passing[0]["passes"] == "Sprongdalshytta"
    assert "Sprongdalshytta" in passing[0]["name"]
    # By a name given it.
    routes.update(conn, a, routes.detail(conn, a)["version"], AUTHOR, name="Langturen over breen")
    assert search.routes(conn, "langturen")[0]["code"] == "bre18"
    assert search.routes(conn, "nowhere at all") == [] and search.routes(conn, "b") == []     # one letter says too little


def test_the_route_editor_finds_every_route_of_ours_in_use_or_not(conn):
    kept = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    routes.make(conn, candidate(conn, "bre19"), AUTHOR)
    winter = routes.make(conn, conn.execute("SELECT id FROM source_index.winter_route WHERE label = 'bre8v'").fetchone()[0], AUTHOR)
    # A route laid out here, which Turrutebasen has no candidate for, and which is given up since.
    ends = [(e["lon"], e["lat"]) for e in routes.detail(conn, kept)["ends"]][:2]
    old = routes.lay_out(conn, AUTHOR, ends, "bre97", "The old way round")
    routes.discontinue(conn, old, routes.detail(conn, old)["version"], AUTHOR, "given up for the reindeer", "2009-01-01")
    # The front page finds it too, says that it is discontinued, and has the routes in use first.
    assert [(r["code"], r["discontinued"]) for r in search.routes(conn, "bre97")] == [("bre97", True)]
    assert [(r["code"], r["discontinued"]) for r in search.routes(conn, "bre")] == [("bre18", False), ("bre19", False), ("bre97", True)]
    found = search.ours(conn, "bre97")
    assert [(r["code"], r["discontinued"], r["season"], r["name"]) for r in found] == [("bre97", True, "summer", "The old way round")]
    assert search.ours(conn, "old way")[0]["id"] == old                 # by part of its name
    # The code itself first, then the codes that begin so; a winter route among them, said to be of the winter.
    assert [r["code"] for r in search.ours(conn, "bre8v")] == ["bre8v"] and search.ours(conn, "bre8v")[0]["season"] == "winter"
    assert search.ours(conn, "bre8v")[0]["id"] == winter
    begun = [r["code"] for r in search.ours(conn, "BRE1")]
    assert begun[:2] == ["bre18", "bre19"] and "bre97" not in begun
    # Not published is found too, and says so; withdrawn is no route of ours.
    routes.unpublish(conn, kept, routes.detail(conn, kept)["version"], AUTHOR, "not ready")
    assert search.ours(conn, "bre18")[0]["unpublished"] is True
    assert search.routes(conn, "bre18") == []                           # not published: not shown on the front page
    routes.retire(conn, old, AUTHOR)
    assert search.ours(conn, "bre97") == [] and search.ours(conn, "b") == []


def test_the_search_is_asked_over_http(loaded, monkeypatch):
    monkeypatch.setattr(settings, "editor", AUTHOR)
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/search/routes", params={"q": "nowhere at all"}).json() == []
        assert client.get("/api/v1/search/routes", params={"q": ""}).status_code == 422
        assert client.get("/api/v1/search/ours", params={"q": "nowhere at all"}).json() == []
        assert client.get("/api/v1/search/ours", params={"q": ""}).status_code == 422
