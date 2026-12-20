"""What needs attention in an area, as a list a person can work through."""
from __future__ import annotations

from psycopg.rows import dict_row

from stiflyt2 import seasons
from stiflyt2.domain import corrections, kept, network, routes
from stiflyt2.say import day, tx

LOW_SHARE = 0.5   # a route with less than this within 20 m of a mapped path is listed


def _rows(conn, sql: str, params: dict) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


def routes_of(conn, area: str, discontinued: bool | None = False, *, season: str = seasons.SUMMER) -> list[str]:
    """Your routes of this area, of the season asked for: made from its Turrutebasen codes, or with a code of the
    area themselves.

    Those in use, unless the discontinued ones are asked for instead (True) or as well (None).
    """
    season = seasons.known(season)
    return [str(r) for (r,) in conn.execute("""
        SELECT r.id FROM core.route r
        WHERE r.status = 'active' AND r.season = %(season)s
          AND (%(d)s::boolean IS NULL OR (r.discontinued_since IS NOT NULL) = %(d)s)
          AND (lower(r.code) ~ ('^' || %(a)s || '[0-9]') OR EXISTS (
            SELECT 1 FROM core.source_reference sr
            WHERE sr.subject_type = 'route' AND sr.subject_id = r.id
              AND lower(sr.external_id) ~ ('^' || %(a)s || '[0-9]')))""",
        {"a": area.lower(), "d": discontinued, "season": season})]


def near_mapped(conn, route_ids: list[str], mapped: str) -> dict[str, float | None]:
    """For each route, how much of its length on the ground lies within 20 m of a mapped path or road.

    None where nothing is mapped within 2 km of it: there is nothing to compare with.
    Worked out stretch by stretch, each once however many routes walk it and
    however often it is asked: laying buffers round the mapped lines is what
    takes the time, and after a change only the stretches changed are new.
    """
    near = kept.answers(conn, "near mapped")       # by revision: its length, whether anything is mapped by it, how much lies by it
    legs = conn.execute("""
        SELECT DISTINCT l.route_id::text, r.id::text
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id
        JOIN core.edge_revision r ON r.id = e.current_revision_id
        WHERE l.route_id = ANY(%s::uuid[]) AND r.kind NOT IN ('water', 'glacier')""", (route_ids,)).fetchall()
    new = list({revision for _, revision in legs} - near.keys())
    if new:
        for revision, metres, something, by_it in conn.execute(f"""
                SELECT r.id::text, ST_Length(r.geom),
                       EXISTS (SELECT 1 FROM {mapped} p WHERE ST_DWithin(p.geom, r.geom, 2000)),
                       coalesce(ST_Length(ST_Intersection(r.geom, (
                           SELECT ST_Union(ST_Buffer(p.geom, 20)) FROM {mapped} p
                           WHERE ST_DWithin(p.geom, r.geom, 20)))), 0)
                FROM core.edge_revision r WHERE r.id = ANY(%s::uuid[])""", (new,)):
            near[revision] = (metres, something, by_it)
    share: dict[str, float | None] = {}
    by_route: dict[str, list[tuple[float, bool, float]]] = {}
    for route, revision in legs:
        by_route.setdefault(route, []).append(near[revision])
    for route, stretches in by_route.items():
        metres = sum(m for m, _, _ in stretches)
        share[route] = (sum(n for _, _, n in stretches) / metres
                        if metres and any(s for _, s, _ in stretches) else None)
    return share


def _who(route: dict) -> list[str]:
    """Everybody said to maintain a route of yours: on the route, or on a stretch of it."""
    return sorted({*(route.get("maintained_by") or []), *(m["name"] for m in route.get("maintainers") or [])} - {"not stated"})


def worklist(conn, area: str, *, season: str = seasons.SUMMER) -> dict:
    """Candidates still to be made yours, and what is wrong with your routes, places and network, of the season
    asked for.

    An area is a three-letter route code prefix, such as jot.
    """
    from stiflyt2.domain import whose

    area = area.lower()
    season = seasons.known(season)
    tables = seasons.CANDIDATES[season]
    items = []
    home = set(whose.home_dnt(conn))       # candidates that say only "DNT" and are DNT Oslo og omegn's

    # The candidates routes of yours were made from that have "DNT" among their maintainers and do not name DNT
    # Oslo og omegn: filled below once their ids are known. Such a route was made on the word "DNT" alone.
    on_dnt: set[str] = set()

    def dnt(ids, names) -> str | None:
        """For a route that says only "DNT", or one of yours made on the word "DNT" alone: "home" where it is DNT
        Oslo og omegn's by the routes it meets, else "bare", for a person to say whose it is."""
        if not (whose.bare(names) or set(ids) & on_dnt):
            return None
        return "home" if set(ids) & home else "bare"
    # The winter's candidates have no shape worked out: none is said to be one clean line.
    shape = ("s.shape, s.pieces, s.ends", "JOIN source_index.route_shape s ON s.route_id = r.id")
    if season != seasons.SUMMER:
        shape = ("NULL::text AS shape, NULL::int AS pieces, NULL::int AS ends", "")
    candidates = _rows(conn, f"""
        SELECT r.id, r.label, r.name, {shape[0]}, r.maintainers,
               round((r.length_m / 1000)::numeric, 1)::float8 AS length_km
        FROM source_index.{tables.route} r {shape[1]}
        WHERE r.area_prefix = %(a)s ORDER BY length(r.code), r.label""", {"a": area})
    clean, left = 0, 0
    withdrawn = routes.withdrawn_by_a_person(conn)
    said_why = routes.withdrawn_why(conn)
    taken_out = routes.taken_out_by_a_person(conn)
    rows = []       # every route of the area, yours or not, for the one list a person works from
    for c in candidates:
        if routes.owner_of(conn, c["id"]):
            continue
        row = {"kind": "candidate", "id": c["id"], "code": c["label"], "km": c["length_km"],
               "name": None if (c["name"] or "Ukjent") == "Ukjent" else c["name"], "done": False,
               "maintainers": sorted(c["maintainers"] or []), "dnt": dnt([c["id"]], c["maintainers"])}
        rows.append(row)
        if c["label"] in taken_out:
            # A route of yours was made from it and no longer runs over it: a person took it out.
            # A number on a bit of line away from its route, not a route to make yours.
            left += 1
            row["withdrawn"] = True
            over = [code for (code,) in conn.execute(f"""
                SELECT DISTINCT y.code FROM source_index.{tables.route_segment} rs
                JOIN core.source_reference ad ON ad.subject_type = 'edge' AND ad.source_key = 'turrutebasen'
                     AND ad.ref_type = 'adopted_from' AND ad.external_id = rs.segment_id
                JOIN core.route_leg l ON l.edge_id = ad.subject_id
                JOIN core.route y ON y.id = l.route_id AND y.status = 'active' AND y.season = %s
                WHERE rs.route_id = %s ORDER BY 1""", (season, c["id"]))]
            out = taken_out[c["label"]]
            row["problems"] = [
                tx("Taken out of {0}, which was made from it: {1} runs there. Kartverket is asked to take the number off",
                   out, over[0]) if len(over) == 1
                else tx("Taken out of {0}, which was made from it: {1} run there. Kartverket is asked to take the number off",
                        out, tx("{0} and {1}", ", ".join(over[:-1]), over[-1])) if over
                else tx("Taken out of {0}, which was made from it. Kartverket is asked to take the number off", out)]
            continue
        # A withdrawn candidate is withdrawn whatever its shape: one of three ends, made yours to be withdrawn, is
        # no longer something to make yours (ron80, the line of ron46 under a second number).
        if c["shape"] in ("line", None) or c["label"] in withdrawn:
            if c["label"] in withdrawn:
                left += 1  # a person withdrew its route: making in bulk leaves it alone
                row["withdrawn"] = True
                # Where other routes of yours run over all of it, it was a number too many, not a route.
                covered = conn.execute(f"""
                    SELECT coalesce(sum(t.length_m) FILTER (WHERE EXISTS (
                               SELECT 1 FROM core.source_reference ad JOIN core.route_leg l ON l.edge_id = ad.subject_id
                               JOIN core.route y ON y.id = l.route_id AND y.status = 'active' AND y.season = %s
                               WHERE ad.subject_type = 'edge' AND ad.source_key = 'turrutebasen'
                                 AND ad.ref_type = 'adopted_from' AND ad.external_id = t.id)), 0)
                           / nullif(sum(t.length_m), 0)
                    FROM source_index.{tables.route_segment} rs
                    JOIN source_index.{tables.segment} t ON t.id = rs.segment_id
                    WHERE rs.route_id = %s""", (season, c["id"])).fetchone()[0] or 0
                row["problems"] = [tx("You withdrew it ({0}), and Kartverket is asked to take the number off",
                                      said_why[c["label"]]) if c["label"] in said_why
                                   else tx("You withdrew it: other routes of yours run there, and Kartverket is asked "
                                      "to take the number off") if covered >= corrections.COVERED
                                   else tx("You withdrew it: a number on a stray bit of line, which Kartverket is asked "
                                           "to take off") if c["length_km"] * 1000 < corrections.STRAY_M
                                   else tx("You withdrew it: it is left as a candidate")]
            elif c["shape"] is None:
                row["problems"] = [tx("Not made yours yet")]
            else:
                clean += 1
                row["problems"] = [tx("One clean line, not made yours yet")]
            continue
        what = (tx("in {0} pieces", c["pieces"]) if c["shape"] == "pieces"
                else tx("a loop") if c["shape"] == "loop" else tx("{0} ends", c["ends"]))
        row["problems"] = [tx("Not one line: {0}", what)]
        items.append({"about": "candidate", "id": c["id"], "label": c["label"],
                      "problem": "shape", "text": tx("Not yours yet: {0}", what)})

    mine = routes_of(conn, area, season=season)
    gone = routes_of(conn, area, discontinued=True, season=season)
    made_from: dict[str, list] = {}
    for route_id, candidate in conn.execute(
            """SELECT subject_id::text, detail->>'candidate_id' FROM core.source_reference
               WHERE subject_type = 'route' AND ref_type = 'adopted_from' AND subject_id = ANY(%s::uuid[])""",
            ([str(m) for m in [*mine, *gone]],)):
        made_from.setdefault(route_id, []).append(candidate)
    made_ids = [c for cs in made_from.values() for c in cs if c]
    on_dnt.update(i for i, names in conn.execute(
        f"SELECT id, maintainers FROM source_index.{tables.route} WHERE id = ANY(%s)", (made_ids,))
        if whose.BARE in {whose.norm(n) for n in names or []} and whose.HOME not in {whose.norm(n) for n in names or []})
    mapped = routes.mapped_lines(conn)      # paths, and roads where they are loaded
    share = near_mapped(conn, mine, mapped)
    told = routes.summaries(conn, [*mine, *gone])         # each route as the list needs it, all at once
    reviewed, yours = 0, []
    for route_id in mine:
        r = told[route_id]
        reviewed += r["reviewed"]
        yours.append({"id": r["id"], "code": r["code"], "name": r["name"] or r["generated_name"],
                      "reviewed": r["reviewed"], "shape": r["shape"], "maintainers": _who(r),
                      "dnt": dnt(made_from.get(str(r["id"]), []), _who(r)),
                      "unpublished": r["unpublished"] and r["unpublished"]["why"], "manual": r["manual"],
                      "km": round(r["length"]["on_foot_m"] / 1000, 1)})

        def add(problem, text, route=r):
            items.append({"about": "route", "id": route["id"], "label": route["code"],
                          "problem": problem, "text": text})

        if r["shape"] == "pieces":
            gap = max(g["metres"] for g in r["gaps"])
            add("shape", tx("In {0} pieces, the widest gap {1} m", r["pieces"], gap))
        elif r["shape"] == "branched":
            add("shape", tx("{0} ends: a spur or a fork", len(r["ends"])))
        elif r["shape"] == "doubled":
            twice = [g["metres"] for d in r["doubles"] for g in d["stretches"][1:]]
            add("shape", tx("Two stretches between the same two junctions ({0} m): one too many", max(twice))
                if twice else tx("It goes round a loop on its way: more stretches than one line has"))
        if not r["name"] and not r["generated_name"]:
            loose = sum(1 for e in r["ends"] if not e["place"])
            add("name", tx("No name: a round trip is not named after its ends") if r["shape"] == "loop"
                else tx("No name: it does not run between two places") if r["shape"] != "line"
                else tx("No name: {0} of its ends is not at a place", loose) if loose == 1
                else tx("No name: {0} of its ends are not at a place", loose))
        if share.get(route_id) is not None and share[route_id] < LOW_SHARE and r["length"]["on_foot_m"] > 500:
            add("geometry", tx("Only {0} % lies within 20 m of a mapped path or road", round(share[route_id] * 100)))
        if r["code_provisional"]:
            add("code", tx("Has a temporary code"))

    for p in _rows(conn, """
            SELECT p.id, p.name, (SELECT count(*) FROM core.node n
                                  WHERE n.place_id = p.id AND n.status = 'active')::int AS points
            FROM core.place p
            WHERE p.status = 'confirmed' AND NOT p.reviewed AND p.id IN (
                SELECT sr.subject_id FROM core.source_reference sr
                JOIN source_index.route_end e ON e.anchor_id = sr.detail->>'anchor_id'
                JOIN source_index.route r ON r.id = e.route_id
                WHERE sr.subject_type = 'place' AND r.area_prefix = %(a)s)
            ORDER BY 3 DESC, 2""", {"a": area}):
        if p["points"] > 1:
            items.append({"about": "place", "id": str(p["id"]), "label": p["name"], "problem": "place",
                          "text": tx("Routes arrive at {0} spots: check which belong", p["points"])})
    net = network.validate(conn, mine, season=season)
    # A finding a person has looked at and found right is kept apart, and can be brought back.
    settled = {key for (key,) in conn.execute("SELECT key FROM core.accepted_finding")}
    accepted = []
    for f in net.pop("findings"):
        item = {"about": "network", "id": None, "label": f["label"], "kind": f["kind"],
                "problem": "end" if f["kind"] in ("open end", "dead end") else "network",
                "text": f["text"], "lon": f["lon"], "lat": f["lat"], "key": f["key"],
                "whole": f.get("whole", False), "bbox": f.get("bbox")}
        (accepted if f["key"] in settled else items).append(item)
    # Discontinued routes are kept and listed, and nothing is asked of them.
    for route_id in gone:
        r = told[route_id]
        rows.append({"kind": "yours", "id": r["id"], "code": r["code"], "name": r["name"] or r["generated_name"],
                     "km": round(r["length"]["on_foot_m"] / 1000, 1), "done": r["reviewed"], "discontinued": True,
                     "maintainers": _who(r), "dnt": dnt(made_from.get(str(r["id"]), []), _who(r)),
                     "unpublished": r["unpublished"] and r["unpublished"]["why"], "manual": r["manual"],
                     "problems": [tx("Discontinued since {0}: {1}", day(r["discontinued"]["since"]), r["discontinued"]["why"])]})
    for r in yours:
        rows.append({"kind": "yours", "id": r["id"], "code": r["code"], "name": r["name"], "km": r["km"],
                     "done": r["reviewed"], "unpublished": r["unpublished"], "manual": r["manual"], "maintainers": r["maintainers"], "dnt": r["dnt"],
                     "problems": [i["text"] for i in items if i["about"] == "route" and i["id"] == r["id"]]})
    rows.sort(key=lambda r: (len(r["code"].split("/")[0]), r["code"]))
    order = {"shape": 0, "network": 1, "geometry": 2, "name": 3, "place": 4, "code": 5, "end": 6}
    items.sort(key=lambda i: (order[i["problem"]], i["about"], i.get("kind", ""),
                              len(i["label"]), i["label"]))
    return {"area": area, "candidates": len(candidates), "clean_candidates": clean,
            "withdrawn_candidates": left,
            "your_routes": len(mine), "reviewed_routes": reviewed,
            "discontinued_routes": sum(1 for r in rows if r.get("discontinued")), "network": net, "items": items,
            "accepted": accepted, "all": rows,
            "routes": sorted(yours, key=lambda r: (len(r["code"]), r["code"]))}
