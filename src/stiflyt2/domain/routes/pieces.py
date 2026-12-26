"""A route's pieces: another route taken into it, a candidate added or the route made from it, a crossing
(water, glacier, other) put in, a stretch or a leg taken out.
"""
from __future__ import annotations

import math

from stiflyt2 import seasons
from stiflyt2.domain import identity
from stiflyt2.domain.places import Conflict, Invalid, NotFound
from stiflyt2.domain.routes.common import (
    _FACTS,
    CROSSINGS,
    _add_legs,
    _adopted,
    _candidate,
    _edges_of,
    _event,
    _graph,
    _inherit,
    _new_edge,
    _refer,
    _reorder,
    _route,
    _touch,
    owner_of,
    season_of,
)
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows


def absorb(conn, route_id: str, other_id: str, author: str) -> None:
    """Take another route of yours into this one, as a further piece of it. The other is then no route.

    Its stretches keep who maintains them, and what it was made from now
    belongs to this route. The two pieces are left for a person to join: over
    a glacier, over water or on foot.
    """
    this, other = _route(conn, route_id), _route(conn, other_id)
    if season_of(conn, route_id) != season_of(conn, other_id):
        raise Invalid(tx("{0} and {1} are of different seasons: a summer route and a winter route are never one route", this['code'], other['code']))
    legs = conn.execute("SELECT edge_id::text, maintainers FROM core.route_leg WHERE route_id = %s ORDER BY seq",
                        (other_id,)).fetchall()
    have = {str(e) for (e,) in conn.execute("SELECT edge_id FROM core.route_leg WHERE route_id = %s",
                                            (route_id,))}
    _add_legs(conn, route_id, [e for e, _ in legs])
    for edge, said in legs:
        theirs = said if said is not None else other["maintainers"]
        if edge not in have and sorted(theirs) != sorted(this["maintainers"]):
            conn.execute("UPDATE core.route_leg SET maintainers = %s WHERE route_id = %s AND edge_id = %s",
                         (sorted(theirs), route_id, edge))
    conn.execute("""
        INSERT INTO core.source_reference (subject_type, subject_id, source_key, external_id, snapshot_id,
                                           ref_type, detail)
        SELECT subject_type, %s, source_key, external_id, snapshot_id, ref_type, detail
        FROM core.source_reference WHERE subject_type = 'route' AND subject_id = %s""", (route_id, other_id))
    conn.execute("DELETE FROM core.route_leg WHERE route_id = %s", (other_id,))
    conn.execute("""UPDATE core.route SET status = 'retired', version = version + 1, updated_at = now()
                    WHERE id = %s""", (other_id,))
    identity.succeed(conn, "route", other_id, [route_id], "absorbed")
    _event(conn, author, "route.joined_into", other_id, {"into": this["code"]})
    _event(conn, author, "route.piece_added", route_id,
           {"candidate": other["code"], "legs": len(legs), "was_a_route_of_yours": True})
    _touch(conn, route_id, author)


def add_piece(conn, route_id: str, version: int, candidate_id: str, author: str) -> None:
    """Add another candidate's segments to the route, as a further piece of it.

    Where the candidate is a route of yours already (two parts of one code, made
    separately), that route is taken into this one instead.
    """
    _route(conn, route_id, version)
    candidate = _candidate(conn, candidate_id)
    owner = owner_of(conn, candidate_id)
    if owner and str(owner) == route_id:
        raise Conflict(tx("this candidate is already part of the route"))
    if owner:
        absorb(conn, route_id, str(owner), author)
        return
    if candidate["season"] != season_of(conn, route_id):
        raise Invalid(tx("{0} is a {1} route's candidate: a route takes pieces of its own season only",
                         candidate["label"], tx(candidate["season"])))
    _refer(conn, route_id, candidate)
    legs = _add_legs(conn, route_id, _edges_of(conn, candidate, author))
    _event(conn, author, "route.piece_added", route_id,
           {"candidate": candidate["label"], "legs": legs})
    _inherit(conn, route_id, candidate_id, author)
    _touch(conn, route_id, author)


def _held(conn, route_id: str, candidate: dict) -> tuple[float, float]:
    """How much of a candidate the route runs on (its stretches that are the candidate's own segments), and the
    candidate's whole length: as `owner_of` measures it."""
    t = seasons.CANDIDATES[candidate["season"]]
    held, whole = conn.execute(f"""
        SELECT coalesce(sum(s.length_m) FILTER (WHERE EXISTS (
                   SELECT 1 FROM core.source_reference sr JOIN core.route_leg l ON l.edge_id = sr.subject_id
                   WHERE sr.subject_type = 'edge' AND sr.source_key = 'turrutebasen' AND sr.external_id = s.id
                     AND {_adopted(t.layer)} AND l.route_id = %(r)s)), 0),
               coalesce(sum(s.length_m), 0)
        FROM source_index.{t.route_segment} rs JOIN source_index.{t.segment} s ON s.id = rs.segment_id
        WHERE rs.route_id = %(c)s""", {"r": route_id, "c": candidate["id"]}).fetchone()
    return float(held), float(whole)


def made_from(conn, route_id: str, version: int, candidate_id: str, author: str, dry_run: bool = False) -> dict:
    """Say afterwards that a route of ours is a candidate of Turrutebasen's: one laid out anew over the
    candidate's own stretches, with or without its number, that was not made from it.

    Its line is not changed. It is linked to the candidate as a route made from it is: the candidate is no longer
    listed as not ours, Kartverket is asked to change the route it has (its name, its line, who maintains it)
    rather than to make a new one with that number, and who maintains it and its grading are taken from
    Turrutebasen where the route says nothing, as when a route is made. Refused where the route runs on half the
    candidate or less (by `owner_of`'s measure), the candidate is another route's, or of the other season.
    """
    route = _route(conn, route_id, version)
    candidate = _candidate(conn, candidate_id)
    if candidate["season"] != season_of(conn, route_id):
        raise Invalid(tx("{0} is a {1} route's candidate: a route takes pieces of its own season only",
                         candidate["label"], tx(candidate["season"])))
    owner = owner_of(conn, candidate_id)
    if owner == str(route_id):
        raise Conflict(tx("{0} is made from {1} already", route["code"], candidate["label"]))
    if owner:
        theirs = conn.execute("SELECT code FROM core.route WHERE id = %s", (owner,)).fetchone()[0]
        raise Conflict(tx("{0} is {1}'s: it was made from it", candidate["label"], theirs))
    held, whole = _held(conn, route_id, candidate)
    if held * 2 <= whole:
        raise Invalid(tx("{0} runs on {1} m of {2}'s {3} m, not on more than half of it: lay it on {2}'s line, or "
                         "take {2} in as a piece of it", route["code"], round(held), candidate["label"], round(whole)))
    told = {"route": route["code"], "candidate": candidate["label"], "candidate_name": candidate["name"],
            "held_m": round(held), "of_m": round(whole),
            "number_differs": route["code"].lower() != (candidate["code"] or "").lower()}
    if dry_run:
        return told
    others = conn.execute("SELECT count(*) FROM core.route_leg WHERE route_id = %s AND maintainers IS NOT NULL",
                          (route_id,)).fetchone()[0]
    _refer(conn, route_id, candidate)
    _inherit(conn, route_id, candidate_id, author, tell=True)
    if owner_of(conn, candidate_id) != str(route_id):         # what owner_of asks for is there, or nothing is kept
        raise Invalid(tx("{0} could not be said to be made from {1}", route["code"], candidate["label"]))
    after = _rows(conn, "SELECT maintainers, grading, special_type FROM core.route WHERE id = %(id)s", {"id": route_id})[0]
    told.update(maintainers=after["maintainers"], grading=after["grading"],
                stretches_maintained_otherwise=conn.execute(
                    "SELECT count(*) FROM core.route_leg WHERE route_id = %s AND maintainers IS NOT NULL",
                    (route_id,)).fetchone()[0] - others)
    _event(conn, author, "route.made_from", route_id,
           {"candidate": candidate["label"], "held_m": told["held_m"], "of_m": told["of_m"]})
    _touch(conn, route_id, author)
    return told


def add_crossing(conn, route_id: str, version: int, from_node: str, to_node: str, kind: str,
                 author: str) -> str:
    """Join two nodes of the route with a crossing: a straight line to begin with.

    kind: water (boat, never counted as walking distance), glacier (walked and
    signed, never marked), other, or connector (a short walk between two ends).
    """
    _route(conn, route_id, version)
    if kind not in CROSSINGS:
        raise Invalid(tx("a crossing is one of {0}", ', '.join(CROSSINGS)))
    on_route = _graph(conn, route_id)["at"]
    if from_node == to_node or from_node not in on_route or to_node not in on_route:
        raise Invalid(tx("a crossing joins two different points of the route"))
    metres = round(math.dist(on_route[from_node], on_route[to_node]))
    # A crossing of that kind between the same two junctions, which another route uses: the ice is crossed
    # once, by both. A second one would lie on top of the first, and the two would be signed apart.
    # Of the route's season: a winter route crosses the ice as the winter does, apart from the summer's crossing.
    season = season_of(conn, route_id)
    there = conn.execute("""
        SELECT e.id::text FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE e.status = 'active' AND e.season = %(season)s AND r.kind = %(kind)s
          AND (r.a_node, r.b_node) IN ((%(a)s::uuid, %(b)s::uuid), (%(b)s::uuid, %(a)s::uuid))
          AND NOT EXISTS (SELECT 1 FROM core.route_leg l WHERE l.route_id = %(route)s AND l.edge_id = e.id)
        ORDER BY e.created_at LIMIT 1""",
        {"kind": kind, "a": from_node, "b": to_node, "route": route_id, "season": season}).fetchone()
    if there:
        _add_legs(conn, route_id, [there[0]])
        _event(conn, author, "route.crossing_added", route_id, {"kind": kind, "metres": metres, "shared": there[0]})
        _touch(conn, route_id, author)
        return there[0]
    marked, signed = _FACTS[kind]
    edge = _new_edge(
        conn, author,
        """(SELECT ST_MakeLine(a.geom, b.geom) FROM core.node a, core.node b
            WHERE a.id = %(a)s AND b.id = %(b)s)""", {}, from_node, to_node, kind, "drawn",
        marked, signed, season=season)
    _add_legs(conn, route_id, [edge])
    _event(conn, author, "route.crossing_added", route_id, {"kind": kind, "metres": metres})
    _touch(conn, route_id, author)
    return edge


def take_away(conn, edge_id: str, author: str) -> None:
    """Take away a stretch that no route uses: a crossing made twice, a line drawn and left, or a bit of
    Turrutebasen that is no route of ours (ron24's road west from Høvringen, a route that is not to be).

    A stretch a route runs along is taken out of the route first. One that came
    from Turrutebasen has its numbers asked off by Kartverket, as any segment a
    route has left. Finding a way does not offer its segment again; added to a
    route by its segment, it becomes a stretch anew. The stretch is kept in the
    history, and can be undone.
    """
    found = conn.execute("""
        SELECT e.status, round(ST_Length(r.geom))::int, r.kind,
               (SELECT string_agg(t.code, ', ' ORDER BY t.code) FROM core.route_leg l
                JOIN core.route t ON t.id = l.route_id AND t.status = 'active' WHERE l.edge_id = e.id),
               (SELECT sr.external_id FROM core.source_reference sr WHERE sr.subject_type = 'edge'
                AND sr.subject_id = e.id AND sr.source_key = 'turrutebasen' AND sr.ref_type = 'adopted_from' LIMIT 1)
        FROM core.edge e JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE e.id::text = %s FOR UPDATE OF e""", (edge_id,)).fetchone()
    if not found or found[0] != "active":
        raise NotFound(tx("no such stretch"))
    _, metres, kind, used_by, segment = found
    if used_by:
        raise Conflict(tx("{0} run along that stretch: take it out of the route first", used_by) if ", " in used_by else
                       tx("{0} runs along that stretch: take it out of the route first", used_by))
    conn.execute("UPDATE core.edge SET status = 'retired', version = version + 1 WHERE id = %s", (edge_id,))
    _event(conn, author, "edge.taken_away", edge_id,
           {"kind": kind, "metres": metres, **({"segment": segment} if segment else {})}, subject="edge")


def remove_leg(conn, route_id: str, version: int, edge_id: str, author: str) -> None:
    """Take a leg out of the route. The edge stays; other routes may use it.

    Not its only leg: a route with no stretches is no route, and is withdrawn instead.
    """
    route = _route(conn, route_id, version)
    if conn.execute("SELECT count(*) FROM core.route_leg WHERE route_id = %s", (route_id,)).fetchone()[0] == 1:
        raise Invalid(tx("that is the only stretch of {0}: withdraw the route instead", route['code']))
    gone = conn.execute("DELETE FROM core.route_leg WHERE route_id = %s AND edge_id = %s",
                        (route_id, edge_id)).rowcount
    if not gone:
        raise NotFound(tx("the route has no such leg"))
    _reorder(conn, route_id)
    _event(conn, author, "route.leg_removed", route_id, {"edge_id": edge_id})
    _touch(conn, route_id, author)
