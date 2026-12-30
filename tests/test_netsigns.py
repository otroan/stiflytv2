"""The signs a person says in a trail network: what follows from where they stand and where they point, taking over what
hangs there, and what becomes of them from an order until they are up."""
from io import BytesIO

import psycopg
import pytest
from conftest import TEST_DB
from openpyxl import load_workbook
from test_networks import WHO, X, Y, trail, wood

from stiflyt2.ops import hungsigns, netsigns, networks, signplaces
from stiflyt2.ops.netgraph import Graph
from stiflyt2.ops.signs import made
from stiflyt2.refusals import Conflict, Invalid, NotFound

BY = "Test Editor"


@pytest.fixture
def net(loaded):
    """A trail 6 km to the east with a side trail to the north at each kilometre; three places on the list. One transaction."""
    with psycopg.connect(dbname=TEST_DB) as c:
        c.execute("SET ROLE stiflyt2_import")
        c.execute("""INSERT INTO source_index.maintainer (name, length_m, association, dnt) VALUES (%s, 1, 'DNT Oslo og omegn', true)
                     ON CONFLICT (name) DO UPDATE SET association = EXCLUDED.association, dnt = true""", (WHO[0],))
        c.execute("SET ROLE stiflyt2_api")
        trail(c, "main", (0, 0), (6000, 0))
        for i in range(1, 6):
            trail(c, f"side{i}", (i * 1000, 0), (i * 1000, 300))
        made_ = wood(c, 7000)
        ids = {name: signplaces.keep(c, BY, made_, None, name, words, main=main, at=lonlat(c, x, y)) for name, words, main, x, y in (
            ("Enden", ["Enden (buss)"], True, 6000, 0), ("Hytta", [], False, 3500, 0), ("Starten", [], False, 0, 0))}
        yield c, made_, ids
        c.rollback()


def lonlat(c, x, y=0, srid=4326):
    return c.execute("SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 25833), %s::int) AS p) q", (X + x, Y + y, srid)).fetchone()


def graph(c, net_id):
    return Graph(networks.network(c, net_id))


def site_of(c, net_id, own):
    return next(s for s in hungsigns.of_network(c, net_id)["sites"] if s.get("own") == own)


def test_what_a_sign_says_follows_from_where_it_stands_and_where_it_points(net):
    c, n, ids = net
    own = netsigns.add_site(c, BY, n, graph(c, n), *lonlat(c, 2010, 8), "  Krysset ")
    s = site_of(c, n, own)
    assert (s["name"], s["signs"], s["post"]["assumed"]) == ("Krysset", [], True) and s["junction"] is not None
    # Each way that leads to a place could have a sign: the nearest, and the main one beyond it.
    assert sorted([[x["text"] for x in g["lines"]] for g in s["could"]]) == [["Hytta", "Enden"], ["Starten"]]
    sign = netsigns.add_sign(c, BY, n, own, [{"place": ids["Hytta"]}, {"place": ids["Enden"]}, {"text": "Utsikten", "km": 0.4}])
    g, = site_of(c, n, own)["signs"]
    # 1.5 and 4 km by the trails, 5 % added, to the tenth; the place is on the middle of a trail.
    assert [(x["text"], x["km"], x["by_hand"]) for x in g["lines"]] == [("Hytta", 1.6, False), ("Enden", 4.2, False), ("Utsikten", 0.4, True)]
    assert (g["state"], g["differs"], g["ordered"], g["arrow_by_hand"]) == ("new", False, None, False)
    # Shown as in the mountains, and with nothing added.
    netsigns.set_shown(c, BY, n, tenths=False)
    assert [x["km"] for x in site_of(c, n, own)["signs"][0]["lines"]] == [1.5, 4.0, 0.4]
    netsigns.set_shown(c, BY, n, tenths=True, factor=1.0)
    assert [x["km"] for x in site_of(c, n, own)["signs"][0]["lines"]] == [1.5, 4.0, 0.4]
    # The post on the other side of the trail: the arrow points the other way. Said by hand, it is as said.
    netsigns.set_site(c, BY, n, own, graph(c, n), post=lonlat(c, 2000, 5))
    north = site_of(c, n, own)["signs"][0]["direction"]
    netsigns.set_site(c, BY, n, own, graph(c, n), post=lonlat(c, 2000, -5))
    assert {north, site_of(c, n, own)["signs"][0]["direction"]} == {"høyre", "venstre"} and north == "høyre"
    netsigns.set_sign(c, BY, n, sign, {"direction": "begge", "two_sided": True})
    g = site_of(c, n, own)["signs"][0]
    assert (g["direction"], g["arrow_by_hand"], g["points"]) == ("begge", True, "venstre")
    # A place with another name now, and one that is another way than the first line.
    signplaces.keep(c, BY, n, ids["Hytta"], "Nyhytta", [], at=lonlat(c, 3500))
    netsigns.set_sign(c, BY, n, sign, {"lines": [{"place": ids["Hytta"]}, {"place": ids["Starten"]}]})
    assert [(x["text"], x["other_way"]) for x in site_of(c, n, own)["signs"][0]["lines"]] == [("Nyhytta", False), ("Starten", True)]


def test_the_signs_that_hang_at_a_place_are_taken_over_and_what_hangs_there_is_kept(net):
    c, n, _ = net
    e, no = lonlat(c, 1000, 5, 25832)
    far = lonlat(c, 1000, 900, 25832)
    hungsigns.take(c, BY, [
        {"number": "7", "spot": "Vest", "area": None, "status": "Må fornyes", "arrow": "Dobbel høyre", "put_up": "2020-01-02", "checked": None, "east": e, "north": no,
         "lines": [{"text": "Hytta", "km": 2.6}, {"text": "Enden (buss)", "km": 9.0}, {"text": "Noe annet", "km": 1.0}]},
        {"number": "8", "spot": "Vest", "area": None, "status": "Ok", "arrow": "Toppskilt", "put_up": None, "checked": None, "east": e, "north": no, "lines": [{"text": "Vest", "km": None}]},
        {"number": "9", "spot": "Borte", "area": None, "status": "Ok", "arrow": None, "put_up": None, "checked": None, "east": far[0], "north": far[1], "lines": []}])
    assert [s.get("own") for s in hungsigns.of_network(c, n)["sites"]] == [None, None]
    own = netsigns.take_over(c, BY, n, graph(c, n), ["7", "8"])
    got = hungsigns.of_network(c, n)
    assert len(got["sites"]) == 2 and got["facts"]["own"] == 1
    a, b = site_of(c, n, own)["signs"]
    # A word that is of a place is that place, with how far it is; the others stay words. What hangs says 9.0, and it is 5.2.
    assert [(x["text"], x["km"], x["by_hand"]) for x in a["lines"]] == [("Hytta", 2.6, False), ("Enden", 5.2, False), ("Noe annet", 1.0, True)]
    assert (a["direction"], a["two_sided"], a["state"], a["differs"], a["number"], a["put_up"]) == ("høyre", True, "renew", True, "7", "2020-01-02")
    assert (b["direction"], b["state"], b["differs"], b["lines"][0]["km"]) == ("ingen", "ok", False, None)
    # Not twice; not from off the trails; and what hangs there is not just taken away, but said to be taken down.
    with pytest.raises(Conflict, match="taken over already"):
        netsigns.take_over(c, BY, n, graph(c, n), ["7"])
    with pytest.raises(Invalid, match="from every trail"):
        netsigns.take_over(c, BY, n, graph(c, n), ["9"])
    with pytest.raises(Conflict, match="taken down"):
        netsigns.drop_sign(c, BY, n, a["id"])
    netsigns.set_sign(c, BY, n, a["id"], {"to_order": True})
    netsigns.set_sign(c, BY, n, a["id"], {"state": "remove"})
    assert site_of(c, n, own)["signs"][0]["to_order"] is False
    with pytest.raises(Conflict, match="not to be made"):
        netsigns.set_sign(c, BY, n, a["id"], {"to_order": True})
    # The place given back: the sign database's are shown again.
    netsigns.drop_site(c, BY, n, own)
    assert [(s.get("own"), len(s["signs"])) for s in hungsigns.of_network(c, n)["sites"]] == [(None, 2), (None, 1)]


def test_a_sign_is_ordered_made_and_up_as_the_mountains_are(net):
    c, n, ids = net
    own = netsigns.add_site(c, BY, n, graph(c, n), *lonlat(c, 4000), "Øst")
    first = netsigns.add_sign(c, BY, n, own, [{"place": ids["Enden"]}, {"place": ids["Hytta"]}], two_sided=True)
    netsigns.add_sign(c, BY, n, own, [{"place": ids["Hytta"]}])

    def sites():
        return hungsigns.of_network(c, n)["sites"]

    with pytest.raises(Invalid, match="nothing to order"):
        netsigns.take_out_order(c, BY, n, sites())
    netsigns.set_sign(c, BY, n, first, {"to_order": True, "why": "slitt"})
    done = netsigns.take_out_order(c, BY, n, sites(), "Vår")
    got = hungsigns.of_network(c, n)
    assert done["signs"] == 1 and got["orders"][0]["id"] == done["id"] and (got["facts"]["to_order"], got["facts"]["waiting"]) == (0, 1)
    row, = made.order(c, done["id"])["rows"]
    assert (row["text"], row["km"], row["more"], row["why"], row["back_text"]) == ("Enden", 2.1, [{"text": "Hytta", "km": 0.5}], "slitt", "Øst")
    cells = list(load_workbook(BytesIO(made.as_workbook([row], "Skilt"))).active.iter_rows(values_only=True))[1]
    assert cells[1] == "Enden\nHytta" and cells[3].endswith(", tosidig")
    # Up: what the order said is what hangs there. A place moved after that: it should say something else.
    assert netsigns.mark_up(c, BY, n, [first, "00000000-0000-0000-0000-000000000000"]) == 1
    g = site_of(c, n, own)["signs"][0]
    assert (g["state"], g["ordered"]["up"], g["ordered"]["changed"], g["differs"], g["hangs"][0]) == ("ok", True, False, False, {"text": "Enden", "km": 2.1})
    signplaces.keep(c, BY, n, ids["Enden"], "Enden", [], at=lonlat(c, 5200))
    g = site_of(c, n, own)["signs"][0]
    assert (g["lines"][0]["km"], g["ordered"]["changed"], g["differs"]) == (1.3, True, True)
    # A place taken off the list leaves a sign that points nowhere: that one is not made.
    signplaces.drop(c, BY, n, ids["Enden"])
    netsigns.set_sign(c, BY, n, first, {"to_order": True})
    assert site_of(c, n, own)["signs"][0]["lines"][0]["text"] == "?"
    with pytest.raises(Invalid, match="no longer on the list"):
        netsigns.take_out_order(c, BY, n, sites())


def test_the_arrows_that_hang_there_tell_where_the_post_stands(net):
    """Lillomarka: where a post was only assumed to stand, half its arrows came out the other way than they hang."""
    c, n, ids = net
    for hangs in ("høyre", "venstre"):
        own = netsigns.add_site(c, BY, n, graph(c, n), *lonlat(c, 3000), f"Kryss {hangs}")
        netsigns.add_sign(c, BY, n, own, [{"place": ids["Enden"]}], direction=hangs)
        netsigns.add_sign(c, BY, n, own, [{"place": ids["Starten"]}])
        s = site_of(c, n, own)
        # The one said by hand agrees with the map; the one that is worked out points the other way, as its trail does.
        assert s["post"]["assumed"] and [(g["points"], g["direction"]) for g in s["signs"]] == [
            (hangs, hangs), ({"høyre": "venstre", "venstre": "høyre"}[hangs],) * 2]


def test_a_post_is_verified_as_in_the_mountains(net):
    c, n, ids = net
    own = netsigns.add_site(c, BY, n, graph(c, n), *lonlat(c, 2000), "Krysset")
    netsigns.add_sign(c, BY, n, own, [{"place": ids["Enden"]}])
    netsigns.add_sign(c, BY, n, own, [{"place": ids["Starten"]}], direction="venstre")
    s = site_of(c, n, own)
    assert s["post"]["verified"] is None and [g["unsure"] for g in s["signs"]] == [True, False]      # said by hand: no doubt
    with pytest.raises(Invalid, match="only then"):
        netsigns.set_site(c, BY, n, own, graph(c, n), verified=True)
    at = (s["post"]["lon"], s["post"]["lat"])
    netsigns.set_site(c, BY, n, own, graph(c, n), post=at, verified=True)
    s = site_of(c, n, own)
    assert s["post"]["verified"]["by"] == BY and not any(g["unsure"] for g in s["signs"])
    netsigns.set_site(c, BY, n, own, graph(c, n), post=at)
    assert site_of(c, n, own)["post"]["verified"] is None


def test_what_cannot_be_said_is_refused(net):
    c, n, _ = net
    with pytest.raises(Invalid, match="no trail of the network"):
        netsigns.add_site(c, BY, n, graph(c, n), *lonlat(c, 2500, 500), "Borte")
    own = netsigns.add_site(c, BY, n, graph(c, n), *lonlat(c, 2500, 10), "Midt på")
    assert len(graph(c, n).ways(*lonlat(c, 2500))[1]) == 2 and site_of(c, n, own)["off_m"] == 0      # both ways along the trail
    for lines, why in (([], "needs a line"), ([{"text": "a"}] * 4, "room for 3"), ([{"text": " "}], "a place, or words"),
                       ([{"place": "00000000-0000-0000-0000-000000000000"}], "not on the list")):
        with pytest.raises(Invalid, match=why):
            netsigns.add_sign(c, BY, n, own, lines)
    new = netsigns.add_sign(c, BY, n, own, [{"text": "Rasteplass"}])
    netsigns.drop_sign(c, BY, n, new)                  # one that does not hang there is just taken away
    for wrong in (lambda: netsigns.drop_sign(c, BY, n, new), lambda: netsigns.set_sign(c, BY, n, new, {"state": "ok"}), lambda: netsigns.drop_site(c, BY, n, new)):
        with pytest.raises(NotFound):
            wrong()
