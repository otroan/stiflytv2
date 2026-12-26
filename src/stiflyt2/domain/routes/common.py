"""What the parts of a route share: the refusals, the events written, a route and the graph of its stretches,
its legs, and the candidates (Turrutebasen's routes) it is made from, with who maintains them.
"""
from __future__ import annotations

import itertools
import json
import math

from stiflyt2 import seasons
from stiflyt2.domain import area_names, whose
from stiflyt2.domain.changesets import AUTOMATIC, close_changeset, current_changeset
from stiflyt2.refusals import Conflict, Invalid, NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows


class NoWay(Invalid):
    """No stretch leads there. Unlike other refusals, another kind of way may still be found."""


class _GoesThere(NoWay):
    """The route passes the junction nearest to where the line was dropped: beside it, a mapped way is tried."""


class _NothingMapped(NoWay):
    """No mapped path or road lies near where the line was dropped."""


NODE_M = 1      # segment ends this close are one node (the tolerance v1 arrived at)
ACCESS_M = 5    # an end this close to a place's access point arrives at it
CROSSINGS = ("water", "glacier", "other", "connector")
KINDS = ("trail", "tractor_road", "road", "glacier", "water", "off_trail", "connector", "other")
CORRIDOR_M = 250   # mapped paths this far from a stretch are considered when snapping it
BORDER_JOIN_M = 60  # at the border, an end of a mapped path this near OpenStreetMap's way over it joins it
REACH_M = 60       # each end of the stretch must have a mapped path this close
# What is known about a crossing from its kind alone: (marked, signed).
# A glacier is walked and signposted but never marked.
_FACTS = {"water": (False, None), "glacier": (False, True), "other": (None, None),
          "connector": (None, None)}


def _event(conn, author: str, type_: str, subject_id: str, payload: dict,
           subject: str = "route") -> None:
    conn.execute(
        """INSERT INTO history.event (changeset_id, author, type, subject_type, subject_id, payload)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (current_changeset(conn, author), author, type_, subject, subject_id, json.dumps(payload)))


def _route(conn, route_id: str, version: int | None = None) -> dict:
    found = _rows(conn, """SELECT id, code, code_provisional, name, status, version, reviewed,
                                  maintainers, grading, special_type, discontinued_since, discontinued_why,
                                  description, description_back, unpublished_why, utno_id, manual, sketch
                           FROM core.route WHERE id = %(id)s FOR UPDATE""", {"id": route_id})
    if not found or found[0]["status"] != "active":
        raise NotFound(tx("no such route"))
    if version is not None and found[0]["version"] != version:
        raise Conflict(tx("the route has been changed since you loaded it"))
    return found[0]


def _touch(conn, route_id: str, author: str) -> None:
    """Count the change, so that whoever has an older copy of the route is told."""
    conn.execute("UPDATE core.route SET version = version + 1, updated_at = now() WHERE id = %s",
                 (route_id,))


def season_of(conn, route_id: str) -> str:
    """The season of a route of ours."""
    found = conn.execute("SELECT season FROM core.route WHERE id = %s", (route_id,)).fetchone()
    if not found:
        raise NotFound(tx("no such route"))
    return found[0]


def _node_at(conn, geom) -> str:
    """The node at a point: a place's access point within ACCESS_M, any node within NODE_M, or a new one."""
    found = conn.execute(
        """SELECT id FROM core.node
           WHERE status = 'active' AND ST_DWithin(geom, %(g)s::geometry, %(far)s)
             AND (ST_DWithin(geom, %(g)s::geometry, %(near)s) OR place_id IS NOT NULL)
           ORDER BY geom <-> %(g)s::geometry LIMIT 1""",
        {"g": geom, "far": ACCESS_M, "near": NODE_M}).fetchone()
    if found:
        return str(found[0])
    return str(conn.execute("INSERT INTO core.node (geom) VALUES (%s) RETURNING id",
                            (geom,)).fetchone()[0])


def _new_edge(conn, author: str, geom_sql: str, params: dict, a: str, b: str, kind: str,
              origin: str, marked: bool | None, signed: bool | None,
              maintainers: list[str] | None = None, *, season: str) -> str:
    """A new stretch, of a season: of the route it is made for. Never shared with a route of the other season."""
    edge = conn.execute("INSERT INTO core.edge (season) VALUES (%s) RETURNING id",
                        (seasons.known(season),)).fetchone()[0]
    revision = conn.execute(
        f"""INSERT INTO core.edge_revision (edge_id, rev_no, geom, a_node, b_node, kind, origin,
                                            marked, signed, maintainers, changeset_id, author)
            VALUES (%(edge)s, 1, {geom_sql}, %(a)s, %(b)s, %(kind)s, %(origin)s, %(marked)s,
                    %(signed)s, %(maintainers)s, %(changeset)s, %(author)s) RETURNING id""",
        {**params, "edge": edge, "a": a, "b": b, "kind": kind, "origin": origin, "marked": marked,
         "signed": signed, "maintainers": maintainers or [],
         "changeset": current_changeset(conn, author), "author": author},
    ).fetchone()[0]
    conn.execute("UPDATE core.edge SET current_revision_id = %s WHERE id = %s", (revision, edge))
    return str(edge)


def _edges_of(conn, candidate: dict, author: str) -> list[str]:
    """The owned edges for a candidate's segments, made now where they do not exist yet."""
    t = seasons.CANDIDATES[candidate["season"]]
    return _segment_edges(conn, author, f"""t.id IN (SELECT segment_id FROM source_index.{t.route_segment}
                                                     WHERE route_id = %(id)s)""", candidate["id"],
                          season=candidate["season"])


def _adopted(layer: str) -> str:
    """Which layer of Turrutebasen a stretch was adopted from, as its reference says (alias sr): the summer's
    foot routes where it says none, as all did before the winter routes came."""
    return f"coalesce(sr.detail->>'layer', '{seasons.CANDIDATES[seasons.SUMMER].layer}') = '{layer}'"


def _segment_edges(conn, author: str, which: str, value: str, *, season: str) -> list[str]:
    """The owned edges for some Turrutebasen segments of a season (its foot routes, or its winter routes among
    the ski trails), made now where they do not exist yet."""
    t = seasons.CANDIDATES[season]
    segments = _rows(conn, f"""
        SELECT t.id, t.version_id, t.geom, {t.marked} AS marked, t.attrs->>'skilting' AS skilting,
               t.attrs->>'rutefolger' AS follows, t.maintainers, ST_Length(t.geom) AS metres,
               ST_StartPoint(t.geom) AS a, ST_EndPoint(t.geom) AS b
        FROM source_index.{t.segment} t
        WHERE {which} AND GeometryType(t.geom) = 'LINESTRING' ORDER BY t.id""", {"id": value})
    snapshot = conn.execute("""SELECT snapshot_id FROM import_control.active_snapshot
                               WHERE source_key = 'turrutebasen' AND scope = 'NO'""").fetchone()
    edges = []
    for s in segments:
        # A segment that has been divided is several stretches of yours: all of them.
        known = conn.execute(
            f"""SELECT DISTINCT e.id FROM core.source_reference sr JOIN core.edge e ON e.id = sr.subject_id
                WHERE sr.subject_type = 'edge' AND sr.source_key = 'turrutebasen' AND {_adopted(t.layer)}
                  AND sr.ref_type = 'adopted_from' AND sr.external_id = %s AND e.status = 'active'
                  AND e.season = %s""",
            (s["id"], season)).fetchall()
        if known:
            edges += [str(e) for (e,) in known]
            continue
        signed = {"JA": True, "NEI": False}.get(s["skilting"])
        # Turrutebasen says what a segment follows. VV is water: a boat, not a walk.
        kind = "water" if s["follows"] == "VV" else "trail"
        a, b = _node_at(conn, s["a"]), _node_at(conn, s["b"])
        if a == b and s["metres"] < 2 * ACCESS_M:
            continue    # a few metres inside one arrival point of a place: nothing to walk
        edge = _new_edge(conn, author, "%(geom)s", {"geom": s["geom"]}, a, b, kind, "adopted",
                         s["marked"], signed, s["maintainers"], season=season)
        conn.execute(
            """INSERT INTO core.source_reference
                   (subject_type, subject_id, source_key, external_id, snapshot_id, ref_type, detail)
               VALUES ('edge', %s, 'turrutebasen', %s, %s, 'adopted_from', %s)""",
            (edge, s["id"], snapshot[0] if snapshot else None,
             json.dumps({"feature_version": s["version_id"], "layer": t.layer})))
        edges.append(edge)
    return edges


def _graph(conn, route_id: str) -> dict:
    """The route's legs as a graph: its connected pieces, in walking order, and its loose ends."""
    return _graphs(conn, [route_id])[str(route_id)]


def _graphs(conn, route_ids: list[str]) -> dict[str, dict]:
    """`_graph` of many routes, with two questions for them all: their legs, and where their junctions are."""
    legs = _rows(conn, """
        SELECT l.route_id::text AS route, l.edge_id::text AS edge, r.a_node::text AS a, r.b_node::text AS b
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE l.route_id = ANY(%(ids)s::uuid[]) ORDER BY l.route_id, l.seq""", {"ids": [str(i) for i in route_ids]})
    at = {n: (x, y) for n, x, y in conn.execute(
        "SELECT n.id::text, ST_X(n.geom), ST_Y(n.geom) FROM core.node n WHERE n.id = ANY(%s::uuid[])",
        (list({n for g in legs for n in (g["a"], g["b"])}),))}
    of: dict[str, list[dict]] = {}
    for leg in legs:
        of.setdefault(leg.pop("route"), []).append(leg)
    return {str(r): _graph_of(conn, of.get(str(r), []), at) for r in route_ids}


def _graph_of(conn, legs: list[dict], everywhere: dict) -> dict:
    """The graph of one route's legs (edge, a, b; in their order), with where each junction is among `everywhere`."""
    at = {n: everywhere[n] for g in legs for n in (g["a"], g["b"])}
    # A leg that starts and ends at the same node (a few metres inside a place) is
    # walked but does not make that node a junction.
    touching: dict[str, list[dict]] = {}
    for leg in legs:
        touching.setdefault(leg["a"], []).append(leg)
        if leg["b"] != leg["a"]:
            touching.setdefault(leg["b"], []).append(leg)
    seen: set[str] = set()
    pieces = []
    for start_leg in legs:
        if start_leg["edge"] in seen:
            continue
        # The nodes of this piece.
        nodes, frontier = {start_leg["a"]}, [start_leg["a"]]
        while frontier:
            for leg in touching[frontier.pop()]:
                for n in (leg["a"], leg["b"]):
                    if n not in nodes:
                        nodes.add(n)
                        frontier.append(n)
        ends = sorted((n for n in nodes if sum(g["a"] != g["b"] for g in touching[n]) == 1),
                      key=lambda n: at[n])
        # Walk it from its western end, following unused legs. A round trip has no end: it is
        # walked from where its first leg sets out, the way it was laid, or from a place on it.
        order, here = [], ends[0] if ends else _sets_out(conn, [g for g in legs if g["a"] in nodes], nodes)
        start, stack = here, [here]
        while stack:
            here = stack[-1]
            leg = next((g for g in touching[here] if g["edge"] not in seen), None)
            if leg is None:
                stack.pop()
                continue
            seen.add(leg["edge"])
            order.append((leg["edge"], leg["b"] == here))
            stack.append(leg["a"] if leg["b"] == here else leg["b"])
        pieces.append({"order": order, "ends": ends, "nodes": nodes, "start": start,
                       "west": min(at[n] for n in nodes)})
    pieces = _walked_through(pieces, at)
    ends = [n for p in pieces for n in p["ends"]]
    # A line through N junctions has N - 1 stretches, a round trip N. One more, and somewhere two
    # stretches run between junctions that the route already joins: it is walked double there.
    # Also at an end of the route, where the doubling leaves it with one end only.
    walked = sum(1 for g in legs if g["a"] != g["b"])
    if len(pieces) > 1:
        shape = "pieces"
    elif not walked:
        shape = "loop" if legs else "empty"
    elif walked == len(pieces[0]["nodes"]) - 1:
        shape = "line" if len(ends) == 2 else "branched"
    elif not ends and walked == len(pieces[0]["nodes"]):
        shape = "loop"
    else:
        shape = "doubled"
    return {"pieces": pieces, "ends": ends, "shape": shape, "at": at,
            "starts": pieces[0]["start"] if shape == "loop" else None}


def _walked_through(pieces: list[dict], at: dict) -> list[dict]:
    """The pieces of a route in the order, and each the way round, that they are walked one after the other.

    A piece is found walked from its western end. For a route in several
    pieces that is not enough: Juvvasshytta – Galdhøpiggen – Spiterstulen is
    two lines with the glacier between them, both with their western end at
    the ice, and walked each from the west the route would jump from
    Spiterstulen back up to the glacier. So the pieces are put in the order,
    and each plain line turned the way, that leaves the least to cross
    between where one stops and the next begins; of two ways equally good
    (a walk and the same walk backwards), the one that sets out further west.
    """
    if len(pieces) < 2:
        return pieces

    def plain(p: dict) -> bool:            # one line between two ends: it can be walked either way
        return len(p["ends"]) == 2 and len(p["order"]) == len(p["nodes"]) - 1

    def turned(p: dict) -> dict:
        return {**p, "order": [(edge, not back) for edge, back in reversed(p["order"])],
                "ends": p["ends"][::-1], "start": p["ends"][1]}

    def stops(p: dict) -> str:             # where walking it ends
        return p["ends"][1] if plain(p) else p["start"]

    def left_to_cross(walk: list[dict]) -> float:
        return sum(math.dist(at[stops(a)], at[b["start"]]) for a, b in itertools.pairwise(walk))

    pieces = sorted(pieces, key=lambda p: p["west"])
    if len(pieces) > 4:                    # too many to try every way: each next piece the nearest
        walk, rest = [pieces[0]], pieces[1:]
        while rest:
            here = at[stops(walk[-1])]
            best = min(((math.dist(here, at[c["start"]]), i, c) for i, p in enumerate(rest)
                        for c in ([p, turned(p)] if plain(p) else [p])), key=lambda t: t[:2])
            walk.append(best[2])
            rest.pop(best[1])
        return walk
    ways = []
    for order in itertools.permutations(pieces):
        for turns in itertools.product(*[([False, True] if plain(p) else [False]) for p in order]):
            walk = [turned(p) if turn else p for p, turn in zip(order, turns, strict=True)]
            ways.append((round(left_to_cross(walk), 1), at[walk[0]["start"]], len(ways), walk))
    return min(ways, key=lambda w: w[:3])[3]


def _sets_out(conn, legs: list[dict], nodes: set[str]) -> str:
    """Where a round trip sets out from: the junction its first leg leaves, unless a place lies elsewhere on it."""
    first, second = legs[0], legs[1] if len(legs) > 1 else None
    here = first["a"] if second is None or first["a"] not in (second["a"], second["b"]) else first["b"]
    placed = [n for (n,) in conn.execute("""
        SELECT n.id::text FROM core.node n JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
        WHERE n.id = ANY(%s::uuid[]) ORDER BY (p.primary_node_id = n.id) DESC NULLS LAST, n.id""", (list(nodes),))]
    return here if here in placed or not placed else placed[0]


def _reorder(conn, route_id: str) -> None:
    """Store the legs in walking order, piece by piece."""
    graph = _graph(conn, route_id)
    # What a leg says for itself (who maintains it, where that is not the route's word) is kept.
    said = dict(conn.execute("DELETE FROM core.route_leg WHERE route_id = %s "
                             "RETURNING edge_id::text, maintainers", (route_id,)).fetchall())
    seq = 0
    for piece in graph["pieces"]:
        for edge, reversed_ in piece["order"]:
            seq += 1
            conn.execute(
                """INSERT INTO core.route_leg (route_id, seq, edge_id, reversed, maintainers)
                   VALUES (%s, %s, %s, %s, %s)""", (route_id, seq, edge, reversed_, said.get(edge)))


def _same_season(conn, route_id: str, edges: list[str]) -> None:
    """Refuse a stretch of the other season than the route's: a winter route never runs over a summer stretch,
    nor a summer route over a winter one. (The database refuses it too; this says why.)"""
    other = conn.execute("""
        SELECT r.season, count(*) FROM core.route r, core.edge e
        WHERE r.id = %s AND e.id = ANY(%s::uuid[]) AND e.season <> r.season GROUP BY 1""",
        (route_id, edges)).fetchone()
    if other:
        mine, theirs = other[0], seasons.WINTER if other[0] == seasons.SUMMER else seasons.SUMMER
        raise Invalid(tx("a {0} route does not run over a {1} route's stretch: the seasons share junctions "
                         "and places, never a stretch", tx(mine), tx(theirs)))      # "summer", "winter": in the table


def _add_legs(conn, route_id: str, edges: list[str]) -> int:
    _same_season(conn, route_id, edges)
    have = {str(e) for (e,) in conn.execute(
        "SELECT edge_id FROM core.route_leg WHERE route_id = %s", (route_id,))}
    last = conn.execute("SELECT coalesce(max(seq), 0) FROM core.route_leg WHERE route_id = %s",
                        (route_id,)).fetchone()[0]
    new = [e for e in edges if e not in have]
    for i, edge in enumerate(new, 1):
        conn.execute("INSERT INTO core.route_leg (route_id, seq, edge_id) VALUES (%s, %s, %s)",
                     (route_id, last + i, edge))
    _reorder(conn, route_id)
    return len(new)


def _candidate(conn, candidate_id: str) -> dict:
    """A candidate of Turrutebasen's, of either season (its id says which: the codes differ), with its season."""
    for season, t in seasons.CANDIDATES.items():
        found = _rows(conn, f"""SELECT r.id, r.code, r.label, r.name, r.maintainer, {t.graded}
                                FROM source_index.{t.route} r WHERE r.id = %(id)s""", {"id": candidate_id})
        if found:
            return {**found[0], "season": season}
    raise NotFound(tx("no such route candidate"))


def _refer(conn, route_id: str, candidate: dict) -> None:
    conn.execute(
        """INSERT INTO core.source_reference
               (subject_type, subject_id, source_key, external_id, ref_type, detail)
           VALUES ('route', %s, 'turrutebasen', %s, 'adopted_from', %s)""",
        (route_id, candidate["code"], json.dumps({
            "candidate_id": candidate["id"], "label": candidate["label"],
            "name": candidate["name"], "maintainer": candidate["maintainer"], "season": candidate["season"]})))


def spelling(conn):
    """Who maintains, each association spelt as the routes in use spell it most: Turrutebasen spells one association
    several ways ("DNT | DNT Oslo og Omegn", "DNT Oslo og omegn"), and the routes say it one way. Returns what spells
    a list of names so."""
    most: dict[str, tuple[int, str]] = {}
    for name, n in conn.execute("""SELECT m, count(*) FROM core.route r, unnest(r.maintainers) m
                                   WHERE r.status = 'active' GROUP BY m"""):
        key = whose.norm(name)
        if (n, name) > most.get(key, (0, "")):
            most[key] = (n, name)
    return lambda names: sorted({most.get(whose.norm(m), (0, m))[1] for m in names or []})


def _inherit(conn, route_id: str, candidate_id: str, author: str, tell: bool = False) -> None:
    """Take over who maintains the route from Turrutebasen, for the legs that came from a candidate.

    The route gets what holds for most of its length, if it says nothing yet.
    A leg gets a value of its own only where Turrutebasen says otherwise for it.
    Each association is spelt as the routes already spell it; "DNT" alone, in an
    area that is one association's, is that association, and elsewhere, on a
    stretch of a route of one association, that association.
    """
    candidate = _candidate(conn, candidate_id)
    t = seasons.CANDIDATES[candidate["season"]]
    legs = _rows(conn, f"""
        SELECT l.edge_id::text AS edge, rs.maintainers, t.length_m
        FROM source_index.{t.route_segment} rs
        JOIN source_index.{t.segment} t ON t.id = rs.segment_id
        JOIN core.source_reference sr ON sr.subject_type = 'edge' AND sr.source_key = 'turrutebasen'
             AND sr.ref_type = 'adopted_from' AND sr.external_id = rs.segment_id AND {_adopted(t.layer)}
        JOIN core.route_leg l ON l.edge_id = sr.subject_id AND l.route_id = %(route)s
        WHERE rs.route_id = %(c)s""", {"route": route_id, "c": candidate_id})
    route = _rows(conn, "SELECT code, maintainers, grading, special_type FROM core.route WHERE id = %(id)s",
                  {"id": route_id})[0]
    spelt, its = spelling(conn), area_names.association(route["code"])
    for leg in legs:
        leg["maintainers"] = spelt([its if its and whose.norm(m) == whose.BARE else m for m in leg["maintainers"]])
    whole = sorted(route["maintainers"])
    if not whole and legs:
        length: dict[tuple, float] = {}
        for leg in legs:
            key = tuple(sorted(leg["maintainers"]))
            length[key] = length.get(key, 0) + leg["length_m"]
        whole = list(max(length, key=lambda k: (length[k], k)))
        # "DNT" beside one association is that association; so is "DNT" on a route that names only one anywhere.
        named = [m for m in whole if whose.norm(m) != whose.BARE]
        anywhere = sorted({m for leg in legs for m in leg["maintainers"] if whose.norm(m) != whose.BARE})
        whole = named if len(named) == 1 else anywhere if not named and len(anywhere) == 1 else whole
        conn.execute("UPDATE core.route SET maintainers = %s WHERE id = %s", (whole, route_id))
        if whole and tell:
            _event(conn, author, "route.maintainers_changed", route_id,
                   {"from": [], "to": whole, "as": "Turrutebasen has it"})
    one = whole[0] if len(whole) == 1 and whose.norm(whole[0]) != whose.BARE else None
    for leg in legs:
        said = sorted({one if one and whose.norm(m) == whose.BARE else m for m in leg["maintainers"]})
        if said != whole:
            conn.execute("UPDATE core.route_leg SET maintainers = %s WHERE route_id = %s AND edge_id = %s",
                         (said, route_id, leg["edge"]))
    conn.execute("""UPDATE core.route SET grading = coalesce(grading, %s),
                           special_type = coalesce(special_type, %s) WHERE id = %s""",
                 (candidate["grading"], candidate["special_type"], route_id))


def fill_metadata(conn) -> int:
    """Give every summer route that says nothing about who maintains it what Turrutebasen has. Returns how many.
    (A winter route takes it when it is made.)"""
    filled = 0
    for route_id, candidate in conn.execute("""
            SELECT r.id::text, coalesce(c.id, l.id)
            FROM core.route r
            JOIN core.source_reference sr ON sr.subject_type = 'route' AND sr.subject_id = r.id
                 AND sr.source_key = 'turrutebasen'
            LEFT JOIN source_index.route c ON c.id = sr.detail->>'candidate_id'
            LEFT JOIN source_index.route l ON c.id IS NULL AND l.label = sr.detail->>'label'
            WHERE r.status = 'active' AND r.season = %s AND r.maintainers = '{}' AND coalesce(c.id, l.id) IS NOT NULL
            ORDER BY r.code""", (seasons.SUMMER,)).fetchall():
        _inherit(conn, route_id, candidate, AUTOMATIC, tell=True)
        filled += 1
    close_changeset(conn, AUTOMATIC)
    return filled


def owner_of(conn, candidate_id: str) -> str | None:
    """The active owned route made from this candidate, if there is one.

    It is the route that was made from the candidate's Turrutebasen code and
    holds most of its length: a route stays the owner when a person takes
    stretches out of it. Length, not the number of segments: a candidate of
    two segments, 3,085 m and 135 m, stays its route's when the 135 m are
    taken out. Judged that way, not by the candidate's id, it still holds
    after the index has been rebuilt with other groupings. A longer route
    that merely runs over the same stretches does not count.
    """
    try:
        season = _candidate(conn, candidate_id)["season"]
    except NotFound:
        return None
    t = seasons.CANDIDATES[season]
    row = conn.execute(
        f"""SELECT held.route_id
            FROM (SELECT DISTINCT l.route_id, rs.segment_id, s.length_m
                  FROM source_index.{t.route_segment} rs
                  JOIN source_index.{t.segment} s ON s.id = rs.segment_id
                  JOIN core.source_reference sr ON sr.subject_type = 'edge' AND sr.source_key = 'turrutebasen'
                                               AND sr.external_id = rs.segment_id AND {_adopted(t.layer)}
                  JOIN core.route_leg l ON l.edge_id = sr.subject_id
                  JOIN core.route r ON r.id = l.route_id AND r.status = 'active' AND r.season = %(season)s
                  WHERE rs.route_id = %(c)s AND EXISTS (
                      SELECT 1 FROM core.source_reference made
                      WHERE made.subject_type = 'route' AND made.subject_id = r.id
                        AND made.external_id = (SELECT code FROM source_index.{t.route} WHERE id = %(c)s))) held
            GROUP BY held.route_id
            HAVING sum(held.length_m) * 2 > (SELECT sum(s.length_m) FROM source_index.{t.route_segment} rs
                                             JOIN source_index.{t.segment} s ON s.id = rs.segment_id
                                             WHERE rs.route_id = %(c)s)
            ORDER BY sum(held.length_m) DESC, held.route_id
            LIMIT 1""", {"c": candidate_id, "season": season}).fetchone()
    return str(row[0]) if row else None


_LEN = "r.length_m"        # kept with the revision (d0028)
