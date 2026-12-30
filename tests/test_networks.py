"""A trail network: Turrutebasen's pieces put together from junction to junction, and what the junctions are called."""
import json

import psycopg
import pytest
from conftest import TEST_DB

from stiflyt2.ops import hungsigns, networks, signplaces
from stiflyt2.refusals import Conflict, Invalid, NotFound

X, Y = 262000, 6655000       # in the wood north of Oslo, where the tests' data has nothing
WHO = ["DNT | DNT Oslo og omegn"]


@pytest.fixture
def conn(loaded):
    """One transaction, now as the import and now as the service: the trails made here are gone after."""
    with psycopg.connect(dbname=TEST_DB) as c:
        c.execute("SET ROLE stiflyt2_import")
        c.execute("""INSERT INTO source_index.maintainer (name, length_m, association, dnt) VALUES (%s, 1, 'DNT Oslo og omegn', true)
                     ON CONFLICT (name) DO UPDATE SET association = EXCLUDED.association, dnt = true""", (WHO[0],))
        c.execute("SET ROLE stiflyt2_api")
        yield c
        c.rollback()


def trail(conn, name, *points, codes=("f_1",), whose=WHO):
    line = ", ".join(f"{X + x} {Y + y}" for x, y in points)
    conn.execute("SET ROLE stiflyt2_import")
    conn.execute("""INSERT INTO source_index.trail_segment (id, version_id, geom, length_m, marked, codes, maintainers)
                    SELECT %s, min(version_id), ST_GeomFromText(%s, 25833), 1, true, %s, %s FROM source_index.trail_segment""",
                 (name, f"LINESTRING({line})", list(codes), whose))
    conn.execute("SET ROLE stiflyt2_api")


def wood(conn, size=3000):
    around = json.loads(conn.execute("""SELECT ST_AsGeoJSON(ST_Transform(ST_MakeEnvelope(%s, %s, %s, %s, 25833), 4326))""",
                                     (X - size, Y - size, X + size, Y + size)).fetchone()[0])
    return networks.keep(conn, "Test Editor", "  Prøve   marka ", "DNT Oslo og omegn", around)


def test_pieces_become_stretches_from_junction_to_junction(conn):
    # A trail in three pieces, one drawn the other way; a second meets it in the middle of a piece nobody divided there.
    trail(conn, "a", (0, 0), (400, 0))
    trail(conn, "b", (900, 0), (401, 1))
    trail(conn, "c", (900, 0), (1000, 0), codes=("osl12",))
    trail(conn, "d", (200, 2), (200, 500))
    trail(conn, "elsewhere", (0, 100), (400, 100), whose=["Et velforbund"])      # not DNT's
    trail(conn, "outside", (5000, 0), (9000, 0))
    got = networks.network(conn, wood(conn))
    assert got["name"] == "Prøve marka" and [s["length_m"] for s in got["stretches"]] == [799, 498, 200]        # a gap of a metre is no way walked
    long, up, short = got["stretches"]
    assert long["segments"] == ["a", "b", "c"] and long["routes"] == ["osl12"] and long["maintainers"] == ["DNT Oslo og omegn"]
    middle, = [j for j in got["junctions"] if len(j["stretches"]) == 3]
    assert all(middle["id"] in s["ends"] for s in (long, up, short))
    # Its line runs on from one end to the other, whichever way each piece was drawn.
    lon = [c[0] for c in long["geometry"]["coordinates"]]
    assert lon in (sorted(lon), sorted(lon, reverse=True))
    assert {k: got["facts"][k] for k in ("stretches", "junctions", "ends", "parts", "segments", "numbered_m")} == {
        "stretches": 3, "junctions": 1, "ends": 3, "parts": 1, "segments": 4, "numbered_m": 799}


def test_what_lies_close_is_one_junction_and_a_trail_reported_twice_is_one(conn):
    # Two trails cross a third 12 m apart: one junction. The third is there twice, 3 m from itself.
    trail(conn, "west", (-500, 0), (0, 0))
    trail(conn, "bit", (0, 0), (12, 0))
    trail(conn, "east", (12, 0), (500, 0))
    trail(conn, "east-again", (12, 0), (250, 3), (500, 0), codes=("osl9",))
    trail(conn, "north", (0, 0), (0, 400))
    trail(conn, "south", (12, 0), (12, -400))
    # A round from a junction, a trail by itself, and a few metres that are no trail.
    trail(conn, "round", (500, 0), (700, 200), (700, -200), (500, 0))
    trail(conn, "alone", (-1000, 1000), (-1000, 1300))
    trail(conn, "crumb", (1500, 1500), (1504, 1500))
    got = networks.network(conn, wood(conn))
    assert got["facts"]["parts"] == 2 and got["facts"]["ends"] == 5
    assert sorted(len(j["stretches"]) for j in got["junctions"] if j["part"] == 1) == [1, 1, 1, 3, 4]
    east, = [s for s in got["stretches"] if "east" in s["segments"]]
    assert east["segments"] == ["east", "east-again"] and east["routes"] == ["osl9"]
    ring, = [s for s in got["stretches"] if s["segments"] == ["round"]]
    assert ring["ends"][0] == ring["ends"][1]
    assert [s["segments"] for s in got["stretches"] if s["part"] == 2] == [["alone"]]


def test_a_junction_is_called_by_the_nearest_name_and_a_name_is_given_once(conn):
    trail(conn, "a", (0, 0), (300, 0))
    trail(conn, "b", (300, 0), (300, 300))
    trail(conn, "c", (300, 0), (600, 0))
    conn.execute("INSERT INTO core.place (name, kind, geom, reviewed) VALUES ('Trial hut', 'hut', ST_SetSRID(ST_MakePoint(%s, %s), 25833), true)",
                 (X + 310, Y + 5))
    got = networks.network(conn, wood(conn))
    by = {len(j["stretches"]): (j["name"], j["at"]) for j in got["junctions"] if len(j["stretches"]) == 3}
    assert by == {3: ("Trial hut", True)}
    assert all((j["name"], j["at"]) == ("Trial hut", False) for j in got["junctions"] if len(j["stretches"]) == 1)


def test_a_boundary_is_one_sound_polygon_of_a_wood(conn):
    square = {"type": "Polygon", "coordinates": [[[10.8, 59.9], [10.9, 59.9], [10.9, 60.0], [10.8, 60.0], [10.8, 59.9]]]}
    with pytest.raises(Invalid, match="a name and an association"):
        networks.keep(conn, "x", "", "DNT", square)
    with pytest.raises(Invalid, match="one polygon"):
        networks.keep(conn, "x", "A", "DNT", {"type": "Point", "coordinates": [10, 60]})
    with pytest.raises(Invalid, match="crosses itself"):
        networks.keep(conn, "x", "A", "DNT", {"type": "Polygon", "coordinates": [[[10, 60], [10.1, 60.1], [10.1, 60], [10, 60.1], [10, 60]]]})
    with pytest.raises(Invalid, match="not of a county"):
        networks.keep(conn, "x", "A", "DNT", {"type": "Polygon", "coordinates": [[[8, 59], [11, 59], [11, 61], [8, 61], [8, 59]]]})
    first = networks.keep(conn, "x", "A", "DNT", square)
    assert networks.keep(conn, "x", "A", "DNT Oslo og omegn", square) == first       # the same one, drawn anew
    assert networks.network(conn, first)["stretches"] == [] and networks.listed(conn)[0]["association"] == "DNT Oslo og omegn"
    with pytest.raises(NotFound):
        networks.network(conn, "00000000-0000-0000-0000-000000000000")


HEAD = "SkiltID,Sted,Område,Status,Skiltretning,Satt opp,Kontrollert,Koordinat Øst,Koordinat Nord,Linjetekst 1,Linje Km 1,Linje Målt Km 1,Linjetekst 2,Linje Km 2,Endret av"


def test_the_signs_that_hang_are_read_and_what_is_odd_about_them_is_told(conn, tmp_path):
    # A trail 4 km long with a side trail at each kilometre, and a sign at each of the four junctions.
    trail(conn, "main", (0, 0), (4000, 0))
    for i in range(4):
        trail(conn, f"side{i}", (i * 1000, 0), (i * 1000, 300))
    conn.execute("SET ROLE stiflyt2_owner")
    conn.execute("INSERT INTO core.place (name, kind, geom, reviewed) VALUES ('Lilloseter', 'hut', ST_SetSRID(ST_MakePoint(%s, %s), 25833), true)", (X + 4000, Y + 20))
    conn.execute("SET ROLE stiflyt2_api")

    def at(x, y=2):
        return conn.execute("SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 25833), 25832) AS p) q", (X + x, Y + y)).fetchone()

    def sign(number, spot, x, says, km, more=",", status="Ok", y=2):
        e, n = at(x, y)
        return f'{number},{spot},Prøvemarka,{status},Høyre,2020-05-05 00:00:00,1016-01-01 00:00:00,{e},{n},{says},"{km}",0,{more},Somebody (somebody@example.org)'

    lines = [sign(1, "Null", 0, "Lilloseter", "4"), sign(2, "En", 1000, "Lilloseter st.", "3"), sign(3, "To", 2000, "Lilloseter", "2"),
             sign(4, "Tre", 3000, "Lilloseter", "3,5"), sign(5, "Tre", 3003, "Lillosetra", "", status="Må fornyes"),
             sign(6, "Borte", 2500, "Nord", "", y=900), sign(7, "Halvveis", 0, "Rundtur", "5")]
    file = tmp_path / "skilt.csv"
    file.write_text("\n".join([HEAD, *lines]), encoding="utf-8-sig")
    signs = hungsigns.read(file)
    assert "example.org" not in str(signs) and signs[3]["lines"] == [{"text": "Lilloseter", "km": 3.5, "measured": None}]
    assert (signs[0]["put_up"], signs[0]["checked"]) == ("2020-05-05", None)         # no day in the year 1016
    assert hungsigns.take(conn, "Test Editor", signs) == {"signs": 7, "gone": 0, "nowhere": 0}
    made = wood(conn, 5000)
    got = hungsigns.of_network(conn, made)
    by = {s["name"]: s for s in got["sites"]}
    assert len(by["Tre"]["signs"]) == 2 and by["Tre"]["junction"] and by["Borte"]["junction"] is None
    told = {k: [c for c in got["checks"] if c["kind"] == k] for k in ("distance", "off", "status", "spelt", "lost")}
    assert [c["text"] for c in told["distance"]] == ["Tre: Lilloseter 3.5 km, by the trails about 1.0 km"]
    assert [c["sites"] for c in told["off"]] == [[by["Borte"]["id"]]] and told["lost"] == []
    assert [c["text"] for c in told["status"]] == ["Tre: Må fornyes (Lillosetra)"]
    assert [c["text"] for c in told["spelt"]] == ["“Lilloseter” (3), “Lilloseter st.” (1), “Lillosetra” (1)"]
    assert by["Tre"]["odd"] == 2 and by["Null"]["odd"] == 0
    # The next export has other words at one, and lacks another: overwritten, and gone.
    signs[2]["lines"] = [{"text": "Sørskogen", "km": 5.0, "measured": None}]
    assert hungsigns.take(conn, "Test Editor", signs[:5])["gone"] == 2
    got = hungsigns.of_network(conn, made)
    assert {s["name"] for s in got["sites"]} == {"Null", "En", "To", "Tre"}


def test_a_place_the_next_sign_does_not_have_is_told(conn):
    trail(conn, "main", (0, 0), (6000, 0))
    for i in range(6):
        trail(conn, f"side{i}", (i * 1000, 0), (i * 1000, 300))
    east = {i: conn.execute("SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 25833), 25832) AS p) q",
                            (X + i * 1000, Y)).fetchone() for i in range(6)}
    hungsigns.take(conn, "Test Editor", [
        {"number": str(i), "spot": f"P{i}", "area": None, "status": "Ok", "arrow": "Høyre", "put_up": None, "checked": None,
         "lines": [{"text": "Enden" if i != 3 else "Noe annet", "km": 6.0 - i, "measured": None}], "east": e, "north": n} for i, (e, n) in east.items()])
    lost = [c for c in hungsigns.of_network(conn, wood(conn, 7000))["checks"] if c["kind"] == "lost"]
    assert [c["text"] for c in lost] == ["Enden: is on a sign at P2, and not at P3, the next on the way (3.0 km left)"]


def test_what_is_no_export_is_refused(conn, tmp_path):
    file = tmp_path / "x.csv"
    file.write_text("a,b\n1,2\n")
    with pytest.raises(Invalid, match="no column SkiltID"):
        hungsigns.read(file)
    with pytest.raises(Invalid, match="no sign in that"):
        hungsigns.take(conn, "Test Editor", [])


def test_the_places_signs_point_to_are_suggested_by_the_signs_and_kept_by_a_person(conn):
    # A trail 6 km long, a junction at each kilometre with a sign to its end, and one that is written otherwise.
    trail(conn, "main", (0, 0), (6000, 0))
    for i in range(6):
        trail(conn, f"side{i}", (i * 1000, 0), (i * 1000, 300))
    conn.execute("SET ROLE stiflyt2_owner")
    conn.execute("INSERT INTO core.place (name, kind, geom, reviewed) VALUES ('Enden', 'hut', ST_SetSRID(ST_MakePoint(%s, %s), 25833), true)", (X + 6000, Y + 30))
    conn.execute("SET ROLE stiflyt2_api")

    def lonlat(x, y=0, srid=4326):
        return conn.execute("SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 25833), %s::int) AS p) q", (X + x, Y + y, srid)).fetchone()

    said = {0: [("Enden", 6.0), ("Rundtur", 9.0)], 1: [("Enden", 5.0)], 2: [("Enden (buss)", 4.0), ("Myra", 2.0)], 3: [("Enden", 3.0)], 4: [("Enden", 5.0), ("Myra", 0.5)]}
    hungsigns.take(conn, "Test Editor", [
        {"number": str(i), "spot": f"P{i}", "area": None, "status": "Ok", "arrow": "Høyre", "put_up": None, "checked": None,
         "lines": [{"text": t, "km": km, "measured": None} for t, km in lines], "east": lonlat(i * 1000, 0, 25832)[0], "north": lonlat(i * 1000, 0, 25832)[1]}
        for i, lines in said.items()])
    made = wood(conn, 7000)
    got = hungsigns.of_network(conn, made)
    by = {s["name"]: s for s in got["suggested"]}
    assert got["places"] == [] and list(by) == ["Enden", "Myra", "Rundtur"]
    end = by["Enden"]
    assert (end["signs"], end["by"], end["agree"], end["of"], end["sure"]) == (5, "signs", 4, 5, True)
    assert end["words"] == [{"text": "Enden", "places": 4}, {"text": "Enden (buss)", "places": 1}]
    assert by["Rundtur"]["no_place"] and by["Myra"]["by"] is None and not by["Myra"]["sure"]
    # Those that are sure are kept in one go; the rest a person places, or says are none.
    assert hungsigns.keep_suggested(conn, "Test Editor", made) == 1
    signplaces.keep(conn, "Test Editor", made, None, "Myra", ["Myra"], main=True, at=lonlat(4500))
    signplaces.keep(conn, "Test Editor", made, None, "Rundtur", ["Rundtur"], no_place=True, at=lonlat(0))
    got = hungsigns.of_network(conn, made)
    assert got["suggested"] == [] and [(p["name"], p["main"], p["no_place"], p["signs"]) for p in got["places"]] == [
        ("Enden", False, False, 5), ("Myra", True, False, 2), ("Rundtur", False, True, 1)]
    # Every sign is held against where the place is, on the middle of a stretch too: P4 is 2 km from the end, 0.5 from Myra.
    assert [c["text"] for c in got["checks"] if c["kind"] == "distance"] == ["P4: Enden 5.0 km, by the trails about 2.0 km"]
    assert [c["text"] for c in got["checks"] if c["kind"] == "lost"] == ["Myra: is on a sign at P2, and not at P3, the next on the way (1.5 km left)"]
    assert not [c for c in got["checks"] if c["kind"] == "spelt"]
    # A word goes to the place that is said to have it last; a name is one place's; what is dropped is suggested again.
    myra = next(p for p in got["places"] if p["name"] == "Myra")["id"]
    assert signplaces.keep(conn, "Test Editor", made, myra, "Store Myra", ["Myra", "Enden (buss)"], at=lonlat(4500)) == myra
    assert {p["name"]: p["words"] for p in signplaces.kept(conn, made)} == {"Enden": ["Enden"], "Rundtur": ["Rundtur"], "Store Myra": ["Myra", "Enden (buss)"]}
    with pytest.raises(Conflict, match="on the list already"):
        signplaces.keep(conn, "Test Editor", made, None, "store myra", [])
    with pytest.raises(Invalid, match="outside the network"):
        signplaces.keep(conn, "Test Editor", made, None, "Langt borte", [], at=(5.0, 60.0))
    signplaces.drop(conn, "Test Editor", made, myra)
    assert {s["name"] for s in hungsigns.of_network(conn, made)["suggested"]} == {"Myra", "Enden (buss)"}
    with pytest.raises(NotFound):
        signplaces.drop(conn, "Test Editor", made, myra)


def test_to_look_is_one_feature_and_to_say_what_signs_point_to_another(loaded, monkeypatch):
    from fastapi.testclient import TestClient

    from stiflyt2 import access
    from stiflyt2.api import auth
    from stiflyt2.api.app import create_app

    nowhere = "/api/v1/networks/00000000-0000-0000-0000-000000000000/sign-places"
    with TestClient(create_app()) as client:
        for has, listed, kept in (((), 403, 403), (("networks",), 200, 403), (("networks", "network-signs"), 200, 404), (("networks", "signs", "routes"), 200, 403)):
            monkeypatch.setattr(auth, "person_of", lambda request, has=has: access.Person("Somebody", "observer", features=frozenset(has)))
            assert client.get("/api/v1/networks").status_code == listed, has
            assert client.put(nowhere, json={"name": "Lilloseter"}).status_code == kept, has
