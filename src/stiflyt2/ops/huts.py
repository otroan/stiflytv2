"""The huts (the feature `huts`): of what kind each is, whose, and when it is staffed.

A place of ours is a hut or it is not; more than that UT.no knows (`stiflyt2/huts.py` reads it). What it says is kept
beside the places, by its own number, and a place is held against it by where it lies: the hut within 300 m with a
name like it, or within 100 m while its page has not been read, the nearest first and each once. One there with
another name is for a person to say. What a person says goes before what UT.no says, also of kind.

DNT's huts that are no places of ours are listed too, so that they can be made so.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time
from difflib import SequenceMatcher

from psycopg.types.json import Jsonb

from stiflyt2 import features, utno
from stiflyt2 import huts as pages
from stiflyt2.domain import places
from stiflyt2.ops import events
from stiflyt2.refusals import Conflict, Invalid, NotFound
from stiflyt2.say import tx
from stiflyt2.sql import is_uuid
from stiflyt2.sql import rows as _rows

features.feature("huts", "see of what kind the huts are and when they are staffed",
                 "ask the route responsible for the feature `huts`", state="all")

KINDS = tuple(k for k in pages.KINDS if k != "unknown")
HERE_M = 100        # a hut of UT.no's this near a hut of ours is it,
NEAR_M = 300        # and this near, where their names are alike; else a person says
ALIKE = 0.6
OLD_DAYS = 30       # a page read longer ago than this is read again
AREA_M = 15000      # a hut that is no place of ours is of the area of the nearest route within this

_event = events.about("hut")
_PLACED = "p.kind = 'hut' AND p.status = 'confirmed'"


def _bare(name: str | None) -> str:
    return re.sub(r"\b(turisthytte|turisthytta|fjellstue|fjellstove|fjellstova|hotell?|dnt|ubetjent|selvbetjent)\b|\W",
                  "", (name or "").lower())


def alike(a: str | None, b: str | None) -> bool:
    """Whether two names of huts are one, near enough: without what kind of house it is."""
    x, y = _bare(a), _bare(b)
    return bool(x and y) and (x in y or y in x or SequenceMatcher(None, x, y).ratio() >= ALIKE)


# ---- what is read from UT.no ----

def keep_list(conn, listed: list[dict]) -> int:
    """UT.no's list as it is now. Returns how many are gone from it since the last."""
    with conn.transaction():
        conn.execute(f"""
            INSERT INTO ops.utno_hut (number, geom, kind, whose)
            SELECT h.number, {places._POINT % {"lon": "h.lon", "lat": "h.lat"}}, h.kind, h.whose
            FROM jsonb_to_recordset(%(h)s::jsonb) h(number bigint, lon float8, lat float8, kind text, whose text)
            ON CONFLICT (number) DO UPDATE SET geom = EXCLUDED.geom, kind = EXCLUDED.kind, whose = EXCLUDED.whose,
                listed_at = now(), gone_at = NULL""", {"h": json.dumps(listed)})
        return conn.execute("UPDATE ops.utno_hut SET gone_at = now() WHERE gone_at IS NULL AND number <> ALL(%s)",
                            ([h["number"] for h in listed],)).rowcount


def keep_page(conn, number: int, page: dict | None) -> None:
    """What a hut's page says. A page that is not there is read, and says nothing."""
    conn.execute("""UPDATE ops.utno_hut SET read_at = now(), name = coalesce(%(name)s, name),
                           page = coalesce(%(page)s, page) WHERE number = %(n)s""",
                 {"n": number, "name": (page or {}).get("name") or None, "page": Jsonb(page) if page else None})


def to_read(conn) -> list[int]:
    """The huts whose page is to be read: DNT's, and those by a place of ours, not read the last month: the ones
    never read first, then the ones read longest ago."""
    return [n for (n,) in conn.execute(f"""
        SELECT u.number FROM ops.utno_hut u
        WHERE u.gone_at IS NULL AND (u.read_at IS NULL OR u.read_at < now() - make_interval(days => %(old)s))
          AND (u.whose = 'dnt' OR EXISTS (SELECT 1 FROM core.place p WHERE {_PLACED} AND ST_DWithin(p.geom, u.geom, %(near)s))
               OR EXISTS (SELECT 1 FROM ops.hut h WHERE h.number = u.number))
        ORDER BY u.read_at NULLS FIRST, u.number""", {"old": OLD_DAYS, "near": NEAR_M})]


def fetch(conn, *, pages: int = 40, apart: float = pages.APART_S, say=lambda _: None, http=None) -> dict:
    """Read UT.no's list, and some of the pages that are due. Ten pages in a row that cannot be read, and it stops."""
    from stiflyt2 import huts as reader

    own = http is None
    http = http or utno.client()
    try:
        listed = reader.listed(http)
        told = {"listed": len(listed), "gone": keep_list(conn, listed), "read": 0, "failed": 0}
        due, failed = to_read(conn), 0
        for number in due[:pages]:
            time.sleep(apart)
            try:
                keep_page(conn, number, reader.page(http, number))
                told["read"] += 1
                failed = 0
            except reader.Unavailable as e:
                say(f"{number}: {e}")
                told["failed"] += 1
                failed += 1
                if failed >= 10:
                    raise
        return {**told, "left": max(0, len(due) - pages) + told["failed"]}
    finally:
        if own:
            http.close()


# ---- the huts as they are here ----

def _match(conn) -> tuple[list[dict], dict[int, dict]]:
    """Our huts, each with the hut of UT.no's it is (`number`) or may be (`maybe`); and UT.no's huts by number."""
    ours = _rows(conn, f"""
        SELECT p.id::text AS place, p.name, h.number, coalesce(h.none, false) AS none, h.kind AS kind_said, h.whose AS whose_said,
               round(ST_X(g)::numeric, 6)::float8 AS lon, round(ST_Y(g)::numeric, 6)::float8 AS lat
        FROM core.place p LEFT JOIN core.node n ON n.id = p.primary_node_id
        LEFT JOIN ops.hut h ON h.place_id = p.id,
             LATERAL (SELECT ST_Transform(coalesce(n.geom, p.geom), 4326) AS g) x
        WHERE {_PLACED} ORDER BY p.id""")
    theirs = {u["number"]: u for u in _rows(conn, """
        SELECT u.number, u.name, u.kind, u.whose, u.page, u.read_at, u.gone_at, coalesce(h.skip, false) AS skip,
               round(ST_X(ST_Transform(u.geom, 4326))::numeric, 6)::float8 AS lon,
               round(ST_Y(ST_Transform(u.geom, 4326))::numeric, 6)::float8 AS lat
        FROM ops.utno_hut u LEFT JOIN ops.hut h ON h.number = u.number AND h.skip""")}
    by = {o["place"]: o for o in ours}
    taken = {o["number"] for o in ours if o["number"]}
    pairs = _rows(conn, f"""
        SELECT p.id::text AS place, u.number, ST_Distance(p.geom, u.geom) AS m
        FROM core.place p JOIN ops.utno_hut u ON ST_DWithin(p.geom, u.geom, %(near)s) AND u.gone_at IS NULL
        WHERE {_PLACED} ORDER BY 3, 1, 2""", {"near": NEAR_M})
    # Those with the same name first, then the nearest: at Sæteren gård there are three huts within a stone's throw.
    pairs.sort(key=lambda p: (not alike(by[p["place"]]["name"], theirs[p["number"]]["name"]), p["m"]))
    for p in pairs:
        o, u = by[p["place"]], theirs[p["number"]]
        if o["number"] or o["none"] or p["number"] in taken:
            continue
        same = alike(o["name"], u["name"])
        if same or (p["m"] <= HERE_M and u["name"] is None):
            o["number"] = p["number"]
            taken.add(p["number"])
        elif "maybe" not in o and u["name"]:         # one whose page is not read yet is not asked about
            o["maybe"] = p["number"]
    for o in ours:
        if o["number"] or o.get("maybe") in taken:
            o.pop("maybe", None)
    return ours, theirs


def openings(periods: list[dict], today: dt.date) -> tuple[list[dict], str | None]:
    """A hut's periods from today on, the earliest first, with the one we are in marked (`now`). What is over is left
    out; where all of it is, the day the last ended, as nothing is said of what comes. (A period ends the day the
    next begins.)"""
    day = today.isoformat()
    left = [{**p, "now": bool(p["all_year"] or ((p["from"] or p["to"]) and (p["from"] or "") <= day))}
            for p in periods if p["all_year"] or not p["to"] or p["to"] > day]
    ended = max((p["to"] for p in periods if p["to"]), default=None)
    return sorted(left, key=lambda p: (p["from"] or "", p["to"] or "")), None if left else ended


def _said(u: dict) -> dict:
    """What UT.no says of a hut, for a person to read."""
    page = u["page"] or {}
    periods, ended = openings(page.get("open") or [], dt.date.today())
    return {"number": u["number"], "name": u["name"], "address": pages.PAGE.format(number=u["number"]), "owner": page.get("owner"),
            "open": periods, "open_ended": ended, "beds": page.get("beds"), "car": page.get("car"), "booking": page.get("booking"),
            "changed": page.get("changed"), "read_at": u["read_at"], "gone_at": u["gone_at"]}


def collection(conn) -> dict:
    """Every hut, as GeoJSON for the map: ours, and those of UT.no's that are no places of ours, each with its kind
    and whose it is. `ours`: its place. Of one that is not ours only what the map draws."""
    ours, theirs = _match(conn)
    features_, taken = [], set()
    for o in ours:
        u = theirs.get(o["number"])
        taken.add(o["number"])
        features_.append(_feature(o["lon"], o["lat"], name=o["name"], place=o["place"], number=o["number"],
                                  kind=o["kind_said"] or (u["kind"] if u else "unknown"),
                                  whose=o["whose_said"] or (u["whose"] if u else "unknown")))
    for u in theirs.values():
        if u["number"] not in taken and not u["gone_at"]:
            features_.append(_feature(u["lon"], u["lat"], name=u["name"], place=None, number=u["number"], kind=u["kind"],
                                      whose=u["whose"]))
    return {"type": "FeatureCollection", "features": features_}


def _feature(lon: float, lat: float, **said) -> dict:
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]}, "properties": said}


def one(conn, place: str | None = None, number: int | None = None) -> dict:
    """One hut, by its place or by its number on UT.no: its kind and whose it is, who says so, and what UT.no says."""
    ours, theirs = _match(conn)
    o = next((x for x in ours if (place and x["place"] == place) or (number and x["number"] == number)), None)
    if place and not o:
        raise NotFound(tx("no hut of ours is there"))
    u = theirs.get(o["number"] if o else number)
    if not o and not u:
        raise NotFound(tx("UT.no has no hut with the number {0}", number))
    maybe = theirs.get(o.get("maybe")) if o else None
    return {"place": o and o["place"], "name": o["name"] if o else u["name"],
            "kind": (o and o["kind_said"]) or (u["kind"] if u else "unknown"),
            "whose": (o and o["whose_said"]) or (u["whose"] if u else "unknown"),
            "said_by": "hand" if o and o["kind_said"] else "utno" if u else None, "none": bool(o and o["none"]),
            "skip": bool(u and u["skip"]), "lon": o["lon"] if o else u["lon"], "lat": o["lat"] if o else u["lat"],
            "utno": _said(u) if u else None, "maybe": _said(maybe) if maybe else None}


def to_look_at(conn, area: str) -> dict:
    """What a person can settle of an area's huts: ours that may be a hut of UT.no's with another name (`unsure`),
    ours whose kind nobody has said (`unknown`), and DNT's huts that are no places of ours (`new`)."""
    ours, theirs = _match(conn)
    taken = {o["number"] for o in ours}
    unsure = [o for o in ours if "maybe" in o]
    unknown = [o for o in ours if "maybe" not in o and not o["kind_said"] and not theirs.get(o["number"])]
    new = [u for u in theirs.values() if u["whose"] == "dnt" and u["number"] not in taken and not u["skip"] and not u["gone_at"]]
    spots = [*((o["place"], o) for o in unsure + unknown), *((str(u["number"]), u) for u in new)]
    here = {i for (i,) in conn.execute("""
        SELECT h.id FROM unnest(%(id)s::text[], %(lon)s::float8[], %(lat)s::float8[]) h(id, lon, lat),
             LATERAL (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(h.lon, h.lat), 4326), 25833) AS g) x,
             LATERAL (SELECT e.id FROM core.edge_revision v JOIN core.edge e ON e.current_revision_id = v.id AND e.status = 'active'
                      WHERE ST_DWithin(v.geom, x.g, %(far)s) AND EXISTS (SELECT 1 FROM core.route_leg l WHERE l.edge_id = e.id)
                      ORDER BY v.geom <-> x.g LIMIT 1) near
        WHERE EXISTS (SELECT 1 FROM core.route_leg l JOIN core.route r ON r.id = l.route_id AND r.status = 'active'
                      WHERE l.edge_id = near.id AND lower(left(r.code, 3)) = %(area)s)""",
        {"id": [i for i, _ in spots], "lon": [s["lon"] for _, s in spots], "lat": [s["lat"] for _, s in spots],
         "far": AREA_M, "area": area.lower()})}

    def ours_said(o: dict) -> dict:
        maybe = theirs.get(o.get("maybe"))
        return {"place": o["place"], "name": o["name"], "lon": o["lon"], "lat": o["lat"],
                "maybe": maybe and {"number": maybe["number"], "name": maybe["name"], "kind": maybe["kind"], "whose": maybe["whose"]}}
    return {"area": area.lower(), "unsure": [ours_said(o) for o in unsure if o["place"] in here],
            "unknown": [ours_said(o) for o in unknown if o["place"] in here],
            "new": sorted(({"number": u["number"], "name": u["name"], "kind": u["kind"], "whose": u["whose"], "lon": u["lon"],
                            "lat": u["lat"], "owner": (u["page"] or {}).get("owner")} for u in new if str(u["number"]) in here),
                          key=lambda h: h["name"] or "")}


# ---- what a person says ----

def say(conn, author, place: str, said: dict) -> dict:
    """Say of a hut of ours which of UT.no's it is (`number`; null: none of them), its `kind`, or `whose` it is. What
    is not in `said` stands; null takes back what was said of kind and whose."""
    if not is_uuid(place) or not conn.execute(f"SELECT 1 FROM core.place p WHERE p.id = %s AND {_PLACED}", (place,)).fetchone():
        raise NotFound(tx("no hut of ours is there"))
    if said.get("kind") and said["kind"] not in KINDS:
        raise Invalid(f"kind: {', '.join(KINDS)}")
    fields = {k: said[k] for k in ("kind", "whose") if k in said}
    if "number" in said:
        number = said["number"]
        if number is not None:
            if not conn.execute("SELECT 1 FROM ops.utno_hut WHERE number = %s", (number,)).fetchone():
                raise NotFound(tx("UT.no has no hut with the number {0}", number))
            other = conn.execute("""SELECT p.name FROM ops.hut h JOIN core.place p ON p.id = h.place_id
                                    WHERE h.number = %s AND h.place_id <> %s""", (number, place)).fetchone()
            if other:
                raise Conflict(tx("{0} is that hut already", other[0]))
            conn.execute("DELETE FROM ops.hut WHERE number = %s AND place_id IS NULL", (number,))
        fields.update(number=number, none=number is None)
    if fields:
        names = ", ".join(fields)
        conn.execute(f"""INSERT INTO ops.hut (place_id, said_by, {names})
                         VALUES (%(place)s, %(who)s, {", ".join(f"%({f})s" for f in fields)})
                         ON CONFLICT (place_id) DO UPDATE SET said_by = EXCLUDED.said_by, said_at = now(),
                             {", ".join(f"{f} = EXCLUDED.{f}" for f in fields)}""",
                     {"place": place, "who": str(author), **fields})
        _event(conn, author, place, "hut.said", fields)
    return one(conn, place=place)


def skip(conn, author, number: int, on: bool) -> None:
    """Say that a hut of UT.no's is not to be a place of ours, or that it may be after all."""
    if not conn.execute("SELECT 1 FROM ops.utno_hut WHERE number = %s", (number,)).fetchone():
        raise NotFound(tx("UT.no has no hut with the number {0}", number))
    if on:
        done = conn.execute("""INSERT INTO ops.hut (number, skip, said_by) VALUES (%s, true, %s)
                               ON CONFLICT (number) DO NOTHING""", (number, str(author))).rowcount
    else:
        done = conn.execute("DELETE FROM ops.hut WHERE number = %s AND skip", (number,)).rowcount
    if done:
        _event(conn, author, str(number), "hut.said", {"skip": on})


def make_place(conn, author, number: int) -> dict:
    """Make a hut of UT.no's a place of ours, by its name and where UT.no has it."""
    ours, theirs = _match(conn)
    u, there = theirs.get(number), next((o for o in ours if o["number"] == number), None)
    if not u:
        raise NotFound(tx("UT.no has no hut with the number {0}", number))
    if there:
        raise Conflict(tx("{0} is that hut already", there["name"]))
    if not u["name"]:
        raise Conflict(tx("the hut's page on UT.no is not read yet: its name is not known"))
    made = places.make_at(conn, author, u["name"], "hut", u["lon"], u["lat"], {"utno_hut": number})
    return one(conn, place=made)
