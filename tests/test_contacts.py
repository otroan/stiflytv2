"""Who maintains, and who to ask there: the associations for everybody, the people in them for those with the feature."""
import psycopg
import pytest
from conftest import TEST_DB, role_dsn
from fastapi.testclient import TestClient

from stiflyt2 import access, scope
from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import association_pages, associations
from stiflyt2.ops import contacts
from stiflyt2.refusals import Invalid, NotFound

AUTHOR = "Test Editor"
V1 = "/api/v1"
KARI = {"association": "Troms Turlag", "area": None, "name": "Kari Prøve", "email": "kari@example.org", "phone": "+47 900 00 000",
        "note": "merking"}


@pytest.fixture
def conn(loaded):
    with psycopg.connect(role_dsn("stiflyt2_api"), autocommit=True) as c:
        yield c
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner:
        owner.execute("SET ROLE stiflyt2_owner")
        owner.execute("DELETE FROM ops.association_contact")


def test_every_association_has_its_page_and_no_address_is_a_persons():
    assert set(association_pages.PAGES) == set(associations.NAMES)
    assert len({page for page, _ in association_pages.PAGES.values()}) == len(association_pages.PAGES)
    assert all(mail is None or "@" in mail for _, mail in association_pages.PAGES.values())


def test_a_maintainers_name_is_its_association_however_it_is_spelt(conn):
    with psycopg.connect(settings.import_dsn) as c:
        said = c.execute("SELECT name, association FROM source_index.maintainer WHERE association IS NOT NULL").fetchall()
    found = contacts.directory(conn)
    assert said and all(found["names"][name] == association for name, association in said)
    assert "DNT" not in found["names"]
    troms = next(a for a in found["associations"] if a["name"] == "Senja Turlag")
    assert troms["parent"] == "Troms Turlag" and troms["page"].startswith("https://www.dnt.no/dnt-der-du-er/")


def test_somebody_is_written_down_changed_and_gone_for_good(conn):
    made = contacts.add(conn, AUTHOR, **{**KARI, "area": "TRO", "name": "  Kari   Prøve "})
    assert (made["name"], made["area"], made["said_by"]) == ("Kari Prøve", "tro", AUTHOR)
    assert contacts.change(conn, AUTHOR, made["id"], **{**KARI, "phone": None})["area"] is None
    assert [c["phone"] for c in contacts.listed(conn)] == [None]
    contacts.remove(conn, AUTHOR, made["id"])
    assert contacts.listed(conn) == []
    with pytest.raises(NotFound):
        contacts.remove(conn, AUTHOR, made["id"])
    # What was said of them is nowhere: not in the undo log, and not in what is told of it.
    assert conn.execute("SELECT count(*) FROM ops.undo_log WHERE tbl = 'association_contact'").fetchone() == (0,)
    told = conn.execute("SELECT type, payload::text FROM ops.event WHERE subject = 'contact' AND subject_id = %s ORDER BY seq",
                        (made["id"],)).fetchall()
    assert [t for t, _ in told] == ["contact.added", "contact.changed", "contact.removed"]
    assert not any(word in payload for _, payload in told for word in ("Kari", "example.org", "900"))


@pytest.mark.parametrize("wrong", [{"association": "Hurdal turlag"}, {"name": " "}, {"email": "nobody"}, {"phone": "ring me"}])
def test_what_cannot_be_right_is_refused(conn, wrong):
    with pytest.raises(Invalid):
        contacts.add(conn, AUTHOR, **{**KARI, **wrong})


def test_one_limited_to_some_areas_writes_down_only_theirs(conn):
    hers = access.Person("Area Contact", "editor", may_areas=frozenset({"tro"}))
    token = scope.CURRENT.set(hers)
    try:
        made = contacts.add(conn, "Area Contact", **{**KARI, "area": "tro"})
        for area in (None, "nar"):
            with pytest.raises(scope.OutOfScope, match="tro"):
                contacts.add(conn, "Area Contact", **{**KARI, "area": area})
        with pytest.raises(scope.OutOfScope):
            contacts.change(conn, "Area Contact", made["id"], **{**KARI, "area": None})
    finally:
        scope.CURRENT.reset(token)
    token = scope.CURRENT.set(access.Person("Of Troms", "editor", may_maintainers=frozenset({"DNT | Troms Turlag"})))
    try:
        contacts.add(conn, "Of Troms", **KARI)
        with pytest.raises(scope.OutOfScope):
            contacts.add(conn, "Of Troms", **{**KARI, "association": "Voss Utferdslag"})
    finally:
        scope.CURRENT.reset(token)


def test_over_http_the_people_are_for_those_with_the_feature(conn, monkeypatch):
    with TestClient(create_app()) as looking:
        assert looking.get(f"{V1}/associations").json()["associations"]
        assert looking.get(f"{V1}/contacts").status_code == 403
        assert looking.post(f"{V1}/contacts", json=KARI).status_code == 403
    monkeypatch.setattr(settings, "editor", AUTHOR)
    with TestClient(create_app(), headers={"X-Stiflyt-Through": "viewer"}) as client:
        made = client.post(f"{V1}/contacts", json=KARI)
        assert made.status_code == 201
        one = f"{V1}/contacts/{made.json()['id']}"
        assert client.put(one, json={**KARI, "area": "tro"}).json()["area"] == "tro"
        assert client.put(one, json={**KARI, "phone": "x"}).status_code == 422
        assert [c["name"] for c in client.get(f"{V1}/contacts").json()["contacts"]] == ["Kari Prøve"]
        assert client.delete(one).status_code == 204 and client.delete(one).status_code == 404
