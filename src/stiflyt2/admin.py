"""Who is let in, as what, and what has been changed: the page /admin, for whoever looks after the tool.

The feature `admin` (ADR-005). It shows and changes nothing: who is listed, the roles and what each is a bundle of,
and how a feature stands are changed from the command line (`stiflyt2 access`), as the database's owner. A token is
named and counted, never shown.
"""
from __future__ import annotations

from psycopg.rows import dict_row

from stiflyt2 import access, feedback, oauth
from stiflyt2.features import feature

feature("admin", "see who is let in, as what, and what has been changed", "ask whoever runs Stiflyt")

CHANGES_DAYS = 14       # how far back the changes are listed, unless asked otherwise


def _rows(conn, sql: str, params: dict) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def people(conn) -> dict:
    """Everybody let in: their role, what they may use (their role's and their own, and what is taken from them),
    where what they may change is limited, when they were last here, how much they have changed, and the
    assistants and scripts that work as them (named, not shown). The roles there are and the features, as
    `stiflyt2 access roles` and `stiflyt2 access features` say them."""
    done = {r["author"]: r for r in _rows(conn, """
        SELECT author, count(*) FILTER (WHERE at > now() - interval '30 days')::int AS changes_30_days,
               count(*)::int AS changes, max(at) AS last_change_at
        FROM history.event GROUP BY author""", {})}
    listed, connected = [], oauth.connections(conn)
    for p in access.people(conn):
        who = access.resolved(conn, access.Person(p["name"], p["role"], p["email"]))
        did = done.get(p["name"], {})
        listed.append({
            "name": p["name"], "email": p["email"], "role": p["role"], "added_at": p["added_at"],
            "added_by": p["added_by"], "last_seen_at": p["last_seen_at"],
            "may_areas": p["may_areas"], "may_maintainers": p["may_maintainers"],
            "features": sorted(who.features or []),
            "given": [f["feature"] for f in p["own"] if f["given"]],
            "denied": [f["feature"] for f in p["own"] if not f["given"]],
            "tokens": [{"through": t["through"], "label": t["label"], "last_used_at": t["last_used_at"]} for t in p["tokens"]],
            "assistants": [{"name": c["client_name"], "since": c["created_at"], "last_used_at": c["last_used_at"]}
                           for c in connected if c["email"] == p["email"]],
            "changes": did.get("changes", 0), "changes_30_days": did.get("changes_30_days", 0),
            "last_change_at": did.get("last_change_at")})
    return {"people": listed, "roles": access.roles(conn), "features": access.features(conn)}


def changes(conn, days: int = CHANGES_DAYS) -> list[dict]:
    """What has been changed, a person and a day at a time, newest first: how many changes, of what kinds, how
    (in the map, by an assistant, by a script) and the routes they were to."""
    days = max(1, min(int(days), 365))
    groups = _rows(conn, """
        SELECT e.author, (e.at AT TIME ZONE 'Europe/Oslo')::date AS day,
               count(*)::int AS events, min(e.at) AS first_at, max(e.at) AS last_at,
               array_agg(DISTINCT coalesce(e.through, 'map')) AS through,
               (array_agg(DISTINCT r.code) FILTER (WHERE r.code IS NOT NULL)) AS routes,
               count(DISTINCT e.subject_id) FILTER (WHERE e.subject_type = 'place')::int AS places
        FROM history.event e LEFT JOIN core.route r ON e.subject_type = 'route' AND r.id = e.subject_id
        WHERE e.at > now() - make_interval(days => %(days)s)
        GROUP BY 1, 2 ORDER BY max(e.at) DESC""", {"days": days})
    kinds = _rows(conn, """
        SELECT author, (at AT TIME ZONE 'Europe/Oslo')::date AS day, type, count(*)::int AS n
        FROM history.event WHERE at > now() - make_interval(days => %(days)s)
        GROUP BY 1, 2, 3 ORDER BY 4 DESC""", {"days": days})
    for g in groups:
        g["kinds"] = {k["type"]: k["n"] for k in kinds if (k["author"], k["day"]) == (g["author"], g["day"])}
        g["routes"] = sorted(g["routes"] or [], key=lambda c: (c[:3], len(c), c))
    return groups


def reported(conn, everything: bool = False) -> list[dict]:
    """What people and assistants have said is wrong or missing in the tool, entries that say the same counted
    together; without `everything`, only what nobody has looked at yet."""
    return [g for g in feedback.grouped(conn, everything) if g["kind"] == "reported"]
