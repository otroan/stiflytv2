"""The places the signs of a trail network point to, as a person has said them (the feature `networks`;
docs/reference/networks.md): each with one name and one position, and every word that signs have for it. Near a town this
is what the signs are made from: a sign points to places on this list, and how far it is follows from where they are.

What the signs that hang there suggest (`ops/hungsigns.py`) is a draft for it, and nothing until a person keeps it.
"""
from __future__ import annotations

from stiflyt2 import features
from stiflyt2.ops import events
from stiflyt2.refusals import Conflict, Invalid, NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

# Apart from the feature `networks`, which is to look, and from `signs`, which is the mountains' signs: one who looks after
# a town's trails may be let decide about theirs, and nothing else.
features.feature("network-signs", "decide what the signs of the trail networks near the towns point to",
                 "ask the route responsible for the feature `network-signs`")

NEAR_M = 3000       # a place may lie this far outside the boundary: a station down in the town
_event = events.about("sign_place")


def kept(conn, network_id: str) -> list[dict]:
    """The places a person has said, and the words that are no place, by name."""
    return _rows(conn, """SELECT id::text, name, main, no_place, words, ST_X(ST_Transform(geom, 4326)) AS lon, ST_Y(ST_Transform(geom, 4326)) AS lat
                          FROM ops.sign_place WHERE network_id = %s ORDER BY lower(name)""", (network_id,))


def keep(conn, author, network_id: str, place_id: str | None, name: str, words: list[str], *, main: bool = False,
         no_place: bool = False, at: tuple[float, float] | None = None) -> str:
    """Keep a place, a new one or one there is (`place_id`), as said here from now on. A word is of one place: one that
    another had is taken from it."""
    name = " ".join((name or "").split())
    words = list(dict.fromkeys(w for w in (" ".join(x.split()) for x in words) if w))
    if not name:
        raise Invalid(tx("a place needs a name"))
    if no_place:
        main, at = False, None
    if not conn.execute("SELECT 1 FROM ops.trail_network WHERE id = %s FOR SHARE", (network_id,)).fetchone():
        raise NotFound(tx("no such network"))
    if conn.execute("""SELECT 1 FROM ops.sign_place WHERE network_id = %s AND lower(name) = lower(%s) AND id IS DISTINCT FROM %s::uuid""",
                    (network_id, name, place_id)).fetchone():
        raise Conflict(tx("{0} is on the list already: add the words to that one", name))
    if at and not conn.execute("""SELECT ST_DWithin(geom, ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 25833), %s)
                                  FROM ops.trail_network WHERE id = %s""", (*at, NEAR_M, network_id)).fetchone()[0]:
        raise Invalid(tx("that is more than {0} km outside the network", NEAR_M // 1000))
    said = {"network": network_id, "name": name, "main": main, "no_place": no_place, "words": words, "who": str(author),
            "lon": at and at[0], "lat": at and at[1], "id": place_id}
    conn.execute("""UPDATE ops.sign_place SET words = ARRAY(SELECT w FROM unnest(words) w WHERE w <> ALL(%(words)s))
                    WHERE network_id = %(network)s AND id IS DISTINCT FROM %(id)s::uuid AND words && %(words)s::text[]""", said)
    point = "ST_Transform(ST_SetSRID(ST_MakePoint(%(lon)s::float8, %(lat)s::float8), 4326), 25833)"
    if place_id:
        done = conn.execute(f"""UPDATE ops.sign_place SET name = %(name)s, main = %(main)s, no_place = %(no_place)s, words = %(words)s, geom = {point},
                                    said_at = now(), said_by = %(who)s WHERE id = %(id)s AND network_id = %(network)s RETURNING id::text""", said).fetchone()
        if not done:
            raise NotFound(tx("no such place"))
    else:
        done = conn.execute(f"""INSERT INTO ops.sign_place (network_id, name, main, no_place, words, geom, said_by)
                                VALUES (%(network)s, %(name)s, %(main)s, %(no_place)s, %(words)s, {point}, %(who)s) RETURNING id::text""", said).fetchone()
    _event(conn, author, done[0], "sign_place.kept", {k: said[k] for k in ("network", "name", "main", "no_place", "words", "lon", "lat")})
    return done[0]


def drop(conn, author, network_id: str, place_id: str) -> None:
    """Take a place off the list: its words are what the signs suggest again."""
    gone = conn.execute("DELETE FROM ops.sign_place WHERE id = %s AND network_id = %s RETURNING name", (place_id, network_id)).fetchone()
    if not gone:
        raise NotFound(tx("no such place"))
    _event(conn, author, place_id, "sign_place.dropped", {"network": network_id, "name": gone[0]})
