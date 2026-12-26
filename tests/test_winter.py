"""The winter (the feature `winter`): when each winter route is staked and open, winter by winter, said of many routes
at once, kept apart from the winters before, undone as the rest of operations; and the tracks it was staked by."""
import datetime as dt

import psycopg
import pytest
from conftest import TEST_DB
from fastapi.testclient import TestClient
from test_tracks import AUTHOR, act, conn, gpx, lonlat, walk  # noqa: F401  (the tracks' fixture, which clears them)

from stiflyt2.api.app import create_app
from stiflyt2.config import settings
from stiflyt2.domain import routes
from stiflyt2.domain.places import Invalid
from stiflyt2.ops import undo, winter

D = dt.date
V1 = "/api/v1"
PAGE = {"X-Stiflyt-Through": "viewer"}


@pytest.fixture
def cleared(conn):  # noqa: F811
    yield conn
    with psycopg.connect(dbname=TEST_DB, autocommit=True) as owner:
        owner.execute("SET ROLE stiflyt2_owner")
        owner.execute("DELETE FROM ops.staking_track; DELETE FROM ops.winter_period")


def candidate(conn, label, table="winter_route"):  # noqa: F811  (not the tracks' own)
    return conn.execute(f"SELECT id FROM source_index.{table} WHERE label = %s", (label,)).fetchone()[0]


def test_a_winter_is_the_year_of_its_spring_and_a_route_stands_by_its_days():
    assert (winter.winter_of(D(2026, 12, 22)), winter.winter_of(D(2027, 3, 1)), winter.winter_of(D(2027, 6, 30))) == (2027, 2027, 2027)
    said = {"staked_on": D(2027, 2, 3), "opens": D(2027, 2, 13), "closes": D(2027, 4, 21)}
    assert [winter.state(said, D(2027, m, d)) for m, d in ((1, 20), (2, 5), (2, 13), (4, 21), (4, 22))] == [
        "coming", "staked", "open", "open", "closed"]
    assert winter.state(None, D(2027, 3, 1)) == winter.state({"note": "x"}, D(2027, 3, 1)) == "unknown"


def test_the_days_are_said_of_many_routes_at_once_kept_per_winter_and_undone(cleared):
    c = cleared
    first = act(c, lambda: routes.make(c, candidate(c, "bre8v"), AUTHOR))
    other = act(c, lambda: routes.make(c, candidate(c, "bre12v"), AUTHOR))
    summer = act(c, lambda: routes.make(c, candidate(c, "bre18", "route"), AUTHOR))
    code = c.execute("SELECT code FROM core.route WHERE id = %s", (first,)).fetchone()[0]
    listed = winter.periods(c, "bre", 2027, D(2027, 2, 1))
    assert {r["id"] for r in listed["routes"]} >= {first, other} and summer not in {r["id"] for r in listed["routes"]}
    assert listed["counts"]["unknown"] == len(listed["routes"])

    # Said of both at once; then a word on one, which leaves its days as they are.
    act(c, lambda: winter.say(c, AUTHOR, [first, other], 2027, {"staked_on": D(2027, 2, 3), "opens": D(2027, 2, 13),
                                                                 "closes": D(2027, 4, 21)}))
    act(c, lambda: winter.say(c, AUTHOR, [code], 2027, {"note": "staked as far as the lake only"}))
    on = {r["id"]: r for r in winter.periods(c, "bre", 2027, D(2027, 2, 5))["routes"]}
    assert (on[first]["state"], on[first]["opens"], on[first]["note"], on[other]["note"]) == (
        "staked", D(2027, 2, 13), "staked as far as the lake only", None)
    assert winter.periods(c, "bre", 2027, D(2027, 3, 1))["counts"]["open"] == 2
    assert winter.this_winter(c, D(2027, 3, 1))[first]["state"] == "open"

    # What does not fit is refused in words.
    with pytest.raises(Invalid, match="only a winter route"), c.transaction():
        winter.say(c, AUTHOR, [summer], 2027, {"opens": D(2027, 2, 13)})
    with pytest.raises(Invalid, match="is not in the winter 2027"), c.transaction():
        winter.say(c, AUTHOR, [first], 2027, {"opens": D(2027, 8, 1)})
    with pytest.raises(Invalid, match="would close before it opens"), c.transaction():
        winter.say(c, AUTHOR, [first], 2027, {"closes": D(2027, 2, 1)})

    # Last winter's days are kept apart, and the route says both.
    act(c, lambda: winter.say(c, AUTHOR, [first], 2026, {"opens": D(2026, 2, 14), "closes": D(2026, 4, 20)}))
    told = winter.of_route(c, first, D(2027, 3, 1))
    assert (told["winter"], told["this"]["state"], [b["winter"] for b in told["before"]]) == (2027, "open", [2026])

    # Taken away (nothing left said), and undone.
    act(c, lambda: winter.say(c, AUTHOR, [other], 2027, {"staked_on": None, "opens": None, "closes": None}))
    assert c.execute("SELECT count(*) FROM ops.winter_period WHERE route_id = %s", (other,)).fetchone()[0] == 0
    assert undo.last(c, AUTHOR)["what"] == "when a winter route is staked and open"
    act(c, lambda: undo.undo(c, AUTHOR))
    assert winter.periods(c, "bre", 2027, D(2027, 3, 1))["counts"]["open"] == 2


def test_a_track_is_tied_to_the_routes_it_staked_and_gives_them_their_day(cleared):
    c = cleared
    route = act(c, lambda: routes.make(c, candidate(c, "bre8v"), AUTHOR))
    staked = dt.datetime(2027, 2, 2, 8, 0, tzinfo=dt.UTC).timestamp()
    data = gpx([lonlat(c, route, walk(400, t0=staked))], name="Staking bre8v")
    from stiflyt2.ops import tracks

    t = act(c, lambda: tracks.add(c, AUTHOR, data, filename="staking.gpx"))
    assert winter.staking_of(c, t["id"])["winter"] == 2027
    told = act(c, lambda: winter.tie(c, AUTHOR, t["id"], [route]))
    assert [r["id"] for r in told["routes"]] == [route]
    this = winter.of_route(c, route, D(2027, 2, 10))["this"]
    assert this["staked_on"] == D(2027, 2, 2) and this["state"] == "staked" and this["tracks"][0]["name"] == "Staking bre8v"
    # A day said by a person is not overwritten by a track.
    act(c, lambda: winter.say(c, AUTHOR, [route], 2027, {"staked_on": D(2027, 2, 1)}))
    act(c, lambda: winter.untie(c, AUTHOR, t["id"], route))
    act(c, lambda: winter.tie(c, AUTHOR, t["id"], [route]))
    assert winter.of_route(c, route, D(2027, 2, 10))["this"]["staked_on"] == D(2027, 2, 1)
    listed = {r["id"]: r for r in winter.periods(c, "bre", 2027, D(2027, 2, 10))["routes"]}
    assert [x["name"] for x in listed[route]["tracks"]] == ["Staking bre8v"]


def test_the_pages_say_and_show_the_days(cleared, monkeypatch):
    c = cleared
    monkeypatch.setattr(settings, "editor", "Test Editor")
    route = act(c, lambda: routes.make(c, candidate(c, "bre8v"), AUTHOR))
    with TestClient(create_app()) as client:
        said = client.put(f"{V1}/winter/periods", headers=PAGE,
                          json={"routes": [route], "winter": 2027, "opens": "2027-02-13", "closes": "2027-04-21"})
        assert said.status_code == 200, said.text
        got = client.get(f"{V1}/winter/periods", params={"area": "bre", "winter": 2027, "on": "2027-03-01"}).json()
        mine = next(r for r in got["routes"] if r["id"] == route)
        assert (mine["state"], mine["opens"], mine["staked_on"]) == ("open", "2027-02-13", None)
        # Only what the body has is changed.
        client.put(f"{V1}/winter/periods", headers=PAGE, json={"routes": [route], "winter": 2027, "staked_on": "2027-02-05"})
        assert client.get(f"{V1}/winter/routes/{route}").json()["before"] == []
        got = client.get(f"{V1}/winter/periods", params={"area": "bre", "winter": 2027}).json()
        assert next(r for r in got["routes"] if r["id"] == route)["opens"] == "2027-02-13"
        assert client.post(f"{V1}/winter/undo", headers=PAGE, json={}).status_code == 200
        assert "function winterFold" in client.get("/static/front/winter.js").text


def test_the_winter_tiles_say_where_the_routes_stand_on_a_day(cleared):
    import math

    from test_routes import mvt_features

    c = cleared
    route = act(c, lambda: routes.make(c, candidate(c, "bre8v"), AUTHOR))
    act(c, lambda: winter.say(c, AUTHOR, [route], 2027, {"opens": D(2027, 2, 13), "closes": D(2027, 4, 21)}))
    lon, lat = c.execute("""SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_PointOnSurface(ST_Collect(v.geom)), 4326) p
                            FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
                            JOIN core.edge_revision v ON v.id = e.current_revision_id WHERE l.route_id = %s) x""", (route,)).fetchone()

    def said(on, z=12):
        x = int((lon + 180) / 360 * 2 ** z)
        y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2 ** z)
        states = {r: d["state"] for r, d in winter.this_winter(c, on).items()}
        return {f["winter"] for f in mvt_features(routes.tile(c, z, x, y, season="winter", states=states)) if f"|{route}|" in f["ids"]}

    assert said(D(2027, 3, 1)) == {routes.WINTER_RANK["open"]}
    assert said(D(2027, 1, 20)) == {routes.WINTER_RANK["coming"]}
    assert said(D(2027, 5, 1)) == {routes.WINTER_RANK["closed"]}
    assert said(D(2027, 3, 1), z=8) == {routes.WINTER_RANK["open"]}           # drawn together below the stretches' zoom
    # A change to the days is a change to what the map shows: the tiles' mark is another.
    before = routes.lines_version(c)
    act(c, lambda: winter.say(c, AUTHOR, [route], 2027, {"staked_on": D(2027, 2, 2)}))
    assert routes.lines_version(c) != before
