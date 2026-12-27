"""The winter's signs: worked out from the winter routes, on posts of their own, and what is decided about them kept
apart from the summer's, also at a hut both seasons lead to."""
import psycopg
import pytest
from conftest import role_dsn
from fastapi.testclient import TestClient

from stiflyt2.api.app import create_app
from stiflyt2.domain import places, routes
from stiflyt2.ops import sheet, signs
from stiflyt2.refusals import Invalid

AUTHOR = "Test Editor"
V1 = "/api/v1"


@pytest.fixture
def conn(loaded):
    """A connection as the API role. Nothing a test does here is committed."""
    with psycopg.connect(role_dsn("stiflyt2_api")) as c:
        yield c
        c.rollback()


def make(conn, label, table):
    return routes.make(conn, conn.execute(f"SELECT id FROM source_index.{table} WHERE label = %s", (label,)).fetchone()[0], AUTHOR)


def end_of(conn, route, not_at=()):
    """A junction only one stretch of the route is at, and nothing else."""
    return conn.execute("""
        SELECT n FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id, LATERAL (VALUES (r.a_node), (r.b_node)) v(n)
        WHERE l.route_id = %s AND NOT n::text = ANY(%s) GROUP BY n HAVING count(*) = 1 ORDER BY n LIMIT 1""",
        (route, list(not_at))).fetchone()[0]


@pytest.fixture
def both(conn):
    """A summer route and two winter routes, with one hut that the summer's and the winter's both end at."""
    summer = make(conn, "bre18", "route")
    winter = [make(conn, label, "winter_route") for label in ("bre8v", "bre12v")]
    fork = next(s["key"].split(":")[1] for s in signs.listing(conn, "bre", "winter")["sites"])
    hut = places.adopt(conn, "place:27269", AUTHOR)
    conn.execute("UPDATE core.place SET kind = 'hut' WHERE id = %s", (hut,))
    summer_end, winter_end = end_of(conn, summer), end_of(conn, winter[0], [fork])
    conn.execute("UPDATE core.node SET place_id = %s WHERE id = ANY(%s)", (hut, [summer_end, winter_end]))
    return {"conn": conn, "hut": hut, "winter_end": str(winter_end), "fork": fork}


def at(conn, hut, season):
    key = signs.in_season(f"place:{hut}", season)
    return next(s for s in signs.listing(conn, "bre", season)["sites"] if s["key"] == key)


def test_a_key_says_its_season():
    assert signs.in_season("place:x", "winter") == "v-place:x" and signs.in_season("place:x", "summer") == "place:x"
    assert signs.season_of("v-place:x") == ("winter", "place:x") and signs.season_of("place:x") == ("summer", "place:x")
    key = signs.sign_key("n", "e", "place", "hut", "bre8v", "winter")
    assert key == "v-n|e|place:hut|bre8v" and signs.worked._key_parts(key) == ("n", "e", "place", "hut", "bre8v")


def test_the_winters_signs_are_of_the_winter_routes_and_a_loose_end_has_no_post(both):
    c = both["conn"]
    summer, winter = (signs.listing(c, "bre", s) for s in ("summer", "winter"))
    assert (summer["season"], winter["season"]) == ("summer", "winter") and signs.listing(c, "bre") == summer
    assert {r for s in summer["sites"] for r in s["routes"]} == {"bre18"}
    assert {r for s in winter["sites"] for r in s["routes"]} == {"bre8v", "bre12v"}
    # The junction and the hut: the ends that are at no place, which in the summer would have a post each, have none.
    assert {s["key"] for s in winter["sites"]} == {f"v-node:{both['fork']}", f"v-place:{both['hut']}"}
    keys = [k for s in winter["sites"] for p in s["posts"] for k in (p["key"], p["node"], *(g["key"] for g in p["signs"]))]
    assert keys and all(k.startswith("v-") for k in keys)
    assert {a["area"]: a["routes"] for a in signs.areas(c, "winter")} == {"bre": 2}


def test_what_is_decided_at_a_hut_in_the_winter_is_not_said_of_the_summers_signs(both):
    c, hut = both["conn"], both["hut"]
    summer, adrift = at(c, hut, "summer"), len(signs.adrift(c, "summer"))       # other tests leave some
    post = at(c, hut, "winter")["posts"][0]
    signs.set_post(c, post["key"], AUTHOR, lon=post["lon"], lat=post["lat"] + 0.0002, name_sign=True)
    signs.set_site(c, f"v-place:{hut}", AUTHOR, area="bre", name="Vinterinngangen", no_signs=False)
    signs.set_sign(c, post["signs"][0]["key"], AUTHOR, colour="grønn")
    now = at(c, hut, "winter")
    assert now["name"] == "Vinterinngangen" and not now["posts"][0]["assumed"] and now["posts"][0]["name_sign"]
    assert now["posts"][0]["signs"][0]["colour"] == "grønn"
    assert at(c, hut, "summer") == summer
    # The same junction, said of in both seasons: a row each, and a further post in the winter is the winter's.
    node = both["winter_end"]
    signs.set_post(c, f"{node}:1", AUTHOR, taken_out=True)
    assert not at(c, hut, "winter")["posts"][0]["taken_out"]
    further = signs.add_post(c, post["node"], AUTHOR, post["lon"], post["lat"])
    assert further == f"v-{node}:2" and len(at(c, hut, "winter")["posts"]) == 2
    # No signs in the winter; the summer's stand.
    signs.set_site(c, f"v-place:{hut}", AUTHOR, no_signs=True)
    assert at(c, hut, "winter")["no_signs"] and not at(c, hut, "summer")["no_signs"]
    # Nothing of the winter's is adrift for having no summer sign, and what is asked of one season is of it.
    assert signs.adrift(c, "winter") == []
    now = signs.adrift(c)
    assert len(now) == adrift + 1 and {a["season"] for a in now} == {"summer"}      # the post said of above: the summer has none there


def test_the_short_stretch_routes_share_at_a_hut_is_no_way_back_in_the_winter():
    net = object.__new__(signs.network._Network)
    net.metres = {"stub": 88, "long": 900, "out": 4_000, "on": 9_000}
    came, on, back = frozenset({"out", "stub"}), frozenset({"stub", "on"}), frozenset({"stub", "long", "on"})
    net.season = "winter"
    assert not net.turns_back(came, on) and net.turns_back(came | {"long"}, back)
    net.season = "summer"
    assert net.turns_back(came, on) and not net.turns_back(frozenset({"out"}), on)


def test_a_destination_and_a_site_at_a_spot_are_of_the_posts_own_season(both):
    c = both["conn"]
    fork = next(s for s in signs.listing(c, "bre", "winter")["sites"] if s["key"].startswith("v-node:"))
    lon, lat = c.execute("""
        SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_LineInterpolatePoint(r.geom, 0.5), 4326) AS p FROM core.route t
        JOIN core.route_leg l ON l.route_id = t.id JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE t.code = 'bre12v' AND t.status = 'active' ORDER BY r.length_m DESC LIMIT 1) q""").fetchone()
    got = signs.add_destination(c, AUTHOR, fork["posts"][0]["key"], lon=lon, lat=lat, name="Vaket")
    assert got["key"].startswith("v-")
    listed = [g for s in signs.listing(c, "bre", "winter")["sites"] for p in s["posts"] for g in p["signs"]]
    assert next(g for g in listed if g["key"] == got["key"])["routes"][0] in ("bre8v", "bre12v")
    with pytest.raises(Invalid):            # no summer route runs there
        signs.add_site(c, AUTHOR, "bre", lon, lat)
    key = signs.add_site(c, AUTHOR, "bre", lon, lat, "Ved vaket", "winter")
    assert key.startswith("v-point:")
    assert key in {s["key"] for s in signs.listing(c, "bre", "winter")["sites"]}
    assert key[2:] not in {s["key"] for s in signs.listing(c, "bre")["sites"]}
    signs.remove_site(c, key, AUTHOR)
    assert key not in {s["key"] for s in signs.listing(c, "bre", "winter")["sites"]}


def test_an_order_is_of_one_seasons_signs_and_so_are_the_sheets(both):
    c, hut = both["conn"], both["hut"]
    winter = at(c, hut, "winter")
    signs.set_post(c, winter["posts"][0]["key"], AUTHOR, name_sign=True)
    key = f"{winter['posts'][0]['key']}|name"
    signs.mark(c, [key], AUTHOR)
    assert signs.order_rows(c, "bre") == [] and [r["key"] for r in signs.order_rows(c, "bre", season="winter")] == [key]
    done = signs.take_out_order(c, "bre", AUTHOR, season="winter")
    assert [o["id"] for o in signs.orders(c, "bre", "winter")] == [done["id"]] and signs.orders(c, "bre", "summer") == []
    top = at(c, hut, "winter")["posts"][0]["name_sign"]
    assert top["ordered"]["order"] == done["id"] and not top["to_order"] and not top["ordered"]["up"]
    assert at(c, hut, "summer")["code"] is None and at(c, hut, "winter")["code"].startswith("BRE-SS-")
    assert signs.mark_up(c, [key], AUTHOR) == 1 and at(c, hut, "winter")["posts"][0]["name_sign"]["ordered"]["up"]
    # The sheets: of a site by its key, of an order, and of the season asked for.
    for page in (sheet.page(c, "bre", site=f"v-place:{hut}"), sheet.page(c, "bre", order=done["id"])):
        assert "bre8v" in page and sheet.WINTER_LINE in page
    assert "bre18" not in sheet.page(c, "bre", season="winter") and "bre8v" not in sheet.page(c, "bre")


def test_the_undo_log_keeps_the_season_of_a_row(loaded):
    """A row put back without one would be refused."""
    with psycopg.connect(role_dsn("stiflyt2_api")) as c:
        node = "00000000-0000-0000-0000-00000000000a"
        c.execute("INSERT INTO ops.sign_post (season, node_id, no) VALUES ('winter', %s, 1)", (node,))
        c.execute("UPDATE ops.sign_post SET taken_out = true WHERE node_id = %s", (node,))
        assert c.execute("SELECT old->>'season' FROM ops.undo_log WHERE tbl = 'sign_post' AND op = 'U' ORDER BY id DESC LIMIT 1"
                         ).fetchone() == ("winter",)
        c.rollback()


def test_the_page_asks_for_the_winters_signs(loaded, monkeypatch):
    with TestClient(create_app()) as client:
        for path, more in (("signs", {}), ("signs/turned", {}), ("signs/orders", {}), ("signs/adrift", {}), ("signs/areas", {})):
            assert client.get(f"{V1}/{path}", params={"area": "bre", "season": "winter", **more}).status_code == 200, path
        assert client.get(f"{V1}/signs", params={"area": "bre", "season": "winter"}).json()["season"] == "winter"
        assert client.get(f"{V1}/signs", params={"area": "bre"}).json()["season"] == "summer"      # each kept for itself
        assert client.get(f"{V1}/signs", params={"area": "bre", "season": "spring"}).status_code == 422
