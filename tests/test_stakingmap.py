"""The staking map: the stretches put together from hut to hut, names that cover nothing, and the page."""
import datetime as dt

from fastapi.testclient import TestClient
from test_tracks import AUTHOR, act, conn  # noqa: F401  (the tracks' fixture)
from test_winter import candidate, cleared  # noqa: F401

from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import routes
from stiflyt2.ops import stakingmap, winter


def stretch(a, b, metres, route, line):
    return {"a": a, "b": b, "metres": metres, "routes": [route], "coords": line, "own": True}


def test_stretches_are_put_together_from_hut_to_hut_and_where_routes_part():
    #  hut A - n1 - n2 (a fork) - hut B, and n2 - hut C, laid the wrong way round
    told = stakingmap.sections([stretch("A", "n1", 1000, "x", [[0, 0], [1, 0]]), stretch("n2", "n1", 2000, "x", [[2, 0], [1, 0]]),
                                stretch("n2", "B", 3000, "x", [[2, 0], [3, 0]]), stretch("C", "n2", 4000, "y", [[2, 5], [2, 0]])], {"A", "B", "C"})
    assert sorted(s["metres"] for s in told) == [3000, 3000, 4000]
    joined = next(s for s in told if len(s["coords"]) == 3)
    assert joined["coords"] in ([[0, 0], [1, 0], [2, 0]], [[2, 0], [1, 0], [0, 0]])
    # A round with no hut on it is one, and all of it is there.
    assert [s["metres"] for s in stakingmap.sections([stretch("p", "q", 10, "x", [[0, 0], [1, 1]]), stretch("q", "p", 20, "x", [[1, 1], [0, 0]])], set())] == [30]


def test_a_name_is_put_where_it_covers_nothing_and_left_out_where_there_is_no_room():
    room = stakingmap.Room(200, 100)
    room.take((90, 40, 110, 60))
    first = room.name(100, 50, "Glitterheim", 13, 14)
    second = room.name(100, 50, "Glitterheim", 13, 14)
    assert first[2] == "start" and second[2] == "end"
    boxes = room.boxes
    assert all(a[0] >= b[2] or a[2] <= b[0] or a[1] >= b[3] or a[3] <= b[1] for i, a in enumerate(boxes) for b in boxes[i + 1:])
    assert stakingmap.Room(60, 20).name(30, 10, "Skogadalsbøen turisthytte", 13, 14) is None


def test_the_map_is_a_page_to_print_and_of_a_day_when_asked(cleared, monkeypatch):  # noqa: F811
    c = cleared
    made = act(c, lambda: routes.make(c, candidate(c, "bre8v"), AUTHOR))
    act(c, lambda: winter.say(c, AUTHOR, [made], 2027, {"opens": dt.date(2027, 2, 13), "closes": dt.date(2027, 4, 21)}))
    monkeypatch.setattr(settings, "editor", AUTHOR)
    with TestClient(create_app()) as client:
        page = client.get("/api/v1/winter/map/bre")
        assert page.status_code == 200 and "Staked winter routes in Breheimen" in page.text and 'class="own"' in page.text
        assert "size: 420mm 297mm" in page.text or "size: 297mm 420mm" in page.text
        assert "stroke-dasharray" not in page.text
        assert "Not open on the day" in client.get("/api/v1/winter/map/bre?on=2027-05-20&paper=A2").text
        assert "Not open on the day" not in client.get("/api/v1/winter/map/bre?on=2027-03-01").text
        assert "Kvistede vinterruter i Breheimen" in client.get("/api/v1/winter/map/bre?lang=nb&on=").text
        assert client.get("/api/v1/winter/map/bre?on=tomorrow").status_code == 422
        assert client.get("/api/v1/winter/map/zzz").status_code == 404
