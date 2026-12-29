"""A trail network: Turrutebasen's pieces put together from junction to junction, and what the junctions are called."""
import json

import psycopg
import pytest
from conftest import TEST_DB

from stiflyt2.ops import networks
from stiflyt2.refusals import Invalid, NotFound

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
