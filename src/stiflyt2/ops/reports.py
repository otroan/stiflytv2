"""Reports of what was done on the routes: the feature `reports` (step 2 of the plan; import migration 0020).

An inspection, a work party (dugnad) or a diary note says what was done on
which day, and where: whole routes, or parts of them, as issues say where
they are (`along`). For a whole route the stretches it walked that day are
kept, so that a part added to the route later has not been inspected.

When each stretch was last inspected, and last had a work party, is worked
out from the reports each time it is asked, as skisporet.no shows when a ski
track was last prepared: nobody keeps it by hand. A route is due when the
latest has been too long ago (`DUE_YEARS`), or was never; otherwise what is
reported wrong on it (the issues) says what is to be done.

A report may say issues are done, and photos may be of it. The report as a
document is kept elsewhere (SharePoint), and a report here links to it; or it
is uploaded with it, as a file of its own (PDF, Word, a spreadsheet: asked
2026-12-20), kept as photos are (`documents/` in the store).
Every change is an event and can be taken back (`ops/undo.py`).
"""
from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path, PurePath
from urllib.parse import urlparse

from psycopg.types.json import Jsonb

from stiflyt2 import features, filestore, seasons
from stiflyt2.config import settings
from stiflyt2.domain import whose
from stiflyt2.domain.places import Invalid, NotFound
from stiflyt2.ops import along as on_route
from stiflyt2.ops import anchor
from stiflyt2.ops import areas as areas_of
from stiflyt2.say import later, tx
from stiflyt2.sql import is_uuid as _uuid
from stiflyt2.sql import rows as _rows

features.feature("reports", "report inspections and work parties on the routes, and see when each was last done",
                 "ask to be given the feature `reports`")

KINDS = {"inspection": later("inspection"), "work": later("work party"), "note": later("diary note")}
DONE = ("clearing", "marking", "signs", "bridges", "boards", "drainage", "other")
CONDITIONS = ("good", "fair", "poor")
# Decided 2026-11-23: a route is inspected every third year and has a work party every tenth; between, the
# issues reported on it say what is to be done.
DUE_YEARS = {"inspection": 3, "work": 10}
MOST_ROUTES = 60
# A report's own files: what it was written as. Each kind is told by how it begins, not by its name alone.
FILE_KINDS = ("pdf", "docx", "doc", "xlsx", "xls", "odt", "ods", "pptx", "rtf", "txt")
MOST_FILE_BYTES = 25_000_000
_ZIP, _OLE = b"PK\x03\x04", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_BEGINS = {"pdf": b"%PDF-", "docx": _ZIP, "xlsx": _ZIP, "pptx": _ZIP, "odt": _ZIP, "ods": _ZIP, "doc": _OLE, "xls": _OLE,
           "rtf": b"{\\rtf"}


def _event(conn, author, subject: str, some_id: str, type_: str, payload: dict) -> None:
    conn.execute("""INSERT INTO ops.event (who, through, subject, subject_id, type, payload)
                    VALUES (%s, %s, %s, %s, %s, %s)""",
                 (str(author), getattr(author, "through", "viewer"), subject, some_id, type_, Jsonb(payload)))


def _covers(conn, covers: list[dict]) -> list[dict]:
    """What a report covers, as kept: for each route, the whole of it (its stretches now) or parts of it."""
    if not covers:
        raise Invalid(tx("say which routes it was on"))
    if len(covers) > MOST_ROUTES:
        raise Invalid(tx("at most {0} routes in one report", MOST_ROUTES))
    kept = []
    for c in covers:
        r = on_route.in_use(conn, c.get("route"))
        route = on_route.Route(conn, r["id"])
        if c.get("parts"):
            along = on_route.parts_of(conn, route, c["parts"])
            edges = on_route.edges(along)
        else:
            along, edges = [], list(dict.fromkeys(leg["edge"] for leg in route.legs))
        kept.append({"route": r["id"], "code": r["code"], "along": along, "edges": edges})
    return kept


def _said(kind: str, done_on, condition, persons, hours, done, link, text, year_only: bool = False) -> dict:
    if kind not in KINDS:
        raise Invalid(tx("a report is one of {0}", ', '.join(KINDS)))
    if isinstance(done_on, str):
        done_on = dt.date.fromisoformat(done_on)
    if year_only and done_on:
        # Only the year is known: counted from the middle of it, or from today in a year that is not half over.
        done_on = min(dt.date(done_on.year, 7, 1), dt.date.today())
    # A day ahead is let through: the page says the day where the person is, the server where it is.
    if not done_on or done_on > dt.date.today() + dt.timedelta(days=1) or done_on.year < 1950:
        raise Invalid(tx("say the day it was done: not a day still to come"))
    if condition is not None and condition not in CONDITIONS:
        raise Invalid(tx("the state found is one of {0}", ', '.join(CONDITIONS)))
    done = list(dict.fromkeys(done or []))
    if set(done) - set(DONE):
        raise Invalid(tx("what was done is among {0}", ', '.join(DONE)))
    link = (link or "").strip() or None
    if link and (urlparse(link).scheme not in ("http", "https") or not urlparse(link).netloc):
        raise Invalid(tx("the link is to be an address beginning with https://"))
    return {"kind": kind, "done_on": done_on, "year_only": bool(year_only), "condition": condition if kind == "inspection" else None,
            "persons": persons if kind == "work" else None, "hours": hours if kind == "work" else None,
            "done": done if kind == "work" else [], "link": link, "text": (text or "").strip()[:4000] or None}


def _close(conn, author, report: str, entries: list[str]) -> list[str]:
    """Say these issues are done, by this report."""
    closed = []
    for entry in dict.fromkeys(entries or []):
        found = _rows(conn, "SELECT id::text, state FROM ops.entry WHERE id = %(e)s::uuid", {"e": entry}) if _uuid(entry) else []
        if not found:
            raise NotFound(tx("no such issue"))
        if found[0]["state"] in ("done", "dismissed"):
            continue
        conn.execute("""UPDATE ops.entry SET state = 'done', closed_by = %s::uuid, updated_at = now(), updated_by = %s
                        WHERE id = %s::uuid""", (report, str(author), entry))
        _event(conn, author, "entry", entry, "entry.changed", {"state": [found[0]["state"], "done"], "report": report})
        closed.append(entry)
    return closed


def report(conn, author, *, kind: str, done_on, covers: list[dict], text: str | None = None,
           condition: str | None = None, persons: int | None = None, hours: float | None = None,
           done: list[str] | None = None, link: str | None = None, closes: list[str] | None = None,
           year_only: bool = False, photos: list[str] | None = None) -> dict:
    """Report what was done on which day, on which routes: each `{"route": id}` for the whole of it, or with
    `"parts"` as issues have them. Issues it says are done (`closes`) are done, by this report."""
    said = _said(kind, done_on, condition, persons, hours, done, link, text, year_only)
    kept = _covers(conn, covers)
    made = conn.execute("""
        INSERT INTO ops.report (kind, done_on, year_only, area, text, condition, persons, hours, done, link, made_by, updated_by)
        VALUES (%(kind)s, %(done_on)s, %(year_only)s, lower(left(%(code)s, 3)), %(text)s, %(condition)s, %(persons)s, %(hours)s,
                %(done)s, %(link)s, %(who)s, %(who)s) RETURNING id::text""",
        {**said, "code": kept[0]["code"], "who": str(author)}).fetchone()[0]
    _keep_covers(conn, made, kept)
    closed = _close(conn, author, made, closes or [])
    of_it = _of_it(conn, author, made, photos or [])
    _event(conn, author, "report", made, "report.added", {"kind": kind, "done_on": str(said["done_on"]),
                                                          "routes": [k["code"] for k in kept], "closed": closed, "photos": len(of_it)})
    return one(conn, made)


def _of_it(conn, author, report: str, photos: list[str]) -> list[str]:
    """Say these photos are of this report: those that are of none yet."""
    ids = [p for p in dict.fromkeys(photos) if _uuid(p)]
    return [i for (i,) in conn.execute("""UPDATE ops.photo SET report_id = %s::uuid, updated_at = now(), updated_by = %s
                                          WHERE id = ANY(%s::uuid[]) AND report_id IS NULL RETURNING id::text""",
                                       (report, str(author), ids))] if ids else []


def _keep_covers(conn, report: str, kept: list[dict]) -> None:
    for no, k in enumerate(kept):
        conn.execute("""INSERT INTO ops.report_part (report_id, no, route_id, along, edge_ids)
                        VALUES (%s::uuid, %s, %s::uuid, %s, %s::uuid[])""", (report, no, k["route"], Jsonb(k["along"]), k["edges"]))


def _kept(conn, report: str) -> dict:
    found = _rows(conn, "SELECT * FROM ops.report WHERE id = %(r)s::uuid", {"r": report}) if _uuid(report) else []
    if not found:
        raise NotFound(tx("no such report"))
    return found[0]


def file_path(sha: str, ext: str) -> Path:
    """Where a report's file is kept on the disk (and, in the bucket, under documents/ by the same name)."""
    return Path(settings.documents_dir) / sha[:2] / f"{sha}.{ext}"


def _file(r: dict) -> dict:
    return {"id": str(r["id"]), "name": r["name"], "ext": r["ext"], "bytes": r["bytes"], "made_at": r["made_at"],
            "made_by": r["made_by"]}


def add_file(conn, author, report: str, data: bytes, name: str) -> dict:
    """Keep a file a report was written as, with the name it came with. A PDF, a Word or a spreadsheet file (and a
    few more, `FILE_KINDS`), told by how it begins as well as by its name; at most MOST_FILE_BYTES."""
    _kept(conn, report)
    name = " ".join(PurePath((name or "").replace("\\", "/")).name.split())[:200]
    ext = PurePath(name).suffix.lstrip(".").lower()
    if ext not in FILE_KINDS:
        raise Invalid(tx("a report's file is a PDF, a Word or a spreadsheet file ({0})", ", ".join(FILE_KINDS)))
    if not data:
        raise Invalid(tx("there is no file"))
    if len(data) > MOST_FILE_BYTES:
        raise Invalid(tx("a report's file can be at most {0} MB", MOST_FILE_BYTES // 1_000_000))
    if (ext in _BEGINS and not data.startswith(_BEGINS[ext])) or (ext == "txt" and b"\x00" in data[:4096]):
        raise Invalid(tx("that file is not what its name says it is ({0})", ext))
    sha = hashlib.sha256(data).hexdigest()
    filestore.keep(file_path(sha, ext), data)
    made = _rows(conn, """INSERT INTO ops.report_file (report_id, sha256, ext, bytes, name, made_by)
                          VALUES (%(r)s::uuid, %(sha)s, %(ext)s, %(n)s, %(name)s, %(who)s) RETURNING *""",
                 {"r": report, "sha": sha, "ext": ext, "n": len(data), "name": name, "who": str(author)})[0]
    _event(conn, author, "report", report, "report.file_added", {"name": name, "bytes": len(data)})
    return _file(made) | {"sha256": sha}


def a_file(conn, report: str, file: str) -> dict:
    """One of a report's files, with where it is kept."""
    found = _rows(conn, """SELECT * FROM ops.report_file WHERE id = %(f)s::uuid AND report_id = %(r)s::uuid
                           AND removed_at IS NULL""", {"f": file, "r": report}) if _uuid(file) and _uuid(report) else []
    if not found:
        raise NotFound(tx("no such file"))
    return _file(found[0]) | {"path": file_path(found[0]["sha256"], found[0]["ext"])}


def remove_file(conn, author, report: str, file: str) -> dict:
    """Take a file off a report. It is kept in the store, and Undo puts it back."""
    gone = a_file(conn, report, file)
    conn.execute("UPDATE ops.report_file SET removed_at = now(), removed_by = %s WHERE id = %s::uuid", (str(author), file))
    _event(conn, author, "report", report, "report.file_removed", {"name": gone["name"]})
    return {"removed": gone["name"]}


def change(conn, author, report: str, said: dict) -> dict:
    """Say something else in a report; `covers` says anew which routes and parts it was on."""
    was = _kept(conn, report)
    now = _said(said.get("kind", was["kind"]), said.get("done_on", was["done_on"]), said.get("condition", was["condition"]),
                said.get("persons", was["persons"]), said.get("hours", was["hours"]), said.get("done", was["done"]),
                said.get("link", was["link"]), said.get("text", was["text"]), said.get("year_only", was["year_only"]))
    changed = [k for k, v in now.items() if v != was[k] and not (k == "hours" and v is not None and was[k] is not None
                                                                  and float(v) == float(was[k]))]
    if said.get("photos") and _of_it(conn, author, report, said["photos"]):
        changed.append("photos")
    if "covers" in said:
        kept = _covers(conn, said["covers"])
        conn.execute("DELETE FROM ops.report_part WHERE report_id = %s::uuid", (report,))
        _keep_covers(conn, report, kept)
        changed.append("covers")
    if not changed:
        return one(conn, report)
    conn.execute("""UPDATE ops.report SET kind = %(kind)s, done_on = %(done_on)s, year_only = %(year_only)s, text = %(text)s, condition = %(condition)s,
                        persons = %(persons)s, hours = %(hours)s, done = %(done)s, link = %(link)s,
                        updated_at = now(), updated_by = %(who)s WHERE id = %(id)s::uuid""",
                 {**now, "who": str(author), "id": report})
    _event(conn, author, "report", report, "report.changed", {"changed": changed})
    return one(conn, report)


def take_away(conn, author, report: str) -> dict:
    """Take a report away. The issues it said are done stay done; Undo brings the report back."""
    was = _kept(conn, report)
    conn.execute("DELETE FROM ops.report_part WHERE report_id = %s::uuid", (report,))
    conn.execute("DELETE FROM ops.report WHERE id = %s::uuid", (report,))
    _event(conn, author, "report", report, "report.taken_away", {"kind": was["kind"], "done_on": str(was["done_on"])})
    return {"taken_away": report}


# --- reading ------------------------------------------------------------------------------------------------------

def _coverage(conn, parts: list[dict]) -> list[dict]:
    """What each part of a report covers now: the stretches, their lines, and for parts where they begin and end."""
    if not parts:
        return []
    whole_edges = anchor.stands_for(conn, "edge", {str(e) for p in parts if not p["along"] for e in p["edge_ids"]})
    routes = anchor.stands_for(conn, "route", {str(p["route_id"]) for p in parts})
    codes = dict(conn.execute("SELECT id::text, code FROM core.route WHERE id = ANY(%s::uuid[]) AND status = 'active'",
                              ([r for v in routes.values() for r in v],)).fetchall())
    walked: dict[str, on_route.Route] = {}
    told = []
    for p in parts:
        route = anchor.one(routes.get(str(p["route_id"])))
        item = {"report": str(p["report_id"]), "route": {"id": route, "code": codes.get(route)} if route in codes else None,
                "whole": not p["along"], "parts": [], "edges": [], "lines": []}
        if not p["along"]:
            item["edges"] = list(dict.fromkeys(e for old in map(str, p["edge_ids"]) for e in whole_edges.get(old, [])))
        elif route in codes:
            r = walked.get(route) or walked.setdefault(route, on_route.Route(conn, route))
            now = [x for x in ({"from": a, "to": b} for a, b in
                               zip(*[iter(on_route.follow(conn, [e for x in p["along"] for e in (x["from"], x["to"])]))] * 2,
                                   strict=True)) if x["from"] and x["to"]]
            item["lines"], item["parts"], item["edges"] = on_route.drawn(conn, r, now)
        told.append(item)
    lines = dict(conn.execute("""
        SELECT e.id::text, ST_AsGeoJSON(ST_Transform(v.geom, 4326), 6)::json -> 'coordinates'
        FROM core.edge e JOIN core.edge_revision v ON v.id = e.current_revision_id
        WHERE e.id = ANY(%s::uuid[])""", ([e for t in told if t["whole"] for e in t["edges"]],)).fetchall())
    for t in told:
        if t["whole"]:
            t["lines"] = [lines[e] for e in t["edges"] if e in lines]
    return told


def _routes_of(conn, area: str | None, *, season: str = seasons.SUMMER) -> list[dict]:
    """The routes in use of the season asked for of an area (those added to it from another too), or of every area,
    with their stretches."""
    season = seasons.known(season)
    found = _rows(conn, """
        SELECT r.id::text, r.code, coalesce(r.name, '') AS name, array_agg(DISTINCT l.edge_id::text) AS edges
        FROM core.route r JOIN core.route_leg l ON l.route_id = r.id
        WHERE r.status = 'active' AND r.season = %(season)s AND r.discontinued_since IS NULL AND r.unpublished_why IS NULL
          AND (%(area)s::text IS NULL OR lower(left(r.code, 3)) = %(area)s OR r.id = ANY(%(added)s::uuid[]))
        GROUP BY r.id ORDER BY length(r.code), r.code""",
                  {"area": (area or "").lower() or None, "season": season,
                   "added": areas_of.added_to(conn, area, season=season) if area else []})
    return found


def _in_area(conn, area: str | None, told: list[dict], *, season: str = seasons.SUMMER) -> list[dict]:
    """The reports of the season asked for said in an area, or on a route added to it from another; of every area
    where none is asked for. A report is of the seasons of the routes it was said on (the summer's, if none)."""
    season = seasons.known(season)
    said_of: dict[str, set[str]] = {}
    for report, of in conn.execute("""
            SELECT DISTINCT p.report_id::text, r.season FROM ops.report_part p JOIN core.route r ON r.id = p.route_id
            WHERE p.report_id = ANY(%s::uuid[])""", ([t["id"] for t in told],)):
        said_of.setdefault(report, set()).add(of)
    told = [t for t in told if season in said_of.get(t["id"], {seasons.SUMMER})]
    if not area:
        return told
    more = set(areas_of.added_to(conn, area, season=season))
    return [t for t in told if t["area"] == area.lower() or any(c["route"] and c["route"]["id"] in more for c in t["covers"])]


def _shown(conn, reports: list[dict]) -> list[dict]:
    parts = _rows(conn, "SELECT * FROM ops.report_part WHERE report_id = ANY(%s::uuid[]) ORDER BY report_id, no",
                  ([r["id"] for r in reports],)) if reports else []
    covered = _coverage(conn, parts)
    files: dict[str, list[dict]] = {}
    for f in (_rows(conn, """SELECT * FROM ops.report_file WHERE report_id = ANY(%s::uuid[]) AND removed_at IS NULL
                              ORDER BY made_at""", ([r["id"] for r in reports],)) if reports else []):
        files.setdefault(str(f["report_id"]), []).append(_file(f))
    told = []
    for r in reports:
        mine = [c for c in covered if c["report"] == str(r["id"])]
        told.append({"id": str(r["id"]), "kind": r["kind"], "says": KINDS[r["kind"]], "done_on": r["done_on"], "year_only": r["year_only"],
                     "area": r["area"], "text": r["text"], "condition": r["condition"], "persons": r["persons"],
                     "hours": float(r["hours"]) if r["hours"] is not None else None, "done": r["done"], "link": r["link"],
                     "files": files.get(str(r["id"]), []),
                     "covers": [{"route": c["route"], "whole": c["whole"], "parts": c["parts"]} for c in mine],
                     "lines": [line for c in mine for line in c["lines"]], "edges": [e for c in mine for e in c["edges"]],
                     "made_at": r["made_at"], "made_by": r["made_by"], "updated_at": r["updated_at"], "updated_by": r["updated_by"]})
    return told


def listing(conn, area: str | None = None, route: str | None = None, *, season: str = seasons.SUMMER) -> list[dict]:
    """The reports of an area, of the season asked for, or of a route (those that cover some of it now): the latest
    done first."""
    rows = _rows(conn, "SELECT * FROM ops.report ORDER BY done_on DESC, made_at DESC")
    told = _shown(conn, rows) if route else _in_area(conn, area, _shown(conn, rows), season=season)
    if route:
        of = conn.execute("SELECT season FROM core.route WHERE id::text = %s", (route,)).fetchone()     # its own
        legs = {e for r in _routes_of(conn, None, season=of[0] if of else seasons.SUMMER) if r["id"] == route
                for e in r["edges"]}
        told = [t for t in told if legs & set(t["edges"])]
    return told


def one(conn, report: str) -> dict:
    """One report, with the issues it said are done, and what has happened to it."""
    told = _shown(conn, [_kept(conn, report)])[0]
    told["closed"] = _rows(conn, "SELECT id::text, kind, text FROM ops.entry WHERE closed_by = %(r)s::uuid ORDER BY made_at",
                           {"r": report})
    told["history"] = _rows(conn, """SELECT at, who, type, payload FROM ops.event WHERE subject = 'report' AND subject_id = %(r)s
                                     ORDER BY seq""", {"r": report})
    return told


def status(conn, area: str | None = None, maintainer: str | None = None, *, season: str = seasons.SUMMER) -> list[dict]:
    """Each route in use of an area, of the season asked for: when it was last inspected and last had a work party,
    whether that covered all of it or part, and whether it is due. Those due longest first. Each says who looks after
    it, and whether that is the maintainer asked for (`ours`; the home maintainer when none is asked for): another
    association's routes are in the tool, and are not theirs to report on."""
    routes = _routes_of(conn, area, season=season)
    whom = whose.looks_after(conn, [r["id"] for r in routes], maintainer or settings.home_maintainer)
    reports = _shown(conn, _rows(conn, "SELECT * FROM ops.report WHERE kind IN ('inspection', 'work') ORDER BY done_on DESC"))
    today = dt.date.today()
    told = []
    for r in routes:
        legs = set(r["edges"])
        item = {"id": r["id"], "code": r["code"], "name": r["name"], **whom.get(r["id"], {"ours": True, "maintainers": []})}
        for kind in ("inspection", "work"):
            mine = [x for x in reports if x["kind"] == kind and legs & set(x["edges"])]
            last = mine[0] if mine else None
            item[kind] = None if not last else {
                "done_on": last["done_on"], "year_only": last["year_only"], "report": last["id"], "condition": last["condition"],
                "all_of_it": legs <= set(last["edges"]), "years": round((today - last["done_on"]).days / 365.25, 1),
                "due": (today - last["done_on"]).days > DUE_YEARS[kind] * 365.25}
        told.append(item)
    return sorted(told, key=lambda x: (x["inspection"]["done_on"] if x["inspection"] else dt.date.min, x["code"]))


def coverage(conn, area: str | None, kind: str, *, season: str = seasons.SUMMER) -> list[dict]:
    """What the reports of a kind and of the season asked for cover, as lines with the day each was done: for a map
    that shows how long since, stretch by stretch. The latest are last, to be drawn on top."""
    if kind not in ("inspection", "work"):
        raise Invalid(tx("coverage is of inspections or work parties"))
    rows = _rows(conn, "SELECT * FROM ops.report WHERE kind = %(k)s ORDER BY done_on", {"k": kind})
    return [{"report": t["id"], "done_on": t["done_on"], "line": line}
            for t in _in_area(conn, area, _shown(conn, rows), season=season) for line in t["lines"]]


# --- what a year came to ------------------------------------------------------------------------------------------

def _metres(line: list) -> float:
    """The length of a line of longitudes and latitudes, on the sphere: what a part of a route a report covers is."""
    import math
    from itertools import pairwise

    m = 0.0
    for (a, b), (c, d) in pairwise(line):
        p1, p2 = math.radians(b), math.radians(d)
        h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(c - a) / 2) ** 2
        m += 2 * 6371008.8 * math.asin(math.sqrt(h))
    return m


def year(conn, year: int, area: str | None = None, today: dt.date | None = None) -> dict:
    """What a calendar year came to, for the annual report: per area, per association and in all, the inspections
    and work parties done (how many, the km of route they covered, the people and hours of the work parties), and the
    issues reported and done that year; for this year, also how many routes are due an inspection or a work party now.

    Km is ground: a stretch counts once however many reports covered it, the whole of it where a report covered the
    whole, and what was covered where it was a part. A report is of the associations that look after the routes it
    covered, and counts for each of them (its hours too): the sum over the associations may be more than all.
    """
    today = today or dt.date.today()
    start, end = dt.date(year, 1, 1), dt.date(year + 1, 1, 1)
    reports = {r["id"]: r for r in _rows(conn, """
        SELECT id::text, kind, done_on, area, persons, hours FROM ops.report
        WHERE kind IN ('inspection', 'work') AND done_on >= %(a)s AND done_on < %(b)s""", {"a": start, "b": end})}
    parts = _rows(conn, """SELECT report_id, route_id, along, edge_ids FROM ops.report_part
                           WHERE report_id = ANY(%(r)s::uuid[]) ORDER BY report_id, no""", {"r": list(reports)})
    covers = _coverage(conn, parts)
    if area:
        added = {r for s in seasons.SEASONS for r in areas_of.added_to(conn, area, season=s)}
        mine = {c["report"] for c in covers if c["route"] and c["route"]["id"] in added}
        reports = {i: r for i, r in reports.items() if r["area"] == area.lower() or i in mine}
        covers = [c for c in covers if c["report"] in reports]
    length = dict(conn.execute("""SELECT e.id::text, v.length_m FROM core.edge e JOIN core.edge_revision v ON v.id = e.current_revision_id
                                  WHERE e.id = ANY(%s::uuid[])""", ([e for c in covers if c["whole"] for e in c["edges"]],)).fetchall())
    spelt: dict[str, str] = {}
    of_route: dict[str, set[str]] = {}
    for route, names in conn.execute("""
            SELECT r.id::text, array_remove(r.maintainers || coalesce((SELECT array_agg(DISTINCT m) FROM core.route_leg l,
                       unnest(l.maintainers) m WHERE l.route_id = r.id), '{}'), NULL)
            FROM core.route r WHERE r.id = ANY(%s::uuid[])""", ([c["route"]["id"] for c in covers if c["route"]],)):
        for n in names or []:
            spelt.setdefault(whose.norm(n), n)
        of_route[route] = {whose.norm(n) for n in names or []} or {"not stated"}
    spelt.setdefault("not stated", tx("not stated"))

    rows: dict[tuple, dict] = {}

    def row(kind: str, key: str) -> dict:
        return rows.setdefault((kind, key), {"kind": kind, "key": key, "inspection": set(), "work": set(),
                                              "inspection_edges": set(), "work_edges": set(), "inspection_part_m": 0.0,
                                              "work_part_m": 0.0, "persons": 0, "hours": 0.0, "with_hours": 0,
                                              "reported": 0, "issues_done": 0, "due_inspection": None, "due_work": None})
    reports_of: dict[str, list[dict]] = {}
    for c in covers:
        reports_of.setdefault(c["report"], []).append(c)
    for rid, r in reports.items():
        mine = reports_of.get(rid, [])
        who = {a for c in mine if c["route"] for a in of_route.get(c["route"]["id"], set())}
        for kind, key in [("total", ""), ("area", r["area"]), *(("association", a) for a in who)]:
            x = row(kind, key)
            if rid in x[r["kind"]]:
                continue
            x[r["kind"]].add(rid)
            if r["kind"] == "work":
                x["persons"] += r["persons"] or 0
                x["hours"] += float(r["hours"] or 0)
                x["with_hours"] += r["hours"] is not None
        for c in mine:
            keys = [("total", ""), ("area", r["area"]), *(("association", a) for a in (of_route.get(c["route"]["id"], set()) if c["route"] else ()))]
            for kind, key in keys:
                x = row(kind, key)
                if c["whole"]:
                    x[f"{r['kind']}_edges"].update(c["edges"])
                else:
                    x[f"{r['kind']}_part_m"] += sum(_metres(line) for line in c["lines"])
    for a, reported, done in conn.execute("""
            SELECT area, count(*) FILTER (WHERE made_at >= %(a)s AND made_at < %(b)s),
                   count(*) FILTER (WHERE state = 'done' AND updated_at >= %(a)s AND updated_at < %(b)s)
            FROM ops.entry WHERE %(area)s::text IS NULL OR area = %(area)s GROUP BY area""",
            {"a": start, "b": end, "area": area.lower() if area else None}):
        for kind, key in (("total", ""), ("area", a)):
            x = row(kind, key)
            x["reported"] += reported
            x["issues_done"] += done
    now = start <= today < end
    if now:
        for item in status(conn, area):
            if not item.get("ours", True):
                continue
            for kind, key in (("total", ""), ("area", item["code"][:3].lower())):
                x = row(kind, key)
                for what in ("inspection", "work"):
                    due = item[what] is None or item[what]["due"]
                    x[f"due_{what}"] = (x[f"due_{what}"] or 0) + bool(due)
    told = []
    for (kind, key), x in rows.items():
        told.append({"kind": kind, "key": key,
                     "name": spelt.get(key, key) if kind == "association" else key.upper() if kind == "area" else tx("All"),
                     "inspections": len(x["inspection"]),
                     "inspected_km": round((sum(length.get(e, 0) for e in x["inspection_edges"]) + x["inspection_part_m"]) / 1000, 1),
                     "work_parties": len(x["work"]),
                     "work_km": round((sum(length.get(e, 0) for e in x["work_edges"]) + x["work_part_m"]) / 1000, 1),
                     "persons": x["persons"], "hours": round(x["hours"], 1), "with_hours": x["with_hours"],
                     "issues_reported": x["reported"], "issues_done": x["issues_done"],
                     "due_inspection": x["due_inspection"], "due_work": x["due_work"]})
    order = {"total": 0, "area": 1, "association": 2}
    told.sort(key=lambda t: (order[t["kind"]], -t["inspections"] - t["work_parties"], t["name"]))
    years = [y for (y,) in conn.execute("""SELECT DISTINCT extract(year FROM done_on)::int FROM ops.report
                                           WHERE kind IN ('inspection', 'work') ORDER BY 1 DESC""")]
    return {"year": year, "area": area.lower() if area else None, "now": now, "rows": told,
            "years": sorted({*years, today.year}, reverse=True)}


YEAR_COLUMNS = (("name", later("Who")), ("inspections", later("Inspections")), ("inspected_km", later("Km inspected")),
                ("work_parties", later("Work parties")), ("work_km", later("Km of work")), ("persons", later("People")),
                ("hours", later("Hours")), ("issues_reported", later("Issues reported")), ("issues_done", later("Issues done")),
                ("due_inspection", later("Routes due an inspection now")), ("due_work", later("Routes due a work party now")))


def year_csv(told: dict) -> str:
    """The year as a spreadsheet (CSV, with semicolons and a decimal comma, as a Norwegian spreadsheet reads it)."""
    import csv
    import io

    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow([tx("Year"), tx("Kind"), *(tx(label) for _, label in YEAR_COLUMNS)])
    kinds = {"total": tx("All"), "area": tx("Area"), "association": tx("Association")}
    def cell(v):
        if v is None:
            return ""
        if isinstance(v, float):
            return str(v).replace(".", ",")
        # A name a spreadsheet would take for a formula (=, +, -, @) is said as text: it is a name, not a sum.
        return f"'{v}" if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v
    for r in told["rows"]:
        w.writerow([told["year"], kinds[r["kind"]], *(cell(r[k]) for k, _ in YEAR_COLUMNS)])
    return out.getvalue()
