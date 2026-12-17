"""Who manages the land a route crosses: the feature `authorities` (in the pages, «Forvaltning»).

Before work on a route (a work party, a bridge, new marking, staking a winter route, driving in to a hut), those
who manage the land may have to be asked or told. This says who they are, from public registers: along a route, in
the order it crosses them, with where along it and how far; at a spot (a hut); and for an area, which routes cross
each of them.

- The municipalities, and the counties they are in (Kartverket's administrative units): the municipality decides
  on driving in the outfield and on building. Whether it is in the Sami language administrative area.
- The protected areas (Miljødirektoratet's Naturbase): national parks, landscape protection areas, nature reserves
  and the rest, each with who manages it (a national park board, a protected area board, the county governor or
  the municipality), its regulation at Lovdata and its fact sheet.
- Where reindeer are herded (Landbruksdirektoratet): the districts of the Sami reindeer herding area, and the
  areas licensed outside it (the tame reindeer companies).
- The wild reindeer areas (Miljødirektoratet): the living area and its wild reindeer board, and where along the
  route the herds calve, graze or migrate, and when.
- The heritage sites near the route (Riksantikvaren's Kulturminnesøk), which the county municipality manages.

What the rules ask of the work in each is not said here: the registers say who and where, the regulations and
those who manage the land say what. All of it is public, and none of it is kept: it is worked out from the
registers as they are each time it is asked for.
"""
from __future__ import annotations

import uuid

from psycopg.rows import dict_row

from stiflyt2 import features, seasons
from stiflyt2.domain.places import Invalid, NotFound
from stiflyt2.index.query import WEB_MERCATOR_WIDTH
from stiflyt2.ops import along as on_route
from stiflyt2.ops import areas as areas_of
from stiflyt2.say import later, tx

features.feature("authorities", "see who manages the land the routes cross: municipalities, protected areas, "
                 "reindeer herding and wild reindeer", "ask to be given the feature `authorities`")

GAP_M = 2               # pieces of one area this near along the route are one span
OUTSIDE_M = 20          # a stretch in no municipality this long is said (abroad, or out at sea)
HERITAGE_M = 150        # a heritage site this near the route is counted, as on the route card
MOST_SITES = 50         # heritage sites listed, at most
LIVING = "leveområde"   # a wild reindeer area as a whole; its parts are what the herds use it for
_POINT = "ST_Transform(ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326), 25833)"
TABLES = {"municipality": later("the municipalities"), "protected_area": later("the protected areas"),
          "reindeer_herding": later("reindeer herding"), "wild_reindeer": later("the wild reindeer areas")}
KINDS = {"nasjonalpark": later("national park"), "landskapsvernområde": later("landscape protection area"),
         "naturreservat": later("nature reserve"), "marintVerneområde": later("marine protected area"),
         "annenFredning": later("other protection")}
MANAGERS = {"nasjonalparkstyre": later("national park board"), "verneområdestyre": later("protected area board"),
            "statsforvalter": later("county governor"), "kommune": later("municipality"),
            "statsforvalterOgKommune": later("county governor and municipality"),
            "syssemesteren": later("Governor of Svalbard")}
HERDING = {"district": later("reindeer herding district"), "licence": later("licensed reindeer herding")}
USES = {LIVING: later("living area"), "kalvingsområde": later("calving area"), "trekkområde": later("migration passage"),
        "beiteområde": later("grazing area")}
PERIODS = {"heleÅret": later("all year"), "vinter": later("winter"), "vår": later("spring"),
           "sommerHøst": later("summer and autumn")}


def _rows(conn, sql: str, params: dict | None = None) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params or {}).fetchall()


def _said(words: dict, key: str | None) -> str | None:
    return tx(words[key]) if key in words else key


def _loaded(conn) -> set[str]:
    """The registers that are imported here."""
    return {t for t in TABLES if conn.execute("SELECT to_regclass(%s) IS NOT NULL", (f"source_index.{t}",)).fetchone()[0]}


def county_name(county: str | None) -> str | None:
    """A county as one says it: the first of its names ("Innlandet - Sisdajve" is Innlandet)."""
    return county.split(" - ")[0].strip() if county else None


def _county(no: str | None, county: str | None) -> dict | None:
    name = county_name(county)
    return {"no": no, "name": name, "council": tx("{0} county municipality", name)} if name else None


# --- along a route -------------------------------------------------------------------------------------------------

def _crossed(conn, walked: on_route.Route, table: str, columns: str) -> list[dict]:
    """The pieces of a register's areas a route crosses: of each, the columns asked for, where along the route it goes
    in and out, and the line of the route in it (in degrees, as walked)."""
    legs = {leg["seq"]: leg for leg in walked.legs}
    if not legs:
        return []
    found = _rows(conn, f"""
        SELECT x.seq, {columns},
               ST_LineLocatePoint(v.geom, ST_StartPoint(part.geom)) AS a, ST_LineLocatePoint(v.geom, ST_EndPoint(part.geom)) AS b,
               ST_AsGeoJSON(ST_Transform(part.geom, 4326), 6)::json -> 'coordinates' AS line
        FROM unnest(%(seqs)s::int[], %(edges)s::uuid[]) x(seq, edge)
        JOIN core.edge e ON e.id = x.edge JOIN core.edge_revision v ON v.id = e.current_revision_id
        JOIN source_index.{table} t ON ST_Intersects(t.geom, v.geom)
        CROSS JOIN LATERAL ST_Dump(ST_CollectionExtract(ST_Intersection(v.geom, t.geom), 2)) part
        WHERE ST_Length(part.geom) > 0.5""",
        {"seqs": list(legs), "edges": [leg["edge"] for leg in legs.values()]})
    out = []
    for x in found:
        leg = legs[x.pop("seq")]
        lo, hi = sorted((x.pop("a"), x.pop("b")))
        if leg["reversed"]:
            lo, hi = 1 - hi, 1 - lo
        line = x["line"] if not leg["reversed"] else list(reversed(x["line"]))
        out.append({**x, "from_m": leg["start"] + leg["m"] * lo, "to_m": leg["start"] + leg["m"] * hi, "line": line})
    return out


def _gathered(parts: list[dict], key, part: tuple[float, float]) -> list[dict]:
    """The pieces of one thing (by `key`) as one: its spans along the part of the route asked for, joined where they
    meet, how far in all, and its lines. In the order the route first comes to each."""
    lo, hi = part
    things: dict = {}
    for p in sorted(parts, key=lambda p: p["from_m"]):
        a, b = max(p["from_m"], lo), min(p["to_m"], hi)
        if b - a <= 0.5:
            continue
        t = things.setdefault(key(p), {**{k: v for k, v in p.items() if k not in ("from_m", "to_m", "line")},
                                       "spans": [], "lines": []})
        spans = t["spans"]
        if spans and a - spans[-1][1] <= GAP_M:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, b])
        t["lines"].append(p["line"])
    for t in things.values():
        t["metres"] = round(sum(b - a for a, b in t["spans"]))
        t["spans"] = [{"from_m": round(a), "to_m": round(b)} for a, b in t["spans"]]
    return list(things.values())


def _municipalities(parts: list[dict], part) -> list[dict]:
    return [{"no": m["no"], "name": m["name"], "county": _county(m["county_no"], m["county"]), "sami": m["sami"],
             "spans": m["spans"], "metres": m["metres"], "lines": m["lines"]}
            for m in _gathered(parts, lambda p: p["no"], part)]


def _protected(p: dict) -> dict:
    return {"id": p["id"], "name": p["name"], "kind": p["kind"], "kind_said": _said(KINDS, p["kind"]),
            "manager": p["manager"], "manager_kind": p["manager_kind"],
            "manager_said": _said(MANAGERS, p["manager_kind"]), "manager_url": p["manager_url"],
            "regulation": p["regulation"], "factsheet": p["factsheet"]}


def _herding(p: dict) -> dict:
    return {"kind": p["kind"], "kind_said": _said(HERDING, p["kind"]), "code": p["code"], "name": p["name"],
            "label": p["label"]}


def _wild(parts: list[dict], part) -> list[dict]:
    """The wild reindeer areas: each with its board, where the route is in it, and the parts of it the route goes
    through that the herds use for something (calving, grazing, migrating), and when."""
    areas = []
    for a in _gathered(parts, lambda p: p["area"], part):
        mine = [p for p in parts if p["area"] == a["area"]]
        living = _gathered([p for p in mine if p["function"] == LIVING], lambda p: p["area"], part)
        uses = _gathered([p for p in mine if p["function"] != LIVING], lambda p: (p["name"], p["period"]), part)
        whole = living[0] if living else a
        areas.append({"area": a["area"], "board": whole["board"] or a["board"], "factsheet": whole["factsheet"],
                      "norm": whole.get("norm") or a.get("norm"), "spans": whole["spans"], "metres": whole["metres"],
                      "lines": whole["lines"],
                      "uses": [{"name": u["name"], "use": u["function"], "use_said": _said(USES, u["function"]),
                                "period": u["period"], "period_said": _said(PERIODS, u["period"]),
                                "spans": u["spans"], "metres": u["metres"], "lines": u["lines"]} for u in uses]})
    return areas


def _heritage(conn, route: str, walked: on_route.Route, part, municipalities: list[dict]) -> dict:
    """The heritage sites near the part of the route asked for, a site once with its monuments, and the county
    municipalities that manage them (by the municipality the route is in where it passes each)."""
    lo, hi = part
    if not conn.execute("SELECT to_regclass('source_index.heritage') IS NOT NULL").fetchone()[0]:
        return {"near_m": HERITAGE_M, "count": 0, "protected": 0, "sites": [], "councils": []}
    found = _rows(conn, """
        SELECT DISTINCT ON (h.kind, h.id) h.kind, h.id, h.name, h.protection, h.url, h.site_id, l.seq,
               ST_LineLocatePoint(v.geom, ST_ClosestPoint(v.geom, h.geom)) AS at
        FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision v ON v.id = e.current_revision_id
        JOIN source_index.heritage h ON ST_DWithin(h.geom, v.geom, %(near)s)
        WHERE l.route_id = %(r)s AND h.kind IN ('lokalitet', 'enkeltminne')
        ORDER BY h.kind, h.id, ST_Distance(v.geom, h.geom)""", {"r": route, "near": HERITAGE_M})
    legs = {leg["seq"]: leg for leg in walked.legs}
    sites: dict[str, dict] = {}
    for h in sorted(found, key=lambda h: h["kind"] != "lokalitet"):      # a site before its monuments
        leg = legs[h["seq"]]
        at_m = leg["start"] + leg["m"] * ((1 - h["at"]) if leg["reversed"] else h["at"])
        if not lo - 0.5 <= at_m <= hi + 0.5:
            continue
        key = h["site_id"] or (h["id"].split("-")[0] if h["kind"] == "lokalitet" else f"{h['kind']}:{h['id']}")
        if key in sites:
            sites[key]["protected"] = sites[key]["protected"] or h["protection"] == "AUT"
            continue
        sites[key] = {"name": h["name"], "protected": h["protection"] == "AUT", "url": h["url"], "at_m": round(at_m)}
    listed = sorted(sites.values(), key=lambda s: s["at_m"])
    councils: dict[str, dict] = {}
    for s in listed:
        m = next((m for m in municipalities if any(x["from_m"] - GAP_M <= s["at_m"] <= x["to_m"] + GAP_M for x in m["spans"])), None)
        if m and m["county"]:
            councils.setdefault(m["county"]["no"], {**m["county"], "sites": 0})["sites"] += 1
    return {"near_m": HERITAGE_M, "count": len(listed), "protected": sum(s["protected"] for s in listed),
            "sites": listed[:MOST_SITES], "councils": list(councils.values())}


def _outside(municipalities: list[dict], part) -> list[dict]:
    """Where the part of the route asked for is in no municipality of Norway: abroad, or out at sea."""
    lo, hi = part
    covered = sorted((s["from_m"], s["to_m"]) for m in municipalities for s in m["spans"])
    gaps, at = [], lo
    for a, b in covered:
        if a - at > OUTSIDE_M:
            gaps.append({"from_m": round(at), "to_m": round(a)})
        at = max(at, b)
    if hi - at > OUTSIDE_M:
        gaps.append({"from_m": round(at), "to_m": round(hi)})
    return gaps


def _route(conn, route: str) -> tuple:
    try:
        uuid.UUID(route)
    except ValueError:
        raise NotFound(tx("no route in use has the id {0}", route)) from None
    r = conn.execute("SELECT code, name, season FROM core.route WHERE id = %s AND status = 'active'", (route,)).fetchone()
    if not r:
        raise NotFound(tx("no route in use has the id {0}", route))
    return r


def along(conn, route: str, from_m: float | None = None, to_m: float | None = None) -> dict:
    """Who manages the land a route crosses, in the order it crosses it, with where along it and how far: the whole
    route, or the part of it from `from_m` to `to_m` (metres from its start)."""
    code, name, season = _route(conn, route)
    walked = on_route.Route(conn, route)
    lo, hi = from_m or 0.0, walked.metres if to_m is None else to_m
    if not 0 <= lo < hi <= walked.metres + 0.5:
        raise Invalid(tx("the route is {0} km long: say a part of it from 0 to there", format(walked.metres / 1000, ".1f")))
    part, loaded = (lo, min(hi, walked.metres)), _loaded(conn)
    municipalities = _municipalities(_crossed(conn, walked, "municipality", "t.no, t.name, t.county_no, t.county, t.sami"), part) \
        if "municipality" in loaded else []
    counties: dict[str, dict] = {}
    for m in municipalities:
        if m["county"]:
            c = counties.setdefault(m["county"]["no"], {**m["county"], "metres": 0, "municipalities": []})
            c["metres"] += m["metres"]
            c["municipalities"].append(m["name"])
    protected = [{**_protected(p), "spans": p["spans"], "metres": p["metres"], "lines": p["lines"]}
                 for p in _gathered(_crossed(conn, walked, "protected_area",
                                             "t.id, t.name, t.kind, t.manager, t.manager_kind, t.manager_url, "
                                             "t.regulation, t.factsheet"), lambda p: p["id"], part)] \
        if "protected_area" in loaded else []
    herding = [{**_herding(p), "spans": p["spans"], "metres": p["metres"], "lines": p["lines"]}
               for p in _gathered(_crossed(conn, walked, "reindeer_herding", "t.kind, t.code, t.name, t.label"),
                                  lambda p: (p["kind"], p["code"]), part)] if "reindeer_herding" in loaded else []
    wild = _wild(_crossed(conn, walked, "wild_reindeer", "t.area, t.name, t.function, t.period, t.board, t.factsheet, t.norm"),
                 part) if "wild_reindeer" in loaded else []
    return {"route": {"id": route, "code": code, "name": name, "season": season}, "metres": round(walked.metres),
            "from_m": round(part[0]), "to_m": round(part[1]),
            "municipalities": municipalities, "counties": list(counties.values()), "protected": protected,
            "reindeer_herding": herding, "wild_reindeer": wild,
            "heritage": _heritage(conn, route, walked, part, municipalities),
            "outside": _outside(municipalities, part) if "municipality" in loaded else [],
            "not_loaded": [tx(TABLES[t]) for t in TABLES if t not in loaded]}


# --- at a spot ------------------------------------------------------------------------------------------------------

def at(conn, lon: float, lat: float) -> dict:
    """Who manages the land at a spot (a hut, a parking place): its municipality and county, the protected areas,
    reindeer herding and wild reindeer areas it lies in, and the heritage sites near it."""
    p, loaded = {"lon": lon, "lat": lat, "near": HERITAGE_M}, _loaded(conn)
    m = _rows(conn, f"SELECT no, name, county_no, county, sami FROM source_index.municipality "
                    f"WHERE ST_Intersects(geom, {_POINT}) LIMIT 1", p) if "municipality" in loaded else []
    protected = [_protected(x) for x in _rows(conn, f"""
        SELECT DISTINCT ON (id) id, name, kind, manager, manager_kind, manager_url, regulation, factsheet
        FROM source_index.protected_area WHERE ST_Intersects(geom, {_POINT}) ORDER BY id""", p)] \
        if "protected_area" in loaded else []
    herding = [_herding(x) for x in _rows(conn, f"""
        SELECT DISTINCT kind, code, name, label FROM source_index.reindeer_herding WHERE ST_Intersects(geom, {_POINT})
        ORDER BY kind, code""", p)] if "reindeer_herding" in loaded else []
    wild = []
    if "wild_reindeer" in loaded:
        found = _rows(conn, f"""SELECT DISTINCT ON (id) area, name, function, period, board, factsheet
                                FROM source_index.wild_reindeer WHERE ST_Intersects(geom, {_POINT}) ORDER BY id""", p)
        for area in dict.fromkeys(x["area"] for x in found):
            mine = [x for x in found if x["area"] == area]
            whole = next((x for x in mine if x["function"] == LIVING), mine[0])
            wild.append({"area": area, "board": whole["board"], "factsheet": whole["factsheet"],
                         "uses": [{"name": x["name"], "use": x["function"], "use_said": _said(USES, x["function"]),
                                   "period": x["period"], "period_said": _said(PERIODS, x["period"])}
                                  for x in mine if x["function"] != LIVING]})
    heritage = conn.execute(f"""SELECT count(DISTINCT coalesce(site_id, split_part(id, '-', 1))),
                                       count(DISTINCT coalesce(site_id, split_part(id, '-', 1))) FILTER (WHERE protection = 'AUT')
                                FROM source_index.heritage WHERE kind IN ('lokalitet', 'enkeltminne')
                                  AND ST_DWithin(geom, {_POINT}, %(near)s)""", p).fetchone() \
        if conn.execute("SELECT to_regclass('source_index.heritage') IS NOT NULL").fetchone()[0] else (0, 0)
    here = m[0] if m else None
    return {"lon": lon, "lat": lat,
            "municipality": {"no": here["no"], "name": here["name"], "sami": here["sami"],
                             "county": _county(here["county_no"], here["county"])} if here else None,
            "protected": protected, "reindeer_herding": herding, "wild_reindeer": wild,
            "heritage": {"near_m": HERITAGE_M, "count": heritage[0], "protected": heritage[1]},
            "not_loaded": [tx(TABLES[t]) for t in TABLES if t not in loaded]}


def at_place(conn, place: str) -> dict:
    """Who manages the land at one of our places (a hut, a parking place), by its id."""
    try:
        uuid.UUID(place)
    except ValueError:
        raise NotFound(tx("no place has the id {0}", place)) from None
    row = conn.execute("""SELECT name, kind, ST_X(ST_Transform(geom, 4326)), ST_Y(ST_Transform(geom, 4326))
                          FROM core.place WHERE id = %s AND status = 'confirmed'""", (place,)).fetchone()
    if not row:
        raise NotFound(tx("no place has the id {0}", place))
    return {"place": {"id": place, "name": row[0], "kind": row[1]}, **at(conn, row[2], row[3])}


# --- an area --------------------------------------------------------------------------------------------------------

def area(conn, area: str, season: str = seasons.SUMMER) -> dict:
    """Of an area's routes in use (those added to it from another too): who manages the land each crosses, and for
    each who manages land there (`about`: protected, reindeer_herding, wild_reindeer, municipalities), the routes
    that cross it. So that a board can be told of a season's work at once."""
    season = seasons.known(season)
    loaded = _loaded(conn)
    routes = _rows(conn, """
        SELECT r.id::text, r.code, coalesce(r.name, '') AS name FROM core.route r
        WHERE r.status = 'active' AND r.season = %(season)s AND r.discontinued_since IS NULL AND r.unpublished_why IS NULL
          AND (lower(left(r.code, 3)) = %(area)s OR r.id = ANY(%(added)s::uuid[]))
        ORDER BY length(r.code), r.code""",
        {"area": area.lower(), "season": season, "added": areas_of.added_to(conn, area, season=season)})
    ids = [r["id"] for r in routes]

    def crossing(table: str, columns: str) -> list[dict]:
        if table not in loaded or not ids:
            return []
        return _rows(conn, f"""
            SELECT DISTINCT l.route_id::text AS route, {columns}
            FROM core.route_leg l JOIN core.edge e ON e.id = l.edge_id JOIN core.edge_revision v ON v.id = e.current_revision_id
            JOIN source_index.{table} t ON ST_Intersects(t.geom, v.geom)
            WHERE l.route_id = ANY(%(ids)s::uuid[]) AND ST_Length(ST_Intersection(t.geom, v.geom)) > 0.5""", {"ids": ids})

    code = {r["id"]: r["code"] for r in routes}
    of_route: dict[str, dict] = {r["id"]: {"municipalities": [], "protected": [], "reindeer_herding": [], "wild_reindeer": []}
                                 for r in routes}
    held: dict[tuple, dict] = {}

    def add(kind: str, key, said: dict, route: str, name: str) -> None:
        h = held.setdefault((kind, key), {**said, "about": kind, "routes": set()})
        h["routes"].add(route)
        if name not in of_route[route][kind]:
            of_route[route][kind].append(name)

    for x in crossing("municipality", "t.no, t.name, t.county_no, t.county, t.sami"):
        add("municipalities", x["no"], {"no": x["no"], "name": x["name"], "sami": x["sami"],
                                        "county": _county(x["county_no"], x["county"])}, x["route"], x["name"])
    for x in crossing("protected_area", "t.id, t.name, t.kind, t.manager, t.manager_kind, t.manager_url, t.regulation, t.factsheet"):
        add("protected", x["id"], _protected(x), x["route"], x["name"])
    for x in crossing("reindeer_herding", "t.kind, t.code, t.name, t.label"):
        add("reindeer_herding", (x["kind"], x["code"]), _herding(x), x["route"], x["name"])
    for x in crossing("wild_reindeer", "t.area, t.board, t.factsheet"):
        add("wild_reindeer", x["area"], {"area": x["area"], "name": x["area"], "board": x["board"]}, x["route"], x["area"])
    order = {"protected": 0, "reindeer_herding": 1, "wild_reindeer": 2, "municipalities": 3}
    listed = sorted(held.values(), key=lambda h: (order[h["about"]], -len(h["routes"]), h.get("name") or ""))
    for h in listed:
        h["routes"] = sorted((code[r] for r in h["routes"]), key=lambda c: (len(c), c))
    return {"area": area.lower(), "season": season,
            "routes": [{**r, **of_route[r["id"]]} for r in routes], "authorities": listed,
            "not_loaded": [tx(TABLES[t]) for t in TABLES if t not in loaded]}


# --- on the map -----------------------------------------------------------------------------------------------------

MIN_ZOOM = 7


def tile(conn, z: int, x: int, y: int) -> bytes:
    """A vector tile of the protected areas (`protected`), where reindeer are herded (`herding`) and the wild
    reindeer areas as wholes (`wild`). An area's pieces in the tile are joined again, so that its edge is drawn
    where it is and not where it was cut."""
    if z < MIN_ZOOM:
        return b""
    loaded = _loaded(conn)
    width = WEB_MERCATOR_WIDTH / 2**z
    bounds = """SELECT ST_TileEnvelope(%(z)s, %(x)s, %(y)s) AS tile,
                       ST_Transform(ST_Segmentize(ST_TileEnvelope(%(z)s, %(x)s, %(y)s, margin => 0.03), %(step)s), 25833) AS area"""
    layers = [("protected", "protected_area", "t.id, t.name, t.kind", "TRUE"),
              ("herding", "reindeer_herding", "t.kind, t.code, t.name", "TRUE"),
              ("wild", "wild_reindeer", "t.area AS name, t.board", f"t.function = '{LIVING}'")]
    body = b""
    for layer, table, columns, where in layers:
        if table not in loaded:
            continue
        row = conn.execute(f"""
            WITH b AS ({bounds}),
            f AS (SELECT ST_AsMVTGeom(ST_Simplify(ST_Transform(ST_Union(ST_ClipByBox2D(t.geom, b.area::box2d)), 3857),
                                                  %(tolerance)s), b.tile, 4096, 64, true) AS geom, {columns}
                  FROM source_index.{table} t, b WHERE t.geom && b.area AND {where}
                  GROUP BY {columns.replace(" AS name", "")}, b.tile)
            SELECT ST_AsMVT(f, %(layer)s, 4096, 'geom') FROM f WHERE geom IS NOT NULL""",
            {"z": z, "x": x, "y": y, "layer": layer, "step": width / 8, "tolerance": width / 4096}).fetchone()
        body += bytes(row[0] or b"")
    return body
