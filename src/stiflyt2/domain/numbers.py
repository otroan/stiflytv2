"""The register of route numbers: each route a number of its own, given once.

A route number in Turrutebasen is the word of whoever maintains the route, and nothing kept it from being given
twice (hul95 on hul24's line), from being left on stray bits (osl, osl1), or from being taken by two associations
in one area. Until DNT keeps a register of its own, this is it (Ole, 2026-12-10: "La oss bygge inn registeret i
verktøyet inntil videre"), for every area:

- A number is an area's three letters and a number, with a letter after it for a real alternative (har40a), and a
  v after that for the winter route that goes with the summer one (jot11v). A code with a / in it (hul19/2) is the
  tool's own for a piece of a route: provisional, and no number of the register.
- A number is taken when a route of ours has it or has had it (withdrawn or discontinued, or as an earlier code),
  when Turrutebasen has it for another line, whoever maintains that, or when it is kept back for a route to come.
  A number that is taken is not given to another route, also not once its route is withdrawn: books, signs and
  pages still name it. A route made again from the Turrutebasen route it was made from has its number back.
- The next free number of an area is one above the highest used there by anybody, letters left aside.
- A number may be kept back for a route to come, saying why (`core.route_number`). The route that takes it uses
  it up; one let go may be kept back again.

The register itself is worked out each time from what is there: our routes, their earlier codes, Turrutebasen's
routes of both seasons, and what is kept back.
"""
from __future__ import annotations

import re

from stiflyt2 import seasons
from stiflyt2.features import feature
from stiflyt2.refusals import Conflict, Invalid, NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

FEATURE = feature("numbers", "keep route numbers back for routes to come, and let them go",
                  "ask for route numbers to be added to your role")

FORM = re.compile(r"^([a-z]{3})([1-9][0-9]*)([a-z]?)(v?)$")
THEIRS = 0.5        # a Turrutebasen route at least this much of which is a route of ours is that route


def provisional(code: str) -> bool:
    """A code of the tool's own, for a piece of a route (hul19/2): no number of the register."""
    return "/" in (code or "")


def parse(code: str) -> tuple[str, int, str, bool] | None:
    """A number's area, number, letter and whether it is a winter route's; None where it is no number."""
    found = FORM.match((code or "").strip().lower())
    return (found.group(1), int(found.group(2)), found.group(3), bool(found.group(4))) if found else None


def order(code: str) -> tuple[str, int, str, int]:
    """What puts routes in the order of their numbers: jot9, jot10, ron35, ron35a, ron36. As `core.by_number` does."""
    found = re.match(r"([^0-9]*)([0-9]*)(.*)", (code or "").lower(), re.DOTALL)
    return found.group(1), int(found.group(2) or 0), found.group(3), len(code or "")


def _form(code: str) -> None:
    if parse(code) is None:
        raise Invalid(tx("a route number is an area's three letters and a number, with a letter after it for a real "
                         "alternative (har40a) and a v for a winter route (jot11v): {0} is none", code))


def _ours(conn, code: str, route_id: str | None) -> list[dict]:
    """Routes of ours other than this one that have the number, or have had it."""
    return _rows(conn, """
        SELECT r.id::text AS id, r.code, r.status, r.discontinued_since IS NOT NULL AS discontinued, false AS earlier,
               (SELECT array_agg(sr.external_id) FROM core.source_reference sr WHERE sr.subject_type = 'route'
                AND sr.subject_id = r.id AND sr.source_key = 'turrutebasen') AS numbers
        FROM core.route r WHERE lower(r.code) = lower(%(c)s) AND r.status IN ('active', 'retired')
          AND r.id IS DISTINCT FROM %(r)s::uuid
        UNION ALL
        SELECT r.id::text, r.code, r.status, r.discontinued_since IS NOT NULL, true, NULL
        FROM core.alias a JOIN core.route r ON r.id = a.subject_id
        WHERE a.subject_type = 'route' AND a.kind = 'code' AND lower(a.value) = lower(%(c)s)
          AND r.status IN ('active', 'retired') AND r.id IS DISTINCT FROM %(r)s::uuid""",
        {"c": code, "r": route_id})


def _turrutebasen(conn, code: str, route_id: str | None, gave_up: set[str] = frozenset()) -> list[dict]:
    """Turrutebasen's routes of either season with the number that are not this route of ours: neither made it nor
    lying mostly on it. A piece of Turrutebasen's that a route of ours was made from and that is withdrawn (fem6/1,
    a stray bit by Ellefsplass) is not: its number is asked off it already. Nor is what the routes that `gave_up` the
    number to this one were made from."""
    found = []
    for season in seasons.SEASONS:
        T = seasons.CANDIDATES[season]
        found += _rows(conn, f"""
            SELECT c.id, c.label, c.maintainers, round(c.length_m)::int AS metres, %(season)s AS season,
                   -- a route of ours in use made from it: a piece of Turrutebasen's number, made a route of its own
                   (SELECT y.code FROM core.source_reference sr JOIN core.route y ON y.id = sr.subject_id AND y.status = 'active'
                    WHERE sr.subject_type = 'route' AND sr.source_key = 'turrutebasen'
                      AND (sr.detail->>'candidate_id' = c.id OR sr.detail->>'label' = c.label)
                      AND y.id <> ALL(%(gave)s::uuid[])
                    ORDER BY y.code LIMIT 1) AS ours
            FROM source_index.{T.route} c
            WHERE lower(c.code) = lower(%(c)s)
              AND NOT EXISTS (SELECT 1 FROM core.source_reference sr JOIN core.route y ON y.id = sr.subject_id
                              WHERE sr.subject_type = 'route' AND sr.source_key = 'turrutebasen'
                                AND (y.id = %(r)s::uuid OR y.status = 'retired' OR y.id = ANY(%(gave)s::uuid[]))
                                AND (sr.detail->>'candidate_id' = c.id OR sr.detail->>'label' = c.label))
              AND (%(r)s::uuid IS NULL OR coalesce((
                    SELECT sum(t.length_m) FROM source_index.{T.route_segment} rs
                    JOIN source_index.{T.segment} t ON t.id = rs.segment_id
                    WHERE rs.route_id = c.id AND EXISTS (
                        SELECT 1 FROM core.source_reference ad JOIN core.route_leg l ON l.edge_id = ad.subject_id
                        WHERE ad.subject_type = 'edge' AND ad.source_key = 'turrutebasen'
                          AND ad.ref_type = 'adopted_from' AND ad.external_id = t.id AND l.route_id = %(r)s::uuid)),
                    0) < %(share)s * c.length_m)""",
            {"c": code, "r": route_id, "season": season, "share": THEIRS, "gave": list(gave_up)})
    return found


def _piece_of(conn, code: str, route_id: str | None) -> bool:
    """Whether the route is or has been a piece of the number: its code is, or was, the number with a stroke after."""
    return bool(route_id) and conn.execute("""
        SELECT EXISTS (SELECT 1 FROM core.route WHERE id = %(r)s AND starts_with(lower(code), lower(%(c)s) || '/'))
            OR EXISTS (SELECT 1 FROM core.alias WHERE subject_type = 'route' AND subject_id = %(r)s AND kind = 'code'
                       AND starts_with(lower(value), lower(%(c)s) || '/'))""", {"r": route_id, "c": code}).fetchone()[0]


def _kept(conn, code: str) -> dict | None:
    found = _rows(conn, """SELECT id::text, code, why, reserved_by, reserved_at FROM core.route_number
                           WHERE code = lower(%(c)s) AND route_id IS NULL AND released_at IS NULL""", {"c": code})
    return found[0] if found else None


def why_taken(conn, code: str, *, route_id: str | None = None, made_from: str | None = None,
              kept_back: bool = True) -> str | None:
    """Why a number may not be given to this route (`route_id`, None for one to come), in a sentence; None where
    it may. `made_from` is the Turrutebasen number a route is being made from: a route of ours that was made from
    it and withdrawn gives it back. A number kept back for a route to come is taken only with `kept_back`."""
    if provisional(code):
        return None
    ours = _ours(conn, code, route_id)
    # A piece of the number (hed1/bok) may have it once the route that had it has given it up for a code of a piece.
    gave_up = {o["id"] for o in ours if o["earlier"] and o["code"].lower().startswith(f"{code.lower()}/")} \
        if _piece_of(conn, code, route_id) else set()
    for other in ours:
        if other["id"] in gave_up:
            continue
        if made_from and other["status"] == "retired" and not other["earlier"] and made_from.lower() in (
                n.lower() for n in other["numbers"] or []):
            continue
        if other["earlier"]:
            return tx("{0} was the number of {1} before: a number is not given to another route", code, other["code"])
        if other["status"] == "retired":
            return tx("{0} was the number of a route that is withdrawn: a number is not given out again", code)
        return tx("the code {0} is already used by another of your routes", code)
    theirs = _turrutebasen(conn, code, route_id, gave_up)
    mine = [t for t in theirs if t["ours"]]
    if mine:
        # A piece of the same number that is a route of yours (ble3/2 beside ble3/3): yours to clear away first.
        return tx("{0} is held by {1}, a route of yours made from Turrutebasen's {2}: withdraw {1} saying why, or take "
                  "it into this route as a piece, first", code, mine[0]["ours"], mine[0]["label"])
    if theirs:
        who = sorted({m for t in theirs for m in t["maintainers"] or []})
        return tx("Turrutebasen has {0} for another line ({1}, maintained by {2}): a number is given once",
                  code, theirs[0]["label"], ", ".join(who) or tx("nobody named"))
    kept = _kept(conn, code) if kept_back else None
    if kept:
        return tx("{0} is kept back for a route to come: {1}", code, kept["why"])
    return None


def check(conn, code: str, *, route_id: str | None = None, made_from: str | None = None) -> None:
    """Refuse a number this route may not have. A number a person chooses is of the register's form; the one a
    route is made from (`made_from`) is Turrutebasen's own, and stands as it is."""
    if provisional(code):
        return
    if not (made_from and made_from.lower() == code.lower()):
        _form(code)
    why = why_taken(conn, code, route_id=route_id, made_from=made_from, kept_back=False)
    if why:
        raise Conflict(why)


def use(conn, code: str, route_id: str, author: str) -> None:
    """A route has taken the number: what was kept back for it is used up."""
    from stiflyt2.domain import routes

    if provisional(code):
        return
    found = conn.execute("""UPDATE core.route_number SET route_id = %s, used_at = now()
                            WHERE code = lower(%s) AND route_id IS NULL AND released_at IS NULL RETURNING id""",
                         (route_id, code)).fetchone()
    if found:
        routes._event(conn, author, "number.used", str(found[0]), {"code": code.lower(), "route": route_id},
                      subject="number")


def _highest(conn, area: str) -> int:
    """The highest number used in the area by anybody: our routes now and before, Turrutebasen, what is kept back."""
    codes = [c for (c,) in conn.execute("""
        SELECT code FROM core.route WHERE lower(code) LIKE %(a)s AND status IN ('active', 'retired')
        UNION SELECT value FROM core.alias WHERE subject_type = 'route' AND kind = 'code' AND lower(value) LIKE %(a)s
        UNION SELECT code FROM source_index.route WHERE lower(code) LIKE %(a)s
        UNION SELECT code FROM source_index.winter_route WHERE lower(code) LIKE %(a)s
        UNION SELECT code FROM core.route_number WHERE area = %(area)s""", {"a": f"{area}%", "area": area})]
    return max((p[1] for p in map(parse, codes) if p and p[0] == area), default=0)


def next_free(conn, area: str) -> str:
    """The number a new route of the area gets: one above the highest used there by anybody."""
    area = _area(area)
    return f"{area}{_highest(conn, area) + 1}"


def _area(area: str) -> str:
    area = (area or "").strip().lower()
    if not re.fullmatch(r"[a-z]{3}", area):
        raise Invalid(tx("an area is three letters, like jot"))
    return area


def keep_back(conn, area: str, author: str, why: str, code: str | None = None) -> dict:
    """Keep a number back for a route to come, saying why: the one given, or the next free one."""
    from stiflyt2.domain import routes

    area, why = _area(area), (why or "").strip()
    if not why:
        raise Invalid(tx("say what the number is kept back for"))
    code = (code or "").strip().lower() or next_free(conn, area)
    _form(code)
    if parse(code)[0] != area:
        raise Invalid(tx("{0} is no number of {1}", code, area))
    taken = why_taken(conn, code)
    if taken:
        raise Conflict(taken)
    kept = _rows(conn, """INSERT INTO core.route_number (code, area, why, reserved_by) VALUES (%s, %s, %s, %s)
                          RETURNING id::text, code, area, why, reserved_by, reserved_at""",
                 (code, area, why, str(author)))[0]
    routes._event(conn, author, "number.kept_back", kept["id"], {"code": code, "why": why}, subject="number")
    return kept


def let_go(conn, code: str, author: str) -> None:
    """Let a number that was kept back go: it may be kept back again, or given to a route."""
    from stiflyt2.domain import routes

    found = conn.execute("""UPDATE core.route_number SET released_by = %s, released_at = now()
                            WHERE code = lower(%s) AND route_id IS NULL AND released_at IS NULL RETURNING id""",
                         (str(author), code)).fetchone()
    if not found:
        raise NotFound(tx("{0} is not kept back", code))
    routes._event(conn, author, "number.let_go", str(found[0]), {"code": code.lower()}, subject="number")


def register(conn, area: str) -> dict:
    """The numbers of an area: each with what has it (a route of ours, now or before; Turrutebasen; kept back),
    numbers that are none (Turrutebasen's osl), numbers two have, and the next free one."""
    area = _area(area)
    ours = _rows(conn, """
        SELECT r.id::text, r.code, r.name, r.status, r.reviewed AS done, r.season,
               r.discontinued_since IS NOT NULL AS discontinued, r.unpublished_why IS NOT NULL AS unpublished
        FROM core.route r WHERE lower(r.code) LIKE %(a)s AND r.status IN ('active', 'retired') AND r.code NOT LIKE '%%/%%'
        ORDER BY r.status, r.updated_at DESC""", {"a": f"{area}%"})
    earlier = _rows(conn, """
        SELECT DISTINCT ON (lower(a.value)) lower(a.value) AS code, r.id::text, r.code AS now
        FROM core.alias a JOIN core.route r ON r.id = a.subject_id
        WHERE a.subject_type = 'route' AND a.kind = 'code' AND lower(a.value) LIKE %(a)s AND a.value NOT LIKE '%%/%%'
        ORDER BY lower(a.value), a.until DESC""", {"a": f"{area}%"})
    theirs = []
    for season in seasons.SEASONS:
        T = seasons.CANDIDATES[season]
        theirs += _rows(conn, f"""
            SELECT lower(c.code) AS code, c.label, c.name, c.maintainers, round(c.length_m)::int AS metres,
                   %(season)s AS season,
                   EXISTS (SELECT 1 FROM core.source_reference sr JOIN core.route y ON y.id = sr.subject_id
                           AND y.status = 'active'
                           WHERE sr.subject_type = 'route' AND sr.source_key = 'turrutebasen'
                             AND (sr.detail->>'candidate_id' = c.id OR sr.detail->>'label' = c.label)) AS made
            FROM source_index.{T.route} c WHERE lower(c.code) LIKE %(a)s ORDER BY c.label""",
            {"a": f"{area}%", "season": season})
    kept = _rows(conn, """SELECT code, why, reserved_by, reserved_at FROM core.route_number
                          WHERE area = %(area)s AND route_id IS NULL AND released_at IS NULL""", {"area": area})
    numbers: dict[str, dict] = {}

    def at(code: str) -> dict:
        return numbers.setdefault(code.lower(), {"code": code.lower(), "routes": [], "before": [],
                                                 "turrutebasen": [], "kept_back": None})

    for r in ours:
        at(r["code"])["routes"].append(r)
    for e in earlier:
        at(e["code"])["before"].append({"id": e["id"], "code": e["now"]})
    odd = []
    for t in theirs:
        (at(t["code"])["turrutebasen"] if parse(t["code"]) else odd).append(t)
    for k in kept:
        at(k["code"])["kept_back"] = k
    told = []
    for n in numbers.values():
        live = [r for r in n["routes"] if r["status"] == "active"]
        n["state"] = ("kept back" if n["kept_back"] else "in use" if live else "withdrawn" if n["routes"]
                      else "before" if n["before"] else "turrutebasen")
        n["twice"] = len(live) > 1        # two routes of ours have it (Turrutebasen's: `checks`)
        told.append(n)
    # A route of ours may have a code that is no number (jot03, of a route withdrawn long ago): listed last.
    told.sort(key=lambda n: (False, *parse(n["code"])[1:]) if parse(n["code"]) else (True, 0, n["code"], False))
    return {"area": area, "next": next_free(conn, area), "numbers": told,
            "not_numbers": [{"code": t["code"], "label": t["label"], "name": t["name"], "maintainers": t["maintainers"],
                             "metres": t["metres"], "season": t["season"]} for t in odd]}
