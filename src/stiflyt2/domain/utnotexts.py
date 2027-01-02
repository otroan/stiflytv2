"""Many route descriptions from UT.no at once (asked for 2026-12-29): the pages read beforehand, each held against the
routes of ours, and its texts taken only where nothing can be wrong with it.

UT.no's map loads a file of its routes for everybody (`https://cdn.dnt.org/prod/ut-no/map/tiles/`), whose lines say the
numbers of the pages. A page says where the route goes from and to, and a description each way (`utno.fetch`).

A text is taken for a route of ours that has none of its own, where the page's line on UT.no is the route's: nearly
all of either lies along the other. UT.no goes by from and to, and shows no route number; the data behind a page has a
code, left from when the page was made and not kept up (Sigridsbu–Eriksbu, ble3 in the book and in Turrutebasen, has
"ble6"). So the code settles nothing where the line is the same; it only lets a line that has been mended here since
(three quarters the same) be taken, where the names of both ends are the route's too.

Which of the two texts is which way the names of the ends say; where they do not, a person must. So must one say where
two pages have the same line, or two routes of ours the same page.
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from stiflyt2 import height, pmtiles, utno
from stiflyt2.domain import routes
from stiflyt2.domain.changesets import AUTOMATIC
from stiflyt2.refusals import Conflict, Invalid
from stiflyt2.sql import rows as _rows


def _ours(conn) -> list[dict]:
    """The summer routes in use, with the places at their ends as they are walked."""
    found = _rows(conn, """
        SELECT r.id::text AS id, r.code, r.name, r.version, r.utno_id, r.description IS NOT NULL OR r.description_back IS NOT NULL AS described
        FROM core.route r WHERE r.status = 'active' AND r.season = 'summer' AND r.discontinued_since IS NULL
          AND r.unpublished_why IS NULL AND r.sketch IS NULL ORDER BY core.by_number(r.code)""")
    heights = height.of_routes(conn, [r["id"] for r in found])
    named = dict(conn.execute("""SELECT n.id::text, p.name FROM core.node n JOIN core.place p ON p.id = n.place_id
                                 AND p.status = 'confirmed'""").fetchall())
    for r in found:
        h = heights[r["id"]]
        r.update(first=named.get(h["from_node"]), last=named.get(h["to_node"]))
    return found


def _ends(page: dict, route: dict) -> int:
    """How many of the page's two ends are the route's, the better way round."""
    along = utno._same(page["from"], route["first"]) + utno._same(page["to"], route["last"])
    against = utno._same(page["from"], route["last"]) + utno._same(page["to"], route["first"])
    return max(along, against)


ALONG_M = 60        # a line lies along another within this of it
SAME = 0.9          # and is the same as it where this much of each lies along the other
MENDED = 0.75       # or this much, where the names of both ends are the route's too: a line mended here since
LIKE = 0.6          # less than this, and they are two


def same_lines(conn, file: Path) -> dict[tuple[str, int], tuple[float, float]]:
    """UT.no's routes held against ours by their lines: for each route of ours and page whose lines meet, how much of
    ours lies along theirs, and of theirs along ours."""
    drawn: dict[int, list[str]] = {}
    for said, parts in pmtiles.lines(file, "foot_routes"):
        # A line is of every route that runs over it: "#136680#137055#".
        for number in re.findall(r"\d{5,}", said.get("routes") or ""):
            drawn.setdefault(int(number), []).extend("(" + ",".join(f"{x:.1f} {y:.1f}" for x, y in part) + ")" for part in parts)
    told: dict[tuple[str, int], tuple[float, float]] = {}
    numbers = sorted(drawn)
    for k in range(0, len(numbers), 100):
        some = numbers[k:k + 100]
        for route, number, ours, theirs in conn.execute("""
            WITH ut AS MATERIALIZED (
                SELECT number, geom, ST_Buffer(geom, %(m)s, 2) AS near FROM (
                    SELECT number, ST_Simplify(ST_Transform(ST_GeomFromText(wkt, 3857), 25833), 5) AS geom
                    FROM unnest(%(n)s::bigint[], %(w)s::text[]) u(number, wkt)) x),
            our AS MATERIALIZED (
                SELECT l.route_id, ST_Simplify(ST_Collect(v.geom), 5) AS geom FROM core.route r JOIN core.route_leg l ON l.route_id = r.id
                JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision v ON v.id = e.current_revision_id
                WHERE r.status = 'active' AND r.season = 'summer' AND v.kind <> 'water'
                  AND v.geom && (SELECT ST_SetSRID(ST_Extent(near)::geometry, 25833) FROM ut) GROUP BY 1)
            SELECT our.route_id::text, ut.number,
                   ST_Length(ST_Intersection(our.geom, ut.near)) / nullif(ST_Length(our.geom), 0),
                   ST_Length(ST_Intersection(ut.geom, ST_Buffer(our.geom, %(m)s, 2))) / nullif(ST_Length(ut.geom), 0)
            FROM our JOIN ut ON ut.near && our.geom AND ST_Intersects(ut.near, our.geom)""",
                {"m": ALONG_M, "n": some, "w": [f"MULTILINESTRING({','.join(drawn[n])})" for n in some]}):
            if ours and theirs and min(ours, theirs) >= 0.3:
                told[route, number] = (ours, theirs)
    return told


def match(conn, pages: list[dict], same: dict[tuple[str, int], tuple[float, float]]) -> dict:
    """Which page is which route's: `sure` (route, page) to take; `nearly` (route, page, why) for a person to look at;
    and `lacking`, the routes with no text and no page like them."""
    usable = {p["number"]: p for p in pages if not p.get("gone") and (p.get("there") or p.get("back")) and p.get("kind") in (None, "foot")}
    ours = _ours(conn)
    taken = {r["utno_id"] for r in ours if r["utno_id"]}
    along: dict[str, list[tuple[float, dict]]] = {}
    for (route, number), (a, b) in same.items():
        if number in usable and number not in taken:
            along.setdefault(route, []).append((min(a, b), usable[number]))
    told: dict = {"sure": [], "nearly": [], "lacking": [], "described": sum(r["described"] for r in ours), "routes": len(ours)}

    def code(p: dict) -> str:
        return (p["code"] or "").strip().lower()
    # How many of our routes each page has the line of: described or not, a page can be one route's only.
    wanted = Counter(p["number"] for pairs in along.values() for share, p in pairs if share >= SAME)
    for r in ours:
        if r["described"]:
            continue
        near = sorted(along.get(r["id"], []), key=lambda x: (-x[0], x[1]["number"]))
        mine = [p for share, p in near if share >= SAME] or [p for share, p in near if share >= MENDED and code(p) == r["code"].lower() and _ends(p, r) == 2]
        if len(mine) == 1 and wanted[mine[0]["number"]] <= 1 and (utno.ways(mine[0], r["first"], r["last"])["sure"] or (mine[0]["there"] or "") == (mine[0]["back"] or "")):
            told["sure"].append((r, mine[0]))
            continue
        why = [(r, p, "two pages have its line" if len(mine) > 1 else "two routes have the line of this page" if wanted[p["number"]] > 1
                else "which way each text goes is not said by the ends") for p in mine]
        why = why or [(r, p, f"{share:.0%} of the line") for share, p in near[:2] if share >= LIKE]
        told["nearly" if why else "lacking"].extend(why or [r])
    return told


def take(conn, sure: list[tuple[dict, dict]], author: str = AUTOMATIC) -> list[tuple[str, str]]:
    """Take the texts, each route by itself: as told from there, the way the route is walked. Returns those refused."""
    refused = []
    for r, page in sure:
        way = utno.ways(page, r["first"], r["last"])
        try:
            with conn.transaction():
                routes.update(conn, r["id"], r["version"], author, description=way["there"], description_back=way["back"], utno_id=page["number"])
        except (Conflict, Invalid) as e:
            refused.append((r["code"], str(e)))
    return refused
