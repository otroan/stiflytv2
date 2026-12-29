"""What to ask Kartverket to change in Turrutebasen.

The difference between what is yours and the Turrutebasen that is loaded now,
told per segment by Turrutebasen's own id (`lokalid`) and in its own attribute
names (`merking`, `skilting`, `rutefolger`, `rutenummer`, `rutenavn`). Nothing
is stored: when Kartverket has made a change and it has been imported, that
correction is no longer in the list.
"""
from __future__ import annotations

import re

from stiflyt2 import height, seasons
from stiflyt2.domain import changesets, routes, whose
from stiflyt2.say import later, listed, tx
from stiflyt2.sql import rows as _rows

OFFSET_M = 1.0    # a line that has moved less than this is not reported
COVERED = 0.95    # a withdrawn route this much of which other routes of yours run over was one number too many
STRAY_M = 100     # and so was a withdrawn route shorter than this: a number on a stray bit of line, never a route

_LAID_ON = {"fkb_wfs": later("the mapped path (FKB)"), "vegnett": later("the road centre line (NVDB)")}
_FOLLOWS = {"water": "VV"}      # where a kind of ours has a value of rutefolger
_KIND = {"trail": later("path"), "tractor_road": later("tractor road"), "road": later("road"), "glacier": later("glacier"),
         "water": later("water"), "off_trail": later("no path, in terrain"), "connector": later("short link on foot"),
         "other": later("other")}


def _why(said: str | None) -> str | None:
    """Why a number comes off, which the question to the database words, in the language asked."""
    since = said and re.fullmatch(r"discontinued since (\S+): (.*)", said, flags=re.DOTALL)
    hidden = said and re.fullmatch(r"not published: (.*)", said, flags=re.DOTALL)
    gone = said and re.fullmatch(r"withdrawn: (.*)", said, flags=re.DOTALL)
    return (tx("discontinued since {0}: {1}", *since.groups()) if since
            else tx("not published: {0}", hidden.group(1)) if hidden
            else tx("withdrawn: {0}", gone.group(1)) if gone else said)


def _loop(metres, place) -> str:
    return (tx("Remove the segment: it is {0} m long and it begins and ends at the same junction, the arrival point of {1}",
               metres, place) if place else
            tx("Remove the segment: it is {0} m long and it begins and ends at the same junction", metres))
_YES = {True: "JA", False: "NEI"}
_ASSOCIATION = whose.NORM_SQL.format(m="x")    # an association, however it is spelt


def _merking(marked: bool, marks: tuple[str, ...]) -> str:
    """What merking is asked for a stretch marked or not: in the winter, staked for the season (SM)."""
    return marks[0] if marked else "NEI"


def _marked_as_said(marked: bool, merking: str | None, marks: tuple[str, ...]) -> bool:
    """Whether Turrutebasen's merking says what you say: marked by any of the season's values (JA or SM in the
    winter, a trail marked for good being marked too)."""
    return merking in marks if marked else merking == "NEI"


def corrections(conn, area: str | None = None, srid: int = 4326, *, season: str = seasons.SUMMER,
                lines: bool = True) -> list[dict]:
    """Every change to Turrutebasen that follows from your routes of a season, for one area prefix or for all.

    Kinds of change: geometry, attributes, delete (a segment that is no stretch
    at all), remove from route, add to route, new segment, route attribute (who
    maintains it, grading), route name, route code.

    Of the summer's routes, what Turrutebasen's foot routes (fotrute) are to become; of the winter's, what its
    ski trails (skiloype) are, where DNT's winter routes are: each against its own layer, by that layer's ids, and
    each correction says which layer it is about. A winter route's line is its normal line: where it is staked
    in a given winter is not told.

    With `lines` false, the lines are left out (None): for a list, which shows where each is and what it says.
    """
    season = seasons.known(season)
    T = seasons.CANDIDATES[season]
    digits = 7 if srid == 4326 else 2
    params = {"area": (area or "").lower(), "srid": srid, "digits": digits, "season": season, "lines": lines}
    out: list[dict] = []

    def add(change, text, *, lokalid=None, versjonid=None, rutenummer=(), was=None, now=None,
            geometry=None, was_geometry=None, at=None, **more):
        out.append({"change": change, "layer": T.layer, "lokalid": lokalid, "versjonid": versjonid,
                    "rutenummer": sorted(rutenummer), "text": text, "was": was or {},
                    "now": now or {}, "geometry": geometry, "was_geometry": was_geometry,
                    "lon": at[0] if at else None, "lat": at[1] if at else None, **more})

    # Segments that have become stretches of yours: has the line or what is said about it changed?
    segments = _rows(conn, f"""
        SELECT t.id AS lokalid, t.attrs->>'versjonid' AS versjonid, t.codes,
               bool_or(e.status = 'active') AS live, count(*) FILTER (WHERE e.status = 'active') AS parts,
               -- A route of yours whose number stays in Turrutebasen runs along it: its line and marks are asked about.
               bool_or(e.status = 'active' AND EXISTS (
                   SELECT 1 FROM core.route_leg l JOIN core.route y ON y.id = l.route_id AND y.status = 'active'
                   WHERE l.edge_id = e.id AND y.discontinued_since IS NULL AND y.unpublished_why IS NULL)) AS kept,
               -- A person took it away: a bit of Turrutebasen that is no route of yours.
               bool_or(e.status = 'retired' AND EXISTS (
                   SELECT 1 FROM history.event ev WHERE ev.subject_type = 'edge' AND ev.subject_id = e.id
                     AND ev.type = 'edge.taken_away')) AS taken_away,
               array_agg(DISTINCT r.kind) FILTER (WHERE e.status = 'active') AS kinds,
               array_agg(DISTINCT r.marked) FILTER (WHERE e.status = 'active') AS marked,
               array_agg(DISTINCT r.signed) FILTER (WHERE e.status = 'active') AS signed,
               coalesce(bool_and(r.a_node = r.b_node) FILTER (WHERE e.status = 'active'), false) AS loop,
               t.attrs->>'merking' AS merking, t.attrs->>'skilting' AS skilting,
               t.attrs->>'rutefolger' AS rutefolger,
               ST_HausdorffDistance(ST_LineMerge(ST_Collect(r.geom) FILTER (WHERE e.status = 'active')),
                                    t.geom) AS moved,
               round(t.length_m)::int AS was_m,
               round(sum({routes._LEN}) FILTER (WHERE e.status = 'active'))::int AS now_m,
               CASE WHEN %(lines)s THEN ST_AsGeoJSON(ST_Transform(ST_LineMerge(ST_Collect(r.geom) FILTER (WHERE e.status = 'active')),
                                         %(srid)s), %(digits)s)::json END AS geometry,
               CASE WHEN %(lines)s THEN ST_AsGeoJSON(ST_Transform(t.geom, %(srid)s), %(digits)s)::json END AS was_geometry,
               ARRAY[ST_X(c.p), ST_Y(c.p)] AS at,
               (SELECT array_agg(DISTINCT x.source_key) FROM core.source_reference x
                JOIN core.edge xe ON xe.id = x.subject_id AND xe.status = 'active'
                JOIN core.source_reference own ON own.subject_type = 'edge' AND own.subject_id = xe.id
                     AND own.source_key = 'turrutebasen' AND own.external_id = t.id
                WHERE x.subject_type = 'edge' AND x.ref_type = 'traced') AS laid_on,
               (array_agg(p.name) FILTER (WHERE p.name IS NOT NULL))[1] AS place
        FROM core.source_reference sr JOIN core.edge e ON e.id = sr.subject_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        JOIN source_index.{T.segment} t ON t.id = sr.external_id
        LEFT JOIN core.node n ON n.id = r.b_node
        LEFT JOIN core.place p ON p.id = n.place_id AND p.status = 'confirmed',
             LATERAL (SELECT ST_Transform(ST_LineInterpolatePoint(ST_GeometryN(t.geom, 1), 0.5), 4326) AS p) c
        WHERE sr.subject_type = 'edge' AND sr.source_key = 'turrutebasen' AND sr.ref_type = 'adopted_from'
          AND e.status <> 'undone' AND e.season = %(season)s
          AND (%(area)s = '' OR EXISTS (SELECT 1 FROM unnest(t.codes) code
                                        WHERE code ~ ('^' || %(area)s || '[0-9]')))
        GROUP BY t.id, c.p ORDER BY t.id""", params)
    gone = set()
    for s in segments:
        about = {"lokalid": s["lokalid"], "versjonid": s["versjonid"], "rutenummer": s["codes"],
                 "at": s["at"]}
        if not s["live"] and (s["was_m"] >= 2 * routes.ACCESS_M or s["taken_away"]):
            continue        # a real stretch no route of yours uses any more, or one taken away: told per route below
        if s["loop"] or not s["live"]:
            add("delete", _loop(s["was_m"], s["place"]),
                geometry=s["was_geometry"], was={"length_m": s["was_m"]}, **about)
            gone.add(s["lokalid"])
            continue
        if not s["kept"]:
            continue        # its numbers are asked off, below; where it lies and how it is marked is nobody's to say
        if s["moved"] > OFFSET_M:
            onto = listed(tx(_LAID_ON.get(k, k)) for k in sorted(s["laid_on"] or []))
            add("geometry",
                tx("Move the line: it lies up to {0} m from where it should, and becomes {1} m from {2} m. Laid on {3}",
                   format(s["moved"], ".0f"), s["now_m"], s["was_m"], onto) if onto else
                tx("Move the line: it lies up to {0} m from where it should, and becomes {1} m from {2} m",
                   format(s["moved"], ".0f"), s["now_m"], s["was_m"]),
                geometry=s["geometry"], was_geometry=s["was_geometry"], offset_m=round(s["moved"], 1),
                was={"length_m": s["was_m"]}, now={"length_m": s["now_m"]}, **about)
        if len(s["kinds"]) > 1 or len(s["marked"]) > 1 or len(s["signed"]) > 1:
            # You have divided the segment and its parts are not alike: say so, part by part.
            parts = _rows(conn, f"""
                SELECT r.kind, r.marked, r.signed, round({routes._LEN})::int AS metres
                FROM core.source_reference sr JOIN core.edge e ON e.id = sr.subject_id AND e.status = 'active'
                JOIN core.edge_revision r ON r.id = e.current_revision_id
                WHERE sr.subject_type = 'edge' AND sr.source_key = 'turrutebasen'
                  AND sr.ref_type = 'adopted_from' AND sr.external_id = %(id)s
                ORDER BY (sr.detail->>'from')::float8 NULLS FIRST""", {"id": s["lokalid"]})
            told = "; ".join(f"{p['metres']} m {tx(_KIND.get(p['kind'], p['kind']))}"
                             + ("" if p["marked"] is None else ", merking " + _merking(p["marked"], T.marks))
                             + ("" if p["signed"] is None else ", skilting " + _YES[p["signed"]])
                             for p in parts)
            add("attributes", tx("Divide the segment, its parts are not alike: {0}", told),
                geometry=s["geometry"], now={"parts": told}, **about)
            continue
        kind, marked, signed = s["kinds"][0], s["marked"][0], s["signed"][0]
        was, now = {}, {}
        if marked is not None and not _marked_as_said(marked, s["merking"], T.marks):
            was["merking"], now["merking"] = s["merking"], _merking(marked, T.marks)
        if signed is not None and _YES[signed] != s["skilting"]:
            was["skilting"], now["skilting"] = s["skilting"], _YES[signed]
        follows = _FOLLOWS.get(kind)
        if (kind != "trail" and follows != s["rutefolger"]) or (
                s["rutefolger"] == "VV" and kind != "water"):
            was["rutefolger"], now["rutefolger"] = s["rutefolger"], follows or f"({tx(_KIND[kind])})"
        if now:
            add("attributes", tx("Change {0}", "; ".join(
                tx("{0} from {1} to {2}", k, was[k] or tx("nothing"), now[k]) for k in now)),
                geometry=s["geometry"], was=was, now=now, **about)

    # Routes: which segments they run over, and what they are called. A route laid out here that Turrutebasen
    # has no number for (hul3b, where hul3 was two routes) is new to it, under its own number: once that
    # number is settled.
    made = _rows(conn, f"""
        SELECT * FROM (
        SELECT r.id::text AS id, r.code, r.code_provisional, r.name, r.reviewed, r.grading,
               {"c.grading" if T.grades else "NULL::text"} AS gradering, sr.external_id AS rutenummer,
               coalesce(c.id, l.id) AS candidate, coalesce(c.name, l.name, sr.detail->>'name') AS rutenavn,
               false AS new
        FROM core.route r
        JOIN core.source_reference sr ON sr.subject_type = 'route' AND sr.subject_id = r.id
                                     AND sr.source_key = 'turrutebasen'
        LEFT JOIN source_index.{T.route} c ON c.id = sr.detail->>'candidate_id'
        LEFT JOIN source_index.{T.route} l ON c.id IS NULL AND l.label = sr.detail->>'label'
        WHERE r.status = 'active' AND r.season = %(season)s AND r.discontinued_since IS NULL
          AND r.unpublished_why IS NULL      -- not published: nothing is added for it; its number is asked off, below
          AND (%(area)s = '' OR lower(sr.external_id) ~ ('^' || %(area)s || '[0-9]'))
        UNION ALL
        SELECT r.id::text, r.code, r.code_provisional, r.name, r.reviewed, r.grading, NULL::text, r.code,
               NULL::text, NULL::text, true
        FROM core.route r
        WHERE r.status = 'active' AND r.season = %(season)s AND r.discontinued_since IS NULL
          AND r.unpublished_why IS NULL AND NOT r.code_provisional
          AND NOT EXISTS (SELECT 1 FROM core.source_reference sr WHERE sr.subject_type = 'route'
                          AND sr.subject_id = r.id AND sr.source_key = 'turrutebasen')
          AND (%(area)s = '' OR lower(r.code) ~ ('^' || %(area)s || '[0-9]'))) m
        ORDER BY length(m.code), m.code""", params)
    ids = sorted({m["id"] for m in made})
    legs = _rows(conn, f"""
        SELECT l.route_id::text AS route, e.id::text AS edge, ad.external_id AS lokalid, t.codes,
               t.attrs->>'versjonid' AS versjonid, rv.kind, round(rv.length_m)::int AS metres,
               {routes.abroad('rv.geom')} AS abroad,
               CASE WHEN %(lines)s THEN ST_AsGeoJSON(ST_Transform(rv.geom, %(srid)s), %(digits)s)::json END AS geometry,
               ARRAY[ST_X(c.p), ST_Y(c.p)] AS at
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision rv ON rv.id = e.current_revision_id
        LEFT JOIN core.source_reference ad ON ad.subject_type = 'edge' AND ad.subject_id = e.id
             AND ad.source_key = 'turrutebasen' AND ad.ref_type = 'adopted_from'
        LEFT JOIN source_index.{T.segment} t ON t.id = ad.external_id,
             LATERAL (SELECT ST_Transform(ST_LineInterpolatePoint(rv.geom, 0.5), 4326) AS p) c
        WHERE l.route_id = ANY(%(ids)s::uuid[])""", {**params, "ids": ids})
    numbers: dict[str, set] = {}        # route -> the Turrutebasen codes it was made from
    for m in made:
        numbers.setdefault(m["id"], set()).add(m["rutenummer"])
    used: dict[str, set] = {}           # Turrutebasen code -> segments your routes with that code use
    added: set[tuple] = set()
    lacking: dict[str, set] = {}        # a stretch Turrutebasen has no segment for -> the numbers that run along it
    legs = [leg for leg in legs if not (leg["lokalid"] is None and leg["abroad"])]     # Turrutebasen is Norway's
    for leg in legs:
        if leg["lokalid"] is None:
            lacking.setdefault(leg["edge"], set()).update(numbers[leg["route"]])
    for leg in legs:
        codes = numbers[leg["route"]]
        if leg["lokalid"] is None:
            # One segment to add, with every number that runs along it: two routes that cross the same
            # ice by one stretch are one segment to Kartverket, not two on top of each other.
            together = lacking.pop(leg["edge"], None)
            if together:
                add("new segment",
                    tx("Add a segment for {0}: {1} m, {2}", ", ".join(sorted(together)), leg["metres"],
                       tx(_KIND.get(leg["kind"], leg["kind"]))),
                    rutenummer=together, geometry=leg["geometry"], at=leg["at"],
                    now={"length_m": leg["metres"], "rutefolger": _FOLLOWS.get(leg["kind"])})
            continue
        for code in codes:
            used.setdefault(code, set()).add(leg["lokalid"])
        if leg["lokalid"] not in gone and not codes & set(leg["codes"] or []) and (
                leg["lokalid"], tuple(sorted(codes))) not in added:
            added.add((leg["lokalid"], tuple(sorted(codes))))
            add("add to route", tx("Add rutenummer {0} to the segment: the route runs here", ", ".join(sorted(codes))),
                lokalid=leg["lokalid"], versjonid=leg["versjonid"], rutenummer=leg["codes"] or [],
                geometry=leg["geometry"], at=leg["at"], now={"rutenummer": sorted(codes)})
    dropped = _rows(conn, f"""
        SELECT DISTINCT ON (c.code, t.id) c.code AS rutenummer, t.id AS lokalid, t.codes,
               t.attrs->>'versjonid' AS versjonid, round(t.length_m)::int AS metres,
               CASE WHEN %(lines)s THEN ST_AsGeoJSON(ST_Transform(t.geom, %(srid)s), %(digits)s)::json END AS geometry,
               ARRAY[ST_X(p.p), ST_Y(p.p)] AS at,
               -- A few metres with both ends inside one arrival point: never made a stretch.
               (SELECT coalesce(pl.name, '') FROM core.node n LEFT JOIN core.place pl ON pl.id = n.place_id
                WHERE n.status = 'active' AND t.length_m < %(short)s
                  AND ST_DWithin(n.geom, ST_StartPoint(ST_GeometryN(t.geom, 1)), %(reach)s)
                  AND ST_DWithin(n.geom, ST_EndPoint(ST_GeometryN(t.geom, 1)), %(reach)s)
                ORDER BY n.place_id IS NULL LIMIT 1) AS inside
        FROM source_index.{T.route} c JOIN source_index.{T.route_segment} rs ON rs.route_id = c.id
        JOIN source_index.{T.segment} t ON t.id = rs.segment_id,
             LATERAL (SELECT ST_Transform(ST_LineInterpolatePoint(ST_GeometryN(t.geom, 1), 0.5), 4326) AS p) p
        WHERE c.id = ANY(%(candidates)s)""",
        {**params, "candidates": [m["candidate"] for m in made if m["candidate"]],
         "short": 2 * routes.ACCESS_M, "reach": routes.ACCESS_M})
    for d in dropped:
        if d["lokalid"] in gone or d["lokalid"] in used.get(d["rutenummer"], set()):
            continue
        if d["inside"] is not None:
            add("delete", _loop(d["metres"], d["inside"]),
                lokalid=d["lokalid"], versjonid=d["versjonid"], rutenummer=d["codes"],
                geometry=d["geometry"], at=d["at"], was={"length_m": d["metres"]})
            gone.add(d["lokalid"])
            continue
        add("remove from route",
            tx("Take rutenummer {0} off the segment ({1} m): the route does not run here", d["rutenummer"], d["metres"]),
            lokalid=d["lokalid"], versjonid=d["versjonid"], rutenummer=d["codes"],
            geometry=d["geometry"], at=d["at"], was={"rutenummer": d["rutenummer"]})
    # A route a person has withdrawn, where other routes of yours run over what it ran over: a
    # misspelt number or the same route twice. Its number is one too many on those segments. A
    # route withdrawn that nothing else of yours covers is a route left to others, and says nothing.
    withdrawn: dict[str, list] = {}
    for w in _rows(conn, f"""
            WITH gone AS (
                -- A route a person withdrew: said why, its number comes off wherever it is. Withdrawn more than
                -- once, the latest withdrawal says.
               -- Not where it gave its number to another route of yours first and nothing was said (hed1 over
               -- 445 km, a trail of many routes, and hed1 of the book): Turrutebasen's trail may keep its number.
               (SELECT w.id, w.code, w.why FROM (
                SELECT DISTINCT ON (c.id) c.id, c.code, 'withdrawn: ' || (e.payload->>'why') AS why,
                       EXISTS (SELECT 1 FROM core.alias a JOIN core.route y ON lower(y.code) = lower(a.value)
                                    AND y.status = 'active' AND y.id <> r.id
                               WHERE a.subject_type = 'route' AND a.subject_id = r.id AND a.kind = 'code'
                                 AND lower(a.value) = lower(c.code)) AS given_on
                FROM history.event e
                JOIN core.route r ON r.id = e.subject_id AND r.status = 'retired' AND r.season = %(season)s
                JOIN core.source_reference sr ON sr.subject_type = 'route' AND sr.subject_id = r.id
                     AND sr.source_key = 'turrutebasen'
                JOIN source_index.{T.route} c ON c.label = sr.detail->>'label'
                WHERE e.type = 'route.retired' AND e.author <> %(auto)s
                  AND (%(area)s = '' OR lower(c.code) ~ ('^' || %(area)s || '[0-9]'))
                  AND NOT EXISTS (SELECT 1 FROM core.source_reference x
                                  JOIN core.route y ON y.id = x.subject_id AND y.status = 'active'
                                  WHERE x.subject_type = 'route' AND x.source_key = 'turrutebasen'
                                    AND x.detail->>'label' = c.label)
                ORDER BY c.id, e.seq DESC) w WHERE w.why IS NOT NULL OR NOT w.given_on)
              UNION
                SELECT DISTINCT c.id, c.code,
                       'discontinued since ' || to_char(r.discontinued_since, 'FMDD.FMMM.YYYY') || ': ' || r.discontinued_why
                FROM core.route r
                JOIN core.source_reference sr ON sr.subject_type = 'route' AND sr.subject_id = r.id
                     AND sr.source_key = 'turrutebasen'
                JOIN source_index.{T.route} c ON c.label = sr.detail->>'label'
                WHERE r.status = 'active' AND r.season = %(season)s AND r.discontinued_since IS NOT NULL
                  AND (%(area)s = '' OR lower(c.code) ~ ('^' || %(area)s || '[0-9]'))
              UNION     -- kept and not published: not to be shown by Turrutebasen either
                SELECT DISTINCT c.id, c.code, 'not published: ' || r.unpublished_why
                FROM core.route r
                JOIN core.source_reference sr ON sr.subject_type = 'route' AND sr.subject_id = r.id
                     AND sr.source_key = 'turrutebasen'
                JOIN source_index.{T.route} c ON c.label = sr.detail->>'label'
                WHERE r.status = 'active' AND r.season = %(season)s AND r.unpublished_why IS NOT NULL
                  AND r.discontinued_since IS NULL
                  AND (%(area)s = '' OR lower(c.code) ~ ('^' || %(area)s || '[0-9]')))
            SELECT g.code AS rutenummer, g.why, t.id AS lokalid, t.codes, t.attrs->>'versjonid' AS versjonid,
                   t.length_m AS metres, CASE WHEN %(lines)s THEN ST_AsGeoJSON(ST_Transform(t.geom, %(srid)s), %(digits)s)::json END AS geometry,
                   ARRAY[ST_X(p.p), ST_Y(p.p)] AS at,
                   (SELECT array_agg(DISTINCT y.code ORDER BY y.code) FROM core.source_reference ad
                    JOIN core.route_leg l ON l.edge_id = ad.subject_id
                    JOIN core.route y ON y.id = l.route_id AND y.status = 'active' AND y.season = %(season)s
                    WHERE ad.subject_type = 'edge' AND ad.source_key = 'turrutebasen'
                      AND ad.ref_type = 'adopted_from' AND ad.external_id = t.id) AS others,
                   -- A route of yours in use with that very number runs here (ble3 over a withdrawn piece of
                   -- itself, ble3/1): the number is right where it is.
                   EXISTS (SELECT 1 FROM core.source_reference ad
                           JOIN core.route_leg l ON l.edge_id = ad.subject_id
                           JOIN core.route y ON y.id = l.route_id AND y.status = 'active' AND y.season = %(season)s
                                AND y.discontinued_since IS NULL AND y.unpublished_why IS NULL
                                AND lower(y.code) = lower(g.code)
                           WHERE ad.subject_type = 'edge' AND ad.source_key = 'turrutebasen'
                             AND ad.ref_type = 'adopted_from' AND ad.external_id = t.id) AS its_number_runs_here
            FROM gone g JOIN source_index.{T.route_segment} rs ON rs.route_id = g.id
            JOIN source_index.{T.segment} t ON t.id = rs.segment_id AND g.code = ANY(t.codes),
                 LATERAL (SELECT ST_Transform(ST_LineInterpolatePoint(ST_GeometryN(t.geom, 1), 0.5), 4326) AS p) p
            ORDER BY g.code, t.id""", {**params, "auto": changesets.AUTOMATIC}):
        withdrawn.setdefault(w["rutenummer"], []).append(w)
    for code, segments in withdrawn.items():
        # Set for a route withdrawn saying why, discontinued or not published: its number comes off wherever it is.
        # Pieces of one number withdrawn apart (ble3/1, ble3/2) each say their own why.
        why = next((s["why"] for s in segments if s["why"]), None)
        whole = sum(s["metres"] for s in segments)
        covered = sum(s["metres"] for s in segments if s["others"]) / (whole or 1)
        if not why and covered < COVERED and whole >= STRAY_M:
            continue
        for s in segments:
            if s["lokalid"] in gone or s["its_number_runs_here"]:
                continue
            others = [o for o in (s["others"] or []) if o.lower() != code.lower()]
            runs = (tx(", and {0} runs here", others[0]) if len(others) == 1
                    else tx(", and {0} run here", listed(others)) if others else "")
            add("remove from route",
                tx("Take rutenummer {0} off the segment ({1} m): {0} is {2}", code, round(s["metres"]), _why(s["why"] or why)) if why else
                tx("Take rutenummer {0} off the segment ({1} m): {0} is withdrawn as no route of its own", code, round(s["metres"]))
                + runs + (tx(": all of it is {0} m", round(whole)) if whole < STRAY_M else ""),
                lokalid=s["lokalid"], versjonid=s["versjonid"], rutenummer=s["codes"],
                geometry=s["geometry"], at=s["at"], was={"rutenummer": code})
    # Who maintains: Turrutebasen keeps it per route on each segment. A change is told once for
    # all the segments of a route it holds for. Where you say nobody and Turrutebasen names somebody,
    # that is a change too: a route made from Turrutebasen starts with who Turrutebasen has, so nobody
    # is what a person has said. An association spelt otherwise is the same association: not told.
    for change in _rows(conn, f"""
            SELECT sr.external_id AS rutenummer, rs.maintainers AS was,
                   coalesce(l.maintainers, r.maintainers) AS now,
                   array_agg(rs.segment_id ORDER BY rs.segment_id) AS lokalids,
                   (SELECT count(*) FROM core.route_leg x WHERE x.route_id = r.id) AS legs,
                   CASE WHEN %(lines)s THEN ST_AsGeoJSON(ST_Transform(ST_Collect(t.geom), %(srid)s), %(digits)s)::json END AS geometry
            FROM core.route r
            -- A route made of two pieces of one number (hul19/1 and hul19/2) is that number once.
            JOIN (SELECT DISTINCT subject_id, external_id FROM core.source_reference
                  WHERE subject_type = 'route' AND source_key = 'turrutebasen') sr ON sr.subject_id = r.id
            JOIN core.route_leg l ON l.route_id = r.id
            JOIN core.source_reference ad ON ad.subject_type = 'edge' AND ad.subject_id = l.edge_id
                 AND ad.source_key = 'turrutebasen' AND ad.ref_type = 'adopted_from'
            JOIN source_index.{T.route} c ON c.code = sr.external_id
            JOIN source_index.{T.route_segment} rs ON rs.route_id = c.id AND rs.segment_id = ad.external_id
            JOIN source_index.{T.segment} t ON t.id = rs.segment_id
            WHERE r.id = ANY(%(ids)s::uuid[])
              AND (SELECT array_agg(DISTINCT {_ASSOCIATION} ORDER BY {_ASSOCIATION}) FROM unnest(rs.maintainers) x)
                  IS DISTINCT FROM (SELECT array_agg(DISTINCT {_ASSOCIATION} ORDER BY {_ASSOCIATION})
                                    FROM unnest(coalesce(l.maintainers, r.maintainers)) x)
            GROUP BY sr.external_id, rs.maintainers, coalesce(l.maintainers, r.maintainers), r.id
            ORDER BY 1""", {**params, "ids": ids}):
        n = len(change["lokalids"])
        where = tx("all its segments") if n >= change["legs"] else tx("{0} of its segments", n)
        add("route attribute",
            tx("Change vedlikeholdsansvarlig for {0} from {1} to {2}, on {3}", change["rutenummer"],
               "; ".join(sorted(change["was"])) or tx("nothing"), "; ".join(sorted(change["now"])), where)
            if change["now"] else
            tx("Take {0} off as vedlikeholdsansvarlig for {1}, on {2}: nobody is said to maintain it there",
               "; ".join(sorted(change["was"])), change["rutenummer"], where),
            rutenummer=[change["rutenummer"]], geometry=change["geometry"],
            was={"vedlikeholdsansvarlig": sorted(change["was"])},
            now={"vedlikeholdsansvarlig": sorted(change["now"])}, lokalids=change["lokalids"])
    # A new route: Turrutebasen has nobody for it yet, so who maintains it is told wherever somebody does.
    for said in _rows(conn, """
            SELECT r.code AS rutenummer, coalesce(l.maintainers, r.maintainers) AS now,
                   array_agg(DISTINCT ad.external_id ORDER BY ad.external_id) AS lokalids,
                   (SELECT count(*) FROM core.route_leg x WHERE x.route_id = r.id) AS legs
            FROM core.route r JOIN core.route_leg l ON l.route_id = r.id
            JOIN core.source_reference ad ON ad.subject_type = 'edge' AND ad.subject_id = l.edge_id
                 AND ad.source_key = 'turrutebasen' AND ad.ref_type = 'adopted_from'
            WHERE r.id = ANY(%(ids)s::uuid[]) AND cardinality(coalesce(l.maintainers, r.maintainers)) > 0
            GROUP BY r.id, r.code, coalesce(l.maintainers, r.maintainers) ORDER BY 1""",
            {"ids": sorted(m["id"] for m in made if m["new"])}):
        n = len(said["lokalids"])
        add("route attribute",
            tx("Set vedlikeholdsansvarlig for {0} to {1}, on {2}", said["rutenummer"], "; ".join(sorted(said["now"])),
               tx("all its segments") if n >= said["legs"] else tx("{0} of its segments", n)),
            rutenummer=[said["rutenummer"]], now={"vedlikeholdsansvarlig": sorted(said["now"])},
            lokalids=said["lokalids"])
    asked = set()
    for m in made:
        if (m["id"], m["rutenummer"]) in asked:
            continue        # its other piece under the same number has asked already
        asked.add((m["id"], m["rutenummer"]))
        # A name is proposed only for a route a person has looked at: a name worked out
        # from the places at the ends of a route nobody has checked is a guess.
        theirs = m["rutenavn"] or ""
        ours = m["name"] or (m["reviewed"] and routes.name_from_ends(conn, m["id"])) or None
        same = ours and all(part.strip().lower() in theirs.lower() for part in ours.split(" – "))
        if m["new"]:
            add("route name", tx("Call the new route {0} “{1}”", m["rutenummer"], ours) if ours else
                tx("{0} is a new route: it has no name yet", m["rutenummer"]),
                rutenummer=[m["rutenummer"]], now={"rutenavn": ours} if ours else {})
        elif ours and ours != theirs and not same:
            add("route name", tx("Call {0} “{1}”: Turrutebasen has “{2}”", m["rutenummer"], ours, theirs),
                rutenummer=[m["rutenummer"]], was={"rutenavn": theirs}, now={"rutenavn": ours})
        # A grading a person has set is asked for as it is. Where nobody has set one, the grading the
        # route's length and climb give is asked for, once a person has looked at the route: worked
        # out for a line nobody has checked, it is a guess like the name. The ski trails keep none.
        grading, worked_out = (m["grading"] if T.grades else None), False
        if T.grades and (m["candidate"] or m["new"]) and m["reviewed"] and (not grading or grading == "I"):
            high = height.of_route(conn, m["id"])
            by_numbers = height.harder(high["there"]["at_least"], high["back"]["at_least"]) if high["there"] else None
            if by_numbers:
                grading, worked_out = by_numbers, True
        if (m["candidate"] or m["new"]) and (grading or None) != (m["gradering"] or None) and grading:
            add("route attribute",
                tx("Change gradering for {0} from {1} to {2}, by its length and climb", m["rutenummer"],
                   m["gradering"] or tx("nothing"), grading) if worked_out else
                tx("Change gradering for {0} from {1} to {2}", m["rutenummer"], m["gradering"] or tx("nothing"), grading),
                rutenummer=[m["rutenummer"]], was={"gradering": m["gradering"]},
                now={"gradering": grading})
        if not m["code_provisional"] and m["code"].lower() != m["rutenummer"].lower():
            add("route code", tx("Number {0} as {1}", m["rutenummer"], m["code"]),
                rutenummer=[m["rutenummer"]], was={"rutenummer": m["rutenummer"]},
                now={"rutenummer": m["code"]})

    order = ["delete", "geometry", "attributes", "remove from route", "add to route", "new segment",
             "route attribute", "route name", "route code"]
    out.sort(key=lambda c: (order.index(c["change"]),
                            [(len(n), n) for n in c["rutenummer"]], c["lokalid"] or ""))
    return out


def as_geojson(found: list[dict], srid: int = 4326, *, layer: str = seasons.CANDIDATES[seasons.SUMMER].layer) -> dict:
    """The corrections as features: the line as it should be, and for a moved line also as it is now. All of one
    layer of Turrutebasen, named in the file and in each feature."""
    features = []
    for c in found:
        properties = {"change": c["change"], "layer": c["layer"], "lokalid": c["lokalid"], "versjonid": c["versjonid"],
                      "rutenummer": ", ".join(c["rutenummer"]), "text": c["text"],
                      **{f"was_{k}": v for k, v in c["was"].items()},
                      **{f"now_{k}": v for k, v in c["now"].items()}}
        if "offset_m" in c:
            properties["offset_m"] = c["offset_m"]
        if "lokalids" in c:
            properties["lokalids"] = ", ".join(c["lokalids"])
        features.append({"type": "Feature", "geometry": c["geometry"],
                         "properties": {**properties, "state": "proposed"}})
        if c["was_geometry"]:
            features.append({"type": "Feature", "geometry": c["was_geometry"],
                             "properties": {**properties, "state": "in Turrutebasen now"}})
    collection = {"type": "FeatureCollection", "name": f"stiflyt-corrections-to-turrutebasen-{layer}",
                  "features": features}
    if srid != 4326:
        collection["crs"] = {"type": "name", "properties": {"name": f"urn:ogc:def:crs:EPSG::{srid}"}}
    return collection


def as_text(found: list[dict], *, layer: str = seasons.CANDIDATES[seasons.SUMMER].layer) -> str:
    """The corrections as plain lines, one per change, under a heading per kind of change."""
    headings = {"delete": "Segments to remove", "geometry": "Lines to move",
                "attributes": "Attributes to change", "remove from route": "Route numbers to take off segments",
                "add to route": "Route numbers to add to segments", "new segment": "Segments to add",
                "route attribute": "What is said about a route",
                "route name": "Route names", "route code": "Route numbers"}
    lines, change = [f"{len(found)} corrections to Turrutebasen ({layer})"], None
    for c in found:
        if c["change"] != change:
            change = c["change"]
            lines += ["", headings[change]]
        who = (c["lokalid"] or "(no segment yet)"
               if c["change"] not in ("route name", "route code", "route attribute") else "")
        lines.append(f"  {who:<38}{', '.join(c['rutenummer']):<24} {c['text']}".rstrip())
    return "\n".join(lines)
