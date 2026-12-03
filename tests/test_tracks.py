"""GPX tracks: read as they came, cleaned (jumps, stops, gaps, cuts by hand), kept once, behind a flag."""
import datetime as dt
import math
import xml.etree.ElementTree as ET

import numpy as np
import psycopg
import pytest
from conftest import TEST_DB, role_dsn
from fastapi.testclient import TestClient
from test_mcp import call, rpc
from typer.testing import CliRunner

from stiflyt2 import access, garmin
from stiflyt2.api.app import create_app
from stiflyt2.api.auth import Author
from stiflyt2.cli import app as cli
from stiflyt2.config import settings
from stiflyt2.domain import routes
from stiflyt2.domain import undo as routes_undo
from stiflyt2.domain.places import Invalid
from stiflyt2.ops import tracks, undo

AUTHOR = Author("Test Editor", "viewer")
V1 = "/api/v1"
FOLLOW = 2 * tracks.FOLLOW_STEP_M        # how far off a length along the routes may be: it is asked every 25 m
PAGE = {"X-Stiflyt-Through": "viewer"}
START = dt.datetime(2025, 8, 14, 7, 0, tzinfo=dt.UTC).timestamp()


@pytest.fixture
def conn(loaded):
    """Autocommit, so that each call is a transaction of its own, as each request is. Cleared afterwards."""
    with psycopg.connect(role_dsn("stiflyt2_api"), autocommit=True) as c:
        start = c.execute("SELECT coalesce(max(txid), 0) FROM core.undo_log").fetchone()[0]
        mark = c.execute("SELECT (SELECT coalesce(max(id), 0) FROM ops.undo_log), (SELECT coalesce(max(seq), 0) FROM ops.event)").fetchone()
        yield c
        with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner:
            owner.execute("SET ROLE stiflyt2_owner")
            owner.execute("DELETE FROM ops.track_line; DELETE FROM ops.track; DELETE FROM ops.track_raw")
            owner.execute("DELETE FROM ops.undo_log WHERE id > %s", (mark[0],))
            owner.execute("DELETE FROM ops.event WHERE seq > %s", (mark[1],))
            # What was saved stays saved: taking the mark away would make what others saved before unsaved again.
        while (latest := routes_undo.last(c)) and latest["txid"] > start:
            with c.transaction():
                routes_undo.undo(c, "Test Editor")


def act(conn, what):
    with conn.transaction():
        return what()


def candidate(conn, label):
    return conn.execute("SELECT id FROM source_index.route WHERE label = %s", (label,)).fetchone()[0]


def walk(n=600, step=1.25, every=1.0, x0=0.0, y0=0.0, t0=START, z0=800.0):
    """A walk east at 1.25 m a second, a point a second, climbing a metre every 20 m: x, y, z, t."""
    i = np.arange(n, dtype=float)
    return np.column_stack([x0 + i * step, y0 + np.zeros(n), z0 + i * step / 20, t0 + i * every])


def gpx(parts, name="Rondane", times=True, heights=True, ns=True):
    """A GPX file as a watch writes it, from parts of lon, lat, height, time."""
    pts = []
    for part in parts:
        pts.append("<trkseg>" + "".join(
            f'<trkpt lat="{lat:.7f}" lon="{lon:.7f}">' + (f"<ele>{z:.1f}</ele>" if heights else "")
            + (f"<time>{dt.datetime.fromtimestamp(t, dt.UTC):%Y-%m-%dT%H:%M:%SZ}</time>" if times else "") + "</trkpt>"
            for lon, lat, z, t in part) + "</trkseg>")
    xmlns = ' xmlns="http://www.topografix.com/GPX/1/1"' if ns else ""
    return (f'<?xml version="1.0" encoding="UTF-8"?><gpx version="1.1" creator="test"{xmlns}>'
            f'<metadata><time>2025-08-14T07:00:00Z</time></metadata>'
            f'<wpt lat="61" lon="8"><name>A waypoint</name></wpt><trk><name>{name}</name>{"".join(pts)}</trk></gpx>').encode()


def middle(conn, route):
    """The middle of a route's first stretch, in metres (EPSG:25833)."""
    return conn.execute("""
        SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_LineInterpolatePoint(r.geom, 0.5) AS p FROM core.route_leg l
        JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE l.route_id = %s ORDER BY l.seq LIMIT 1) m""", (route,)).fetchone()


def lonlat(conn, route, part):
    """A walk in metres from the middle of a route's first stretch, as lon, lat, height, time."""
    x0, y0 = middle(conn, route)
    got = conn.execute("""SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(x, y), 25833), 4326) AS p
                          FROM unnest(%s::float8[], %s::float8[]) WITH ORDINALITY u(x, y, n) ORDER BY n) q""",
                       ([x0 + x for x in part[:, 0]], [y0 + y for y in part[:, 1]])).fetchall()
    return np.column_stack([np.array(got), part[:, 2], part[:, 3]])


# --- reading and cleaning, with no database ---------------------------------------------------------------------------

def test_a_gpx_file_is_read_as_its_parts_with_heights_and_times_and_its_name():
    a, b = np.array([[8.0, 61.0, 900.0, START], [8.001, 61.0, 905.0, START + 60]]), np.array([[8.002, 61.0, 910.0, START + 120], [8.003, 61.0, 915.0, START + 180]])
    parts, name, has_height, has_time = tracks.parse(gpx([a, b]))
    assert (len(parts), name, has_height, has_time) == (2, "Rondane", True, True)
    assert parts[1][1].tolist() == [8.003, 61.0, 915.0, START + 180]
    # With no namespace, and with no heights or times: a line alone.
    parts, _, has_height, has_time = tracks.parse(gpx([a], times=False, heights=False, ns=False))
    assert (has_height, has_time) == (False, False) and parts[0][:, 2:].tolist() == [[0, 0], [0, 0]]
    # A route (rte) is read as a part too.
    route = b'<gpx><rte><name>Planned</name><rtept lat="61" lon="8"/><rtept lat="61.01" lon="8"/></rte></gpx>'
    parts, name, _, _ = tracks.parse(route)
    assert (len(parts), name) == (1, "Planned")
    with pytest.raises(Invalid, match="not a GPX file"):
        tracks.parse(b"<gpx><trk>")
    with pytest.raises(Invalid, match="no track in the file"):
        tracks.parse(b'<gpx><wpt lat="61" lon="8"/></gpx>')


def test_a_walk_cleaned_is_as_long_as_it_walked_and_times_its_walking():
    told = tracks.clean([walk()], True, True)
    assert len(told["parts"]) == 1 and told["length_m"] == pytest.approx(599 * 1.25)
    assert (told["total_s"], told["moving_s"]) == (599, 599)
    assert told["up_m"] == pytest.approx(599 * 1.25 / 20, abs=4) and told["down_m"] == 0
    assert told["cleaned"]["jumps"] == told["cleaned"]["still"] == 0


def test_a_jump_away_and_back_is_taken_out_and_a_stop_is_one():
    w = walk(900)
    w[300, 1] += 200                        # out 200 m north for a second, and back
    w[500:800, :2] = w[500, :2] + np.random.default_rng(1).normal(0, 1.5, (300, 2))    # stood still five minutes
    w[800:, 0] = w[800:, 0] - w[800, 0] + w[500, 0] + 1.25
    told = tracks.clean([w], True, True)
    c = told["cleaned"]
    assert c["jumps"] == 1 and len(c["stops"]) == 1 and c["stops"][0]["s"] == pytest.approx(299, abs=12) and c["still"] > 290
    assert told["total_s"] == 899 and told["moving_s"] == pytest.approx(899 - c["stops"][0]["s"], abs=1)
    # The line goes on where it stood, and is as long as the walking.
    assert told["length_m"] == pytest.approx((500 + 100) * 1.25, rel=0.02)


def test_a_track_is_cut_where_the_device_was_off_and_joined_where_the_file_was_paused():
    first = walk(200)
    paused = walk(200, x0=first[-1, 0] + 8, t0=first[-1, 3] + 300)            # paused five minutes, on again 8 m on
    drove = walk(200, x0=paused[-1, 0] + 3000, t0=paused[-1, 3] + 1800)       # 3 km and half an hour later
    told = tracks.clean([first, paused, drove], True, True)
    assert len(told["parts"]) == 2 and told["cleaned"]["gaps"] == 0
    assert told["total_s"] == drove[-1, 3] - first[0, 3]
    # Walking: neither the drive nor the pause (an hour's gap and five minutes at one spot are no walking).
    assert told["moving_s"] == pytest.approx(3 * 199, abs=2)
    # In one part of the file: cut in two all the same, and said to be a gap.
    told = tracks.clean([np.vstack([first, drove])], True, True)
    assert len(told["parts"]) == 2 and told["cleaned"]["gaps"] == 1


def test_a_ride_faster_than_one_walks_is_left_out_and_is_no_jump():
    first = walk(200)
    drive = walk(120, step=15, x0=first[-1, 0] + 15, t0=first[-1, 3] + 1)          # two minutes at 54 km/h
    last = walk(200, x0=drive[-1, 0] + 1.25, t0=drive[-1, 3] + 1)
    told = tracks.clean([np.vstack([first, drive, last])], True, True)
    c = told["cleaned"]
    assert (c["rides"], c["jumps"], c["gaps"], len(told["parts"])) == (1, 0, 0, 2)
    assert c["ride_m"] == pytest.approx(120 * 15, abs=20)
    assert told["length_m"] == pytest.approx(2 * 199 * 1.25, abs=2) and told["moving_s"] == pytest.approx(2 * 199, abs=2)
    # Fast for a few seconds only (a jog down a slope): kept.
    quick = walk(30, step=7, x0=first[-1, 0] + 7, t0=first[-1, 3] + 1)
    told = tracks.clean([np.vstack([first, quick])], True, True)
    assert (told["cleaned"]["rides"], told["cleaned"]["jumps"], len(told["parts"])) == (0, 0, 1)


def test_with_no_times_a_jump_is_seen_by_its_shape_and_points_on_top_of_each_other_are_one():
    w = walk(100, step=10)
    w[50, 1] += 150
    w = np.insert(w, 20, w[20] + [0.5, 0, 0, 0], axis=0)
    told = tracks.clean([w], False, False)
    assert told["cleaned"]["jumps"] == 1 and told["cleaned"]["doubles"] == 1
    assert told["length_m"] == pytest.approx(990, abs=1) and told["moving_s"] is None and told["up_m"] is None


def test_what_is_cut_out_by_hand_is_left_out_and_the_track_goes_on_after_it():
    told = tracks.clean([walk(600)], True, True, cuts=[{"from": 100, "to": 299}])
    assert len(told["parts"]) == 2 and told["cleaned"]["cut"] == 200 and told["points"] == 400
    assert told["length_m"] == pytest.approx((99 + 299) * 1.25)


def test_a_line_goes_to_postgis_and_back_with_its_heights_and_times():
    parts = [walk(5), walk(3, x0=100)]
    back = tracks._parts_of(tracks._ewkb(parts, 25833))
    assert [p.tolist() for p in back] == [p.tolist() for p in parts]


# --- kept, in the database ---------------------------------------------------------------------------------------------

def test_a_track_is_kept_once_of_the_area_it_was_walked_in_with_what_it_comes_to(conn):
    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    w = walk(900)
    w[300, 1] += 200
    data = gpx([lonlat(conn, route, w)])
    t = act(conn, lambda: tracks.add(conn, AUTHOR, data, filename="activity_1.gpx"))
    assert (t["name"], t["area"], t["has_time"], t["has_height"], t["parts"], t["points_came"]) == ("Rondane", "bre", True, True, 1, 900)
    assert t["length_m"] == pytest.approx(899 * 1.25, rel=0.01) and t["cleaned"]["jumps"] == 1
    assert t["started_at"] == dt.datetime.fromtimestamp(START, dt.UTC) and t["moving_s"] == pytest.approx(899, abs=2)
    assert tracks.path(conn.execute("SELECT sha256 FROM ops.track_raw").fetchone()[0]).read_bytes() == data
    # Heights and times went through the projection as they were.
    assert conn.execute("SELECT ST_Z(ST_PointN(ST_GeometryN(geom, 1), 3)), ST_M(ST_PointN(ST_GeometryN(geom, 1), 3)) "
                        "FROM ops.track_raw").fetchone() == (pytest.approx(w[2, 2], abs=0.05), START + 2)
    again = act(conn, lambda: tracks.add(conn, AUTHOR, data))
    assert again["id"] == t["id"] and again["again"]
    assert [x["id"] for x in tracks.listing(conn, "bre")] == [t["id"]] and tracks.listing(conn, "jot") == []
    drawn = tracks.lines(conn, "bre")["features"]
    assert len(drawn) == 1 and drawn[0]["geometry"]["type"] == "MultiLineString" and drawn[0]["properties"]["name"] == "Rondane"
    shown = tracks.one(conn, t["id"], drawn=True)
    assert shown["line"]["type"] == "MultiLineString" and shown["came"]["type"] == "MultiLineString" and shown["cuts"] == []
    with pytest.raises(Invalid, match="not a GPX"):
        act(conn, lambda: tracks.add(conn, AUTHOR, b"no gpx"))


def test_a_part_cut_out_by_hand_is_put_back_and_undo_takes_it_back_too(conn):
    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    w = lonlat(conn, route, walk(600))
    t = act(conn, lambda: tracks.add(conn, AUTHOR, gpx([w])))
    cut = act(conn, lambda: tracks.cut(conn, AUTHOR, t["id"], w[400, :2].tolist(), w[200, :2].tolist()))
    assert cut["parts"] == 2 and cut["cut_out"] == 1 and cut["cleaned"]["cut"] == 201
    assert (cut["cuts"][0]["from"], cut["cuts"][0]["to"]) == (200, 400) and cut["cuts"][0]["to_m"] - cut["cuts"][0]["from_m"] == pytest.approx(250, abs=1)
    assert undo.last(conn, AUTHOR)["what"] == "a part cut out of a track"
    # Another that runs into it is one with it.
    more = act(conn, lambda: tracks.cut(conn, AUTHOR, t["id"], w[350, :2].tolist(), w[450, :2].tolist()))
    assert [(c["from"], c["to"]) for c in more["cuts"]] == [(200, 450)]
    act(conn, lambda: undo.undo(conn, AUTHOR))
    assert [(c["from"], c["to"]) for c in tracks.one(conn, t["id"], drawn=True)["cuts"]] == [(200, 400)]
    back = act(conn, lambda: tracks.put_back(conn, AUTHOR, t["id"], 0))
    assert back["parts"] == 1 and back["cuts"] == [] and back["length_m"] == pytest.approx(t["length_m"])
    act(conn, lambda: undo.undo(conn, AUTHOR))
    assert tracks.one(conn, t["id"])["parts"] == 2
    with pytest.raises(Invalid, match="same point"):
        act(conn, lambda: tracks.cut(conn, AUTHOR, t["id"], w[10, :2].tolist(), w[10, :2].tolist()))


def test_a_track_taken_away_comes_back_with_undo_and_is_renamed(conn):
    t = act(conn, lambda: tracks.add(conn, AUTHOR, gpx([np.column_stack([8 + np.arange(20) * 1e-4, np.full(20, 61.0), np.full(20, 900.0), START + np.arange(20) * 10])]), area="JOT"))
    assert t["area"] == "jot"           # near no route: of the area it was added in
    renamed = act(conn, lambda: tracks.change(conn, AUTHOR, t["id"], {"name": "Galdhøpiggen"}))
    assert renamed["name"] == "Galdhøpiggen"
    act(conn, lambda: tracks.take_away(conn, AUTHOR, t["id"]))
    assert tracks.listing(conn, "jot") == [] and undo.last(conn, AUTHOR)["what"] == "a track taken away"
    act(conn, lambda: undo.undo(conn, AUTHOR))
    assert [x["name"] for x in tracks.listing(conn, "jot")] == ["Galdhøpiggen"]
    # The track cleaned, as GPX: read back, it is the same track.
    body, name = tracks.gpx(conn, t["id"])
    parts, named, has_height, has_time = tracks.parse(body)
    assert (name, named, has_height, has_time, len(parts[0])) == ("Galdhøpiggen (cleaned).gpx", "Galdhøpiggen", True, True, 20)
    ET.fromstring(body)


def test_v1s_tracks_are_taken_in_as_lines_from_its_table_and_cleaned_again_when_asked(conn, tmp_path):
    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    x0, y0 = middle(conn, route)
    line = ", ".join(f"{x0 + i * 10} {y0}" for i in range(50))
    exported = tmp_path / "v1-tracks.csv"
    exported.write_text("id,area_code,name,point_count,length_m,uploaded_by,uploaded_at,wkt\n"
                        f'7,bre,Fra v1,50,490,someone,2025-07-01,"MULTILINESTRING (({line}))"\n', encoding="utf-8")
    run = CliRunner()
    told = run.invoke(cli, ["tracks", "take-in", str(exported), "--by", "Kari"])
    assert told.exit_code == 0 and '"added": 1' in told.output, told.output
    t = tracks.listing(conn, "bre")[0]
    assert (t["name"], t["origin"], t["made_by"], t["has_time"], t["has_height"], t["moving_s"]) == ("Fra v1", "v1:7", "Kari", False, False, None)
    assert t["length_m"] == pytest.approx(490) and not t["has_file"]
    assert '"again": 1' in run.invoke(cli, ["tracks", "take-in", str(exported), "--by", "Kari"]).output
    # The cleaned lines are left out of the nightly copy: made again when missing.
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner:
        owner.execute("SET ROLE stiflyt2_owner")
        owner.execute("DELETE FROM ops.track_line")
    assert tracks.listing(conn, "bre")[0]["length_m"] is None
    assert '"cleaned": 1' in run.invoke(cli, ["tracks", "clean-again"]).output
    assert tracks.listing(conn, "bre")[0]["length_m"] == pytest.approx(490)
    assert "bre 1" in run.invoke(cli, ["tracks"]).output


def test_tracks_are_a_feature_of_their_own_in_the_page_and_for_an_assistant(conn, monkeypatch):
    monkeypatch.setattr(settings, "editor", "Test Editor")
    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    w = lonlat(conn, route, walk(300))
    data = gpx([w])
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner, TestClient(create_app()) as client:
        owner.execute("SET ROLE stiflyt2_owner")
        try:
            no = client.post(f"{V1}/tracks", content=data, headers=PAGE)
            assert (no.status_code, no.json()["detail"]) == (403, "that is not switched on for you: ask to be given the feature `tracks`")
            assert "route_tracks" not in {t["name"] for t in rpc(client, "tools/list")["result"]["tools"]}

            access.set_state(owner, "tracks", "all", "test")
            as_reader = {**PAGE, "X-Stiflyt-As": "reader"}
            no = client.post(f"{V1}/tracks", content=data, headers=as_reader)
            assert (no.status_code, no.json()["detail"]) == (403, "you may look at tracks; adding and changing them needs the editor or operations role")
            made = client.post(f"{V1}/tracks", params={"filename": "Morning walk.gpx", "area": "bre"}, content=data, headers=PAGE)
            assert made.status_code == 201 and made.json()["area"] == "bre"
            tid = made.json()["id"]
            assert client.get(f"{V1}/tracks", params={"area": "bre"}, headers=as_reader).json()[0]["id"] == tid
            assert client.get(f"{V1}/tracks.geojson", params={"area": "bre"}).json()["features"][0]["properties"]["id"] == tid
            shown = client.get(f"{V1}/tracks/{tid}").json()
            assert shown["line"]["type"] == "MultiLineString" and shown["stops"] == []
            assert client.get(f"{V1}/tracks/{tid}/gpx").content == data
            cleaned = client.get(f"{V1}/tracks/{tid}/gpx", params={"cleaned": True})
            assert cleaned.status_code == 200 and "Rondane%20%28cleaned%29.gpx" in cleaned.headers["content-disposition"]
            cut = client.post(f"{V1}/tracks/{tid}/cuts", json={"from_point": w[100, :2].tolist(), "to_point": w[150, :2].tolist()}, headers=PAGE)
            assert cut.status_code == 200 and cut.json()["parts"] == 2
            assert client.delete(f"{V1}/tracks/{tid}/cuts/0", headers=PAGE).json()["parts"] == 1
            assert client.delete(f"{V1}/tracks/{tid}/cuts/0", headers=PAGE).status_code == 404
            assert client.patch(f"{V1}/tracks/{tid}", json={"name": "Up bre18"}, headers=PAGE).json()["name"] == "Up bre18"
            assert client.patch(f"{V1}/tracks/{tid}", json={"name": "x"}, headers=as_reader).status_code == 403
            assert client.post(f"{V1}/tracks", content=b"", headers=PAGE).status_code == 422
            said, refused = call(client, "route_tracks", route="bre18")
            assert not refused and said["tracks"][0]["id"] == tid and said["tracks"][0]["name"] == "Up bre18"
            assert client.delete(f"{V1}/tracks/{tid}", headers=PAGE).status_code == 204
            assert client.get(f"{V1}/tracks", params={"area": "bre"}).json() == []
        finally:
            owner.execute("DELETE FROM access.feature WHERE key = 'tracks'")


def test_the_device_climb_counts_a_rise_once_it_comes_to_four_metres():
    z = 800 + 3 * np.sin(np.arange(200) / 3)            # up and down three metres: noise, no climb
    assert tracks._climb(z) == (0.0, 0.0)
    up, down = tracks._climb(np.r_[np.linspace(800, 900, 50), np.linspace(900, 850, 30)])
    assert (math.isclose(up, 100, abs_tol=4), math.isclose(down, 50, abs_tol=4)) == (True, True)


# --- a stretch laid on a track ----------------------------------------------------------------------------------------

def stretch_of(conn, route):
    """The first stretch of a route: its id, and its line every 2 m (EPSG:25833)."""
    edge = conn.execute("SELECT edge_id::text FROM core.route_leg WHERE route_id = %s ORDER BY seq LIMIT 1", (route,)).fetchone()[0]
    pts = conn.execute("""SELECT ST_X(p.geom), ST_Y(p.geom) FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
                          ST_DumpPoints(ST_Segmentize(r.geom, 2)) p WHERE e.id = %s ORDER BY p.path""", (edge,)).fetchall()
    return edge, np.array(pts)


def as_gpx(conn, xy, t0=START, every=1.6):
    got = conn.execute("""SELECT ST_X(p), ST_Y(p) FROM (SELECT n, ST_Transform(ST_SetSRID(ST_MakePoint(x, y), 25833), 4326) AS p
                          FROM unnest(%s::float8[], %s::float8[]) WITH ORDINALITY u(x, y, n)) q ORDER BY n""",
                       (xy[:, 0].tolist(), xy[:, 1].tolist())).fetchall()
    n = len(got)
    return gpx([np.column_stack([np.array(got), np.full(n, 900.0), t0 + np.arange(n) * every])])


def test_a_stretch_is_laid_on_a_track_between_its_ends_and_undo_takes_it_back(conn):
    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    edge, line = stretch_of(conn, route)
    beside = line + [0, 6]                                  # walked six metres north of the line, all the way
    t = act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, beside)))
    was = conn.execute("SELECT r.rev_no, ST_AsText(r.geom) FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id WHERE e.id = %s", (edge,)).fetchone()
    found = routes.tracks_along(conn, edge)
    assert [f["track"]["id"] for f in found] == [t["id"]] and found[0]["ends_m"] == [6, 6]
    assert found[0]["length_m"] == pytest.approx(found[0]["was_m"], abs=15)
    # Dry, nothing changes.
    dry = routes.on_track(conn, edge, "Test Editor", t["id"], dry_run=True)
    assert dry["geometry"]["type"] == "LineString" and conn.execute(
        "SELECT r.rev_no FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id WHERE e.id = %s", (edge,)).fetchone()[0] == was[0]
    done = act(conn, lambda: routes.on_track(conn, edge, "Test Editor", t["id"], dry_run=False))
    assert done["undo_rev"] == was[0] and done["track"]["name"] == "Rondane"
    now = conn.execute("""SELECT ST_HausdorffDistance(r.geom, ST_SetSRID(ST_GeomFromText(%s), 25833)), ST_Distance(ST_StartPoint(r.geom), ST_StartPoint(ST_GeomFromText(%s, 25833))) < 0.01,
                                 ST_Distance(ST_EndPoint(r.geom), ST_EndPoint(ST_GeomFromText(%s, 25833))) < 0.01
                          FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id WHERE e.id = %s""", (was[1], was[1], was[1], edge)).fetchone()
    assert now[0] == pytest.approx(6, abs=1) and now[1] and now[2]           # six metres over, the ends where they were
    assert conn.execute("SELECT detail->>'name' FROM core.source_reference WHERE subject_id = %s AND source_key = 'track'", (edge,)).fetchone()[0] == "Rondane"
    assert routes_undo.last(conn)["what"] == "a stretch laid on a GPX track"
    act(conn, lambda: routes_undo.undo(conn, "Test Editor"))
    assert conn.execute("SELECT ST_AsText(r.geom) FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id WHERE e.id = %s", (edge,)).fetchone()[0] == was[1]


def test_out_and_back_the_way_nearest_the_stretch_is_taken_and_a_track_that_misses_an_end_is_refused(conn):
    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    edge, line = stretch_of(conn, route)
    on = (line[-1] - line[-2]) / np.hypot(*(line[-1] - line[-2]))
    beyond = line[-1] + np.outer(np.arange(1, 151) * 2, on)              # 300 m on past the end, and back
    there = np.vstack([line, beyond, beyond[::-1], line[::-1]]) + [0, 4]
    t = act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, there)))
    dry = routes.on_track(conn, edge, "Test Editor", t["id"])
    assert dry["length_m"] == pytest.approx(dry["was_m"], abs=15)
    half = act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, line[: len(line) // 2] + [0, 4], t0=START + 86400)))
    with pytest.raises(Invalid, match="does not pass both ends"):
        routes.on_track(conn, edge, "Test Editor", half["id"])
    assert [f["track"]["id"] for f in routes.tracks_along(conn, edge)] == [t["id"]]


def test_laying_a_stretch_on_a_track_needs_the_editor_and_the_feature(conn, monkeypatch):
    monkeypatch.setattr(settings, "editor", "Test Editor")
    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    edge, line = stretch_of(conn, route)
    t = act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, line + [0, 5])))
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner, TestClient(create_app()) as client:
        owner.execute("SET ROLE stiflyt2_owner")
        try:
            assert client.get(f"{V1}/owned/stretches/{edge}/tracks").status_code == 403
            access.set_state(owner, "tracks", "all", "test")
            assert [x["track"]["id"] for x in client.get(f"{V1}/owned/stretches/{edge}/tracks").json()] == [t["id"]]
            dry = client.post(f"{V1}/owned/stretches/{edge}/track", json={"track": t["id"], "dry_run": True}, headers=PAGE)
            assert dry.status_code == 200 and "undo_rev" not in dry.json()
            no = client.post(f"{V1}/owned/stretches/{edge}/track", json={"track": t["id"]}, headers={**PAGE, "X-Stiflyt-As": "operations"})
            assert no.status_code == 403
            said, refused = call(client, "lay_on_track", stretch=edge)
            assert not refused and said["tracks"][0]["track"]["id"] == t["id"]
            done = client.post(f"{V1}/owned/stretches/{edge}/track", json={"track": t["id"]}, headers=PAGE)
            assert done.status_code == 200 and done.json()["undo_rev"] >= 1
        finally:
            owner.execute("DELETE FROM access.feature WHERE key = 'tracks'")


# --- against the height model and Naismith's rule ---------------------------------------------------------------------

def test_a_track_is_checked_against_the_height_model_and_naismiths_rule(conn, monkeypatch):
    from stiflyt2 import height

    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    x0 = middle(conn, route)[0]
    w = walk(1800)                                  # 2,249 m east in half an hour, a metre up every 20 m
    t = act(conn, lambda: tracks.add(conn, AUTHOR, gpx([lonlat(conn, route, w)])))
    assert tracks.unchecked(conn) == [t["id"]]
    asked = []

    def model(http, points, tries=4):               # the ground three metres above where the device said it was
        asked.append(len(points))
        return [(800 + (x - x0) / 20 + 3, "ÅpentOmråde", "dtm1") for x, y in points]

    monkeypatch.setattr(height, "ask", model)
    told = tracks.check(conn, t["id"], http=object())
    assert sum(asked) == pytest.approx(2249 / height.STEP_M + 2, abs=2)          # every 10 m along it
    assert told["model_up_m"] == pytest.approx(112, abs=2) and told["device_up_m"] == pytest.approx(112, abs=2)
    assert told["device_above_m"] == pytest.approx(-3, abs=0.1) and told["device_spread_m"] < 0.5
    assert told["naismith_min"] == height.minutes(told["metres"], told["model_up_m"]) == pytest.approx(39, abs=1)
    assert told["walking_min"] == 30 and told["against_rule"] == pytest.approx(30 / 39, abs=0.02)
    act(conn, lambda: tracks.keep_check(conn, t["id"], told))
    assert tracks.one(conn, t["id"])["checked"]["naismith_min"] == told["naismith_min"] and tracks.unchecked(conn) == []
    together = tracks.compared(conn, "bre")
    assert (together["tracks"], together["against_rule"]) == (1, told["against_rule"]) and tracks.compared(conn, "jot") == {"tracks": 0}
    # Cut anew, the line is another, and is checked anew.
    act(conn, lambda: tracks.cut(conn, AUTHOR, t["id"], lonlat(conn, route, w[100:101])[0, :2].tolist(), lonlat(conn, route, w[200:201])[0, :2].tolist()))
    assert tracks.one(conn, t["id"])["checked"] is None and tracks.unchecked(conn) == [t["id"]]
    # A line alone, with no times or heights, is not checked.
    line = act(conn, lambda: tracks.add_line(conn, AUTHOR, f"LINESTRING({x0} 6850000, {x0 + 500} 6850000)", name="v1", area="bre", origin="v1:1"))
    with pytest.raises(Invalid, match="times and heights"):
        tracks.check(conn, line["id"], http=object())


def test_a_track_is_checked_from_the_page_by_one_who_may_change_it(conn, monkeypatch):
    from stiflyt2 import height

    monkeypatch.setattr(settings, "editor", "Test Editor")
    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    t = act(conn, lambda: tracks.add(conn, AUTHOR, gpx([lonlat(conn, route, walk(400))])))
    monkeypatch.setattr(height, "ask", lambda http, points, tries=4: [(850.0, "ÅpentOmråde", "dtm1") for _ in points])
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner, TestClient(create_app()) as client:
        owner.execute("SET ROLE stiflyt2_owner")
        try:
            access.set_state(owner, "tracks", "all", "test")
            assert client.post(f"{V1}/tracks/{t['id']}/check", headers={**PAGE, "X-Stiflyt-As": "reader"}).status_code == 403
            done = client.post(f"{V1}/tracks/{t['id']}/check", headers=PAGE)
            assert done.status_code == 200 and done.json()["checked"]["model_up_m"] == 0 and done.json()["line"]
            assert client.get(f"{V1}/tracks/compared", params={"area": "bre"}).json()["tracks"] == 1

            def down(http, points, tries=4):
                raise height.Unavailable("Kartverket's height service: answered 503")
            monkeypatch.setattr(height, "ask", down)
            assert client.post(f"{V1}/tracks/{t['id']}/check", headers=PAGE).status_code == 502
        finally:
            owner.execute("DELETE FROM access.feature WHERE key = 'tracks'")


# --- kept only where it follows a route -------------------------------------------------------------------------------

def longest(conn, route):
    """The longest stretch of a route: its line every 2 m or less (EPSG:25833)."""
    return np.array(conn.execute("""
        SELECT ST_X(p.geom), ST_Y(p.geom) FROM (SELECT r.geom FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id WHERE l.route_id = %s ORDER BY ST_Length(r.geom) DESC LIMIT 1) s,
        ST_DumpPoints(ST_Segmentize(s.geom, 2)) p ORDER BY p.path""", (route,)).fetchall())


def first(line, metres):
    """The first so many metres of a line."""
    return line[np.r_[0, np.cumsum(np.hypot(*np.diff(line, axis=0).T))] <= metres]


def across(line, metres=1000):
    """A walk straight across a line at its middle, every 2 m: so far in all, half of it on either side."""
    m = len(line) // 2
    on = (line[m + 5] - line[m - 5]) / np.hypot(*(line[m + 5] - line[m - 5]))
    return line[m] + np.outer(np.arange(-metres / 2, metres / 2 + 1, 2), [-on[1], on[0]])


def test_a_track_asked_to_follow_a_route_is_kept_where_it_does_and_leaves_nothing_behind_where_it_does_not(conn):
    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    line = longest(conn, route)
    assert tracks.areas_here(conn) == ["bre"]
    shelf = settings.tracks_dir
    before = set(shelf.rglob("*.gpx"))
    crossing = as_gpx(conn, across(line))
    no = act(conn, lambda: tracks.add(conn, AUTHOR, crossing, only_along=["bre"]))
    assert no["kept"] is False and no["followed"] == {"metres": 0, "routes": []} and no["length_m"] == pytest.approx(1000, abs=5)
    assert conn.execute("SELECT (SELECT count(*) FROM ops.track_raw) + (SELECT count(*) FROM ops.track) + (SELECT count(*) "
                        "FROM ops.track_line)").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM ops.event WHERE subject = 'track'").fetchone()[0] == 0 and set(shelf.rglob("*.gpx")) == before
    # Beside the route for 700 m, eight metres off: kept, and said to follow it.
    yes = act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, first(line, 700) + [0, 8]), only_along=["bre"]))
    assert "bre18" in yes["followed"]["routes"] and yes["followed"]["metres"] == pytest.approx(yes["length_m"], abs=FOLLOW) and yes["length_m"] > 600
    assert yes["area"] == "bre" and tracks.followed(conn, yes["id"], ["jot"]) == {"metres": 0, "routes": []}
    assert act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, first(line, 700) + [0, 8]), only_along=["jot"]))["again"]
    # Of other areas than those asked for, the same walk another day is not kept. Not asked to follow, the walk across is.
    other = act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, first(line, 700) + [0, 8], t0=START + 86400), only_along=["jot"]))
    assert other["kept"] is False and other["followed"]["metres"] == 0
    kept = act(conn, lambda: tracks.add(conn, AUTHOR, crossing))
    assert kept["length_m"] == pytest.approx(1000, abs=5) and tracks.path(conn.execute(
        "SELECT r.sha256 FROM ops.track t JOIN ops.track_raw r ON r.id = t.raw_id WHERE t.id = %s", (kept["id"],)).fetchone()[0]).exists()
    assert len(set(shelf.rglob("*.gpx")) - before) == len(tracks.files(conn)) == 2
    # Along the route a short way, off to a top and back, and along it a short way more: beside it for more than
    # half a kilometre in all, and following it nowhere.
    top = across(line, 600)[150:]
    twice = np.vstack([line[len(line) // 2 - 60:len(line) // 2], top, top[::-1], line[len(line) // 2:len(line) // 2 + 60]])
    no = act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, twice, t0=START + 2 * 86400), only_along=["bre"]))
    assert no["kept"] is False and no["followed"]["metres"] == 0 and no["length_m"] > 800


def test_a_track_along_a_route_of_dnts_that_is_not_ours_is_of_that_routes_area(conn):
    line = np.array(conn.execute("""
        SELECT ST_X(p.geom), ST_Y(p.geom) FROM (SELECT t.geom FROM source_index.route r JOIN source_index.route_segment rs ON rs.route_id = r.id
        JOIN source_index.trail_segment t ON t.id = rs.segment_id WHERE r.label = 'bre18' ORDER BY t.length_m DESC LIMIT 1) s,
        ST_DumpPoints(ST_Segmentize(s.geom, 2)) p ORDER BY p.path""").fetchall())
    assert tracks.areas_here(conn) == []                    # none of the routes is made ours
    t = act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, first(line, 700) + [0, 8]), only_along=["bre"]))
    assert "bre18" in t["followed"]["routes"] and t["area"] == tracks.one(conn, t["id"])["area"] == "bre"
    assert [x["id"] for x in tracks.listing(conn, "bre")] == [t["id"]]
    # Not asked to follow a route, and near none of ours, a track is of no area, as before.
    assert act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, first(line, 700) + [0, 8], t0=START + 86400)))["area"] is None


def test_the_page_and_the_command_line_ask_for_tracks_along_the_routes_only(conn, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "editor", "Test Editor")
    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    line = longest(conn, route)
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner, TestClient(create_app()) as client:
        owner.execute("SET ROLE stiflyt2_owner")
        try:
            access.set_state(owner, "tracks", "all", "test")
            no = client.post(f"{V1}/tracks", params={"only_along": True}, content=as_gpx(conn, across(line)), headers=PAGE)
            assert no.status_code == 200 and no.json()["kept"] is False and client.get(f"{V1}/tracks", params={"area": "bre"}).json() == []
            yes = client.post(f"{V1}/tracks", params={"only_along": True}, content=as_gpx(conn, first(line, 700) + [0, 8]), headers=PAGE)
            assert yes.status_code == 201 and "bre18" in yes.json()["followed"]["routes"]
        finally:
            owner.execute("DELETE FROM access.feature WHERE key = 'tracks'")
    for name, xy in (("across.gpx", across(line, 800)), ("along.gpx", first(line, 600) + [0, -6])):
        (tmp_path / name).write_bytes(as_gpx(conn, xy, t0=START + 86400))
    told = CliRunner().invoke(cli, ["tracks", "take-in", str(tmp_path / "across.gpx"), str(tmp_path / "along.gpx"), "--by", "Kari",
                                    "--only-along-routes"])
    assert told.exit_code == 0 and '"added": 1' in told.output and '"not_along": 1' in told.output, told.output
    assert sorted(t["made_by"] for t in tracks.listing(conn, "bre")) == ["Kari", "Test Editor"]
    # What the command line takes in is to stay: it is saved as it is made, and waits for nobody to save or discard it.
    assert undo.item(conn, Author("Kari", "api"))["changes"] == [] and undo.last(conn, Author("Kari", "api"))["what"] == "a track added"


# --- the routes against the tracks ------------------------------------------------------------------------------------

def beside(line, metres, off):
    """The first so many metres of a line, so far to the side of it."""
    piece = first(line, metres)
    on = (piece[-1] - piece[0]) / np.hypot(*(piece[-1] - piece[0]))
    return piece + off * np.array([-on[1], on[0]])


def test_a_stretch_that_lies_away_from_where_two_tracks_agree_is_found(conn):
    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    line = longest(conn, route)
    # One track thirty metres to the side of the line for 400 m: one walker's way that day, and nothing to go by.
    act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, beside(line, 400, 30))))
    assert tracks.off_the_tracks(conn, "bre") == []
    # A second, three metres from the first: the two agree with each other, and not with the line.
    act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, beside(line, 400, 33), t0=START + 86400)))
    found = tracks.off_the_tracks(conn, "bre")
    assert len(found) == 1
    off = found[0]
    assert off["tracks"] == 2 and [r["code"] for r in off["routes"]] == ["bre18"] and off["routes"][0]["id"] == route
    assert off["off_m"] == off["run_m"] == pytest.approx(375, abs=50) and off["away_m"] == pytest.approx(30, abs=3) and off["most_m"] <= 34
    assert off["length_m"] > 10_000
    spot = conn.execute("""SELECT ST_Distance(r.geom, ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 25833))
                           FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id WHERE e.id = %s""",
                        (off["lon"], off["lat"], off["edge_id"])).fetchone()[0]
    assert spot < 1                                         # a spot on the stretch, in the middle of what lies off
    assert tracks.off_the_tracks(conn, "jot") == []
    # A third that follows the line itself says the line may well be right there: nothing is found.
    act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, beside(line, 400, 4), t0=START + 2 * 86400)))
    assert tracks.off_the_tracks(conn, "bre") == []


def test_two_tracks_that_do_not_agree_say_nothing_about_a_stretch(conn):
    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    line = longest(conn, route)
    act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, beside(line, 400, 30))))
    act(conn, lambda: tracks.add(conn, AUTHOR, as_gpx(conn, beside(line, 400, -30), t0=START + 86400)))
    assert tracks.off_the_tracks(conn, "bre") == []


# --- from Garmin Connect ----------------------------------------------------------------------------------------------

class Garmin:
    """Garmin Connect as the library gives it: a person's activities, the latest first, and the GPX of each."""

    class ActivityDownloadFormat:
        GPX = "gpx"

    def __init__(self, listed, files, too_many_after=None):
        self.listed, self.files, self.fetched, self.too_many_after = listed, files, [], too_many_after

    def get_activities(self, start, limit):
        return self.listed[start:start + limit]

    def download_activity(self, activity_id, dl_fmt=None):
        assert dl_fmt == "gpx"
        if self.too_many_after is not None and len(self.fetched) >= self.too_many_after:
            raise garmin.TooMany("429")
        self.fetched.append(activity_id)
        if activity_id not in self.files:
            raise garmin.NotThere("404")
        return self.files[activity_id]


def activity(n, kind, began=None, metres=0.0, day="2025-08-14"):
    """An activity as Garmin lists it: where it began as lon, lat, or nowhere (done indoors)."""
    return {"activityId": n, "activityName": f"{kind} {n}", "activityType": {"typeKey": kind}, "startTimeLocal": f"{day} 08:00:00",
            "startLongitude": began[0] if began else None, "startLatitude": began[1] if began else None,
            "distance": metres, "hasPolyline": began is not None}


def at(conn, xy):
    """A point in metres (EPSG:25833) as lon, lat."""
    return conn.execute("SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 25833), 4326) AS p) q",
                        (float(xy[0]), float(xy[1]))).fetchone()


def test_of_a_persons_activities_at_garmin_those_within_reach_of_a_route_are_fetched_and_those_along_one_kept(conn, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "garmin_dir", tmp_path)
    route = act(conn, lambda: routes.make(conn, candidate(conn, "bre18"), AUTHOR))
    line = longest(conn, route)
    over = across(line)
    listed = [activity(1, "hiking", at(conn, line[0]), 700),                                # along the route
              activity(2, "trail_running", at(conn, over[0]), 1000),                       # began 500 m off, and crossed it
              activity(3, "running", (10.75, 59.95), 10_000),                              # at home, far from any of them
              activity(4, "mountain_biking", at(conn, line[0]), 20_000),                   # on the route, on a bike
              activity(5, "strength_training"),                                            # indoors
              activity(6, "hiking", (-105.6, 40.3), 15_000),                               # abroad
              activity(7, "hiking", at(conn, line[0] + [0, 30_000]), 2000),                # 30 km off, and 2 km long
              activity(8, "hiking", at(conn, line[10]), 5000),                             # listed, and gone at Garmin
              activity(9, "hiking", at(conn, line[0]), 700, day="2019-07-01")]             # before the day asked from
    files = {"1": as_gpx(conn, first(line, 700) + [0, 8]), "2": as_gpx(conn, over, t0=START + 3600)}
    asked = Garmin(listed, files)
    dry = garmin.fetch(conn, asked, AUTHOR, areas=["bre"], since="2020-01-01", dry_run=True)
    assert dry["listed"] == 8 and dry["counts"]["would_fetch"] == 3 and asked.fetched == [] and not list(tmp_path.rglob("*"))
    lines = []
    told = garmin.fetch(conn, asked, AUTHOR, areas=["bre"], since="2020-01-01", pause=0, said=lines.append)
    assert asked.fetched == ["1", "2", "8"] and told["stopped"] is None
    # It says how far it has come as it goes: what the list came to, and a line for each activity fetched.
    assert lines[0] == "8 activities listed: 3 began within reach of a route, and are fetched now" and len(lines) == 4
    assert lines[1].startswith("1/3  2025-08-14  hiking: kept, 0.7 km in bre, along ") and "bre18" in lines[1]
    assert lines[2].startswith("2/3  2025-08-14  trail_running: not kept, 1.0 km and 0 m of it along a route")
    assert lines[3] == "3/3  2025-08-14  hiking: Garmin has no track of it"
    assert told["counts"] == {"other_kind": 1, "no_position": 1, "far": 3, "fetched": 2, "kept": 1, "not_along": 1, "no_track": 1}
    assert told["other_kinds"] == {"mountain_biking": 1}
    assert told["kept"] == [{"day": "2025-08-14", "name": "hiking 1", "km": 0.7, "area": "bre", "routes": told["kept"][0]["routes"]}]
    assert "bre18" in told["kept"][0]["routes"]
    kept = tracks.listing(conn, "bre")
    assert [(t["name"], t["origin"], t["made_by"]) for t in kept] == [("hiking 1", "garmin:1", "Test Editor")]
    # What is fetched and kept is to stay: saved as it is made, with nothing left waiting to be saved or discarded.
    assert undo.item(conn, AUTHOR)["changes"] == [] and undo.last(conn, AUTHOR)["what"] == "a track added"
    assert conn.execute("SELECT count(*) FROM ops.track_raw").fetchone()[0] == 1
    # The next time, nothing is fetched twice; what is new is looked at.
    asked.listed.insert(0, activity(10, "hiking", at(conn, line[0]), 700, day="2025-08-20"))
    asked.files["10"] = as_gpx(conn, first(line, 700) + [0, -8], t0=START + 6 * 86400)
    more = garmin.fetch(conn, asked, AUTHOR, areas=["bre"], pause=0, said=lines.append)
    assert lines[4] == "10 activities listed, 8 of them looked at before: 2 began within reach of a route, and are fetched now"
    assert asked.fetched[3:] == ["10", "9"] and more["counts"] == {"looked_at_before": 8, "fetched": 1, "kept": 1, "no_track": 1}
    # With further areas asked for, what lay far from the routes then or did not follow them is looked at anew.
    wider = garmin.fetch(conn, asked, AUTHOR, areas=["bre", "jot"], pause=0)
    assert asked.fetched[5:] == ["2"] and wider["counts"] == {"looked_at_before": 6, "far": 3, "fetched": 1, "not_along": 1}
    # Looked at anew, what is kept already is not fetched; and where Garmin says it is asked too much, the rest waits.
    busy = Garmin(listed, files, too_many_after=0)
    again = garmin.fetch(conn, busy, AUTHOR, areas=["bre", "jot"], again=True, pause=0)
    assert busy.fetched == [] and again["counts"]["here_before"] == 2 and "asked too much" in again["stopped"]
    assert garmin.fetch(conn, asked, AUTHOR, areas=["bre", "jot"], pause=0)["counts"]["fetched"] == 1


def test_signing_in_at_garmin_keeps_what_it_gives_and_what_was_kept_before_stands_where_it_fails(monkeypatch, tmp_path):
    from pathlib import Path

    monkeypatch.setattr(settings, "garmin_dir", tmp_path)

    class Library:
        class Garmin:
            def __init__(self, email=None, password=None, prompt_mfa=None):
                self.password, self.code = password, prompt_mfa

            def login(self, where):
                if self.password is None:
                    assert (Path(where) / garmin.TOKENS).exists()
                    return
                assert not (Path(where) / garmin.TOKENS).exists()           # asked anew, not taken from what was kept
                if self.password != "right" or self.code() != "123456":
                    raise garmin.Refused("401 Unauthorized\nmore")
                (Path(where) / garmin.TOKENS).write_text("new")

    monkeypatch.setattr(garmin, "_library", lambda: Library)
    with pytest.raises(garmin.Unavailable, match="has not signed in"):
        garmin.client("Kari Nordmann")
    assert "has not signed in" in CliRunner().invoke(cli, ["tracks", "from-garmin", "--by", "Kari Nordmann"]).output
    garmin.sign_in("Kari Nordmann", "kari@example.org", "right", lambda: "123456")
    where = garmin.kept_at("Kari Nordmann")
    assert where == tmp_path / "kari-nordmann" and (where / garmin.TOKENS).read_text() == "new" and where.stat().st_mode & 0o777 == 0o700
    (where / garmin.TOKENS).write_text("old")
    with pytest.raises(garmin.Unavailable, match="did not let that in: 401 Unauthorized$"):
        garmin.sign_in("Kari Nordmann", "kari@example.org", "wrong", lambda: "123456")
    assert (where / garmin.TOKENS).read_text() == "old" and [f.name for f in where.iterdir()] == [garmin.TOKENS]
    assert isinstance(garmin.client("Kari Nordmann"), Library.Garmin)
