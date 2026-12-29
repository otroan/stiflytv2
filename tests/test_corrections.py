"""What to ask Kartverket to change in Turrutebasen, worked out from what is yours."""
import psycopg
import pytest
from conftest import role_dsn

from stiflyt2 import seasons
from stiflyt2.domain import corrections, places, routes

AUTHOR = "Test Editor"


@pytest.fixture
def conn(loaded):
    """A connection as the API role. Nothing a test does here is committed."""
    with psycopg.connect(role_dsn("stiflyt2_api")) as c:
        yield c
        c.rollback()


def candidate(conn, label):
    return conn.execute("SELECT id FROM source_index.route WHERE label = %s", (label,)).fetchone()[0]


def test_changes_are_told_by_turrutebasens_own_segment_ids(conn):
    route = routes.detail(conn, routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    # Made yours and left alone, a route asks for nothing.
    assert [c for c in corrections.corrections(conn, "bre") if "bre18" in c["rutenummer"]
            and c["change"] != "route name"] == []

    legs = conn.execute("""
        SELECT e.id::text, sr.external_id, ST_Length(r.geom),
               ST_X(m.p), ST_Y(m.p), ST_X(m.q), ST_Y(m.q)
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        JOIN core.source_reference sr ON sr.subject_type = 'edge' AND sr.subject_id = e.id
             AND sr.source_key = 'turrutebasen',
             LATERAL (SELECT ST_Transform(ST_LineInterpolatePoint(r.geom, 0.5), 4326) AS p,
                             ST_Transform(ST_Translate(ST_LineInterpolatePoint(r.geom, 0.5), 30, 30), 4326) AS q) m
        WHERE l.route_id = %s ORDER BY ST_Length(r.geom) DESC""", (route["id"],)).fetchall()
    (long_edge, long_id, _, glon, glat, dlon, dlat), (mid_edge, mid_id, *_), *_, (_, short_id, *_) = legs

    # The line pulled aside, a stretch said to be unmarked and a glacier, and one taken out.
    routes.bend(conn, long_edge, AUTHOR, (glon, glat), (dlon, dlat))
    routes.set_stretch(conn, mid_edge, AUTHOR, kind="glacier")
    version = routes.detail(conn, route["id"])["version"]
    short_edge = legs[-1][0]
    routes.remove_leg(conn, route["id"], version, short_edge, AUTHOR)

    found = {(c["change"], c["lokalid"]): c for c in corrections.corrections(conn, "bre")
             if "bre18" in c["rutenummer"]}
    moved = found["geometry", long_id]
    assert 30 < moved["offset_m"] < 45 and moved["geometry"]["type"] == "LineString"
    assert moved["was_geometry"]["coordinates"] != moved["geometry"]["coordinates"]
    assert moved["versjonid"] and moved["text"].startswith("Move the line: it lies up to ")
    changed = found["attributes", mid_id]
    assert changed["was"]["merking"] == "JA" and changed["now"] == {
        "merking": "NEI", "skilting": "JA", "rutefolger": "(glacier)"}
    off = found["remove from route", short_id]
    assert off["was"] == {"rutenummer": "bre18"} and "bre18" in off["text"]
    assert set(found) == {("geometry", long_id), ("attributes", mid_id), ("remove from route", short_id)}

    # Carried on along a segment of another route, and joined to a junction further on.
    onward = conn.execute("""
        SELECT t.id FROM source_index.trail_segment t, core.node n
        WHERE n.id = ANY(%s::uuid[]) AND ST_DWithin(t.geom, n.geom, 1) AND NOT 'bre18' = ANY(t.codes)
        ORDER BY t.id LIMIT 1""", ([e["id"] for e in routes.detail(conn, route["id"])["ends"]],)).fetchone()
    if onward:
        routes.add_stretch(conn, route["id"], routes.detail(conn, route["id"])["version"], AUTHOR,
                           segment_id=onward[0])
        added = [c for c in corrections.corrections(conn, "bre") if c["change"] == "add to route"]
        assert [(c["lokalid"], c["now"]) for c in added] == [(onward[0], {"rutenummer": ["bre18"]})]

    # A name is proposed once a person has looked at the route and it runs between two places.
    for hut in ("place:799507", "place:27269"):
        places.adopt(conn, hut, AUTHOR)
    assert not [c for c in corrections.corrections(conn, "bre") if c["change"] == "route name"
                and c["rutenummer"] == ["bre18"]]       # not said to be done yet: its name is a guess
    routes.review(conn, route["id"], routes.detail(conn, route["id"])["version"], AUTHOR)
    names = [c for c in corrections.corrections(conn, "bre") if c["change"] == "route name"
             and c["rutenummer"] == ["bre18"]]
    theirs = conn.execute("SELECT name FROM source_index.route WHERE label = 'bre18'").fetchone()[0]
    ours = routes.detail(conn, route["id"])["generated_name"]
    if ours and not all(p.lower() in (theirs or "").lower() for p in ours.split(" – ")):
        assert [c["now"] for c in names] == [{"rutenavn": ours}]
    else:
        assert names == []

    # As a file: every change is a feature, and a moved line comes as it is now as well.
    everything = corrections.corrections(conn, "bre", srid=25833)
    file = corrections.as_geojson(everything, 25833)
    assert file["crs"]["properties"]["name"].endswith("25833")
    states = [f["properties"]["state"] for f in file["features"] if f["properties"]["lokalid"] == long_id]
    assert sorted(states) == ["in Turrutebasen now", "proposed"]
    x, y = next(f["geometry"]["coordinates"][0] for f in file["features"]
                if f["properties"]["lokalid"] == long_id)
    assert 0 < x < 300_000 and 6_800_000 < y < 6_900_000
    text = corrections.as_text(everything)
    assert f"{len(everything)} corrections to Turrutebasen" in text and long_id in text


def test_a_few_metres_inside_one_arrival_point_are_reported_as_a_segment_to_remove(conn):
    route = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    # A stretch whose two ends have become the same junction: nothing to walk.
    edge, lokalid = conn.execute("""
        SELECT e.id::text, sr.external_id FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.source_reference sr ON sr.subject_type = 'edge' AND sr.subject_id = e.id
             AND sr.source_key = 'turrutebasen'
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE l.route_id = %s ORDER BY ST_Length(r.geom) LIMIT 1""", (route,)).fetchone()
    a, = conn.execute("""SELECT r.a_node::text FROM core.edge e
                         JOIN core.edge_revision r ON r.id = e.current_revision_id WHERE e.id = %s""",
                      (edge,)).fetchone()
    routes.stretches._revise(conn, edge, AUTHOR, nodes=(a, a))
    found = [c for c in corrections.corrections(conn, "bre") if c["lokalid"] == lokalid]
    assert [c["change"] for c in found] == ["delete"]
    assert "begins and ends at the same junction" in found[0]["text"]


def test_routes_are_handed_on_whole_with_what_has_changed(conn):
    from stiflyt2.domain import export

    route = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    routes.make(conn, candidate(conn, "bre19"), AUTHOR)
    before = {f["properties"]["code"]: f for f in export.routes_geojson(conn, "bre")["features"]}
    one = before["bre18"]
    # One unbroken line, though the segments it was made from meet only to within a metre.
    assert one["id"] == str(route) and one["geometry"]["type"] == "LineString"
    assert one["properties"]["turrutebasen_rutenummer"] == "bre18"
    assert one["properties"]["on_foot_m"] == routes.detail(conn, route)["length"]["on_foot_m"]
    assert abs(one["geometry"]["coordinates"][0][0]) < 180       # degrees, unless asked otherwise

    # A change to one route: it is the one that is handed on as changed, under the same id.
    routes.update(conn, route, routes.detail(conn, route)["version"], AUTHOR, maintainers=["Luster Turlag"],
                  everywhere=True, code="bre118")
    changed = export.routes_geojson(conn, "bre", changed_only=True, srid=25833)
    told = {f["id"]: f["properties"] for f in changed["features"]}
    assert str(route) in told and told[str(route)]["code"] == "bre118"
    assert told[str(route)]["earlier_codes"] == "bre18" and told[str(route)]["maintained_by"] == "Luster Turlag"
    assert "vedlikeholdsansvarlig" in told[str(route)]["what_changed"]
    assert before["bre19"]["id"] not in told or told[before["bre19"]["id"]]["changed"]
    assert changed["crs"]["properties"]["name"].endswith("25833")


def test_a_withdrawn_route_that_others_run_over_has_its_number_taken_off_the_segments(conn):
    """A misspelt number, or the same route under two numbers. A route merely left to others says nothing."""
    kept = routes.make(conn, candidate(conn, "bre21"), AUTHOR)
    twin = routes.make(conn, candidate(conn, "bre62"), AUTHOR)
    alone = routes.make(conn, candidate(conn, "bre14"), AUTHOR)
    shared = conn.execute("""SELECT count(*) FROM core.route_leg a JOIN core.route_leg b ON b.edge_id = a.edge_id
                             WHERE a.route_id = %s AND b.route_id = %s""", (kept, twin)).fetchone()[0]
    assert shared == routes.detail(conn, twin)["length"]["legs"] == 3      # every stretch of the one is the other's too

    def about(code):
        return [c for c in corrections.corrections(conn, "bre")
                if c["change"] == "remove from route" and c["was"].get("rutenummer") == code]

    assert about("bre62") == [] and about("bre14") == []
    routes.retire(conn, twin, AUTHOR)
    routes.retire(conn, alone, AUTHOR)
    told = about("bre62")
    assert len(told) == 3 and all(c["lokalid"] and "bre62" in c["rutenummer"] for c in told)
    assert all(c["text"].startswith("Take rutenummer bre62 off the segment (") and
               "bre62 is withdrawn as no route of its own, and bre21 runs here" in c["text"] for c in told)
    assert about("bre14") == []       # nothing else of yours runs there: it is still a route, only not yours
    from stiflyt2.domain import worklist
    rows = {r["code"]: r for r in worklist.worklist(conn, "bre")["all"] if r.get("withdrawn")}
    assert "Kartverket is asked to take the number off" in rows["bre62"]["problems"][0]
    assert rows["bre14"]["problems"] == ["You withdrew it: it is left as a candidate"]
    # Where a route in use has that very number, the number is right where it is: ble3 over ble3/1, a withdrawn
    # piece of itself. (The register would not give the number; here it is given behind its back.)
    conn.execute("UPDATE core.route SET code = 'bre62' WHERE id = %s", (kept,))
    assert about("bre62") == []
    conn.execute("UPDATE core.route SET code = 'bre21' WHERE id = %s", (kept,))
    assert len(about("bre62")) == 3
    # Made yours again, it is a route after all.
    routes.make(conn, candidate(conn, "bre62"), AUTHOR)
    assert about("bre62") == []


def test_a_route_withdrawn_saying_why_has_its_number_taken_off_wherever_it_is(conn):
    """fem56–fem66: boat legs on Femund with numbers of their own, which nothing else of yours covers. Withdrawn
    saying why, Kartverket is asked to take the numbers off; withdrawn without, the route is left to others."""
    from stiflyt2.domain import worklist

    def about():
        return [c for c in corrections.corrections(conn, "bre")
                if c["change"] == "remove from route" and c["was"].get("rutenummer") == "bre14"]

    routes.retire(conn, routes.make(conn, candidate(conn, "bre14"), AUTHOR), AUTHOR)
    assert about() == []
    routes.retire(conn, routes.make(conn, candidate(conn, "bre14"), AUTHOR), AUTHOR, "  part of another route  ")
    told = about()
    assert told and all(c["text"].endswith("bre14 is withdrawn: part of another route") for c in told)
    row, = [r for r in worklist.worklist(conn, "bre")["all"] if r["code"] == "bre14" and r["kind"] == "candidate"]
    assert row["problems"] == ["You withdrew it (part of another route), and Kartverket is asked to take the number off"]
    # Withdrawn once more without a word, the latest withdrawal says: left to others again.
    routes.retire(conn, routes.make(conn, candidate(conn, "bre14"), AUTHOR), AUTHOR)
    assert about() == []


def test_a_withdrawn_route_whose_number_went_to_another_leaves_turrutebasens_alone(conn):
    """hed1, a trail over many routes: its number given to the book's hed1, and the long one withdrawn without a
    word. Kartverket is not asked to take hed1 off the whole trail; said why, it is."""
    def about():
        return [c for c in corrections.corrections(conn, "bre")
                if c["change"] == "remove from route" and c["was"].get("rutenummer") == "bre18"]

    long = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    ends = [(e["lon"], e["lat"]) for e in routes.detail(conn, long)["ends"]]
    routes.lay_out(conn, AUTHOR, ends, "bre99")                      # another route of yours over all of it
    piece = routes.make(conn, candidate(conn, "bre22"), AUTHOR)     # and the number's own route, elsewhere
    routes.update(conn, piece, routes.detail(conn, piece)["version"], AUTHOR, code="bre18/bok")
    routes.update(conn, long, routes.detail(conn, long)["version"], AUTHOR, code="bre18/lang")
    routes.update(conn, piece, routes.detail(conn, piece)["version"], AUTHOR, code="bre18")
    with conn.transaction(force_rollback=True):
        routes.retire(conn, long, AUTHOR, "not a route")
        assert about()
    routes.retire(conn, long, AUTHOR)
    assert about() == []


def test_what_lies_abroad_is_not_told_to_kartverket_and_has_no_signs(conn):
    """A route that leads on over the border into Sweden: Turrutebasen is Norway's, and no signs of ours stand
    abroad. Abroad is outside Norway's outline (`walk.border`); here an outline far off puts bre18 abroad."""
    from conftest import TEST_DB

    from stiflyt2.ops import signs

    route = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    for hut in ("place:799507", "place:27269"):      # the huts at its ends, where its signs stand
        places.adopt(conn, hut, AUTHOR)
    a, b = (e["id"] for e in routes.detail(conn, route)["ends"])
    routes.add_crossing(conn, route, routes.detail(conn, route)["version"], a, b, "water", AUTHOR)

    def told():
        return [c for c in corrections.corrections(conn, "bre") if c["change"] == "new segment"]

    assert told() and signs.listing(conn, "bre")["sites"]
    with psycopg.connect(dbname=TEST_DB) as owner:
        owner.execute("SET ROLE stiflyt2_owner")
        owner.execute("""INSERT INTO walk.border (geom) VALUES
                         (ST_Transform(ST_MakeEnvelope(10.0, 60.0, 10.1, 60.1, 4326), 25833))""")
        owner.commit()
        try:
            assert told() == [] and signs.listing(conn, "bre")["sites"] == []
            assert conn.execute(f"SELECT {routes.abroad('ST_Transform(ST_SetSRID(ST_MakePoint(10.05, 60.05), 4326), 25833)')}").fetchone()[0] is False
        finally:
            owner.execute("DELETE FROM walk.border")
            owner.commit()
    assert told()


def test_a_withdrawn_route_of_a_few_metres_has_its_number_taken_off_whatever_runs_there(conn, monkeypatch):
    """jot95: 50 m at Gjendesheim with a number of its own. Withdrawn, it was a number on a stray bit of line."""
    from stiflyt2.domain import worklist

    alone = routes.make(conn, candidate(conn, "bre14"), AUTHOR)       # one segment, nothing else of yours on it
    metres = routes.detail(conn, alone)["length"]["on_foot_m"]
    routes.retire(conn, alone, AUTHOR)

    def about():
        return [c for c in corrections.corrections(conn, "bre")
                if c["change"] == "remove from route" and c["was"].get("rutenummer") == "bre14"]

    assert about() == []                                              # some hundred metres: a route, only not yours
    monkeypatch.setattr(corrections, "STRAY_M", metres + 50)
    told, = about()
    assert told["text"].startswith("Take rutenummer bre14 off the segment (")
    assert told["text"].endswith("bre14 is withdrawn as no route of its own: all of it is "
                                 f"{round(conn.execute('SELECT length_m FROM source_index.route WHERE label = %s', ('bre14',)).fetchone()[0])} m")
    row, = [r for r in worklist.worklist(conn, "bre")["all"] if r["code"] == "bre14"]
    assert row["problems"] == ["You withdrew it: a number on a stray bit of line, which Kartverket is asked to take off"]


def test_a_withdrawn_candidate_that_is_not_one_line_is_not_offered_again(conn):
    """ron80: the line of ron46 under a second number, with three ends. Made yours to be withdrawn, it is no
    longer in the list as a route to make yours. Every candidate in the fixtures is one line: the index is
    told for a while that bre14 has three ends."""
    from stiflyt2.domain import worklist

    label = "bre14"
    shaped = """UPDATE source_index.route_shape s SET shape = %s, pieces = %s, ends = %s
                FROM source_index.route r WHERE r.id = s.route_id AND r.label = %s"""
    with psycopg.connect(role_dsn("stiflyt2_import")) as index:
        was = index.execute("""SELECT s.shape, s.pieces, s.ends FROM source_index.route_shape s
                               JOIN source_index.route r ON r.id = s.route_id WHERE r.label = %s""", (label,)).fetchone()
        index.execute(shaped, ("branched", 1, 3, label))
        index.commit()
        try:
            before = worklist.worklist(conn, "bre")
            assert [i for i in before["items"] if i["about"] == "candidate" and i["label"] == label]
            routes.retire(conn, routes.make(conn, candidate(conn, label), AUTHOR), AUTHOR)
            after = worklist.worklist(conn, "bre")
            assert not [i for i in after["items"] if i["about"] == "candidate" and i["label"] == label]
            assert after["withdrawn_candidates"] == before["withdrawn_candidates"] + 1
            row, = [r for r in after["all"] if r["code"] == label and r["kind"] == "candidate"]
            assert row["withdrawn"] and row["problems"][0].startswith("You withdrew it")
        finally:
            index.execute(shaped, (*was, label))
            index.commit()


def test_a_segment_no_route_runs_along_has_only_its_number_asked_off_and_can_be_taken_away(conn):
    """ron24: the road west from Høvringen, the start of a route that is not to be. Left by its route and taken
    away, Kartverket is asked to take the number off the segment, not to move its line or mark it otherwise as
    well. Laid again, the segment becomes a stretch anew."""
    route = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    edge, lokalid = conn.execute("""
        SELECT l.edge_id::text, sr.external_id FROM core.route_leg l
        JOIN core.source_reference sr ON sr.subject_type = 'edge' AND sr.subject_id = l.edge_id
             AND sr.source_key = 'turrutebasen' AND sr.ref_type = 'adopted_from'
        WHERE l.route_id = %s ORDER BY l.seq DESC LIMIT 1""", (route,)).fetchone()
    routes.set_stretch(conn, edge, AUTHOR, marked=False)

    def about():
        return sorted(c["change"] for c in corrections.corrections(conn, "bre") if c["lokalid"] == lokalid)

    assert about() == ["attributes"]
    routes.remove_leg(conn, route, routes.detail(conn, route)["version"], edge, AUTHOR)
    assert about() == ["remove from route"]          # no route of yours runs there: only the number comes off
    routes.take_away(conn, edge, AUTHOR)
    assert about() == ["remove from route"]
    # Given up, a route asks for its number off and for nothing about its line.
    routes.discontinue(conn, route, routes.detail(conn, route)["version"], AUTHOR, "given up for the reindeer")
    told = [c for c in corrections.corrections(conn, "bre") if "bre18" in c["rutenummer"]]
    assert told and {c["change"] for c in told} == {"remove from route"}
    routes.take_up_again(conn, route, routes.detail(conn, route)["version"], AUTHOR)
    routes.add_stretch(conn, route, routes.detail(conn, route)["version"], AUTHOR, segment_id=lokalid)
    again, = conn.execute("""SELECT l.edge_id::text FROM core.route_leg l
        JOIN core.source_reference sr ON sr.subject_type = 'edge' AND sr.subject_id = l.edge_id
             AND sr.source_key = 'turrutebasen' AND sr.ref_type = 'adopted_from' AND sr.external_id = %s
        WHERE l.route_id = %s""", (lokalid, route)).fetchall()
    assert again[0] != edge and about() == []


def test_a_stray_bit_taken_out_of_its_route_is_not_offered_as_a_route_again(conn):
    """jot50/1: six metres with the number of jot50 on them, away from the route."""
    from stiflyt2.domain import worklist

    stray, real = candidate(conn, "bre17"), candidate(conn, "bre14")     # two candidates of one segment each
    route = routes.make(conn, stray, AUTHOR)
    routes.add_piece(conn, route, routes.detail(conn, route)["version"], real, AUTHOR)
    first, = conn.execute("""SELECT l.edge_id::text FROM core.route_leg l
        JOIN core.source_reference sr ON sr.subject_type = 'edge' AND sr.subject_id = l.edge_id
        JOIN source_index.route_segment rs ON rs.segment_id = sr.external_id AND rs.route_id = %s
        WHERE l.route_id = %s""", (stray, route)).fetchone()
    routes.remove_leg(conn, route, routes.detail(conn, route)["version"], first, AUTHOR)
    assert routes.owner_of(conn, stray) is None and routes.owner_of(conn, real) == str(route)

    listed = worklist.worklist(conn, "bre")["all"]
    row, = [r for r in listed if r["code"] == "bre17" and r["kind"] == "candidate"]
    # Every row of the list says who is said to maintain the route, yours or not yet: what the list is narrowed by.
    assert all(isinstance(r["maintainers"], list) for r in listed) and row["maintainers"] == ["DNT | DNT Oslo og omegn"]
    assert all(r["maintainers"] for r in listed if r["kind"] == "yours")
    assert row["withdrawn"] and row["problems"][0].startswith("Taken out of bre17, which was made from it")
    # Making routes in bulk leaves it alone, and Kartverket is asked to take the number off.
    assert routes.make_default(conn, "bre")["left withdrawn"] >= 1 and routes.owner_of(conn, stray) is None
    assert [c["change"] for c in corrections.corrections(conn, "bre")
            if c["was"].get("rutenummer") == "bre17"] == ["remove from route"]


def test_a_route_keeps_its_candidate_when_a_short_bit_of_it_is_taken_out(conn):
    """ska21: segments of 3,085 m and 135 m, the 135 m taken out. Here bre21: 53 m, 67 m and 4,863 m, the two
    short ones taken out. Its route holds one segment of three but nearly all the length: it is still the
    candidate's route, and the list shows the code once."""
    from stiflyt2.domain import worklist

    made_from = candidate(conn, "bre21")
    segments = [s for (s,) in conn.execute("""
        SELECT rs.segment_id FROM source_index.route_segment rs
        JOIN source_index.trail_segment t ON t.id = rs.segment_id
        WHERE rs.route_id = %s ORDER BY t.length_m, rs.segment_id""", (made_from,))]
    assert len(segments) == 3
    short = sorted(segments[:2])
    route = routes.make(conn, made_from, AUTHOR)
    legs = [e for (e,) in conn.execute("""
        SELECT l.edge_id::text FROM core.route_leg l
        JOIN core.source_reference sr ON sr.subject_type = 'edge' AND sr.subject_id = l.edge_id
                                     AND sr.source_key = 'turrutebasen' AND sr.external_id = ANY(%s)
        WHERE l.route_id = %s""", (short, route))]
    assert legs
    for edge in legs:
        routes.remove_leg(conn, route, routes.detail(conn, route)["version"], edge, AUTHOR)

    assert routes.owner_of(conn, made_from) == str(route)
    assert [r["kind"] for r in worklist.worklist(conn, "bre")["all"] if r["code"] == "bre21"] == ["yours"]
    # Kartverket is still asked to take the number off the bits taken out, and only those.
    assert sorted(c["lokalid"] for c in corrections.corrections(conn, "bre")
                  if c["change"] == "remove from route" and c["was"].get("rutenummer") == "bre21") == short


def test_kartverket_is_asked_to_take_a_maintainer_off_where_a_person_says_nobody_maintains_it(conn):
    route = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    theirs = sorted({m for (ms,) in conn.execute("""
        SELECT rs.maintainers FROM source_index.route c JOIN source_index.route_segment rs ON rs.route_id = c.id
        WHERE c.label = 'bre18'""") for m in ms})
    assert theirs and routes.detail(conn, route)["maintained_by"] == theirs       # made with who Turrutebasen has

    def asked():
        return [c for c in corrections.corrections(conn, "bre") if c["rutenummer"] == ["bre18"]
                and "vedlikeholdsansvarlig" in c["text"]]

    assert asked() == []
    # Nobody, for the route and every stretch of it: that is said, and Kartverket is asked to take them off.
    routes.update(conn, route, routes.detail(conn, route)["version"], AUTHOR, maintainers=[], everywhere=True)
    said = asked()
    assert len(said) >= 1 and all(c["change"] == "route attribute" and c["now"] == {"vedlikeholdsansvarlig": []} for c in said)
    assert sorted({m for c in said for m in c["was"]["vedlikeholdsansvarlig"]}) == theirs
    assert all(c["text"].startswith("Take ") and "off as vedlikeholdsansvarlig for bre18" in c["text"]
               and c["text"].endswith("nobody is said to maintain it there") for c in said)
    # One stretch is somebody's after all: for that one a change is asked, as before.
    leg = routes.detail(conn, route)["version"]
    edge = conn.execute("SELECT edge_id::text FROM core.route_leg WHERE route_id = %s ORDER BY seq LIMIT 1", (route,)).fetchone()[0]
    routes.set_leg(conn, route, leg, edge, AUTHOR, ["Luster Turlag"])
    assert [c["now"]["vedlikeholdsansvarlig"] for c in asked() if c["text"].startswith("Change ")] == [["Luster Turlag"]]
    # A route that is given up has its number asked off instead: nothing is asked about who maintained it.
    routes.discontinue(conn, route, routes.detail(conn, route)["version"], AUTHOR, "another route runs there")
    assert asked() == []
    assert any("Take rutenummer bre18 off" in c["text"] for c in corrections.corrections(conn, "bre"))


def test_the_winters_routes_are_told_against_turrutebasens_ski_trails(conn):
    summer = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    winter = routes.make(conn, conn.execute("SELECT id FROM source_index.winter_route WHERE label = 'bre8v'").fetchone()[0], AUTHOR)
    # Made ours and left alone, a winter route asks for nothing: staked for the season (SM) is marked. Only where
    # Turrutebasen says "DNT" beside the route's association is "DNT" asked off: on a stretch of a route of one
    # association it is that association (2026-12-13).
    told = corrections.corrections(conn, "bre", season="winter")
    asked_of = [c for c in told if c["change"] not in ("route name",)]
    assert all(c["change"] == "route attribute" and "DNT" in c["was"]["vedlikeholdsansvarlig"]
               and c["now"]["vedlikeholdsansvarlig"] == ["DNT | DNT Oslo og omegn"] for c in asked_of)
    assert not [c for c in corrections.corrections(conn, "bre") if "bre8v" in c["rutenummer"]]

    legs = conn.execute("""
        SELECT e.id::text, sr.external_id, ST_X(m.p), ST_Y(m.p), ST_X(m.q), ST_Y(m.q)
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        JOIN core.source_reference sr ON sr.subject_type = 'edge' AND sr.subject_id = e.id
             AND sr.source_key = 'turrutebasen' AND sr.ref_type = 'adopted_from',
             LATERAL (SELECT ST_Transform(ST_LineInterpolatePoint(r.geom, 0.5), 4326) AS p,
                             ST_Transform(ST_Translate(ST_LineInterpolatePoint(r.geom, 0.5), 30, 30), 4326) AS q) m
        WHERE l.route_id = %s ORDER BY ST_Length(r.geom) DESC""", (winter,)).fetchall()
    (edge, lokalid, glon, glat, dlon, dlat), *_ = legs
    assert conn.execute("SELECT 1 FROM source_index.winter_segment WHERE id = %s", (lokalid,)).fetchone()
    routes.bend(conn, edge, AUTHOR, (glon, glat), (dlon, dlat))
    found = {c["change"]: c for c in corrections.corrections(conn, "bre", season="winter") if c["lokalid"] == lokalid}
    assert set(found) == {"geometry"} and found["geometry"]["layer"] == "skiloype"
    assert found["geometry"]["rutenummer"] == ["bre8v"] and 10 < found["geometry"]["offset_m"] < 45
    # Said not to be staked: merking NEI. Staked where Turrutebasen has NEI, SM is asked for; JA is marked too.
    routes.set_stretch(conn, edge, AUTHOR, marked=False)
    changed = next(c for c in corrections.corrections(conn, "bre", season="winter")
                   if c["change"] == "attributes" and c["lokalid"] == lokalid)
    assert changed["now"] == {"merking": "NEI"} and changed["was"]["merking"] in ("SM", "JA")
    marks = seasons.CANDIDATES["winter"].marks
    assert corrections._merking(True, marks) == "SM" and corrections._merking(True, seasons.CANDIDATES["summer"].marks) == "JA"
    assert corrections._marked_as_said(True, "JA", marks) and not corrections._marked_as_said(True, "NEI", marks)

    # The ski trails keep no grading: none is asked for, set or worked out.
    routes.update(conn, winter, routes.detail(conn, winter)["version"], AUTHOR, grading="R")
    routes.review(conn, winter, routes.detail(conn, winter)["version"], AUTHOR)
    assert not [c for c in corrections.corrections(conn, "bre", season="winter") if "gradering" in c["now"]]
    # And the summer's corrections know nothing of it, nor the winter's of the summer's.
    assert not [c for c in corrections.corrections(conn, "bre") if lokalid == c["lokalid"] or "bre8v" in c["rutenummer"]]
    assert not [c for c in corrections.corrections(conn, "bre", season="winter") if "bre18" in c["rutenummer"]]
    assert summer

    # As a file, of the ski trails.
    winters = corrections.corrections(conn, "bre", season="winter")
    file = corrections.as_geojson(winters, layer="skiloype")
    assert file["name"].endswith("skiloype") and {f["properties"]["layer"] for f in file["features"]} == {"skiloype"}
    assert corrections.as_text(winters, layer="skiloype").startswith(f"{len(winters)} corrections to Turrutebasen (skiloype)")


def test_a_discontinued_route_turrutebasen_never_had_asks_nothing_of_kartverket(conn):
    # A route that was given up before Turrutebasen was made, laid out here to be kept for its history: Turrutebasen
    # has no way of saying that a route is discontinued, so it is not to be told of it at all.
    kept = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    told = lambda: [(c["change"], c["lokalid"], c["rutenummer"], c["text"]) for c in corrections.corrections(conn, "bre")]
    before = told()
    ends = [(e["lon"], e["lat"]) for e in routes.detail(conn, kept)["ends"]][:2]
    old = routes.lay_out(conn, AUTHOR, ends, "bre97", "The old way round")
    routes.discontinue(conn, old, routes.detail(conn, old)["version"], AUTHOR, "given up for the reindeer", "2009-01-01")
    # Nothing new is asked: no segment for it, and its number on none of the segments it runs over.
    assert told() == before
    assert not [c for c in corrections.corrections(conn) if "bre97" in c["rutenummer"] or "bre97" in c["text"]]
    assert "bre97" not in str(corrections.as_geojson(corrections.corrections(conn, "bre")))


def test_a_route_laid_out_new_is_asked_for_under_its_own_number(conn):
    # A route Turrutebasen has no number for (hul3b, where hul3 was two routes): laid out here over its segments,
    # it is to be added to them under its own number, named and said who maintains it. Not before its number is
    # settled.
    kept = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    ends = [(e["lon"], e["lat"]) for e in routes.detail(conn, kept)["ends"]][:2]
    new = routes.lay_out(conn, AUTHOR, ends, "bre97", "Den andre vegen")
    told = lambda: [c for c in corrections.corrections(conn, "bre") if "bre97" in c["rutenummer"]
                    or "bre97" in str(c["now"].get("rutenummer", ""))]
    asked = told()
    added = [c for c in asked if c["change"] == "add to route"]
    assert added and all(c["now"]["rutenummer"] == ["bre97"] and c["lokalid"] for c in added)
    assert {c["lokalid"] for c in added} == {
        lokalid for (lokalid,) in conn.execute("""
            SELECT ad.external_id FROM core.route_leg l JOIN core.source_reference ad ON ad.subject_id = l.edge_id
            AND ad.subject_type = 'edge' AND ad.source_key = 'turrutebasen' AND ad.ref_type = 'adopted_from'
            WHERE l.route_id = %s""", (new,))}
    named = [c for c in asked if c["change"] == "route name"]
    assert [c["now"] for c in named] == [{"rutenavn": "Den andre vegen"}] and "new route" in named[0]["text"]
    assert not [c for c in asked if c["change"] == "route code"]
    routes.update(conn, new, routes.detail(conn, new)["version"], AUTHOR, maintainers=["Luster Turlag"], everywhere=True)
    said = [c for c in told() if c["change"] == "route attribute"]
    assert len(said) == 1 and said[0]["now"] == {"vedlikeholdsansvarlig": ["Luster Turlag"]}
    # A number not yet settled asks nothing.
    routes.update(conn, new, routes.detail(conn, new)["version"], AUTHOR, code="bre/ny")
    assert not [c for c in corrections.corrections(conn, "bre") if c["rutenummer"] == ["bre/ny"]
                or "bre/ny" in str(c["now"])]


def test_a_route_made_of_two_pieces_of_one_number_is_asked_about_once(conn):
    # hul19 was hul19/1 and hul19/2 in Turrutebasen, taken into one route: its name, grading and who maintains it
    # are asked for once, not once per piece.
    route = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    conn.execute("""INSERT INTO core.source_reference (subject_type, subject_id, source_key, external_id, ref_type, detail)
                    SELECT subject_type, subject_id, source_key, external_id, ref_type,
                           detail || '{"label": "bre18/2", "candidate_id": "gone"}'::jsonb
                    FROM core.source_reference WHERE subject_type = 'route' AND subject_id = %s
                      AND source_key = 'turrutebasen'""", (route,))
    routes.update(conn, route, routes.detail(conn, route)["version"], AUTHOR, name="Den eine vegen",
                  maintainers=["Luster Turlag"], everywhere=True)
    asked = [(c["change"], c["text"]) for c in corrections.corrections(conn, "bre") if c["rutenummer"] == ["bre18"]
             and c["change"] in ("route name", "route attribute")]
    assert asked and len(asked) == len(set(asked))
    assert [c for c, _ in asked].count("route name") == 1
