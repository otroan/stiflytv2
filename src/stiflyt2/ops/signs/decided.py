"""What a person decides about signs, kept in `ops` with an event for each: a site (no signs here, its name
and back text), a site put at a spot, a post placed or added, a sign said otherwise or taken out, a destination
the routes do not give, signs marked to be made or said to be up.
"""
from __future__ import annotations

import uuid
import weakref

import psycopg
from psycopg.types.json import Jsonb

from stiflyt2 import seasons
from stiflyt2.domain import identity
from stiflyt2.ops import events
from stiflyt2.ops.signs.common import (
    COLOURS,
    DIRECTIONS,
    NO_SIGNS,
    NO_STRETCH,
    OFF_END_M,
    OFF_JUNCTION_M,
    ON_ROUTE_M,
    PLACE_M,
    SAME_M,
    arrow,
    in_season,
    season_of,
)
from stiflyt2.ops.signs.network import _Network
from stiflyt2.ops.signs.sites import _leaving
from stiflyt2.ops.signs.worked import _key_parts, _said, _the_one, listing, sign_key
from stiflyt2.refusals import Conflict, Invalid, NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

_event = events.write


def _site_parts(key: str) -> tuple[str, str, str]:
    """The season, the kind and the id of what a site is at."""
    season, bare = season_of(key)
    at_type, _, at_id = bare.partition(":")
    if at_type not in ("place", "node", "point") or not at_id:
        raise NotFound(tx("no such sign site"))
    return season, at_type, at_id


def _is_spot(conn, some_id: str) -> bool:
    try:
        some_id = str(uuid.UUID(str(some_id)))
    except ValueError:
        return False
    return bool(conn.execute("SELECT 1 FROM ops.sign_point WHERE id = %s AND NOT removed", (some_id,)).fetchone())


def _current(conn, subject: str, subject_id: str) -> str:
    """The id a junction, place or stretch has now: itself, or what came instead of it."""
    if subject == "point" or (subject == "node" and _is_spot(conn, subject_id)):     # a spot is where it was put
        if not _is_spot(conn, subject_id):
            raise NotFound(tx("no such sign site"))
        return subject_id
    table = {"node": "node", "place": "place", "edge": "edge"}[subject]
    now = identity.current(conn, table, subject_id)
    if now["state"] not in ("current", "replaced"):
        raise NotFound(tx("that {0} is no longer there", subject))
    return now["now"][0]


_brought: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()      # per connection: the transaction it was last done in


def _bring_along(conn, author) -> None:
    """Before anything new is decided: what is kept under ids that have been replaced since is put under
    what stands for them now, so that the new is said about the same row and not beside it. Once per
    transaction. What cannot be followed is left as it is: it is adrift, for a person to settle."""
    now = conn.execute("SELECT txid_current()").fetchone()[0]
    if _brought.get(conn) == now:
        return
    _brought[conn] = now
    for kind, row_id, to in [moved for season in seasons.SEASONS for moved in _said(conn, season)["moved"]]:
        try:
            with conn.transaction():
                if kind == "sign":
                    conn.execute("""UPDATE ops.sign SET node_id = %s, first_edge = %s, to_type = %s, to_id = %s, route = %s
                                    WHERE id = %s""", (*to, row_id))
                elif kind == "site":
                    conn.execute("UPDATE ops.sign_site SET at_type = %s, at_id = %s WHERE id = %s", (*to, row_id))
                else:
                    conn.execute("UPDATE ops.sign_post SET node_id = %s, no = %s WHERE id = %s", (*to, row_id))
        except psycopg.errors.UniqueViolation:
            continue            # two that change places: the next time round
        _event(conn, author, kind, str(row_id), f"{kind}.followed", {"to": [str(part) for part in to]})


def _same_sign(conn, season: str, node: str, edge: str, to_type: str, to_id: str, apart: str) -> None:
    """Where a sign is the only one from its junction along its stretch to where it points, what was kept
    for it while a route told it apart from another is kept for it still (see `_the_one`)."""
    if apart or edge == NO_STRETCH:
        return
    kept = conn.execute("""SELECT id, route FROM ops.sign WHERE season = %s AND node_id = %s AND first_edge = %s
                           AND to_type = %s AND to_id = %s""", (season, node, edge, to_type, to_id)).fetchall()
    if len(kept) == 1 and kept[0][1] != "":
        conn.execute("UPDATE ops.sign SET route = '' WHERE id = %s", (kept[0][0],))


def _same_post(conn, season: str, node: str, no: int) -> None:
    """One post for the junctions of a place that lie close together: what is kept under another of them is
    put under the one the post stands at now."""
    conn.execute("""
        UPDATE ops.sign_post p SET node_id = %(n)s WHERE p.id = (
            SELECT o.id FROM ops.sign_post o JOIN core.node was ON was.id = o.node_id
            JOIN core.node here ON here.id = %(n)s
            WHERE o.season = %(s)s AND o.no = %(no)s AND was.id <> here.id AND was.place_id = here.place_id
              AND ST_DWithin(was.geom, here.geom, %(same)s)
            ORDER BY o.updated_at DESC LIMIT 1)
          AND NOT EXISTS (SELECT 1 FROM ops.sign_post x WHERE x.season = %(s)s AND x.node_id = %(n)s AND x.no = %(no)s)""",
        {"s": season, "n": node, "no": no, "same": SAME_M})


def _site_row(conn, season: str, at_type: str, at_id: str, area: str | None, author) -> dict:
    """What is kept about a site, made when there is nothing yet."""
    was = _rows(conn, "SELECT * FROM ops.sign_site WHERE season = %(s)s AND at_type = %(t)s AND at_id = %(i)s FOR UPDATE",
                {"s": season, "t": at_type, "i": at_id})
    if not was:
        if not area:
            raise Invalid(tx("say which area the site is in"))
        conn.execute("INSERT INTO ops.sign_site (season, at_type, at_id, area, updated_by) VALUES (%s, %s, %s, %s, %s)",
                     (season, at_type, at_id, area.lower(), str(author)))
        was = _rows(conn, "SELECT * FROM ops.sign_site WHERE season = %(s)s AND at_type = %(t)s AND at_id = %(i)s",
                    {"s": season, "t": at_type, "i": at_id})
    return was[0]


def set_site(conn, key: str, author, *, area: str | None = None, no_signs: bool | None = None, name: str | None = None,
             back_text: str | None = None, send_to_name: str | None = None, send_to_address: str | None = None) -> None:
    """Say that a site is to have no signs (or is to have them after all), or say its name, the text on the back
    of its signs and who they go to. An empty text takes what was said by hand away again.

    A site has no other state: it is its signs that hang, are ordered and are put up.
    """
    _bring_along(conn, author)
    season, at_type, at_id = _site_parts(key)
    at_id = _current(conn, at_type, at_id)
    was = _site_row(conn, season, at_type, at_id, area, author)
    changed = {}
    if no_signs is not None and no_signs != (was["status"] == NO_SIGNS):
        changed["status"] = [was["status"], NO_SIGNS if no_signs else "proposed"]
    for field, value in (("name", name), ("back_text", back_text),
                         ("send_to_name", send_to_name), ("send_to_address", send_to_address)):
        if value is None:
            continue
        value = value.strip() or None
        if value != was[field]:
            changed[field] = [was[field], value]
    if not changed:
        return
    conn.execute("""UPDATE ops.sign_site SET status = %(status)s, name = %(name)s, back_text = %(back_text)s,
                        send_to_name = %(send_to_name)s, send_to_address = %(send_to_address)s,
                        updated_at = now(), updated_by = %(by)s WHERE id = %(id)s""",
                 {**{k: was[k] for k in ("status", "name", "back_text", "send_to_name", "send_to_address")},
                  **{k: v[1] for k, v in changed.items()}, "by": str(author), "id": was["id"]})
    _event(conn, author, "site", in_season(f"{at_type}:{at_id}", season), "site.changed",
           {("no_signs" if k == "status" else k): ([v[0] == NO_SIGNS, v[1] == NO_SIGNS] if k == "status" else v)
            for k, v in changed.items()})


def _next_code(conn, area: str) -> str:
    prefix = f"{area.upper()}-SS-"
    last = conn.execute("""SELECT coalesce(max(substr(code, %s)::int), 0) FROM ops.sign_site
                           WHERE code LIKE %s""", (len(prefix) + 1, prefix + "%")).fetchone()[0]
    return f"{prefix}{last + 1:04d}"


def add_site(conn, author, area: str, lon: float, lat: float, name: str | None = None,
             season: str = seasons.SUMMER) -> str:
    """Put a sign site at a spot on a route that is no junction with a post. It has its code from the start.

    On a route of the season asked for. Where two
    stretches meet and nothing more (no end of a route, no third way, no hut
    or parking place) there is no post, so a site may stand there: it is put
    just inside the stretch, where its two ways can be told apart.
    """
    found = _rows(conn, """
        SELECT e.id::text AS edge, r.a_node::text AS a, r.b_node::text AS b, ST_Length(r.geom) AS length,
               l.f * ST_Length(r.geom) AS from_a
        FROM (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326), 25833) AS g) p,
             core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id,
             LATERAL (SELECT ST_LineLocatePoint(r.geom, p.g) AS f) l
        WHERE e.status = 'active' AND r.kind <> 'water' AND ST_DWithin(r.geom, p.g, %(near)s)
          AND EXISTS (SELECT 1 FROM core.route_leg g JOIN core.route t ON t.id = g.route_id AND t.status = 'active'
                      AND t.season = %(season)s AND t.discontinued_since IS NULL AND t.unpublished_why IS NULL
                      WHERE g.edge_id = e.id)
        ORDER BY ST_Distance(r.geom, p.g) LIMIT 1""", {"lon": lon, "lat": lat, "near": ON_ROUTE_M, "season": season})
    if not found:
        raise Invalid(tx("a sign site stands on a route: that spot is more than {0} m from every route in use", ON_ROUTE_M))
    on, net = found[0], _Network(conn, season)
    length, along = on["length"], on["from_a"]
    # Moved in from an end that is near: no further than to the middle of a short stretch.
    along = min(max(along, min(OFF_END_M, length / 2)), length - min(OFF_END_M, length / 2))
    for end, off in ((on["a"], along), (on["b"], length - along)):
        if off < OFF_JUNCTION_M and end in net.at and net.has_post(end):
            raise Invalid(tx("that is at a junction, which has a sign site of its own: open that one, and give it another "
                            "post if there is more than one"))
    at = conn.execute("""SELECT ST_AsEWKT(ST_LineInterpolatePoint(r.geom, %s)) FROM core.edge e
                         JOIN core.edge_revision r ON r.id = e.current_revision_id WHERE e.id = %s""",
                      (along / length if length else 0.5, on["edge"])).fetchone()[0]
    spot = str(conn.execute("""INSERT INTO ops.sign_point (edge_id, geom, created_by) VALUES (%s, %s::geometry, %s)
                               RETURNING id""", (on["edge"], at, str(author))).fetchone()[0])
    code = _next_code(conn, area)
    conn.execute("""INSERT INTO ops.sign_site (season, at_type, at_id, area, code, name, updated_by)
                    VALUES (%s, 'point', %s, %s, %s, %s, %s)""",
                 (season, spot, area.lower(), code, (name or "").strip() or None, str(author)))
    _event(conn, author, "site", in_season(f"point:{spot}", season), "site.put", {"lon": lon, "lat": lat, "code": code, "edge": on["edge"]})
    return in_season(f"point:{spot}", season)


def remove_site(conn, key: str, author) -> None:
    """Take away a sign site that a person put at a spot. A site the graph gives is not taken away: it is rejected."""
    _, at_type, at_id = _site_parts(key)
    if at_type != "point":
        raise Invalid(tx("a sign site at a junction or a place is there because the routes are: say 'no signs here' "
                        "instead"))
    if not _is_spot(conn, at_id):
        raise NotFound(tx("no such sign site"))
    conn.execute("UPDATE ops.sign_point SET removed = true WHERE id = %s", (at_id,))
    _event(conn, author, "site", key, "site.taken_away", {})


def _post_parts(conn, key: str) -> tuple[str, str, int]:
    """The season of a post, its junction as it is now, and its number there."""
    season, bare = season_of(key)
    node, _, no = bare.partition(":")
    if not no.isdigit() or int(no) < 1:
        raise NotFound(tx("no such post"))
    return season, _current(conn, "node", node), int(no)


def _arrows_from(conn, season: str, node: str, at: tuple) -> dict[str, str]:
    """Which way a sign points along each stretch that leaves a post's junction (and the other junctions of its
    place, whose signs hang on the same post), read from a post at `at`: by junction and stretch."""
    nodes = {n["node"]: (n["x"], n["y"]) for n in _rows(conn, """
        SELECT n.id::text AS node, ST_X(n.geom) AS x, ST_Y(n.geom) AS y FROM core.node n
        WHERE n.status = 'active' AND (n.id = %(n)s OR n.place_id = (SELECT place_id FROM core.node WHERE id = %(n)s))""",
        {"n": node})}
    pairs = {(row[0], row[1]) for row in conn.execute("""
        SELECT n.id::text, e.id::text FROM core.node n JOIN core.edge_revision r ON n.id IN (r.a_node, r.b_node)
        JOIN core.edge e ON e.current_revision_id = r.id AND e.status = 'active' AND e.season = %s
        WHERE n.id = ANY(%s::uuid[]) AND r.a_node <> r.b_node""", (season, list(nodes))).fetchall()}
    return {f"{n}|{e}": arrow(nodes[n], at, way) for (n, e), way in _leaving(conn, pairs).items()}


def arrows_at(conn, key: str, lon: float, lat: float) -> dict:
    """Which way the signs of a post would point if it stood here, by the way each leaves (`way` of a sign in the
    listing): for a page to show while the post is dragged. Changes nothing."""
    season, node, _ = _post_parts(conn, key)
    at = conn.execute("SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 25833) AS p) q",
                      (lon, lat)).fetchone()
    return {"ways": _arrows_from(conn, season, node, at)}


def _remember_arrows(conn, season: str, node: str, no: int) -> None:
    """Keep, with a post that a person has placed, which way its signs point now."""
    conn.execute("UPDATE ops.sign_post SET arrows = %s WHERE season = %s AND node_id = %s AND no = %s AND geom IS NOT NULL",
                 (Jsonb(_arrows_from(conn, season, node, conn.execute(
                     "SELECT ST_X(geom), ST_Y(geom) FROM ops.sign_post WHERE season = %s AND node_id = %s AND no = %s",
                     (season, node, no)).fetchone())), season, node, no))


def remember_arrows(conn) -> int:
    """For every placed post that has none remembered: remember which way its signs point now. For the posts that
    were placed before this was kept. No change of anybody's."""
    posts = conn.execute("""SELECT p.season, p.node_id::text, p.no FROM ops.sign_post p JOIN core.node n ON n.id = p.node_id
                            WHERE p.geom IS NOT NULL AND p.arrows IS NULL AND n.status = 'active'""").fetchall()
    conn.execute("SELECT set_config('stiflyt2.undoing', 'on', true)")
    for season, node, no in posts:
        _remember_arrows(conn, season, node, no)
    conn.execute("SELECT set_config('stiflyt2.undoing', 'off', true)")
    return len(posts)


def set_post(conn, key: str, author, *, lon: float | None = None, lat: float | None = None,
             assumed: bool = False, taken_out: bool | None = None, further: bool = False,
             name_sign: bool | None = None, name_text: str | None = None, name_to_order: bool | None = None,
             arrows_right: bool | None = None, verified: bool | None = None) -> None:
    """Say where a post stands (which turns its arrows), put it back where it is assumed to stand, take it out,
    or say that it carries a sign with the place's name on top (and what that says, if not the site's name).
    A post that is placed remembers which way its signs point; `arrows_right` says that they are right as they
    are now, after the routes were mended and one of them turned."""
    _bring_along(conn, author)
    season, node, no = _post_parts(conn, key)
    key, which = in_season(f"{node}:{no}", season), (season, node, no)
    _same_post(conn, season, node, no)
    if no > 1 and not further and not conn.execute(
            "SELECT 1 FROM ops.sign_post WHERE season = %s AND node_id = %s AND no = %s", which).fetchone():
        raise NotFound(tx("no such post"))
    conn.execute("""INSERT INTO ops.sign_post (season, node_id, no, updated_by) VALUES (%s, %s, %s, %s)
                    ON CONFLICT (season, node_id, no) DO NOTHING""", (*which, str(author)))
    if lon is not None and lat is not None:
        far = conn.execute("""
            SELECT ST_Distance(n.geom, ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 25833))
            FROM (SELECT geom FROM core.node WHERE id = %s
                  UNION ALL SELECT geom FROM ops.sign_point WHERE id = %s) n""", (lon, lat, node, node)).fetchone()
        if far is None:
            raise NotFound(tx("no such junction"))
        if far[0] > 400:
            raise Invalid(tx("a post stands by its junction: that is {0} m from it. For a post at another junction, use "
                            "the post there", round(far[0])))
        conn.execute("""UPDATE ops.sign_post SET geom = ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 25833),
                            verified_at = NULL, verified_by = NULL, updated_at = now(), updated_by = %s WHERE season = %s AND node_id = %s AND no = %s""",
                     (lon, lat, str(author), *which))
        _remember_arrows(conn, *which)
        _event(conn, author, "post", key, "post.moved", {"lon": lon, "lat": lat})
    elif assumed:
        conn.execute("""UPDATE ops.sign_post SET geom = NULL, arrows = NULL, verified_at = NULL, verified_by = NULL, updated_at = now(), updated_by = %s
                        WHERE season = %s AND node_id = %s AND no = %s""", (str(author), *which))
        _event(conn, author, "post", key, "post.put_back", {})
    elif arrows_right:
        _remember_arrows(conn, *which)
        conn.execute("UPDATE ops.sign_post SET updated_at = now(), updated_by = %s WHERE season = %s AND node_id = %s AND no = %s",
                     (str(author), *which))
        _event(conn, author, "post", key, "post.arrows_right", {})
    if verified is not None:
        if verified and not conn.execute("SELECT 1 FROM ops.sign_post WHERE season = %s AND node_id = %s AND no = %s AND geom IS NOT NULL", which).fetchone():
            raise Invalid(tx("say where the post stands: only then can it be verified"))
        conn.execute("""UPDATE ops.sign_post SET verified_at = CASE WHEN %(v)s THEN now() END, verified_by = CASE WHEN %(v)s THEN %(who)s END,
                            updated_at = now(), updated_by = %(who)s WHERE season = %(season)s AND node_id = %(node)s AND no = %(no)s""",
                     {"v": verified, "who": str(author), "season": season, "node": node, "no": no})
        if verified:
            _remember_arrows(conn, *which)
        _event(conn, author, "post", key, "post.verified" if verified else "post.not_verified", {})
    if taken_out is not None:
        conn.execute("""UPDATE ops.sign_post SET taken_out = %s, updated_at = now(), updated_by = %s
                        WHERE season = %s AND node_id = %s AND no = %s""", (taken_out, str(author), *which))
        _event(conn, author, "post", key, "post.taken_out" if taken_out else "post.back_in", {})
    if name_sign is not None or name_text is not None:
        conn.execute("""UPDATE ops.sign_post SET name_sign = coalesce(%s, name_sign),
                            name_text = CASE WHEN %s::text IS NULL THEN name_text ELSE nullif(trim(%s), '') END,
                            updated_at = now(), updated_by = %s WHERE season = %s AND node_id = %s AND no = %s""",
                     (name_sign, name_text, name_text, str(author), *which))
        _event(conn, author, "post", key, "post.name_sign",
               {k: v for k, v in (("on", name_sign), ("says", name_text)) if v is not None})
    if name_to_order is not None:
        conn.execute("""UPDATE ops.sign_post SET name_to_order = %s, updated_at = now(), updated_by = %s
                        WHERE season = %s AND node_id = %s AND no = %s""", (name_to_order, str(author), *which))
        _event(conn, author, "post", key, "post.name_sign", {"to_order": name_to_order})


def add_post(conn, node: str, author, lon: float, lat: float) -> str:
    """A further post at a junction, where there is more than one. Signs are moved onto it one by one."""
    season, node = season_of(node)
    node = _current(conn, "node", node)
    no = conn.execute("SELECT coalesce(max(no), 1) + 1 FROM ops.sign_post WHERE season = %s AND node_id = %s",
                      (season, node)).fetchone()[0]
    key = in_season(f"{node}:{no}", season)
    set_post(conn, key, author, lon=lon, lat=lat, further=True)
    return key


def mark(conn, keys: list[str], author, to_order: bool = True, why: str | None = None) -> int:
    """Put signs on the order that is to be taken out next, or take them off it: each by its key, name signs too."""
    for key in keys:
        if key.endswith("|name"):
            set_post(conn, key[:-len("|name")], author, name_to_order=to_order)
        else:
            set_sign(conn, key, author, to_order=to_order, **({"why": why} if why is not None else {}))
    return len(keys)


def mark_up(conn, keys: list[str], author, up: bool = True) -> int:
    """Say that signs that were ordered are up (or not after all). A sign that was never ordered is left as it
    is: it hangs already. Answers with how many were said."""
    _bring_along(conn, author)
    ordered = {k: v for season in {season_of(key)[0] for key in keys} for k, v in _said(conn, season)["ordered"].items()}
    said = 0
    for key in keys:
        before = ordered.get(key) or (None if key.endswith("|name") or key.count("|") > 2 else _the_one(ordered, key, 1))
        if not before:
            continue
        order = before["order"] if up else None
        if key.endswith("|name"):
            season, node, no = _post_parts(conn, key[:-len("|name")])
            _same_post(conn, season, node, no)
            conn.execute("UPDATE ops.sign_post SET name_up_order = %s, updated_at = now(), updated_by = %s "
                         "WHERE season = %s AND node_id = %s AND no = %s", (order, str(author), season, node, no))
        else:
            season, (node, edge, to_type, to_id, apart) = season_of(key)[0], _key_parts(key)
            _same_sign(conn, season, node, edge, to_type, to_id, apart)
            conn.execute("""UPDATE ops.sign SET up_order = %s, updated_at = now(), updated_by = %s
                            WHERE season = %s AND node_id = %s AND first_edge = %s AND to_type = %s AND to_id = %s
                              AND route = %s""", (order, str(author), season, node, edge, to_type, to_id, apart))
        _event(conn, author, "sign", key, "sign.up" if up else "sign.not_up", {"order": before["order"]})
        said += 1
    return said


def set_sign(conn, key: str, author, **said) -> None:
    """Say something else of a sign than what is worked out: arrow, colour, text, distance, which post it
    hangs on, or that it is taken out; or that it is to be made (`to_order`, with `why`). An empty value goes
    back to what is worked out."""
    _bring_along(conn, author)
    season, (node, edge, to_type, to_id, apart) = season_of(key)[0], _key_parts(key)
    node, to_id = _current(conn, "node", node), _current(conn, to_type, to_id)
    edge = edge if edge == NO_STRETCH else _current(conn, "edge", edge)
    _same_sign(conn, season, node, edge, to_type, to_id, apart)
    unknown = set(said) - {"direction", "colour", "text", "distance_m", "post_no", "taken_out", "to_order", "why"}
    if unknown:
        raise Invalid(tx("a sign has no {0}", ', '.join(sorted(unknown))))
    if said.get("direction") not in (None, "", *DIRECTIONS):
        raise Invalid(tx("an arrow points: {0}", ', '.join(DIRECTIONS)))
    if said.get("colour") not in (None, "", *COLOURS):
        raise Invalid(tx("a sign is: {0}", ', '.join(COLOURS)))
    if said.get("post_no") and not conn.execute(
            "SELECT 1 FROM ops.sign_post WHERE season = %s AND node_id = %s AND no = %s AND NOT taken_out",
            (season, node, said["post_no"])
            ).fetchone() and said["post_no"] != 1:
        raise Conflict(tx("there is no such post at that junction"))
    if edge == NO_STRETCH and not conn.execute(
            """SELECT 1 FROM ops.sign WHERE season = %s AND node_id = %s AND first_edge = %s AND to_type = %s AND to_id = %s
               AND added""", (season, node, edge, to_type, to_id)).fetchone():
        raise NotFound(tx("no such sign"))
    if edge == NO_STRETCH and to_type == "point" and said.get("text") == "":
        raise Invalid(tx("a sign to a spot on a route says what the spot is called: give it a text, or take it out"))
    conn.execute("""INSERT INTO ops.sign (season, node_id, first_edge, to_type, to_id, route, updated_by)
                    VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                 (season, node, edge, to_type, to_id, apart, str(author)))
    changed = {}
    for field, value in said.items():
        if value is None:
            continue
        value = (value.strip() or None) if isinstance(value, str) else value
        if field in ("distance_m", "post_no") and not value:
            value = None                                        # 0: back to what is worked out
        conn.execute(f"""UPDATE ops.sign SET {field} = %s, updated_at = now(), updated_by = %s
                         WHERE season = %s AND node_id = %s AND first_edge = %s AND to_type = %s AND to_id = %s AND route = %s""",
                     (value, str(author), season, node, edge, to_type, to_id, apart))
        changed[field] = value
    if changed:
        _event(conn, author, "sign", sign_key(node, edge, to_type, to_id, apart, season), "sign.changed", changed)


def add_destination(conn, author, post: str, *, place: str | None = None, lon: float | None = None,
                    lat: float | None = None, name: str | None = None) -> dict:
    """Add a destination to a post that the routes do not give it: a place of ours, or a spot on a route.

    Given a place, or a position: a place of ours within 150 m of it is the
    place meant; else it is a spot on a route, and the sign needs to be told
    what the spot is called. Answers with the sign's key, or with what is
    missing (`needs`), having done nothing.
    """
    _bring_along(conn, author)
    season, node, no = _post_parts(conn, post)
    if place is None:
        if lon is None or lat is None:
            raise Invalid(tx("say where the sign is to point: a place, or a position"))
        near = conn.execute("""
            SELECT p.id::text FROM core.place p LEFT JOIN core.node n ON n.place_id = p.id AND n.status = 'active',
                 (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 25833) AS g) c
            WHERE p.status = 'confirmed' AND (ST_DWithin(p.geom, c.g, %s) OR ST_DWithin(n.geom, c.g, %s))
            ORDER BY least(ST_Distance(p.geom, c.g), coalesce(ST_Distance(n.geom, c.g), 1e9)) LIMIT 1""",
            (lon, lat, PLACE_M, PLACE_M)).fetchone()
        place = near[0] if near else None
    if place is not None:
        to_type, to_id, text = "place", _current(conn, "place", place), None
        if conn.execute("SELECT 1 FROM core.node WHERE id = %s AND place_id = %s", (node, to_id)).fetchone():
            raise Invalid(tx("that is the place the post stands at"))
    else:
        text = (name or "").strip()
        # A spot on a route of the post's own season.
        found = _rows(conn, """
            SELECT e.id::text AS edge, ST_AsEWKT(ST_LineInterpolatePoint(r.geom, ST_LineLocatePoint(r.geom, p.g))) AS at
            FROM (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326), 25833) AS g) p,
                 core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
            WHERE e.status = 'active' AND ST_DWithin(r.geom, p.g, %(near)s)
              AND EXISTS (SELECT 1 FROM core.route_leg g JOIN core.route t ON t.id = g.route_id AND t.status = 'active'
                          AND t.season = %(season)s AND t.discontinued_since IS NULL AND t.unpublished_why IS NULL
                          WHERE g.edge_id = e.id)
            ORDER BY ST_Distance(r.geom, p.g) LIMIT 1""",
            {"lon": lon, "lat": lat, "near": ON_ROUTE_M, "season": season})
        if not found:
            raise Invalid(tx("a sign points to a place of yours or to a spot on a route: that is more than {0} m from "
                            "every place and more than {1} m from every route in use", PLACE_M, ON_ROUTE_M))
        if not text:
            return {"needs": "name", "why": tx("that is no place of yours, but a spot on a route: say what the sign is to say")}
        to_type, to_id = "point", str(conn.execute(
            "INSERT INTO ops.sign_point (edge_id, geom, created_by) VALUES (%s, %s::geometry, %s) RETURNING id",
            (found[0]["edge"], found[0]["at"], str(author))).fetchone()[0])
    was = conn.execute("""SELECT taken_out FROM ops.sign WHERE season = %s AND node_id = %s AND first_edge = %s
                          AND to_type = %s AND to_id = %s AND route = ''""", (season, node, NO_STRETCH, to_type, to_id)).fetchone()
    if was and not was[0]:
        raise Conflict(tx("that destination has been added to the post already"))
    if to_type == "place":      # what the routes give the post already is not added to it
        hangs = [g for site in listing(conn, season=season)["sites"] for p in site["posts"] if p["node"] == in_season(node, season)
                 for g in p["signs"] if g["to"]["id"] == to_id and not g["added"]]
        if hangs:
            raise Conflict(tx("a sign to {0} hangs on that post already, by {1}", hangs[0]['to']['name'], ', '.join(hangs[0]['routes'])))
    conn.execute("""
        INSERT INTO ops.sign (season, node_id, first_edge, to_type, to_id, added, post_no, text, updated_by)
        VALUES (%s, %s, %s, %s, %s, true, %s, %s, %s)
        ON CONFLICT ON CONSTRAINT sign_found_by DO UPDATE
            SET taken_out = false, updated_at = now(), updated_by = EXCLUDED.updated_by""",
        (season, node, NO_STRETCH, to_type, to_id, no if no > 1 else None, text or None, str(author)))
    key = sign_key(node, NO_STRETCH, to_type, to_id, season=season)
    _event(conn, author, "sign", key, "sign.added", {"to": f"{to_type}:{to_id}", **({"says": text} if text else {})})
    return {"key": key}
