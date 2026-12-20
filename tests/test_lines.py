"""Where the routes go, a feature of its own (`lines`): one who changes the routes may be let change what is said of
them, their states and the places' names, and not their lines, ends and junctions, where places lie, nor which routes
there are. Refused by the service, over HTTP and for an assistant, with a sentence that says so."""
import psycopg
import pytest
from conftest import TEST_DB, role_dsn
from fastapi.testclient import TestClient

from stiflyt2 import access
from stiflyt2.api import auth
from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import routes
from stiflyt2.domain import undo as routes_undo

ANNE, ANNE_EMAIL = "Anne Inspektør", "anne@example.org"
SETUP = "Lines Setup"


@pytest.fixture
def made(loaded):
    """bre18 made a route of ours, and taken away after; Anne listed as an editor who may not change the lines."""
    with psycopg.connect(role_dsn("stiflyt2_api"), autocommit=True) as conn, \
         psycopg.connect(dbname=TEST_DB, autocommit=True) as owner:
        owner.execute("SET ROLE stiflyt2_owner")
        start = conn.execute("SELECT coalesce(max(txid), 0) FROM core.undo_log").fetchone()[0]
        with conn.transaction():
            route = str(routes.make(conn, conn.execute("SELECT id FROM source_index.route WHERE label = 'bre18'").fetchone()[0], SETUP))
        access.add(owner, ANNE_EMAIL, ANNE, "editor", "test")
        access.grant(owner, ANNE_EMAIL, "lines", False, "test")
        try:
            yield owner, conn, route
        finally:
            access.remove(owner, ANNE_EMAIL)
            while (latest := routes_undo.last(conn)) and latest["txid"] > start:
                with conn.transaction():
                    routes_undo.undo(conn, SETUP)


def test_the_editor_role_has_the_lines_and_one_may_be_denied_them():
    assert "lines" in access.BUILT_IN["editor"]
    full = access.Person("Ola", "editor", features=frozenset({"routes", "lines"}))
    said = access.Person("Anne", "editor", features=frozenset({"routes"}))
    assert full.lines and full.edits and not said.lines and said.edits
    assert not access.Person("Kari", "operations", features=frozenset({"lines"})).lines     # the lines alone are nothing


def test_over_http_what_is_said_may_be_changed_and_where_it_goes_may_not(made, monkeypatch):
    owner, conn, route = made
    monkeypatch.setattr(settings, "google_client_id", "client-id")
    monkeypatch.setattr(settings, "session_secret", "a secret for the tests only")
    monkeypatch.setattr(settings, "public_url", "https://testserver")
    monkeypatch.setattr(auth, "REMEMBER_S", 0)
    hers = {"Authorization": f"Bearer {access.new_token(owner, ANNE_EMAIL, 'api', 'for the test')}"}
    with TestClient(create_app(), base_url="https://testserver") as client:
        me = client.get("/api/v1/auth/me", headers=hers).json()
        assert "routes" in me["features"] and "lines" not in me["features"]
        assert client.get("/api/v1/editing", headers=hers).json()["lines"] is False
        now = client.get(f"/api/v1/owned/routes/{route}", headers=hers).json()
        # What is said of the route: yes.
        renamed = client.patch(f"/api/v1/owned/routes/{route}", json={"version": now["version"], "name": "Inspektørens rute"}, headers=hers)
        assert renamed.status_code == 200 and renamed.json()["name"] == "Inspektørens rute"
        manual = client.put(f"/api/v1/owned/routes/{route}/manual", json={"version": renamed.json()["version"], "why": "Se på skiltene"}, headers=hers)
        assert manual.status_code == 200
        # Where it goes: no, and nothing of it is kept.
        end = next(e for e in manual.json()["ends"])
        moved = client.post(f"/api/v1/owned/routes/{route}/end", json={"version": manual.json()["version"], "end": end["id"],
                                                                     "lon": end["lon"] + 0.01, "lat": end["lat"]}, headers=hers)
        assert moved.status_code == 403 and "not where they go" in moved.json()["detail"]
        assert client.delete(f"/api/v1/owned/routes/{route}", params={"why": "test"}, headers=hers).status_code == 403
        assert client.get(f"/api/v1/owned/routes/{route}", headers=hers).json()["length"] == now["length"]
        # A place: its name yes, where it lies no.
        place = conn.execute("SELECT p.id::text, p.version FROM core.place p JOIN core.node n ON n.place_id = p.id "
                             "WHERE p.status = 'confirmed' LIMIT 1").fetchone()
        if place:
            assert client.patch(f"/api/v1/places/{place[0]}", json={"version": place[1], "lon": 7.5, "lat": 61.7}, headers=hers).status_code == 403
        # For an assistant the same.
        said = client.post("/mcp", headers=hers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                       "params": {"name": "move_end", "arguments": {"route": route, "end": end["id"],
                                                                                                    "lon": end["lon"] + 0.01, "lat": end["lat"], "dry_run": False}}}).json()
        assert said["result"]["isError"] and "not where they go" in said["result"]["content"][0]["text"]
        said = client.post("/mcp", headers=hers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                                       "params": {"name": "set_state", "arguments": {"route": route, "state": "withdrawn",
                                                                                                     "the_person_said_so": True}}}).json()
        assert said["result"]["isError"] and "not where they go" in said["result"]["content"][0]["text"]
        said = client.post("/mcp", headers=hers, json={"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                                       "params": {"name": "describe_route", "arguments": {"route": route, "grading": "B"}}}).json()
        assert not said["result"]["isError"]
