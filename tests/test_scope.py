"""What one may change, where it is limited: to areas, and to the routes of associations. Each change is checked as
it is kept, from what it touched; one that reaches anything else is refused, and nothing of it is kept."""
import re
from contextlib import contextmanager

import psycopg
import pytest
from conftest import TEST_DB, role_dsn
from fastapi.testclient import TestClient

from stiflyt2 import access, scope
from stiflyt2.api import auth
from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import numbers, routes, undo

KARI, KARI_EMAIL = "Kari Nordmann", "kari@example.org"
SETUP = "Scope Setup"


def candidate(conn, label):
    return conn.execute("SELECT id FROM source_index.route WHERE label = %s", (label,)).fetchone()[0]


def kari(**may):
    return access.Person(KARI, "editor", KARI_EMAIL, features=frozenset({"routes", "signs", "issues"}),
                         **{k: frozenset(v) for k, v in may.items()})


@contextmanager
def acting(person):
    token = scope.CURRENT.set(person)
    try:
        yield
    finally:
        scope.CURRENT.reset(token)


def checked():
    return scope.Checked.connect(role_dsn("stiflyt2_api"))


def test_a_change_outside_the_areas_one_may_change_is_refused_and_nothing_of_it_kept(loaded):
    with checked() as conn, acting(kari(may_areas={"jot"})):
        routes.make(conn, candidate(conn, "bre18"), KARI)
        with pytest.raises(scope.OutOfScope, match="this reaches bre18, which you may not change: you may change the "
                                                    "routes in jot"):
            conn.commit()
        assert not conn.execute("SELECT 1 FROM core.route WHERE code = 'bre18' AND status = 'active'").fetchone()
    with checked() as conn, acting(kari(may_areas={"bre", "jot"})):
        routes.make(conn, candidate(conn, "bre18"), KARI)
        scope.check(conn, scope.CURRENT.get())          # in Breheimen: hers to change
        conn.rollback()
    # One with no limit, and a script with nobody in particular, are not checked.
    with checked() as conn, acting(kari()):
        routes.make(conn, candidate(conn, "bre18"), KARI)
        scope.check(conn, scope.CURRENT.get())
        conn.rollback()


def test_another_associations_route_is_refused_and_a_route_that_names_nobody_is_anybodys_in_its_area(loaded):
    with checked() as conn, acting(kari(may_maintainers={"DNT | Somebody Else"})):
        made = routes.make(conn, candidate(conn, "bre18"), KARI)
        routes.update(conn, made, routes.detail(conn, made)["version"], KARI, maintainers=["DNT | Luster Turlag"], everywhere=True)
        with pytest.raises(scope.OutOfScope, match=re.escape("you may change the routes DNT | Somebody Else maintains")):
            conn.commit()
    # One association however it is spelt: "DNT | Luster Turlag" is "luster  turlag".
    with checked() as conn, acting(kari(may_maintainers={"luster  turlag"})):
        made = routes.make(conn, candidate(conn, "bre18"), KARI)
        routes.update(conn, made, routes.detail(conn, made)["version"], KARI, maintainers=["DNT | Luster Turlag"], everywhere=True)
        scope.check(conn, scope.CURRENT.get())
        conn.rollback()
    with checked() as conn, acting(kari(may_areas={"bre"}, may_maintainers={"DNT | Somebody Else"})):
        with conn.transaction() as tried:
            ends = [(e["lon"], e["lat"]) for e in routes.detail(conn, routes.make(conn, candidate(conn, "bre18"), SETUP))["ends"]]
            raise psycopg.Rollback(tried)
        laid = routes.lay_out(conn, KARI, ends, numbers.next_free(conn, "bre"))
        assert routes.detail(conn, laid)["maintained_by"] == []
        scope.check(conn, scope.CURRENT.get())          # nobody named yet: hers, in her area
        conn.rollback()


def test_a_stretch_shared_with_another_associations_route_is_for_one_who_may_change_both(loaded):
    """bre21 and bre62 share their stretches: the one is hers, the other is not."""
    with psycopg.connect(role_dsn("stiflyt2_api")) as setup:
        mine = routes.make(setup, candidate(setup, "bre21"), SETUP)
        theirs = routes.make(setup, candidate(setup, "bre62"), SETUP)
        routes.update(setup, mine, routes.detail(setup, mine)["version"], SETUP, maintainers=["DNT | Mine"], everywhere=True)
        routes.update(setup, theirs, routes.detail(setup, theirs)["version"], SETUP, maintainers=["DNT | Theirs"], everywhere=True)
        shared = setup.execute("""SELECT a.edge_id::text FROM core.route_leg a JOIN core.route_leg b ON b.edge_id = a.edge_id
                                  WHERE a.route_id = %s AND b.route_id = %s LIMIT 1""", (mine, theirs)).fetchone()[0]
    try:
        her = kari(may_areas={"bre"}, may_maintainers={"DNT | Mine"})
        with checked() as conn, acting(her):
            routes.update(conn, mine, routes.detail(conn, mine)["version"], KARI, name="Hers to name")
            scope.check(conn, her)                      # her own route: hers
            conn.rollback()
            routes.set_stretch(conn, shared, KARI, marked=False)
            with pytest.raises(scope.OutOfScope, match="this reaches bre62, which you may not change"):
                conn.commit()
        # Taking her own route over to another association is not hers either: as it was, it was hers; as it is, not.
        with checked() as conn, acting(her):
            routes.update(conn, mine, routes.detail(conn, mine)["version"], KARI, maintainers=["DNT | Theirs"], everywhere=True)
            with pytest.raises(scope.OutOfScope, match="bre21"):
                conn.commit()
        # One who may change both may.
        with checked() as conn, acting(kari(may_maintainers={"DNT | Mine", "DNT | Theirs"})):
            routes.set_stretch(conn, shared, KARI, marked=False)
            scope.check(conn, scope.CURRENT.get())
            conn.rollback()
    finally:
        with psycopg.connect(role_dsn("stiflyt2_api")) as setup:
            while undo.last(setup, undo.whose(SETUP)):
                undo.undo(setup, SETUP)
                setup.commit()
            assert not setup.execute("SELECT 1 FROM core.route WHERE id IN (%s, %s) AND status = 'active'", (mine, theirs)).fetchone()


@pytest.fixture
def owner(loaded):
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as conn:
        conn.execute("SET ROLE stiflyt2_owner")
        yield conn
        conn.execute("DELETE FROM access.person WHERE email LIKE '%@example.org'")


def test_over_http_and_through_an_assistant_a_change_outside_is_refused_and_one_is_told_what_one_may_change(owner, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "client-id")
    monkeypatch.setattr(settings, "session_secret", "a secret for the tests only")
    monkeypatch.setattr(settings, "public_url", "https://testserver")
    monkeypatch.setattr(auth, "REMEMBER_S", 0)
    access.add(owner, KARI_EMAIL, KARI, "editor", "test")
    access.limit(owner, KARI_EMAIL, ["jot"], None)
    hers = {"Authorization": f"Bearer {access.new_token(owner, KARI_EMAIL, 'api', 'for the test')}"}
    with TestClient(create_app(), base_url="https://testserver") as client:
        me = client.get("/api/v1/auth/me", headers=hers).json()
        assert me["may_change"] == {"areas": ["jot"], "maintainers": None}
        found = client.get("/api/v1/routes", params={"q": "bre18"}, headers=hers).json()[0]
        refused = client.post("/api/v1/owned/routes", json={"candidate_id": found["id"]}, headers=hers)
        assert refused.status_code == 403 and "bre18, which you may not change" in refused.json()["detail"]
        assert client.get(f"/api/v1/routes/{found['id']}", headers=hers).json()["owned_route_id"] is None
        said = client.post("/mcp", headers=hers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                       "params": {"name": "make_yours", "arguments": {"turrutebasen": "bre18"}}}).json()
        assert said["result"]["isError"] and "you may change the routes in jot" in said["result"]["content"][0]["text"]
    # Without the limit she may.
    access.limit(owner, KARI_EMAIL, None, None)
    assert owner.execute("SELECT may_areas, may_maintainers FROM access.person WHERE email = %s", (KARI_EMAIL,)).fetchone() == (None, None)


def test_the_associations_are_listed_however_the_routes_spell_them_and_a_name_no_route_has_is_said(owner):
    with psycopg.connect(role_dsn("stiflyt2_api")) as setup:
        one = routes.make(setup, candidate(setup, "bre21"), SETUP)
        other = routes.make(setup, candidate(setup, "bre62"), SETUP)
        routes.update(setup, one, routes.detail(setup, one)["version"], SETUP, maintainers=["DNT | Luster Turlag"], everywhere=True)
        routes.update(setup, other, routes.detail(setup, other)["version"], SETUP, maintainers=["Luster  turlag"], everywhere=True)
        setup.commit()
    try:
        access.add(owner, KARI_EMAIL, KARI, "editor", "test")
        assert access.limit(owner, KARI_EMAIL, ["bre"], ["DNT | luster turlag", "Nobody's Turlag"]) == ["Nobody's Turlag"]
        luster = next(a for a in access.associations(owner) if a["association"] and scope.association(a["association"]) == "luster turlag")
        assert {s["name"] for s in luster["spellings"]} >= {"DNT | Luster Turlag", "Luster  turlag"}
        assert luster["areas"]["bre"] >= 2
        assert luster["people"] == [{"name": KARI, "areas": ["bre"]}]
    finally:
        with psycopg.connect(role_dsn("stiflyt2_api")) as setup:
            while undo.last(setup, undo.whose(SETUP)):
                undo.undo(setup, SETUP)
                setup.commit()


def test_a_route_taken_from_turrutebasen_spells_each_association_as_the_routes_do(loaded):
    with psycopg.connect(role_dsn("stiflyt2_api")) as conn:
        for label, said in (("bre21", "DNT | Luster Turlag"), ("bre62", "DNT | Luster Turlag"), ("bre18", "Luster  turlag")):
            made = routes.make(conn, candidate(conn, label), SETUP)
            routes.update(conn, made, None, SETUP, maintainers=[said], everywhere=True)
        spelt = routes.spelling(conn)
        assert spelt(["LUSTER TURLAG", "DNT", "DNT | Somebody New"]) == ["DNT", "DNT | Luster Turlag", "DNT | Somebody New"]
        conn.rollback()


def test_an_association_is_the_same_in_sql_as_in_python(loaded):
    names = ["DNT | DNT Oslo og Omegn", " DNT Oslo  og omegn ", "DNT", "dnt | Luster Turlag", "Trolltunga as"]
    with psycopg.connect(role_dsn("stiflyt2_api")) as conn:
        said = conn.execute(f"SELECT {scope.association_sql('x')} FROM unnest(%s::text[]) WITH ORDINALITY u(x, n) ORDER BY n",
                            (names,)).fetchall()
    assert [s for (s,) in said] == [scope.association(n) for n in names] == [
        "dnt oslo og omegn", "dnt oslo og omegn", "dnt", "luster turlag", "trolltunga as"]
