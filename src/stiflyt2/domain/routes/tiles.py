"""The routes on the map: as GeoJSON, as vector tiles, the bounds of what is shown, and the marks that tell a
page when what it has is no longer so.
"""
from __future__ import annotations

import hashlib
import json

from stiflyt2 import seasons

# A stretch as the map shows it: one row per stretch that an active route of yours uses.
_ON_THE_MAP = """
    SELECT e.id::text AS edge, {geom} AS geom,
           jsonb_build_object('edge_id', e.id, 'kind', r.kind, 'marked', r.marked,
                              'signed', r.signed, 'codes', string_agg(rt.code, ', ' ORDER BY rt.code),
                              'route_id', min(rt.id::text),
                              'rev', r.rev_no,
                              'discontinued', bool_and(rt.discontinued_since IS NOT NULL),
                              'unpublished', bool_and(rt.unpublished_why IS NOT NULL),
                              'manual', bool_or(rt.manual IS NOT NULL AND rt.sketch IS NULL),
                              'routes', jsonb_agg(jsonb_build_object('id', rt.id, 'code', rt.code,
                                  'in_use', rt.discontinued_since IS NULL AND rt.unpublished_why IS NULL,
                                  'discontinued', rt.discontinued_since IS NOT NULL,
                                  'unpublished', rt.unpublished_why IS NOT NULL,
                                  'manual', rt.manual IS NOT NULL)
                                                  ORDER BY core.by_number(rt.code))) AS said
    FROM core.route_leg l JOIN core.route rt ON rt.id = l.route_id AND rt.status = 'active' AND rt.season = %(season)s
    JOIN core.edge e ON e.id = l.edge_id
    JOIN core.edge_revision r ON r.id = e.current_revision_id
    {where}
    GROUP BY e.id, r.id"""


# The stretches of an area: those a route of the season runs over whose code begins with its letters, or that is
# added to it. Each with all the routes that run over it, of any area.
_OF_AREA = """e.id IN (SELECT l2.edge_id FROM core.route_leg l2
                       JOIN core.route r2 ON r2.id = l2.route_id AND r2.status = 'active' AND r2.season = %(season)s
                       WHERE lower(left(r2.code, 3)) = %(area)s
                          OR EXISTS (SELECT 1 FROM ops.area_route ar WHERE ar.route_id = r2.id AND ar.area = %(area)s))"""


def _where(edges: list[str] | None, area: str | None) -> str:
    said = (["e.id = ANY(%(e)s::uuid[])"] if edges is not None else []) + ([_OF_AREA] if area else [])
    return f"WHERE {' AND '.join(said)}" if said else ""


def collection(conn, edges: list[str] | None = None, *, season: str = seasons.SUMMER, area: str | None = None) -> dict:
    """Every edge used by an active owned route of a season, as GeoJSON lines for the map. Or only some of them,
    by id; or those of an area (the route editor and the field page read an area at a time)."""
    rows = conn.execute(_ON_THE_MAP.format(
        geom="ST_AsGeoJSON(ST_Transform(r.geom, 4326), 6)::json", where=_where(edges, area)),
        {"e": edges, "season": seasons.known(season), "area": (area or "").lower()}).fetchall()
    return {"type": "FeatureCollection",
            "features": [{"type": "Feature", "geometry": g, "properties": p} for _, g, p in rows]}


WEB_MERCATOR_WIDTH = 40075016.68557849


OVERVIEW_BELOW = 10     # below this zoom the stretches that run the same routes are drawn as one line, simpler
# Below this one, where the whole country shows, stretches that are no more than a dot are left out. Not further in: a
# route has many short ones in a row, and left out they were gaps in it with only its white edge to see.
DOTS_BELOW = 5
DRAWN = 2       # how the tiles are made: one more when that is changed, so that no browser keeps those made before


WINTER_RANK = {"open": 4, "staked": 3, "coming": 2, "closed": 1}      # a stretch says the best of its routes


def tile(conn, z: int, x: int, y: int, *, season: str = seasons.SUMMER, states: dict[str, str] | None = None) -> bytes:
    """The routes of ours of a season on one map tile (a Mapbox vector tile, layer "routes"), with what the front
    page asks of each line: the routes in use that run there (`ids`, `codes_in_use`), the discontinued ones
    (`gone_ids`, `gone_codes`: drawn grey where no route in use runs, and opened by a click), the sketches (`sketch_ids`, shown only when asked for), the routes on the manual list (`manual_ids`, for a person
    to look at), whether none in use does (`unused`), the areas they are of, by their codes and as routes added to
    an area (`areas`), and the kind of ground (`kind`). Lists are written `|a|b|`, for the map to ask with `in`.
    In the winter, where the routes in use there stand on a day (`winter`, by `states`, route id to state: 4 open,
    3 staked, 2 not open yet, 1 closed, 0 nothing said; the best of them).
    From OVERVIEW_BELOW each stretch is a line of its own with its id (`edge_id`); below it the stretches that say
    the same are one line, simplified to what shows."""
    width = WEB_MERCATOR_WIDTH / 2 ** z
    overview = z < OVERVIEW_BELOW
    drawn = ("""SELECT ST_AsMVTGeom(ST_Simplify(ST_LineMerge(ST_Collect(ST_Transform(l.geom, 3857))), %(tolerance)s * 4),
                       b.tile, 4096, 64, true) AS geom, l.kind, l.ids, l.codes_in_use, l.gone_ids, l.gone_codes, l.sketch_ids, l.manual_ids, l.unused, l.areas, l.winter
                FROM lines l, b WHERE %(dot)s = 0 OR ST_Length(l.geom) > %(dot)s
                GROUP BY l.kind, l.ids, l.codes_in_use, l.gone_ids, l.gone_codes, l.sketch_ids, l.manual_ids, l.unused, l.areas, l.winter, b.tile""" if overview else
             """SELECT ST_AsMVTGeom(ST_Simplify(ST_Transform(l.geom, 3857), %(tolerance)s), b.tile, 4096, 64, true) AS geom,
                       l.edge::text AS edge_id, l.kind, l.ids, l.codes_in_use, l.gone_ids, l.gone_codes, l.sketch_ids, l.manual_ids, l.unused, l.areas, l.winter
                FROM lines l, b""")
    row = conn.execute(f"""
        WITH b AS (SELECT ST_TileEnvelope(%(z)s, %(x)s, %(y)s) AS tile,
                          ST_Transform(ST_TileEnvelope(%(z)s, %(x)s, %(y)s, margin => 0.02), 25833) AS area),
        legs AS (
            SELECT e.id AS edge, r.geom, r.kind, rt.id AS route, rt.code,
                   rt.discontinued_since IS NULL AND rt.unpublished_why IS NULL AND rt.sketch IS NULL AS in_use,
                   rt.discontinued_since IS NOT NULL AND rt.unpublished_why IS NULL AND rt.sketch IS NULL AS gone,
                   rt.sketch IS NOT NULL AND rt.unpublished_why IS NULL AS sketch,
                   rt.manual IS NOT NULL AND rt.sketch IS NULL AS manual,
                   coalesce((%(ranks)s::jsonb ->> rt.id::text)::int, 0) AS rank
            FROM b, core.edge_revision r
            JOIN core.edge e ON e.current_revision_id = r.id
            JOIN core.route_leg l ON l.edge_id = e.id
            JOIN core.route rt ON rt.id = l.route_id AND rt.status = 'active' AND rt.season = %(season)s
            WHERE r.geom && b.area),
        each AS (
            SELECT edge, geom, kind,
                   '|' || coalesce(string_agg(route::text, '|' ORDER BY core.by_number(code)) FILTER (WHERE in_use), '') || '|' AS ids,
                   '|' || coalesce(string_agg(code, '|' ORDER BY core.by_number(code)) FILTER (WHERE in_use), '') || '|' AS codes_in_use,
                   '|' || coalesce(string_agg(route::text, '|' ORDER BY core.by_number(code)) FILTER (WHERE gone), '') || '|' AS gone_ids,
                   '|' || coalesce(string_agg(code, '|' ORDER BY core.by_number(code)) FILTER (WHERE gone), '') || '|' AS gone_codes,
                   '|' || coalesce(string_agg(route::text, '|' ORDER BY route) FILTER (WHERE sketch), '') || '|' AS sketch_ids,
                   '|' || coalesce(string_agg(route::text, '|' ORDER BY route) FILTER (WHERE manual), '') || '|' AS manual_ids,
                   NOT bool_or(in_use) AS unused, array_agg(route) FILTER (WHERE in_use OR gone) AS used,
                   coalesce(max(rank) FILTER (WHERE in_use), 0) AS winter
            FROM legs GROUP BY edge, geom, kind HAVING bool_or(in_use) OR bool_or(gone) OR bool_or(sketch)),
        lines AS (
            SELECT e.*, '|' || coalesce((SELECT string_agg(a, '|' ORDER BY a) FROM (
                       SELECT lower(left(rt.code, 3)) AS a FROM core.route rt WHERE rt.id = ANY(e.used)
                       UNION SELECT ar.area FROM ops.area_route ar WHERE ar.route_id = ANY(e.used)) x), '') || '|' AS areas
            FROM each e),
        f AS ({drawn})
        SELECT ST_AsMVT(f, 'routes', 4096, 'geom') FROM f WHERE geom IS NOT NULL""",
        {"z": z, "x": x, "y": y, "season": seasons.known(season), "tolerance": width / 4096,
         "dot": width / 512 if z < DOTS_BELOW else 0,
         "ranks": json.dumps({r: WINTER_RANK[s] for r, s in (states or {}).items() if s in WINTER_RANK})}).fetchone()
    return bytes(row[0] or b"")


def lines_version(conn) -> str:
    """A mark that is another whenever anything the map shows of the routes may have changed: a change to the routes,
    the stretches or the junctions, one taken back, a route added to an area, or when a winter route is open. The page
    asks for its tiles with it, so that the browser may keep them until it changes."""
    core = conn.execute("SELECT coalesce(max(id), 0), coalesce(max(undone_at)::text, '') FROM core.undo_log").fetchone()
    ops = conn.execute("SELECT coalesce(max(id), 0) FROM ops.undo_log WHERE tbl IN ('area_route', 'winter_period')").fetchone()
    return hashlib.md5(f"{DRAWN}|{core[0]}|{core[1]}|{ops[0]}".encode()).hexdigest()[:12]


def bounds(conn, *, season: str = seasons.SUMMER, area: str | None = None, route: str | None = None) -> list[float] | None:
    """Where on the map the routes in use of an area are, or one route (in use or discontinued): west, south, east,
    north. None where there are none."""
    row = conn.execute("""
        SELECT ST_XMin(b), ST_YMin(b), ST_XMax(b), ST_YMax(b) FROM (
            SELECT ST_Transform(ST_SetSRID(ST_Extent(v.geom)::geometry, 25833), 4326) AS b
            FROM core.route rt JOIN core.route_leg l ON l.route_id = rt.id JOIN core.edge e ON e.id = l.edge_id
            JOIN core.edge_revision v ON v.id = e.current_revision_id
            WHERE rt.status = 'active' AND rt.season = %(season)s
              AND (%(route)s::text IS NULL OR rt.id::text = %(route)s)
              AND (%(area)s::text IS NULL OR (rt.discontinued_since IS NULL AND rt.unpublished_why IS NULL
                   AND (lower(left(rt.code, 3)) = %(area)s OR EXISTS (SELECT 1 FROM ops.area_route ar
                                                                     WHERE ar.route_id = rt.id AND ar.area = %(area)s))))) x
        WHERE b IS NOT NULL""", {"season": seasons.known(season), "route": route, "area": (area or "").lower() or None}).fetchone()
    return [round(v, 6) for v in row] if row else None


def marks(conn, *, season: str = seasons.SUMMER, area: str | None = None) -> dict[str, str]:
    """For every stretch on the map, a mark that is another when anything the map says of it has changed.

    A page that holds the lines asks for the marks after a change and reads
    anew only the stretches whose mark is new to it: its line (a new revision
    is a new mark), what it is, and which routes use it and what they are.
    """
    return dict(conn.execute(
        f"SELECT edge, md5(said::text) FROM ({_ON_THE_MAP.format(geom='NULL', where=_where(None, area))}) x",
        {"season": seasons.known(season), "area": (area or "").lower()}).fetchall())
