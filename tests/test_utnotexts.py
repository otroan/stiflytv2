"""Descriptions from UT.no for many routes at once: only where the page has the route's code and its line."""
import gzip
import struct

from test_tracks import AUTHOR, act, conn  # noqa: F401  (the tracks' fixture)

from stiflyt2 import pmtiles
from stiflyt2.domain import routes, utnotexts


def page(number, code, a, b, there="Dit.", back="Tilbake."):
    return {"number": number, "code": code, "name": None, "from": a, "to": b, "there": there, "back": back, "kind": "foot"}


def test_a_text_is_taken_where_code_and_line_fit_and_turned_as_the_route_is_walked(conn, monkeypatch):  # noqa: F811
    c = conn
    made = str(act(c, lambda: routes.make(c, c.execute("SELECT id FROM source_index.route WHERE label = 'bre18'").fetchone()[0], AUTHOR)))
    ours = utnotexts._ours

    def named(conn):
        return [{**r, "first": "Sprongdalshytta", "last": "Arentzbu"} if r["id"] == made else r for r in ours(conn)]
    monkeypatch.setattr(utnotexts, "_ours", named)

    def told(p, share=(0.98, 0.97)):
        got = utnotexts.match(c, [p], {(made, p["number"]): share} if share else {})
        return ([q["number"] for r, q in got["sure"] if r["id"] == made], [why for r, _, why in got["nearly"] if r["id"] == made],
                made in {r["id"] for r in got["lacking"]})
    # The same line is the route, whatever code lies behind the page. A part of it, or ends that do not say the way: for a person.
    assert told(page(1, "bre99", "Arentzbu", "Sprongdalshytta")) == ([1], [], False)
    assert told(page(2, "bre18", "Sprongdalshytta", "Fåbergstølen"), (0.99, 0.7)) == ([], ["70% of the line"], False)
    two = utnotexts.match(c, [page(8, None, "Arentzbu", "Sprongdalshytta"), page(9, "bre18", "Arentzbu", "Sprongdalshytta")],
                          {(made, 8): (1.0, 1.0), (made, 9): (1.0, 0.96)})
    assert not [r for r, _ in two["sure"] if r["id"] == made] and {w for r, _, w in two["nearly"] if r["id"] == made} == {"two pages have its line"}
    assert told(page(3, "bre18", "Nord", "Sør")) == ([], ["which way each text goes is not said by the ends"], False)
    # Most of the line, with the names of both ends: the line was mended here.
    assert told(page(7, "bre18", "Arentzbu", "Sprongdalshytta"), (0.99, 0.8)) == ([7], [], False)
    # The code on another line altogether is another route's.
    assert told(page(4, "bre18", "Sota", "Skridulaupbu"), None) == ([], [], True) and told({"number": 5, "gone": True}) == ([], [], True)
    # Both fit, told from the other end and with an end spelt another way: the texts are turned, and kept as from there.
    good = page(6, "BRE18", "Arentzbu", "Sprongdalen", "Fra Arentzbu.", "Fra Sprongdalshytta.")
    sure = [(r, p) for r, p in utnotexts.match(c, [good], {(made, 6): (1.0, 0.95)})["sure"] if r["id"] == made]
    assert act(c, lambda: utnotexts.take(c, sure)) == []
    now = routes.detail(c, made)
    assert (now["description"], now["description_back"], now["utno_id"], now["described_from"]) == ("Fra Sprongdalshytta.", "Fra Arentzbu.", 6, "ut.no")
    assert told(good) == ([], [], False)            # one that has a text is left alone


def test_the_lines_of_a_tile_are_read_where_they_lie(tmp_path):
    """A file of one tile with one line, made by hand as the format says."""
    def number(n):
        out = b""
        while n > 127:
            out, n = out + bytes([n & 127 | 128]), n >> 7
        return out + bytes([n])

    def bit(field, value):
        return number(field << 3 | 2) + number(len(value)) + value
    line = b"".join(number(v) for v in (9, 2 * 100, 2 * 200, 10, 2 * 50, 2 * 0 + 1))           # to (100, 200), then on by (50, -1)
    feature = bit(2, number(0) + number(0)) + bit(4, line)
    tile = bit(3, bit(1, b"foot_routes") + bit(2, feature) + bit(3, b"routes") + bit(4, bit(1, b"#136680#")) + number(5 << 3) + number(4096))
    body = gzip.compress(tile)
    directory = gzip.compress(number(1) + number(1) + number(1) + number(len(body)) + number(1))      # one entry: the tile 1, of zoom 1
    head = b"PMTiles" + bytes([3]) + struct.pack("<11Q", 127, len(directory), 0, 0, 0, 0, 127 + len(directory), len(body), 1, 1, 1)
    head += bytes([1, 2, 2, 1, 1, 1])
    file = tmp_path / "r.pmtiles"
    file.write_bytes(head.ljust(127, b"\0") + directory + body)
    (said, [drawn]), = pmtiles.lines(file, "foot_routes")
    half = 20037508.342789244
    assert said == {"routes": "#136680#"} and [round(v) for v in drawn[0]] == [round(-half + 100 / 4096 * half), round(half - 200 / 4096 * half)]
    assert round(drawn[1][0] - drawn[0][0]) == round(50 / 4096 * half) and drawn[1][1] > drawn[0][1]
