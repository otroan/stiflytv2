"""A route as GPX: its line in the order it is walked, the places it passes as waypoints, heights where they are
known, and a file to download."""
import itertools
import math
import xml.etree.ElementTree as ET

import psycopg
import pytest
from conftest import role_dsn
from fastapi.testclient import TestClient

from stiflyt2.api.app import create_app
from stiflyt2.domain import gpx, places, routes

NS = {"g": "http://www.topografix.com/GPX/1/1"}


@pytest.fixture
def conn(loaded):
    with psycopg.connect(role_dsn("stiflyt2_api")) as c:
        yield c
        c.rollback()


def metres(a, b):
    return math.hypot((a[0] - b[0]) * 111320 * math.cos(math.radians(a[1])), (a[1] - b[1]) * 110574)


def test_a_route_as_gpx_is_its_line_as_it_is_walked_with_the_places_it_passes(conn):
    from test_routes import AUTHOR, candidate

    route = routes.make(conn, candidate(conn, "bre18"), AUTHOR)
    for hut in ("place:799507", "place:27269"):
        places.adopt(conn, hut, AUTHOR)
    made, name = gpx.route_gpx(conn, route)
    detail = routes.detail(conn, route)
    assert name.startswith("bre18-") and name.endswith(".gpx") and name.isascii() and " " not in name
    doc = ET.fromstring(made)
    track = doc.find("g:trk", NS)
    assert track.find("g:name", NS).text.startswith("bre18")
    points = [(float(p.get("lon")), float(p.get("lat"))) for p in track.iter(f"{{{NS['g']}}}trkpt")]
    assert len(track.findall("g:trkseg", NS)) == 1 and len(points) > 10
    # As long as the route, give or take the rounding of the points.
    walked = sum(metres(a, b) for a, b in itertools.pairwise(points))
    assert abs(walked - detail["length"]["on_foot_m"]) / detail["length"]["on_foot_m"] < 0.02
    # The places it passes, where they are, in the order they are passed: the first where it is walked from.
    passed = [(w.find("g:name", NS).text, float(w.get("lon")), float(w.get("lat"))) for w in doc.findall("g:wpt", NS)]
    assert sorted(p[0] for p in passed) == ["Arentzbu", "Sprongdalshytta"] and passed[0][0] == detail["walked"]["from"]
    assert metres(points[0], passed[0][1:]) < metres(points[0], passed[-1][1:])
    assert all(min(metres(q, p[1:]) for q in points) < 500 for p in passed)       # beside the route
    # No heights are known in the tests' database: the points have none, and the description says no climb.
    assert doc.find(".//g:ele", NS) is None
    assert "km" in doc.find("g:metadata/g:desc", NS).text and "Kartverket" in doc.find("g:metadata/g:desc", NS).text


def test_where_its_heights_are_known_the_track_is_the_height_profile_broken_where_the_profile_is():
    samples = [[0, 900.0, 0, 7.0, 61.0], [8, 901.0, 0, 7.0001, 61.0], [16, None, 0, None, None],
               [400, 950.0, 0, 7.01, 61.0], [408, 951.5, 0, 7.0101, 61.0]]
    assert gpx._segments_from_profile(samples) == [[(7.0, 61.0, 900.0), (7.0001, 61.0, 901.0)],
                                                   [(7.01, 61.0, 950.0), (7.0101, 61.0, 951.5)]]


def test_the_gpx_is_given_as_a_file_to_download(loaded, monkeypatch):
    monkeypatch.setattr(gpx, "route_gpx", lambda conn, route_id: ("<gpx/>", "bre18-Arentzbu-Sprongdalshytta.gpx"))
    with TestClient(create_app()) as client:
        got = client.get("/api/v1/owned/routes/any/gpx")
    assert (got.status_code, got.text) == (200, "<gpx/>")
    assert got.headers["content-type"].startswith("application/gpx+xml")
    assert got.headers["content-disposition"] == 'attachment; filename="bre18-Arentzbu-Sprongdalshytta.gpx"'
