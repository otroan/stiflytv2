"""What one may change, where it is limited: to some areas, and to the routes of some associations (ADR-010).

Looking is open to everybody signed in. A change is checked once, as it is about to be kept, from what it touched:
the rows the transaction wrote, as the undo logs have them (`core.undo_log`, `ops.undo_log`, by the transaction's
id). Every route it reached must be one the person may change, as it was before and as it is after:

- a route, its stretches (its legs), what it is said to be made from or was called: that route;
- a stretch's line, a junction, a place: every route that runs over it, or did before in the same change;
- an issue, a report, a photo, a track, a sign site, a route added to an area, a number kept back: its area, and its
  route where it has one;
- a sign or a post at a junction, a sign point on a stretch: the routes there.

A route is one the person may change where its area (its code's three letters, or an area it is added to) is one of
theirs, and where one of their associations is among who maintains it, the whole route or one of its stretches. A
route that names nobody (one just laid out by hand) is anybody's in its area. An association is one however the
routes spell it (`association`). Where a change reaches a route that is
not theirs, or an area that is not, it is refused and nothing of it is kept: a stretch shared with another
association's route is for one who may change both.

What runs from the command line and at night is not checked: it is the route responsible's.
"""
from __future__ import annotations

from contextvars import ContextVar

import psycopg
from psycopg.rows import dict_row

from stiflyt2.say import listed, tx

CURRENT: ContextVar = ContextVar("stiflyt2_person", default=None)        # who the request in hand is for


class OutOfScope(Exception):
    """A change that reaches what the person may not change."""


# The rows of operations that say an area, a route, a junction or a stretch.
_OPS_AREA = ("entry", "report", "photo", "track", "sign_site", "area_route")
_OPS_ROUTE = ("entry", "report_part", "area_route")
_OPS_NODE = ("sign", "sign_post")
_OPS_EDGE = ("sign_point",)


def _rows(conn, sql: str, params) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


def _images(conn, schema: str, logged: list[dict]) -> list[tuple[str, dict]]:
    """Each row the transaction wrote, as it was before (where it was there) and as it is now (where it still is)."""
    out: list[tuple[str, dict]] = []
    now: dict[str, list] = {}
    for row in logged:
        if row["old"]:
            out.append((row["tbl"], row["old"]))
        if row["op"] != "D":
            now.setdefault(row["tbl"], []).append(row["key"])
    for table, keys in now.items():
        if schema == "core" and table == "route_leg":
            for k in keys:
                out += [(table, r) for r in _rows(conn, "SELECT * FROM core.route_leg WHERE route_id = %s AND seq = %s",
                                                   (k["route_id"], k["seq"]))]
            continue
        ids = [k["id"] if isinstance(k, dict) else k for k in keys]
        found = _rows(conn, f"SELECT to_jsonb(t) AS row FROM {schema}.{table} t WHERE t.id::text = ANY(%s)",
                      ([str(i) for i in ids],))
        out += [(table, r["row"]) for r in found]
    return out


def touched(conn) -> tuple[set[str], set[str]]:
    """The routes and the areas the transaction in hand has reached, as the person's change. Nothing where it has
    written nothing."""
    txid = conn.execute("SELECT txid_current_if_assigned()").fetchone()[0]
    if txid is None:
        return set(), set()
    routes: set[str] = set()
    edges: set[str] = set()
    nodes: set[str] = set()
    places: set[str] = set()
    areas: set[str] = set()
    core = _rows(conn, "SELECT tbl, op, key, old FROM core.undo_log WHERE txid = %s", (txid,))
    for table, r in _images(conn, "core", core):
        if table == "route":
            routes.add(str(r["id"]))
        elif table == "route_leg":
            routes.add(str(r["route_id"]))
            edges.add(str(r["edge_id"]))
        elif table == "edge":
            edges.add(str(r["id"]))
        elif table == "node":
            nodes.add(str(r["id"]))
        elif table == "place":
            places.add(str(r["id"]))
        elif table in ("source_reference", "alias", "succession"):
            kind, subject = r.get("subject_type"), r.get("subject_id")
            {"route": routes, "edge": edges, "node": nodes, "place": places}.get(kind, set()).add(str(subject))
        elif table == "route_number" and r.get("area"):
            areas.add(r["area"])
    ops = _rows(conn, "SELECT tbl, op, jsonb_build_object('id', key) AS key, old FROM ops.undo_log WHERE txid = %s", (txid,))
    for table, r in _images(conn, "ops", ops):
        if table in _OPS_AREA and r.get("area"):
            areas.add(r["area"])
        if table in _OPS_ROUTE and r.get("route_id"):
            routes.add(str(r["route_id"]))
        if table in _OPS_NODE and r.get("node_id"):
            nodes.add(str(r["node_id"]))
        if table in _OPS_EDGE and r.get("edge_id"):
            edges.add(str(r["edge_id"]))
    if places:
        nodes |= {str(n) for (n,) in conn.execute("SELECT id FROM core.node WHERE place_id::text = ANY(%s)", (list(places),))}
    if nodes:
        edges |= {str(e) for (e,) in conn.execute("""
            SELECT e.id FROM core.edge e JOIN core.edge_revision v ON v.id = e.current_revision_id
            WHERE v.a_node::text = ANY(%(n)s) OR v.b_node::text = ANY(%(n)s)""", {"n": list(nodes)})}
    if edges:
        routes |= {str(r) for (r,) in conn.execute("""
            SELECT DISTINCT l.route_id FROM core.route_leg l JOIN core.route r ON r.id = l.route_id AND r.status = 'active'
            WHERE l.edge_id::text = ANY(%s)""", (list(edges),))}
    return routes, areas


def association(name: str) -> str:
    """An association as routes name it, to be compared: without regard to case or spacing, or to "DNT | " before
    it. The routes spell one association several ways ("DNT | DNT Oslo og omegn", "DNT | DNT Oslo og Omegn",
    "DNT Oslo og Omegn"), and every spelling is it."""
    return " ".join((name or "").split()).lower().removeprefix("dnt | ")


def association_sql(expr: str) -> str:
    """`association` in SQL, of the text `expr`."""
    return f"regexp_replace(lower(regexp_replace(btrim({expr}), '\\s+', ' ', 'g')), '^dnt \\| ', '')"


def _route_may(person, code: str, maintainers: set[str], added: set[str]) -> bool:
    mine = {(code or "")[:3].lower()} | added
    if person.may_areas is not None and not mine & person.may_areas:
        return False
    if person.may_maintainers is None or not maintainers:
        return True
    return bool({association(m) for m in maintainers} & {association(m) for m in person.may_maintainers})


def outside(conn, person, routes: set[str], areas: set[str]) -> tuple[list[str], list[str]]:
    """Of the routes and areas a change reached, those the person may not change: by code, and by letters."""
    bad_areas = sorted(a for a in areas if person.may_areas is not None and a.lower() not in person.may_areas)
    bad: set[str] = set()
    if routes:
        txid = conn.execute("SELECT txid_current_if_assigned()").fetchone()[0]
        for r in _rows(conn, """
                SELECT r.id::text, r.code, r.maintainers,
                       coalesce((SELECT array_agg(DISTINCT m) FROM core.route_leg l, unnest(l.maintainers) m
                                 WHERE l.route_id = r.id), '{}') AS legs,
                       coalesce((SELECT array_agg(a.area) FROM ops.area_route a WHERE a.route_id = r.id), '{}') AS added,
                       (SELECT u.old FROM core.undo_log u WHERE u.tbl = 'route' AND u.key->>'id' = r.id::text
                          AND u.txid = %(t)s AND u.old IS NOT NULL ORDER BY u.id LIMIT 1) AS was
                FROM core.route r WHERE r.id::text = ANY(%(r)s)""", {"r": list(routes), "t": txid}):
            added = {a.lower() for a in r["added"]}
            legs = set(r["legs"])
            now = _route_may(person, r["code"], set(r["maintainers"] or []) | legs, added)
            was = r["was"]
            before = was is None or _route_may(person, was.get("code") or "", set(was.get("maintainers") or []) | legs, added)
            if not (now and before):
                bad.add(r["code"] if now or was is None else (was.get("code") or r["code"]))
    return sorted(bad), bad_areas


def described(person) -> str:
    """What a person may change, in words."""
    areas = listed(sorted(person.may_areas)) if person.may_areas else None
    who = listed(sorted(person.may_maintainers)) if person.may_maintainers else None
    if areas and who:
        return tx("the routes in {0} that {1} maintains", areas, who)
    return tx("the routes in {0}", areas) if areas else tx("the routes {0} maintains", who)


def check(conn, person) -> None:
    """Refuse the change in hand where it reaches what the person may not change. Nothing for one with no limit."""
    if person is None or not getattr(person, "limited", False):
        return
    routes, areas = touched(conn)
    bad, bad_areas = outside(conn, person, routes, areas)
    if bad or bad_areas:
        what = listed(bad + [a for a in bad_areas if not any(b.lower().startswith(a) for b in bad)])
        raise OutOfScope(tx("this reaches {0}, which you may not change: you may change {1}. Ask one who may change "
                            "both to do it", what, described(person)))


class Checked(psycopg.Connection):
    """A connection whose changes are checked against what the person of the request may change, as they are about
    to be kept. Refused, nothing of it is kept."""

    def commit(self) -> None:
        try:
            check(self, CURRENT.get())
        except OutOfScope:
            self.rollback()
            raise
        super().commit()
