"""DNT's trails without a route number: which area they are of, how they hang together, and which are said to be local."""
import psycopg
import pytest
from conftest import TEST_DB, role_dsn
from fastapi.testclient import TestClient

from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import associations, routes
from stiflyt2.domain import undo as routes_undo
from stiflyt2.index import build
from stiflyt2.ops import undo, unnumbered
from stiflyt2.refusals import Invalid

AUTHOR = "Test Editor"
V1 = "/api/v1"


@pytest.fixture
def lost(loaded):
    """bre18's segments as if whoever reported them had given no number; and all of it put back after."""
    with psycopg.connect(settings.import_dsn) as c:
        ids = [i for (i,) in c.execute("""UPDATE source_index.trail_segment SET codes = '{f_19920701}',
                                                 maintainers = '{DNT,"DNT | DNT Drammen og Omegn"}'
                                          WHERE codes = '{bre18}' RETURNING id""")]
    build.build(force=True, only="unnumbered")
    yield sorted(ids)
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner:
        owner.execute("SET ROLE stiflyt2_owner")
        owner.execute("DELETE FROM ops.local_trail")
        # Nothing of it left as the editor's unsaved work: the walk through the pages comes on the same database.
        owner.execute("UPDATE ops.undo_log SET undone_at = now() WHERE tbl = 'local_trail' AND undone_at IS NULL")
    build.build(force=True, only="turrutebasen")


@pytest.fixture
def conn(lost):
    with psycopg.connect(role_dsn("stiflyt2_api"), autocommit=True) as c:
        yield c


def test_a_trail_with_no_number_is_of_the_area_of_the_nearest_route(conn, lost):
    assert lost
    assert conn.execute("SELECT DISTINCT area FROM source_index.unnumbered_segment WHERE segment_id = ANY(%s)",
                        (lost,)).fetchall() == [("bre",)]
    found = unnumbered.listed(conn, "BRE")
    mine = [g for g in found["trails"] if {s["id"] for s in g["segments"]} & set(lost)]
    assert sorted(s["id"] for g in mine for s in g["segments"]) == lost and found["near"] == found["not_ours"] == []
    assert {g["maintainer"] for g in mine} == {"DNT Drammen og Omegn"} and mine[0]["codes"] == ["f_19920701"]
    assert all(s["geometry"]["type"] == "LineString" for g in mine for s in g["segments"])
    # Those that reach a hut come first.
    assert [bool(g["huts"]) for g in found["trails"]] == sorted((bool(g["huts"]) for g in found["trails"]), reverse=True)
    assert unnumbered.listed(conn, "jot")["trails"] == []


def test_what_a_route_of_ours_runs_over_is_not_listed(conn, lost):
    start = conn.execute("SELECT coalesce(max(txid), 0) FROM core.undo_log").fetchone()[0]
    candidate = conn.execute("SELECT id FROM source_index.route WHERE label = 'bre18'").fetchone()[0]
    with conn.transaction():
        routes.make(conn, candidate, AUTHOR)
    try:
        assert not {s["id"] for g in unnumbered.listed(conn, "bre")["trails"] for s in g["segments"]} & set(lost)
    finally:
        while (latest := routes_undo.last(conn)) and latest["txid"] > start:
            with conn.transaction():
                routes_undo.undo(conn, AUTHOR)


def test_a_trail_said_to_be_local_is_apart_and_it_is_undone(conn, lost):
    with conn.transaction():
        assert unnumbered.say(conn, AUTHOR, lost[:1], "near") == {"kind": "near", "segments": 1}
    found = unnumbered.listed(conn, "bre")
    assert [s["id"] for g in found["near"] for s in g["segments"]] == lost[:1]
    assert lost[0] not in {s["id"] for g in found["trails"] for s in g["segments"]}
    with conn.transaction():
        assert undo.undo(conn, AUTHOR)["undone"] == "trails said to be near routes"
    assert unnumbered.listed(conn, "bre")["near"] == []
    with conn.transaction():
        unnumbered.say(conn, AUTHOR, lost, "not_ours")
    with conn.transaction():
        assert unnumbered.say(conn, AUTHOR, lost, None)["segments"] == len(lost)
    assert unnumbered.listed(conn, "bre")["near"] == []
    with pytest.raises(Invalid, match="no such trail"), conn.transaction():
        unnumbered.say(conn, AUTHOR, ["nowhere"], "near")


def test_over_http_it_is_for_one_with_the_feature(lost, monkeypatch):
    with TestClient(create_app()) as looking:
        assert looking.get(f"{V1}/unnumbered", params={"area": "bre"}).status_code == 403
    monkeypatch.setattr(settings, "editor", AUTHOR)
    with TestClient(create_app(), headers={"X-Stiflyt-Through": "viewer"}) as client:
        assert client.get(f"{V1}/unnumbered", params={"area": "bre"}).json()["trails"]
        assert client.put(f"{V1}/unnumbered/said", json={"segments": lost, "kind": "near"}).json()["segments"] == len(lost)
        # The answer is kept until something changes: this is something.
        found = client.get(f"{V1}/unnumbered", params={"area": "bre"}).json()
        assert {s["id"] for g in found["near"] for s in g["segments"]} == set(lost)
        # By association, however Turrutebasen spells it: Drammen's are found by its name on DNT's list.
        told = client.get(f"{V1}/unnumbered/associations").json()
        assert all(a["name"] != "DNT Drammen og Omegn" for a in told["associations"])        # all of it is said of
        by = client.get(f"{V1}/unnumbered", params={"association": "DNT Drammen og Omegn"}).json()
        assert by["trails"] == [] and {s["id"] for g in by["near"] for s in g["segments"]} == set(lost)
        assert client.get(f"{V1}/unnumbered").status_code == 422
        assert client.put(f"{V1}/unnumbered/said", json={"segments": lost, "kind": None}).json()["segments"] == len(lost)
        assert [a["name"] for a in client.get(f"{V1}/unnumbered/associations").json()["associations"]] == ["DNT Drammen og Omegn"]


def test_an_association_is_found_however_turrutebasen_spells_it(loaded):
    spelt = {"DNT | Skien Turlag": "DNT Skien Turlag", "POT | Porsgrunn og Omegn Turistforening": "Porsgrunn Turlag",
             "DNT | DNT Oslo og omegn, Nannestad Turlag": "Nannestad Turlag", "DNT | Sør-Helgeland": "DNT Sør-Helgeland",
             "DNT | DNT Sør": "DNT Sør", "Sogndal Turlag": "Sogndal Turlag", "DNTD": "DNT Drammen og Omegn",
             "DNT | Polarsirkelen Turlag": "DNT Rana og Omegn",
             "DNT | Tvestestrand og Vegårshei Turlag": "Tvedestrand og Vegårshei Turlag",
             "DNT | Stavanger Turistforening, Sandnes kommune": "DNT Stavanger og Omegn",
             "Hamar og Hedemarken Turistforening (HHT) Ringsaker krets": "Ringsaker krets",
             # Not on DNT's list, or no association at all.
             "DNT": None, "Gvarv Turlag": None, "Hurdal turlag": None, "Sola kommune": None, "Vik kommune": None}
    with psycopg.connect(role_dsn("stiflyt2_api")) as c:
        for name, is_ in spelt.items():
            place = c.execute(f"SELECT {associations.sql('%(m)s::text')}", {"m": name}).fetchone()[0]
            assert (associations.NAMES[place - 1] if place else None) == is_, name
    assert len(associations.NAMES) == len(set(associations.NAMES)) == 155
