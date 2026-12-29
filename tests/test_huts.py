"""The huts as UT.no says them: its list and its pages read, held against our places, and what a person says."""
import datetime as dt
import json

import httpx
import psycopg
import pytest
from conftest import HTTP_CLIENT, TEST_DB, role_dsn
from fastapi.testclient import TestClient

from stiflyt2 import huts as utno_huts
from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import places
from stiflyt2.domain import undo as routes_undo
from stiflyt2.ops import huts, undo
from stiflyt2.refusals import Conflict, NotFound

AUTHOR = "Test Editor"
V1 = "/api/v1"
LON, LAT = 7.77, 61.70
CABIN = {"__typename": "Cabin", "id": 10, "status": "PUBLIC", "name": "Prøvebu", "dntCabin": True, "serviceLevel": "SELF_SERVICE",
         "serviceStatus": [{"serviceLevel": "STAFFED", "from": "2026-07-01T00:00:00.000Z", "to": "2026-08-30T00:00:00.000Z",
                            "openAllYear": False, "beds": 20, "key": None}],
         "ownerGroupConnection": {"name": "DNT Oslo og Omegn"}, "bedsStaffed": 20, "bedsSelfService": 8, "bedsNoService": 0,
         "bedsWinter": 4, "carSummer": True, "bookingUrl": "mailto:someone@example.org", "phone": "Vert Kari 99999999",
         "email": "someone@example.org", "updatedAt": "2026-12-04T12:48:01.843Z"}


class UtNo:
    """UT.no's list and hut pages, as far as they are read."""

    def __init__(self, lines, cabins):
        self.lines, self.cabins, self.asked = lines, cabins, []

    def __call__(self, request):
        self.asked.append(request.url.path)
        if request.url.path == "/api/compact-data":
            return httpx.Response(200, json={"cabins": self.lines, "pois": [], "trips": []})
        number = int(request.url.path.rsplit("/", 1)[1])
        if number not in self.cabins:
            return httpx.Response(404, text="Fant ikke siden")
        data = json.dumps({"props": {"pageProps": {"publicCabinData": self.cabins[number]}}})
        return httpx.Response(200, text=f'<script id="__NEXT_DATA__" type="application/json">{data}</script>')


@pytest.fixture
def conn(loaded, monkeypatch):
    monkeypatch.setattr(utno_huts, "FEWEST", 1)
    with psycopg.connect(role_dsn("stiflyt2_api"), autocommit=True) as c:
        start = c.execute("SELECT coalesce(max(txid), 0) FROM core.undo_log").fetchone()[0]
        yield c
        while (latest := routes_undo.last(c)) and latest["txid"] > start:
            with c.transaction():
                routes_undo.undo(c, AUTHOR)
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner:
        owner.execute("SET ROLE stiflyt2_owner")
        owner.execute("DELETE FROM ops.hut; DELETE FROM ops.utno_hut")
        owner.execute("UPDATE ops.undo_log SET undone_at = now() WHERE tbl = 'hut' AND undone_at IS NULL")


def read(conn, lines, cabins=None, **kw):
    site = UtNo(lines, cabins or {})
    with HTTP_CLIENT(transport=httpx.MockTransport(site)) as http:
        return huts.fetch(conn, http=http, apart=0, **kw), site


def place(conn, name, lon=LON, lat=LAT):
    with conn.transaction():
        return places.make_at(conn, AUTHOR, name, "hut", lon, lat, {})


def test_the_list_and_the_pages_are_read_and_no_telephone_or_address_is_kept(conn):
    told, site = read(conn, [f"10;{LON};{LAT};d;a", "11;8.0;61.0;;b", "12;8.1;61.0;s;i", "broken"], {10: CABIN})
    assert (told["listed"], told["read"], told["left"]) == (3, 1, 0)
    assert site.asked == ["/api/compact-data", "/hytte/10"]          # DNT's alone: the private one is no place of ours
    row = conn.execute("SELECT name, kind, whose, page FROM ops.utno_hut WHERE number = 10").fetchone()
    assert row[:3] == ("Prøvebu", "self_service", "dnt") and row[3]["open"][0]["kind"] == "staffed"
    assert "9999" not in json.dumps(row[3]) and "example.org" not in json.dumps(row[3])
    assert conn.execute("SELECT kind, whose FROM ops.utno_hut ORDER BY number").fetchall()[1:] == [("staffed", "private"), ("rental", "statskog")]
    # Read again: nothing is due, and one that is off the list is kept, as gone.
    told, site = read(conn, [f"10;{LON};{LAT};d;a"])
    assert site.asked == ["/api/compact-data"] and told["gone"] == 2


def test_a_list_that_is_not_as_it_was_is_refused_and_what_was_read_stands(conn, monkeypatch):
    read(conn, [f"10;{LON};{LAT};d;a"], {10: CABIN})
    monkeypatch.setattr(utno_huts, "FEWEST", 2)
    with pytest.raises(utno_huts.Unavailable, match="not put together as it used to be"):
        read(conn, [f"10;{LON};{LAT};d;a"])
    assert conn.execute("SELECT count(*) FROM ops.utno_hut WHERE gone_at IS NULL").fetchone()[0] == 1


def test_a_hut_of_ours_is_the_one_that_lies_there_by_name_and_else_a_person_says(conn):
    same, other = place(conn, "Prøvebu turisthytte"), place(conn, "Noe annet", LON + 0.05)
    read(conn, [f"10;{LON + 0.001};{LAT};d;a", f"11;{LON + 0.0505};{LAT};d;c"],
         {10: CABIN, 11: {**CABIN, "id": 11, "name": "Helt ulik"}})
    got = huts.one(conn, same)
    assert (got["kind"], got["whose"], got["said_by"], got["utno"]["number"], got["utno"]["booking"]) == ("self_service", "dnt", "utno", 10, None)
    unsure = huts.one(conn, other)
    assert unsure["kind"] == "unknown" and unsure["maybe"]["number"] == 11
    with conn.transaction():
        assert huts.say(conn, AUTHOR, other, {"number": 11})["kind"] == "unstaffed"
    # What a person says of the kind goes before UT.no, and is taken back with null, or by undo.
    with conn.transaction():
        assert huts.say(conn, AUTHOR, other, {"kind": "closed"})["said_by"] == "hand"
    with conn.transaction():
        assert undo.undo(conn, AUTHOR)["undone"] == "what was said of a hut"
    assert huts.one(conn, other)["kind"] == "unstaffed"
    with pytest.raises(Conflict, match="is that hut already"), conn.transaction():
        huts.say(conn, AUTHOR, same, {"number": 11})
    with conn.transaction():
        assert huts.say(conn, AUTHOR, other, {"number": None})["utno"] is None
    with pytest.raises(NotFound), conn.transaction():
        huts.say(conn, AUTHOR, other, {"number": 404})
    drawn = {f["properties"]["number"]: f["properties"] for f in huts.collection(conn)["features"] if f["properties"]["number"]}
    assert drawn[10]["place"] == same and drawn[11]["place"] is None


def test_a_hut_of_dnts_is_made_a_place_over_http(conn, monkeypatch):
    read(conn, [f"10;{LON};{LAT};d;a", f"13;{LON};{LAT};d;a"], {10: CABIN})
    with TestClient(create_app()) as looking:
        assert looking.get(f"{V1}/huts.geojson").status_code == 403          # nobody in particular, on a server with no editor
        assert looking.post(f"{V1}/huts/10/place").status_code == 403
    monkeypatch.setattr(settings, "editor", AUTHOR)
    with TestClient(create_app(), headers={"X-Stiflyt-Through": "viewer"}) as client:
        assert {10, 13} <= {f["properties"]["number"] for f in client.get(f"{V1}/huts.geojson").json()["features"]}
        assert client.post(f"{V1}/huts/13/place").status_code == 409             # its page was not there: no name
        made = client.post(f"{V1}/huts/10/place").json()
        assert made["name"] == "Prøvebu" and made["utno"]["number"] == 10
        assert client.get(f"{V1}/places/{made['place']}").json()["access_points"] == []
        assert client.post(f"{V1}/huts/10/place").status_code == 409
        assert client.put(f"{V1}/huts/13/skip", json={"skip": True}).status_code == 204
        assert client.get(f"{V1}/huts/one", params={"number": 13}).json()["skip"] is True
        assert client.get(f"{V1}/huts", params={"area": "bre"}).json()["area"] == "bre"
        assert client.get(f"{V1}/huts/one").status_code == 422


def test_what_is_over_is_not_shown_of_a_huts_openings():
    def period(kind, start, end, all_year=False):
        return {"kind": kind, "from": start, "to": end, "all_year": all_year, "beds": 20, "key": None}
    old, winter, spring = period("staffed", "2025-06-19", "2025-09-13"), period("closed", "2026-10-15", "2027-02-14"), period("self_service", "2027-02-14", "2027-03-12")
    left, ended = huts.openings([spring, old, winter], dt.date(2026, 12, 29))
    assert [(p["kind"], p["now"]) for p in left] == [("closed", True), ("self_service", False)] and ended is None
    # The day one ends the next begins.
    assert [p["now"] for p in huts.openings([winter, spring], dt.date(2027, 2, 14))[0]] == [True]
    # All of it over: nothing is shown, and it is said since when. Open all year is never over.
    assert huts.openings([old], dt.date(2026, 12, 29)) == ([], "2025-09-13")
    assert huts.openings([period("unstaffed", None, None, True)], dt.date(2026, 12, 29))[0][0]["now"] is True
