"""The area map: every route has its number, names are said once, and the page to print."""
from fastapi.testclient import TestClient
from test_tracks import AUTHOR, act, conn  # noqa: F401  (the tracks' fixture)

from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import routes
from stiflyt2.ops import areamap, ground


def section(metres, *of):
    return {"metres": metres, "routes": list(of), "coords": [[0, 0], [1, 0]]}


def test_every_route_has_its_number_without_the_letters_and_a_long_one_again():
    codes = {"a": "jot2", "b": "jot88", "c": "bre8", "d": "jot40b", "e": "jot22/1"}
    said = []

    def put(s, text):
        said.append(text)
        return s["metres"] != 900         # no room there
    left = areamap.numbers([section(9000, "a"), section(30000, "a", "b"), section(5000, "c", "other"), section(2000, "d"),
                            section(900, "e")], codes, "jot", put)
    # The two that run together stand together, the lowest first; one of another area keeps its letters.
    assert said == ["2 88", "2", "bre8", "40b", "22"] and left == ["22"]


def test_a_surface_with_bits_of_line_beside_it_is_its_polygons():
    square = [[[0, 0], [1, 0], [1, 1], [0, 0]]]
    assert ground._surfaces({"type": "GeometryCollection", "geometries": [
        {"type": "Polygon", "coordinates": square}, {"type": "LineString", "coordinates": [[0, 0], [1, 1]]}]}) == [square]


def test_smoothing_keeps_the_mean_and_the_shape():
    import numpy as np
    z = np.zeros((20, 30))
    z[10, 15] = 100.0
    out = ground._smoothed(z, 2)
    assert out.shape == z.shape and abs(out.sum() - 100) < 1e-6 and out.max() < 20 and out.argmax() == z.argmax()


def test_the_page_to_print_has_the_route_its_number_and_the_map_under_it(conn, monkeypatch):  # noqa: F811
    c = conn
    candidate = c.execute("SELECT id FROM source_index.route WHERE label = 'bre18'").fetchone()[0]
    act(c, lambda: routes.make(c, candidate, AUTHOR))
    monkeypatch.setattr(settings, "editor", AUTHOR)
    assert not ground.there()                   # no ground is prepared for the tests: Kartverket's map is under it
    with TestClient(create_app()) as client:
        page = client.get("/api/v1/areamap/bre")
        assert page.status_code == 200 and "The routes in Breheimen" in page.text and ">18<" in page.text
        assert "cache.kartverket.no" in page.text and "There was no room" not in page.text
        book = client.get("/api/v1/areamap/bre?paper=book&lang=nb").text
        assert "size: 230mm 195mm" in book and "<header>" not in book and "Bokoppslag" in book
        assert client.get("/api/v1/areamap/zzz").status_code == 404 and client.get("/api/v1/areamap/bre?paper=A9").status_code == 422
