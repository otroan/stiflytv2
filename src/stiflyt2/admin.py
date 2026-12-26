"""Who is let in, as what, and what has been changed: the page /admin, for whoever looks after the tool.

The feature `admin` (ADR-005). Since 2026-12-26 (M8) it changes who is let in as well: lists a person or changes
their name and role, takes them off the list, gives or denies them a feature, limits them to areas and associations.
The service may not write in `access` itself: each change goes through a function of the database's owner
(import migration 0043) that asks first whether the one asking has the feature `admin`, refuses a change to their own
access, and keeps the change in `access.change_log`. What the roles are a bundle of, and how a feature stands as a
whole, are still changed from the command line (`stiflyt2 access`). A token is named and counted, never shown.
"""
from __future__ import annotations

import shutil
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from stiflyt2 import access, feedback, filestore, health, oauth, seasons
from stiflyt2.config import settings
from stiflyt2.domain import corrections
from stiflyt2.features import feature
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

feature("admin", "see who is let in, as what, and what has been changed", "ask whoever runs Stiflyt")

CHANGES_DAYS = 14       # how far back the changes are listed, unless asked otherwise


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
            "features": sorted(who.features or []), "changes_what": _may_change(who),
            "given": [f["feature"] for f in p["own"] if f["given"]],
            "denied": [f["feature"] for f in p["own"] if not f["given"]],
            "tokens": [{"through": t["through"], "label": t["label"], "last_used_at": t["last_used_at"]} for t in p["tokens"]],
            "assistants": [{"name": c["client_name"], "since": c["created_at"], "last_used_at": c["last_used_at"]}
                           for c in connected if c["email"] == p["email"]],
            "changes": did.get("changes", 0), "changes_30_days": did.get("changes_30_days", 0),
            "last_change_at": did.get("last_change_at")})
    return {"people": listed, "roles": access.roles(conn), "features": access.features(conn)}


def _may_change(who: access.Person) -> list[str]:
    """What one may change, by what the service lets through: the routes, their lines and the places for one who
    has `routes` and `lines`; what is said of them for one who has `routes` alone (`routes_said`); signs for one who
    has `signs`; issues, reports, photos and tracks for either of them who has the feature too. Nothing for one who
    has neither, whatever else they may look at."""
    if not (who.edits or who.operates):
        return []
    return ((["routes" if who.lines else "routes_said"] if who.edits else []) + (["signs"] if who.operates else [])
            + [f for f in ("issues", "reports", "photos", "tracks") if who.has(f)])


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


BACKUPS = Path("var/backup")


def nightly(conn) -> dict:
    """The nightly jobs: when the sources were last checked and a copy last written, what there is to warn of (as the
    route editor's foot says it), and each source: when it was last checked and last brought in, and how the checks of
    the last night went, scope by scope."""
    said = health.status(conn, BACKUPS)
    said["sources"] = _rows(conn, """
        SELECT source_key, count(DISTINCT scope)::int AS scopes, max(finished_at) AS checked_at,
               max(finished_at) FILTER (WHERE outcome = 'imported') AS imported_at,
               count(*) FILTER (WHERE finished_at > now() - interval '30 hours' AND outcome = 'imported')::int AS imported,
               count(*) FILTER (WHERE finished_at > now() - interval '30 hours' AND outcome = 'unchanged')::int AS unchanged,
               count(*) FILTER (WHERE finished_at > now() - interval '30 hours' AND outcome IN ('error', 'rejected'))::int AS failed,
               (array_agg(left(detail, 200) ORDER BY finished_at DESC) FILTER (WHERE outcome IN ('error', 'rejected')
                                                                      AND finished_at > now() - interval '30 hours'))[1] AS why
        FROM import_control.check_log GROUP BY source_key ORDER BY source_key""", {})
    return said


KARTVERKET_FRESH_S = 3600     # what waits at Kartverket is worked out anew at most once an hour: it takes a minute
_kartverket: dict = {}
_kartverket_lock = threading.Lock()


def kartverket(conn) -> dict:
    """What Kartverket is to be asked to change in Turrutebasen so that it says what our routes say, in sum: for the
    summer's foot routes and the winter's ski trails, how many changes of each kind, of how many route numbers, and the
    areas with most. Worked out from Turrutebasen as last fetched, and kept for an hour."""
    with _kartverket_lock:
        if _kartverket and time.time() - _kartverket["at_s"] < KARTVERKET_FRESH_S:
            return _kartverket["said"]
        conn.execute("SET LOCAL statement_timeout = 300000")
        said = {"worked_out_at": datetime.now(UTC), "seasons": {}}
        for season in seasons.SEASONS:
            found = corrections.corrections(conn, season=season)
            kinds: dict[str, int] = {}
            areas: dict[str, int] = {}
            numbers: set[str] = set()
            for c in found:
                kinds[c["change"]] = kinds.get(c["change"], 0) + 1
                numbers.update(c["rutenummer"])
                for a in {n[:3].lower() for n in c["rutenummer"]} or {"–"}:
                    areas[a] = areas.get(a, 0) + 1
            said["seasons"][season] = {
                "layer": seasons.CANDIDATES[season].layer, "changes": len(found), "route_numbers": len(numbers),
                "kinds": dict(sorted(kinds.items(), key=lambda k: -k[1])),
                "areas": dict(sorted(areas.items(), key=lambda a: -a[1])[:12])}
        _kartverket.update(at_s=time.time(), said=said)
        return said


def storage(conn) -> dict:
    """What it runs on: the disk the data is on, the database's size, and the files of photos, tracks, books and
    copies: how much is on the disk and in the bucket, and what waits to go there."""
    disk = shutil.disk_usage(settings.data_dir if settings.data_dir.exists() else Path("."))
    said = {"disk": {"total": disk.total, "used": disk.used, "free": disk.free},
            "database": conn.execute("SELECT pg_database_size(current_database())").fetchone()[0]}
    try:
        files = filestore.status()
        said["files"] = {"bucket": files["bucket"], "disk": files["disk"], "in_bucket": files["in_bucket"],
                         "waiting": len(files["waiting"])}
    except (filestore.Unreachable, OSError) as err:
        said["files"] = {"unreachable": str(err)}
    return said


# --- changing who is let in (M8) --------------------------------------------------------------------------------------

def _asking(asking: str | None) -> str:
    if not asking:
        raise access.Refused(tx("only one who signs in may change who is let in"))
    return asking.strip().lower()


def _call(conn, function: str, *args) -> None:
    """One of the owner's functions (import migration 0043), with what it refuses said in words."""
    try:
        with conn.transaction():
            conn.execute(f"SELECT access.{function}({', '.join(['%s'] * len(args))})", args)
    except psycopg.errors.InsufficientPrivilege as err:
        raise access.Refused(tx("not your own access: ask another with the feature admin") if "own access" in str(err)
                             else tx("only one with the feature admin may change who is let in")) from err
    except psycopg.errors.NoDataFound as err:
        raise access.Refused(tx("{0} is not listed", args[1])) from err
    except psycopg.errors.UniqueViolation as err:
        raise access.Refused(tx("that name is another's already: changes are recorded by name, so two cannot share one")) from err
    except psycopg.errors.ForeignKeyViolation as err:
        raise access.Refused(tx("no such role")) from err
    except psycopg.errors.CheckViolation as err:
        raise access.Refused(tx("give the e-mail address the person signs in with, and their name")) from err


def put_person(conn, asking: str | None, email: str, name: str, role: str) -> None:
    """List a person, or change their name and role."""
    email, name = (email or "").strip().lower(), " ".join((name or "").split())
    if "@" not in email or not name:
        raise access.Refused(tx("give the e-mail address the person signs in with, and their name"))
    _call(conn, "admin_person", _asking(asking), email, name, role)


def remove_person(conn, asking: str | None, email: str) -> None:
    """Take a person off the list, and their tokens with them. What they changed stays under their name."""
    _call(conn, "admin_remove", _asking(asking), (email or "").strip().lower())


def set_feature(conn, asking: str | None, email: str, key: str, given: bool | None) -> None:
    """Give a person a feature whatever their role says, deny it them, or (None) leave it to their role."""
    if key not in features_known():
        raise access.Refused(tx("no such feature: {0}", key))
    _call(conn, "admin_grant", _asking(asking), (email or "").strip().lower(), key, given)


def set_limit(conn, asking: str | None, email: str, areas: list[str] | None, maintainers: list[str] | None) -> None:
    """Limit what a person may change to some areas, and to the routes of some associations; empty, no limit."""
    areas = sorted({a.strip().lower() for a in areas or [] if a.strip()})
    if any(len(a) != 3 or not a.isalpha() for a in areas):
        raise access.Refused(tx("an area is three letters"))
    maintainers = sorted({" ".join(m.split()) for m in maintainers or [] if m.strip()})
    _call(conn, "admin_limit", _asking(asking), (email or "").strip().lower(), areas, maintainers)


def features_known() -> set[str]:
    from stiflyt2 import features
    return set(features.load())


def access_changes(conn, most: int = 60) -> list[dict]:
    """The latest changes to who is let in made from the page, newest first: when, by whom, of whom, what."""
    return _rows(conn, """SELECT c.at, c.by, coalesce(b.name, c.by) AS by_name, c.email, coalesce(p.name, c.email) AS name,
                                 c.what, c.said
                          FROM access.change_log c LEFT JOIN access.person p ON p.email = c.email
                          LEFT JOIN access.person b ON b.email = c.by
                          ORDER BY c.id DESC LIMIT %(n)s""", {"n": most})

