"""What map data an area has to lay its routes on: mapped paths, roads, and OpenStreetMap to compare with;
and the property map, for who owns the ground.

Paths and OpenStreetMap are fetched per bounding box, roads and properties per municipality.
An area is a route code prefix; its extent is where Turrutebasen's routes with
that prefix lie.
"""
from __future__ import annotations

from stiflyt2.sql import rows as _rows

MARGIN_M = 2000       # map data is fetched this far beyond the area's routes
APART_M = 5000        # routes whose boxes lie further apart than this are fetched in boxes of their own
NEAR_M = 1000         # a municipality counts for an area when one of its place names lies this near a route


def _has(conn, table: str) -> bool:
    return conn.execute("SELECT to_regclass(%s) IS NOT NULL", (f"source_index.{table}",)).fetchone()[0]


def municipalities(conn, area: str) -> list[dict]:
    """The municipalities the area's routes run through, as Stedsnavn places them. Asked segment by segment: held
    against a route hundreds of kilometres long as one, every place name in the box round it is measured (hed: 49 s)."""
    return _rows(conn, """
        SELECT p.municipality_no AS no, min(p.municipality) AS name
        FROM source_index.route r JOIN source_index.route_segment s ON s.route_id = r.id
        JOIN source_index.trail_segment t ON t.id = s.segment_id
        JOIN source_index.place p ON ST_DWithin(p.geom, t.geom, %(near)s)
        WHERE r.area_prefix = %(a)s AND p.municipality_no IS NOT NULL
        GROUP BY 1 ORDER BY 2""", {"a": area.lower(), "near": NEAR_M})


def box(conn, area: str) -> tuple[int, int, int, int] | None:
    """The bounding box to fetch for the area, in EPSG:25833, on whole kilometres."""
    found = conn.execute("""
        SELECT floor((ST_XMin(e) - %(m)s) / 1000) * 1000, floor((ST_YMin(e) - %(m)s) / 1000) * 1000,
               ceil((ST_XMax(e) + %(m)s) / 1000) * 1000, ceil((ST_YMax(e) + %(m)s) / 1000) * 1000
        FROM (SELECT ST_Extent(geom) AS e FROM source_index.route WHERE area_prefix = %(a)s) x
        WHERE e IS NOT NULL""", {"a": area.lower(), "m": MARGIN_M}).fetchone()
    return tuple(int(v) for v in found) if found else None


def boxes(conn, area: str) -> list[tuple[int, int, int, int]]:
    """The boxes to fetch for the area, in EPSG:25833, on whole kilometres: a box around each route, joined where
    they lie within APART_M of each other. One box where the routes lie together; several where they lie apart
    (Troms, Finnmark, a route whose code is another area's), so that the land between is not fetched."""
    parts = [[x0 - MARGIN_M, y0 - MARGIN_M, x1 + MARGIN_M, y1 + MARGIN_M] for x0, y0, x1, y1 in conn.execute(
        """SELECT ST_XMin(geom), ST_YMin(geom), ST_XMax(geom), ST_YMax(geom) FROM source_index.route
           WHERE area_prefix = %s AND geom IS NOT NULL""", (area.lower(),))]
    joined = True
    while joined:
        joined = False
        for i in range(len(parts)):
            for j in range(i + 1, len(parts)):
                a, b = parts[i], parts[j]
                if (a[0] - APART_M <= b[2] and b[0] - APART_M <= a[2]
                        and a[1] - APART_M <= b[3] and b[1] - APART_M <= a[3]):
                    parts[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del parts[j]
                    joined = True
                    break
            if joined:
                break
    return sorted((int(x0 // 1000 * 1000), int(y0 // 1000 * 1000), int(-(-x1 // 1000) * 1000), int(-(-y1 // 1000) * 1000))
                  for x0, y0, x1, y1 in parts)


def covered(conn, area: str, bbox: tuple[int, int, int, int], table: str) -> float:
    """How much of the area's routes within a box the boxes fetched already cover (`path_box`, `osm_box`)."""
    if not _has(conn, table):
        return 0.0
    share = conn.execute(f"""
        SELECT coalesce(sum(ST_Length(ST_Intersection(r.geom, b.geom))) / nullif(sum(ST_Length(r.geom)), 0), 0)
        FROM source_index.route r, (SELECT ST_Union(geom) AS geom FROM source_index.{table}) b
        WHERE r.area_prefix = %(a)s AND r.geom && ST_MakeEnvelope(%(x0)s, %(y0)s, %(x1)s, %(y1)s, 25833)""",
        {"a": area.lower(), "x0": bbox[0], "y0": bbox[1], "x1": bbox[2], "y1": bbox[3]}).fetchone()[0]
    return round(float(share or 0), 3)


def _checked(conn, source: str, scopes: list[str]) -> object:
    """When these scopes of a source were last looked at for changes, by the refresh log."""
    return conn.execute(
        """SELECT max(coalesce(finished_at, started_at)) FROM import_control.check_log
           WHERE source_key = %s AND scope = ANY(%s) AND outcome IN ('unchanged', 'imported')""",
        (source, scopes)).fetchone()[0]


def status(conn, area: str) -> dict:
    """How much of the area each kind of map data covers, when it was fetched and last checked."""
    out = {}
    for name, table, source in (("paths", "path_box", "fkb_wfs"), ("osm", "osm_box", "osm")):
        if not _has(conn, table):
            out[name] = {"share": 0.0, "fetched": None, "checked": None}
            continue
        share, fetched = conn.execute(f"""
            SELECT coalesce(sum(ST_Length(ST_Intersection(r.geom, b.geom))) / nullif(sum(ST_Length(r.geom)), 0), 0),
                   (SELECT min(x.fetched_at) FROM source_index.{table} x
                    WHERE EXISTS (SELECT 1 FROM source_index.route y
                                  WHERE y.area_prefix = %(a)s AND ST_Intersects(y.geom, x.geom)))
            FROM source_index.route r, (SELECT ST_Union(geom) AS geom FROM source_index.{table}) b
            WHERE r.area_prefix = %(a)s""", {"a": area.lower()}).fetchone()
        scopes = [s for (s,) in conn.execute(f"""
            SELECT x.scope FROM source_index.{table} x WHERE EXISTS (
                SELECT 1 FROM source_index.route y WHERE y.area_prefix = %(a)s AND ST_Intersects(y.geom, x.geom))""",
            {"a": area.lower()})]
        out[name] = {"share": round(float(share or 0), 3), "fetched": fetched,
                     "checked": _checked(conn, source, scopes) or fetched}
    loaded = dict(conn.execute("SELECT municipality_no, fetched_at FROM source_index.road_area")
                  ) if _has(conn, "road_area") else {}
    towns = municipalities(conn, area)
    needed = [{**m, "loaded": m["no"] in loaded} for m in towns]
    dates = [loaded[m["no"]] for m in needed if m["loaded"]]
    out["roads"] = {"municipalities": needed, "fetched": min(dates) if dates else None,
                    "checked": _checked(conn, "vegnett", [f"kommune:{m['no']}" for m in needed if m["loaded"]])
                    or (min(dates) if dates else None)}
    parcels = {s.removeprefix("kommune:"): at for s, at in conn.execute(
        "SELECT scope, activated_at FROM import_control.active_snapshot WHERE source_key = 'teig'")}
    held = [{**m, "loaded": m["no"] in parcels} for m in towns]
    when = [parcels[m["no"]] for m in held if m["loaded"]]
    out["properties"] = {"municipalities": held, "fetched": min(when) if when else None,
                         "checked": _checked(conn, "teig", [f"kommune:{m['no']}" for m in held if m["loaded"]])
                         or (min(when) if when else None)}
    return out
