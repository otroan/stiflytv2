"""The winter: when each winter route is staked and open, and the tracks it was staked by (the feature `winter`;
M1 of the review of 2026-12, ADR-006 "What is left").

A winter route is open from a day to a day each winter, and is staked a little before; the area contact keeps the
days, here (decided 2026-12-22: UT.no is to read them from the trail base). A winter is named by the year its spring
is in: the winter 2027 is staked in February 2027 and closed after Easter. What is said of a route one winter is
kept apart from every other winter's, so that last year's days stay as they were.

The people who stake the routes hand in a GPX track of where they went. Added among the tracks (`ops/tracks.py`),
a track is tied to the routes and the winter it is the staking of: a route then says the tracks it was staked by,
and the day it was staked is the track's, where nobody has said it.

A route is kept by its id as it was, and read through what stands for it now (ADR-004): one taken into another is
followed. Every change is an event of operations, and can be taken back (`ops/undo.py`).
"""
from __future__ import annotations

import datetime as dt

from psycopg.types.json import Jsonb

from stiflyt2 import features, seasons
from stiflyt2.domain.places import Invalid, NotFound
from stiflyt2.ops import anchor
from stiflyt2.ops import areas as areas_of
from stiflyt2.say import day, tx
from stiflyt2.sql import is_uuid
from stiflyt2.sql import rows as _rows

features.feature("winter", "keep when the winter routes are staked and open, and tie the year's staking tracks to them",
                 "ask the route responsible for the feature `winter`")

STATES = ("open", "staked", "coming", "closed", "unknown")
FIELDS = ("staked_on", "opens", "closes", "note")
MOST_ROUTES = 500           # routes said of at once (an area has some 100 winter routes at most)


def winter_of(on: dt.date) -> int:
    """The winter a day belongs to: from July, the next spring's."""
    return on.year + 1 if on.month >= 7 else on.year


def _in_winter(winter: int, on: dt.date | None) -> bool:
    return on is None or dt.date(winter - 1, 7, 1) <= on <= dt.date(winter, 6, 30)


def state(period: dict | None, on: dt.date) -> str:
    """Where a route stands on a day by what is said of it that winter: open, staked (and not open yet), coming
    (a day is set, not reached), closed (for the winter), or unknown (nothing is said)."""
    if not period or not (period.get("opens") or period.get("closes") or period.get("staked_on")):
        return "unknown"
    opens, closes, staked = period.get("opens"), period.get("closes"), period.get("staked_on")
    if closes and on > closes:
        return "closed"
    if opens and opens <= on:
        return "open"
    if staked and staked <= on:
        return "staked"
    return "coming"


def _event(conn, author, route: str, type_: str, payload: dict) -> None:
    conn.execute("""INSERT INTO ops.event (who, through, subject, subject_id, type, payload)
                    VALUES (%s, %s, 'route', %s, %s, %s)""",
                 (str(author), getattr(author, "through", "viewer"), route, type_, Jsonb(payload)))


def _winter_routes(conn, area: str) -> list[dict]:
    """The winter routes of an area in use (those added to it from another too), with their codes and names."""
    added = areas_of.added_to(conn, area, season=seasons.WINTER)
    return _rows(conn, """
        SELECT r.id::text AS id, r.code, r.name, r.discontinued_since IS NOT NULL AS discontinued
        FROM core.route r WHERE r.status = 'active' AND r.season = %(winter)s
          AND (lower(left(r.code, 3)) = %(area)s OR r.id = ANY(%(added)s::uuid[]))
        ORDER BY length(r.code), r.code""", {"winter": seasons.WINTER, "area": area.lower(), "added": added})


def _kept(conn, winter: int) -> dict[str, dict]:
    """What is said of each route one winter, by the id of the route that stands for it now."""
    rows = _rows(conn, """SELECT route_id::text AS route, staked_on, opens, closes, note, updated_at, updated_by
                          FROM ops.winter_period WHERE winter = %(w)s""", {"w": winter})
    now = anchor.stands_for(conn, "route", {r["route"] for r in rows})
    out: dict[str, dict] = {}
    for r in rows:
        for route in now.get(r.pop("route"), []):
            out[route] = r
    return out


def _tracks(conn, winter: int) -> dict[str, list[dict]]:
    """The tracks each route was staked by one winter, by the id of the route that stands for it now."""
    rows = _rows(conn, """
        SELECT s.route_id::text AS route, t.id::text AS track, t.name, l.started_at
        FROM ops.staking_track s JOIN ops.track t ON t.id = s.track_id
        LEFT JOIN ops.track_line l ON l.track_id = t.id AND l.key = t.line_key
        WHERE s.winter = %(w)s ORDER BY l.started_at NULLS LAST, t.name""", {"w": winter})
    now = anchor.stands_for(conn, "route", {r["route"] for r in rows})
    out: dict[str, list[dict]] = {}
    for r in rows:
        for route in now.get(r.pop("route"), []):
            out.setdefault(route, []).append(r)
    return out


def _told(period: dict | None, tracks: list[dict], on: dt.date) -> dict:
    p = period or {}
    return {"staked_on": p.get("staked_on"), "opens": p.get("opens"), "closes": p.get("closes"), "note": p.get("note"),
            "updated_at": p.get("updated_at"), "updated_by": p.get("updated_by"), "state": state(period, on),
            "tracks": tracks}


def periods(conn, area: str, winter: int | None = None, on: dt.date | None = None) -> dict:
    """The winter routes of an area, each with what is said of it the winter asked for (this one, if none) and where
    it stands on the day asked for (today), and the tracks it was staked by."""
    on = on or dt.date.today()
    winter = winter or winter_of(on)
    kept, tracks = _kept(conn, winter), _tracks(conn, winter)
    routes = [{**r, **_told(kept.get(r["id"]), tracks.get(r["id"], []), on)} for r in _winter_routes(conn, area)]
    counts = {s: sum(1 for r in routes if r["state"] == s) for s in STATES}
    return {"area": area.lower(), "winter": winter, "on": on, "routes": routes, "counts": counts}


def of_route(conn, route: str, on: dt.date | None = None) -> dict:
    """What is said of a winter route, this winter and the winters before, newest first."""
    on = on or dt.date.today()
    found = _rows(conn, "SELECT id::text, code, season FROM core.route WHERE id = %(r)s::uuid AND status = 'active'",
                  {"r": route}) if is_uuid(route) else []
    if not found:
        raise NotFound(tx("no such route"))
    if found[0]["season"] != seasons.WINTER:
        return {"route": found[0]["id"], "winter": None, "this": None, "before": []}
    # The route's own id and those it stands for (one it was taken into keeps theirs).
    ids = [found[0]["id"], *[i for (i,) in conn.execute(
        """SELECT DISTINCT route_id::text FROM ops.winter_period WHERE route_id <> %(r)s::uuid
           UNION SELECT DISTINCT route_id::text FROM ops.staking_track WHERE route_id <> %(r)s::uuid""",
        {"r": found[0]["id"]})]]
    mine = {i for i, now in anchor.stands_for(conn, "route", ids).items() if found[0]["id"] in now}
    rows = _rows(conn, """SELECT winter, staked_on, opens, closes, note, updated_at, updated_by FROM ops.winter_period
                          WHERE route_id = ANY(%(ids)s::uuid[]) ORDER BY winter DESC""", {"ids": list(mine)})
    tracks = _rows(conn, """
        SELECT s.winter, t.id::text AS track, t.name, l.started_at
        FROM ops.staking_track s JOIN ops.track t ON t.id = s.track_id
        LEFT JOIN ops.track_line l ON l.track_id = t.id AND l.key = t.line_key
        WHERE s.route_id = ANY(%(ids)s::uuid[]) ORDER BY l.started_at NULLS LAST""", {"ids": list(mine)})
    by_winter = {r["winter"]: r for r in rows}
    winter = winter_of(on)
    told = [{"winter": w, **_told(by_winter.get(w), [{k: t[k] for k in ("track", "name", "started_at")}
                                                       for t in tracks if t["winter"] == w], on)}
            for w in sorted({*by_winter, *(t["winter"] for t in tracks)}, reverse=True)]
    this = next((t for t in told if t["winter"] == winter), {"winter": winter, **_told(None, [], on)})
    return {"route": found[0]["id"], "winter": winter, "this": this, "before": [t for t in told if t["winter"] < winter]}


def _routes(conn, routes: list[str]) -> list[dict]:
    """The winter routes in use asked for, by id or code."""
    if not routes or len(routes) > MOST_ROUTES:
        raise Invalid(tx("say which routes, at most {0}", MOST_ROUTES))
    ids = [r for r in routes if is_uuid(r)]
    codes = [r.lower() for r in routes if not is_uuid(r)]
    found = _rows(conn, """SELECT id::text, code, season FROM core.route
                           WHERE status = 'active' AND (id = ANY(%(ids)s::uuid[]) OR lower(code) = ANY(%(codes)s))""",
                  {"ids": ids, "codes": codes})
    if len(found) < len(set(routes)):
        raise NotFound(tx("not every route asked for is a route of ours in use"))
    summer = [f["code"] for f in found if f["season"] != seasons.WINTER]
    if summer:
        raise Invalid(tx("only a winter route is staked and opened: {0} is of the summer", ", ".join(summer)))
    return found


def say(conn, author, routes: list[str], winter: int, said: dict) -> dict:
    """Say of routes one winter when they are staked, from when and until when they are open, and a word on them:
    what is in `said` (`staked_on`, `opens`, `closes`, `note`) is set, None takes it away, what is not in it stays.
    A route with nothing left said of it that winter has nothing kept."""
    if not isinstance(winter, int) or not 2000 <= winter <= 2200:
        raise Invalid(tx("a winter is the year its spring is in, as 2027"))
    unknown = set(said) - set(FIELDS)
    if unknown or not said:
        raise Invalid(tx("say one or more of {0}", ", ".join(FIELDS)))
    for key in ("staked_on", "opens", "closes"):
        if key in said and not _in_winter(winter, said[key]):
            raise Invalid(tx("{0} is not in the winter {1}: from 1 July {2} until 30 June {1}", day(said[key]), winter,
                             winter - 1))
    if "note" in said:
        said = {**said, "note": (said["note"] or "").strip()[:400] or None}
    found = _routes(conn, routes)
    for r in found:
        was = _rows(conn, """SELECT id::text, staked_on, opens, closes, note FROM ops.winter_period
                             WHERE route_id = %(r)s::uuid AND winter = %(w)s""", {"r": r["id"], "w": winter})
        now = {k: (was[0][k] if was else None) for k in FIELDS} | said
        if now["opens"] and now["closes"] and now["closes"] < now["opens"]:
            raise Invalid(tx("{0} would close before it opens", r["code"]))
        if not any(now.values()):
            if was:
                conn.execute("DELETE FROM ops.winter_period WHERE id = %s::uuid", (was[0]["id"],))
        elif was:
            conn.execute("""UPDATE ops.winter_period SET staked_on = %(staked_on)s, opens = %(opens)s,
                                   closes = %(closes)s, note = %(note)s, updated_at = now(), updated_by = %(who)s
                            WHERE id = %(id)s::uuid""", {**now, "who": str(author), "id": was[0]["id"]})
        else:
            conn.execute("""INSERT INTO ops.winter_period (route_id, winter, staked_on, opens, closes, note, updated_by)
                            VALUES (%(r)s::uuid, %(w)s, %(staked_on)s, %(opens)s, %(closes)s, %(note)s, %(who)s)""",
                         {**now, "r": r["id"], "w": winter, "who": str(author)})
        _event(conn, author, r["id"], "winter.said", {"route": r["code"], "winter": winter,
                                                       **{k: str(v) if isinstance(v, dt.date) else v for k, v in said.items()}})
    return {"winter": winter, "routes": [r["code"] for r in found]}


# --- the year's staking tracks ---------------------------------------------------------------------------------------

def _track(conn, track: str) -> dict:
    found = _rows(conn, """SELECT t.id::text, t.name, t.area, l.started_at, t.made_at FROM ops.track t
                           LEFT JOIN ops.track_line l ON l.track_id = t.id AND l.key = t.line_key
                           WHERE t.id = %(t)s::uuid""", {"t": track}) if is_uuid(track) else []
    if not found:
        raise NotFound(tx("no such track"))
    return found[0]


def staking_of(conn, track: str) -> dict:
    """What a track is the staking of: the routes it is tied to and the winter; and the winter routes it follows,
    to be tied to."""
    from stiflyt2.ops import tracks

    t = _track(conn, track)
    tied = _rows(conn, """SELECT s.route_id::text AS route, s.winter FROM ops.staking_track s
                          WHERE s.track_id = %(t)s::uuid""", {"t": t["id"]})
    now = anchor.stands_for(conn, "route", {r["route"] for r in tied})
    ids = {i for r in tied for i in now.get(r["route"], [])}
    codes = dict(conn.execute("SELECT id::text, code FROM core.route WHERE id = ANY(%s::uuid[])", (list(ids),)).fetchall())
    winter = tied[0]["winter"] if tied else winter_of((t["started_at"] or t["made_at"]).date())
    areas = [t["area"]] if t["area"] else []
    follows = [c for c in tracks.followed(conn, t["id"], areas)["routes"] if seasons.of_code(c) == seasons.WINTER]
    ours = {c.lower(): (i, c) for i, c in conn.execute(
        "SELECT id::text, code FROM core.route WHERE status = 'active' AND season = %s AND lower(code) = ANY(%s)",
        (seasons.WINTER, [c.lower() for c in follows])).fetchall()}
    return {"track": t["id"], "winter": winter, "on": (t["started_at"] or None) and t["started_at"].date(),
            "routes": sorted(({"id": i, "code": codes.get(i, "")} for i in ids), key=lambda r: (len(r["code"]), r["code"])),
            "follows": [{"id": ours[c.lower()][0], "code": ours[c.lower()][1]} for c in follows if c.lower() in ours]}


def tie(conn, author, track: str, routes: list[str], winter: int | None = None) -> dict:
    """Say a track is where routes were staked one winter (the winter of the day it was walked, if none is said).
    A route whose staking day is not said that winter is said to be staked that day."""
    t = _track(conn, track)
    walked = (t["started_at"] or t["made_at"]).date()
    winter = winter or winter_of(walked)
    found = _routes(conn, routes)
    for r in found:
        if conn.execute("""SELECT 1 FROM ops.staking_track WHERE track_id = %s::uuid AND route_id = %s::uuid""",
                        (t["id"], r["id"])).fetchone():
            continue
        conn.execute("""INSERT INTO ops.staking_track (track_id, route_id, winter, tied_by)
                        VALUES (%s::uuid, %s::uuid, %s, %s)""", (t["id"], r["id"], winter, str(author)))
        _event(conn, author, r["id"], "winter.track_tied", {"route": r["code"], "winter": winter, "track": t["name"]})
        if t["started_at"] and _in_winter(winter, walked) and not conn.execute(
                """SELECT staked_on FROM ops.winter_period WHERE route_id = %s::uuid AND winter = %s
                   AND staked_on IS NOT NULL""", (r["id"], winter)).fetchone():
            say(conn, author, [r["id"]], winter, {"staked_on": walked})
    return staking_of(conn, t["id"])


def untie(conn, author, track: str, route: str) -> dict:
    """Say a track is not the staking of a route after all. The staking day it gave stays: undo takes it back."""
    t = _track(conn, track)
    tied = _rows(conn, "SELECT id::text, route_id::text AS route FROM ops.staking_track WHERE track_id = %(t)s::uuid",
                 {"t": t["id"]})
    now = anchor.stands_for(conn, "route", {r["route"] for r in tied})
    gone = [r["id"] for r in tied if route in now.get(r["route"], [])]
    if not gone:
        raise NotFound(tx("the track is not tied to that route"))
    conn.execute("DELETE FROM ops.staking_track WHERE id = ANY(%s::uuid[])", (gone,))
    code = conn.execute("SELECT code FROM core.route WHERE id = %s::uuid", (route,)).fetchone()
    _event(conn, author, route, "winter.track_untied", {"route": code[0] if code else route, "track": t["name"]})
    return staking_of(conn, t["id"])


def this_winter(conn, on: dt.date | None = None) -> dict[str, dict]:
    """Every winter route's days this winter, by route id: for the trail base, the map and whoever asks for all."""
    on = on or dt.date.today()
    winter = winter_of(on)
    return {route: {"winter": winter, **{k: p[k] for k in ("staked_on", "opens", "closes")}, "state": state(p, on)}
            for route, p in _kept(conn, winter).items()}
