"""Finding a route of ours by what one remembers of it: its code, its name, or a place it passes.

For the search at the top of the front page (`routes`: the routes of a season
that are shown there, in use or discontinued and kept), and for the route
editor's (`ours`: every route of ours, not published too, of either season). Looking is not a feature: whoever is let in may search. The place names
of the whole country are searched apart (`index.query.search_places`); the
areas, a handful of codes, in the page.
"""
from __future__ import annotations

from psycopg.rows import dict_row

from stiflyt2 import seasons
from stiflyt2.domain import routes as owned

# Shown on the front page, of the season asked for (%(season)s): in use, or discontinued and kept for its history.
# What is not published is not shown.
SHOWN = "t.status = 'active' AND t.season = %(season)s AND t.unpublished_why IS NULL"


def routes(conn, text: str, limit: int = 10, *, season: str = seasons.SUMMER) -> list[dict]:
    """Routes of the season asked for that match: the code itself first, then codes that begin so, then names, then
    the routes that pass a place so named (with the place); those in use before those that are discontinued. Each
    with its area, what it is called, and whether it is discontinued."""
    season = seasons.known(season)
    q = text.strip()
    if len(q) < 2:
        return []
    with conn.cursor(row_factory=dict_row) as cur:
        found = cur.execute(f"""
            WITH hit AS (
                SELECT t.id, t.code, t.name, t.discontinued_since IS NOT NULL AS discontinued, NULL::text AS passes,
                       CASE WHEN lower(t.code) = lower(%(q)s) THEN 0 WHEN lower(t.code) LIKE lower(%(q)s) || '%%' THEN 1
                            ELSE 2 END AS rank
                FROM core.route t
                WHERE {SHOWN} AND (lower(t.code) LIKE lower(%(q)s) || '%%' OR t.name ILIKE '%%' || %(q)s || '%%')
                UNION ALL
                SELECT t.id, t.code, t.name, t.discontinued_since IS NOT NULL, p.name, 3
                FROM core.route t JOIN core.route_leg l ON l.route_id = t.id
                JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision v ON v.id = e.current_revision_id
                JOIN core.node n ON n.id IN (v.a_node, v.b_node)
                JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed'
                WHERE {SHOWN} AND p.name ILIKE '%%' || %(q)s || '%%')
            SELECT * FROM (SELECT DISTINCT ON (id) id::text, code, name, discontinued, passes, rank FROM hit
                           ORDER BY id, rank, passes) x
            ORDER BY rank, discontinued, core.by_number(code) LIMIT %(limit)s""", {"q": q, "limit": limit, "season": season}).fetchall()
    nameless = [r["id"] for r in found if not r["name"]]
    called = owned.called(conn, nameless) if nameless else {}
    return [{"id": r["id"], "code": r["code"], "area": r["code"][:3].lower(), "name": r["name"] or called.get(r["id"]),
             "passes": r["passes"], "discontinued": r["discontinued"]} for r in found]


def ours(conn, text: str, limit: int = 10) -> list[dict]:
    """Every route of ours that matches, in use or not (discontinued, not published) and of either season: the code
    itself first, then codes that begin so, then names. For the route editor's search: a route laid out here is in
    no list of Turrutebasen's, and one that is given up is still to be found and looked at."""
    q = text.strip()
    if len(q) < 2:
        return []
    with conn.cursor(row_factory=dict_row) as cur:
        found = cur.execute("""
            SELECT t.id::text, t.code, t.name, t.season, t.discontinued_since IS NOT NULL AS discontinued,
                   t.unpublished_why IS NOT NULL AS unpublished
            FROM core.route t
            WHERE t.status = 'active'
              AND (lower(t.code) LIKE lower(%(q)s) || '%%' OR t.name ILIKE '%%' || %(q)s || '%%')
            ORDER BY lower(t.code) <> lower(%(q)s), lower(t.code) NOT LIKE lower(%(q)s) || '%%', core.by_number(t.code)
            LIMIT %(limit)s""", {"q": q, "limit": limit}).fetchall()
    nameless = [r["id"] for r in found if not r["name"]]
    called = owned.called(conn, nameless) if nameless else {}
    return [{**r, "name": r["name"] or called.get(r["id"])} for r in found]
