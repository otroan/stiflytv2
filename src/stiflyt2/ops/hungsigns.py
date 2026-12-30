"""The signs that hang on a trail network near a town, as DNT Oslo's own sign database has them, and what is odd about
them (the feature `networks`; docs/reference/networks.md).

In the mountains what a sign says is worked out from the routes (`ops/signs.py`). Near a town it is chosen: held against
Lillomarka's real signs, no rule gives more than two thirds of what hangs there. So here they are taken as they are, from
an export of the sign database, by its own numbers: a copy, overwritten by each reading. Who changed a sign and what was
noted of it are people's names and words, and are not read.

A sign says a word and how far, and not where that is. Where it is, is found from the signs themselves: the junction or
end that the distances on the signs with that word agree on best, and that lies by the name where the map has it. That is
sure enough to say that one of them is odd when several others agree; each sign is held against the others, never
against itself.

To look at and to check only. What hangs where is still changed in the sign database, until this takes its place.
"""
from __future__ import annotations

import csv
import heapq
import json
import math
import re
import statistics
from collections import defaultdict
from datetime import date
from difflib import SequenceMatcher
from itertools import pairwise
from pathlib import Path
from uuid import uuid4

from stiflyt2.ops import events, networks
from stiflyt2.refusals import Invalid
from stiflyt2.say import language, tx
from stiflyt2.sql import rows as _rows

SAME_POST_M = 15        # signs this near each other hang at one place
NEAR_M = 200            # signs this far outside the boundary are the network's still
AT_TRAIL_M = 50         # further from every trail of the network, a place is odd
AT_JUNCTION_M = 60      # and within this of a junction, it is the junction's
AGREE = 3               # as many other places must have a word before where it is, is known (one more where the map has it not)
SURE_KM = 0.4           # and their distances agree within this, at the median,
WITHIN_KM, MOST = 0.6, 0.6      # and most of them within this
BY_NAME_M = 500         # where the map has the word, it is by that
ODD_KM, ODD_SHARE = 0.7, 0.25       # a distance is odd that is this far off, and by this share of itself
THERE_KM = 0.3          # nearer than this one is there: no sign is missed
APART_M = 100           # two places nearer each other than this share what they say
NO_PLACE = re.compile(r"rundtur|runden$|løype|stien$|leden$|ruta$|umerket|neste")       # words that are no place to come to
ALIKE = 0.86            # two words this alike may be one place written in two ways
_event = events.about("network")
_NEEDED = ("SkiltID", "Sted", "Område", "Status", "Skiltretning", "Koordinat Øst", "Koordinat Nord", "Linjetekst 1", "Linje Km 1")


def _number(said) -> float | None:
    try:
        return float(str(said).replace(",", ".").replace("km", "").strip())
    except ValueError:
        return None


def _day(said) -> str | None:
    """A day as the sign database has it; None for what is none (1016-…, 2104-…)."""
    try:
        day = date.fromisoformat(str(said or "")[:10])
    except ValueError:
        return None
    return day.isoformat() if 1980 <= day.year <= date.today().year else None


def read(file: Path) -> list[dict]:
    """The signs of an export of the sign database, saved as CSV. Of the columns only those told of here are read."""
    with file.open(encoding="utf-8-sig", newline="") as f:
        table = csv.DictReader(f)
        missing = [c for c in _NEEDED if c not in (table.fieldnames or [])]
        if missing:
            raise Invalid(tx("that is no export of the sign database: it has no column {0}", missing[0]))
        signs = []
        for row in table:
            if not (row["SkiltID"] or "").strip():
                continue
            # The distance as measured is filled in only where it is not what the sign says; else it is empty, or 0.
            lines = [{"text": " ".join(text.split()), "km": _number(row.get(f"Linje Km {i}") or ""), "measured": _number(row.get(f"Linje Målt Km {i}") or "") or None}
                     for i in (1, 2, 3) if (text := (row.get(f"Linjetekst {i}") or "").strip())]
            signs.append({"number": row["SkiltID"].strip(), "spot": " ".join((row["Sted"] or "").split()) or None, "area": (row["Område"] or "").strip() or None,
                          "status": (row["Status"] or "").strip() or None, "arrow": (row["Skiltretning"] or "").strip() or None,
                          "put_up": _day(row.get("Satt opp")), "checked": _day(row.get("Kontrollert")), "lines": lines,
                          "east": _number(row["Koordinat Øst"] or ""), "north": _number(row["Koordinat Nord"] or "")})
        return signs


def take(conn, author, signs: list[dict]) -> dict:
    """Keep the signs of an export in place of those of the one before. One that is not in it any more is kept, with
    since when."""
    if not signs:
        raise Invalid(tx("there is no sign in that"))
    conn.execute("""
        INSERT INTO ops.hung_sign (number, spot, area, status, arrow, put_up, checked, lines, geom)
        SELECT number, spot, area, status, arrow, put_up, checked, coalesce(lines, '[]'),
               ST_Transform(ST_SetSRID(ST_MakePoint(east, north), 25832), 25833)
        FROM jsonb_to_recordset(%s::jsonb) AS s(number text, spot text, area text, status text, arrow text, put_up date,
                                                checked date, lines jsonb, east float8, north float8)
        ON CONFLICT (number) DO UPDATE SET spot = EXCLUDED.spot, area = EXCLUDED.area, status = EXCLUDED.status, arrow = EXCLUDED.arrow,
            put_up = EXCLUDED.put_up, checked = EXCLUDED.checked, lines = EXCLUDED.lines, geom = EXCLUDED.geom, read_at = now(),
            gone_at = NULL""", (json.dumps(signs),))
    gone = conn.execute("UPDATE ops.hung_sign SET gone_at = now() WHERE gone_at IS NULL AND number <> ALL(%s)",
                        ([s["number"] for s in signs],)).rowcount
    told = {"signs": len(signs), "gone": gone, "nowhere": sum(s["east"] is None or s["north"] is None for s in signs)}
    _event(conn, author, str(uuid4()), "network.signs_read", told)
    return told


def of_network(conn, network_id: str) -> dict:
    """The places signs hang at in a network, each with its signs, and what is odd (`checks`)."""
    net = networks.network(conn, network_id)
    graph = _Graph(net)
    signs = _rows(conn, """
        SELECT s.number, s.spot, s.area, s.status, s.arrow, s.put_up::text, s.checked::text, s.lines, s.read_at::date::text AS read,
               ST_X(ST_Transform(s.geom, 4326)) AS lon, ST_Y(ST_Transform(s.geom, 4326)) AS lat,
               ST_Covers(n.geom, s.geom) AS inside
        FROM ops.hung_sign s JOIN ops.trail_network n ON ST_DWithin(s.geom, n.geom, %(near)s)
        WHERE n.id = %(id)s AND s.gone_at IS NULL ORDER BY s.number""", {"id": network_id, "near": NEAR_M})
    sites = _sites(signs, graph)
    words = _places(sites, _named(conn, network_id, graph))
    checks = [*_distances(words), *_lost(sites, words, graph), *_off(sites), *_worn(sites), *_spelt(sites)]
    odd = defaultdict(int)
    for c in checks:
        if c["kind"] != "spelt":        # how a word is written is for the whole network to settle, not to look at out there
            odd[c["sites"][0]] += 1
    for s in sites:
        s["odd"] = odd[s["id"]]
    signed = {s["junction"] for s in sites if s["junction"]}
    return {"sites": [{k: v for k, v in s.items() if k not in ("far", "from")} for s in sites], "checks": checks,
            "read": max((s["read"] for s in signs), default=None),
            "facts": {"signs": len(signs), "sites": len(sites), "junctions_signed": len(signed),
                      "words": len({_plain(line["text"]) for s in signs for line in s["lines"]}), "known": len(words)}}


class _Graph:
    """The network to walk in: how far it is from a spot to every junction and end, by the trails."""

    def __init__(self, net: dict) -> None:
        self.junctions = {j["id"]: j for j in net["junctions"]}
        self.wide = 111320 * math.cos(math.radians(net["junctions"][0]["lat"])) if net["junctions"] else 1.0
        self.lines = [(s["ends"][0], s["ends"][1], s["length_m"], [self.flat(*c) for c in s["geometry"]["coordinates"]]) for s in net["stretches"]]
        self.on: dict[int, list[tuple[int, float]]] = defaultdict(list)
        for a, b, metres, _ in self.lines:
            self.on[a].append((b, metres))
            self.on[b].append((a, metres))
        self.meeting = {j["id"]: self.flat(j["lon"], j["lat"]) for j in net["junctions"] if len(j["stretches"]) > 2}
        self._from: dict[int, dict[int, float]] = {}

    def flat(self, lon: float, lat: float) -> tuple[float, float]:
        return lon * self.wide, lat * 111400

    def far(self, start: list[tuple[int, float]]) -> dict[int, float]:
        """How far it is to every junction and end, starting so far from each of these."""
        known: dict[int, float] = {}
        queue = [(m, j) for j, m in start]
        heapq.heapify(queue)
        while queue:
            metres, here = heapq.heappop(queue)
            if here in known:
                continue
            known[here] = metres
            for there, step in self.on[here]:
                if there not in known:
                    heapq.heappush(queue, (metres + step, there))
        return known

    def between(self, junction: int) -> dict[int, float]:
        if junction not in self._from:
            self._from[junction] = self.far([(junction, 0.0)])
        return self._from[junction]

    def nearest(self, spot: tuple[float, float]) -> tuple[float, list[tuple[int, float]]]:
        """How far a spot is from the nearest trail, and from there to that stretch's two ends."""
        best = (math.inf, 0.0, None)
        for line in self.lines:
            walked, points = 0.0, line[3]
            for (ax, ay), (bx, by) in pairwise(points):
                step = math.hypot(bx - ax, by - ay)
                share = max(0.0, min(1.0, ((spot[0] - ax) * (bx - ax) + (spot[1] - ay) * (by - ay)) / step**2)) if step else 0.0
                off = math.hypot(spot[0] - ax - share * (bx - ax), spot[1] - ay - share * (by - ay))
                if off < best[0]:
                    best = (off, walked + share * step, line)
                walked += step
        if best[2] is None:
            return math.inf, []
        a, b, metres, points = best[2]
        whole = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in pairwise(points)) or 1.0
        return best[0], [(a, metres * best[1] / whole), (b, metres * (1 - best[1] / whole))]


def _sites(signs: list[dict], graph: _Graph) -> list[dict]:
    """The places signs hang at: those near each other as one."""
    sites: list[dict] = []
    for s in signs:
        spot = graph.flat(s["lon"], s["lat"])
        site = next((x for x in sites if math.dist(spot, x["from"]) <= SAME_POST_M), None)
        if site is None:
            off, start = graph.nearest(spot)
            near = min(((math.dist(spot, p), j) for j, p in graph.meeting.items()), default=(math.inf, None))
            site = {"id": len(sites) + 1, "name": s["spot"], "area": s["area"], "lon": round(s["lon"], 6), "lat": round(s["lat"], 6),
                    "off_m": round(off) if off < math.inf else None, "inside": s["inside"], "junction": near[1] if near[0] <= AT_JUNCTION_M else None,
                    "signs": [], "from": spot, "far": graph.far(start) if off <= 2 * AT_TRAIL_M else {}}
            sites.append(site)
        site["name"] = site["name"] or s["spot"]
        site["signs"].append({k: s[k] for k in ("number", "status", "arrow", "put_up", "checked", "lines")})
    return sites


def _plain(text: str) -> str:
    """A word on a sign without what is written now one way and now another: a note in brackets, st. for the station."""
    return " ".join(re.sub(r"\([^)]*\)?|\bst\b\.?|\bstasjon\b|\bholdeplass\b|\bP\b|\bDNT\b|[.,]", " ", text).split()).lower()


def _said(sites: list[dict]) -> dict[str, list[tuple[dict, dict]]]:
    """Every word with the lines that have it and say how far, at places by a trail."""
    said = defaultdict(list)
    for site in sites:
        if site["far"]:
            for sign in site["signs"]:
                if sign["status"] != "Fjernes":
                    for line in sign["lines"]:
                        if line["km"] and _plain(line["text"]) and not NO_PLACE.search(_plain(line["text"])):
                            said[_plain(line["text"])].append((site, line))
    return said


def _named(conn, network_id: str, graph: _Graph) -> dict[str, set[int]]:
    """The names the map has in the network and a kilometre round it (a DNT hut, a place of ours, a farm, a lake), and the
    junctions and ends by each."""
    by: dict[str, set[int]] = defaultdict(set)
    spots = {j["id"]: graph.flat(j["lon"], j["lat"]) for j in graph.junctions.values()}
    for name, lon, lat in conn.execute("""
            SELECT x.name, ST_X(ST_Transform(x.geom, 4326)), ST_Y(ST_Transform(x.geom, 4326)) FROM ops.trail_network n CROSS JOIN LATERAL (
                SELECT s.name, s.geom FROM source_index.place s WHERE s.type NOT IN ('adressenavn', 'veg') AND ST_DWithin(s.geom, n.geom, 1000)
              UNION ALL SELECT p.name, p.geom FROM core.place p WHERE p.status = 'confirmed' AND ST_DWithin(p.geom, n.geom, 1000)
              UNION ALL SELECT h.name, h.geom FROM ops.utno_hut h WHERE h.whose = 'dnt' AND h.gone_at IS NULL AND h.name IS NOT NULL
                        AND ST_DWithin(h.geom, n.geom, 1000)) x WHERE n.id = %s""", (network_id,)):
        at = graph.flat(lon, lat)
        by[_plain(name)] |= {j for j, p in spots.items() if math.dist(p, at) <= BY_NAME_M}
    return by


def _where(said: list[tuple[dict, dict]], by_name: set[int] | None, but: dict | None = None) -> int | None:
    """The junction or end that the distances agree on, less those of one place; by the name, where the map has it. None
    where too few agree."""
    others = [(site["far"], line["km"]) for site, line in said if but is None or site["id"] != but["id"]]
    if len({id(far) for far, _ in others}) < AGREE + (by_name is None):
        return None
    spots = set.intersection(*(set(far) for far, _ in others))
    if by_name is not None:
        spots &= by_name
    best = min(((statistics.median(abs(far[j] / 1000 - km) for far, km in others), j) for j in spots), default=(math.inf, None))
    if best[0] > SURE_KM or sum(abs(far[best[1]] / 1000 - km) <= WITHIN_KM for far, km in others) < MOST * len(others):
        return None
    return best[1]


def _places(sites: list[dict], named: dict[str, set[int]]) -> dict[str, dict]:
    """Where each word on the signs is, for those that are known: the junction, as all the signs with it say."""
    return {word: {"at": at, "said": said, "by_name": named.get(word)} for word, said in _said(sites).items()
            if (at := _where(said, named.get(word))) is not None}


def _km(km: float) -> str:
    return f"{km:.1f}".replace(".", "," if language() == "nb" else ".")


def _distances(words: dict[str, dict]) -> list[dict]:
    """Distances that do not go with the others that have the same word, and the trails: those of a place together, as
    they are often wrong together (the place is put wrong on the map, or a longer way is meant)."""
    odd: dict[int, tuple[dict, list]] = {}
    for place in words.values():
        for site, line in place["said"]:
            at = _where(place["said"], place["by_name"], but=site)
            if at is None:
                continue
            by_trail = site["far"][at] / 1000
            off = abs(by_trail - line["km"])
            if off > ODD_KM and off > ODD_SHARE * line["km"]:
                odd.setdefault(site["id"], (site, []))[1].append((off, line, by_trail))
    return sorted(({"kind": "distance", "sites": [site["id"]], "size": max(o[0] for o in found), "text": f"{site['name'] or '?'}: " + "; ".join(
        dict.fromkeys(tx("{0} {1} km, by the trails about {2} km", line["text"], _km(line["km"]), _km(by_trail)) for _, line, by_trail in sorted(found, key=lambda o: -o[0])))}
        for site, found in odd.values()), key=lambda c: -c["size"])


def _lost(sites: list[dict], words: dict[str, dict], graph: _Graph) -> list[dict]:
    """Places a sign sends one to, that the next signs on the way there do not have."""
    at_junction: dict[int, list[dict]] = defaultdict(list)
    for s in sites:
        if s["junction"]:
            at_junction[s["junction"]].append(s)
    has = {j: {_plain(line["text"]) for s in there for sign in s["signs"] for line in sign["lines"]} for j, there in at_junction.items()}
    found: dict[tuple, dict] = {}
    for word, place in words.items():
        left = graph.between(place["at"])
        for site, line in place["said"]:
            here = site["junction"]
            if not here or here not in left:
                continue
            start = here
            while left[here] > THERE_KM * 1000:
                here = min(graph.on[here], key=lambda way: left[way[0]] + way[1])[0]
                if here in at_junction and left[start] - left[here] > APART_M:
                    break
            if here == start or here not in at_junction or left[here] <= THERE_KM * 1000 or any(word in w or w in word for w in has[here] if w):
                continue
            next_ = at_junction[here][0]
            c = found.setdefault((word, here), {"kind": "lost", "sites": [next_["id"]], "size": 0, "text": "", "word": line["text"], "from": [], "next": next_["name"] or "?",
                                                "km": left[here] / 1000})
            c["sites"].append(site["id"])
            c["from"].append(site["name"] or "?")
    for c in found.values():
        c["size"] = len(c["from"])
        c["text"] = tx("{0}: is on a sign at {1}, and not at {2}, the next on the way ({3} km left)", c.pop("word"), ", ".join(sorted(set(c.pop("from")))), c.pop("next"), _km(c.pop("km")))
    return sorted(found.values(), key=lambda c: -c["size"])


def _off(sites: list[dict]) -> list[dict]:
    return sorted(({"kind": "off", "sites": [s["id"]], "size": s["off_m"], "text": tx("{0}: {1} m from the nearest trail of the network", s["name"] or "?", s["off_m"])}
                   for s in sites if s["inside"] and s["off_m"] is not None and s["off_m"] > AT_TRAIL_M), key=lambda c: -c["size"])


def _worn(sites: list[dict]) -> list[dict]:
    """What the sign database itself says is to be done."""
    return [{"kind": "status", "sites": [site["id"]], "size": 1, "text": f"{site['name'] or '?'}: {sign['status']} ({', '.join(line['text'] for line in sign['lines']) or tx('no text')})"}
            for site in sites for sign in site["signs"] if sign["status"] not in (None, "Ok", "Ukjent")]


def _spelt(sites: list[dict]) -> list[dict]:
    """Words so alike that they may be one place, each such place once with all the ways it is written."""
    where: dict[str, set[int]] = defaultdict(set)
    for site in sites:
        for sign in site["signs"]:
            for line in sign["lines"]:
                where[line["text"]].add(site["id"])
    groups: list[list[str]] = []
    for word in sorted(where, key=lambda w: (-len(where[w]), w)):
        x = _plain(word)
        if not x:
            continue
        for g in groups:
            y = _plain(g[0])
            if x == y or (len(x) > 4 and len(y) > 4 and not re.search(r"\d", x + y) and SequenceMatcher(None, x, y).ratio() >= ALIKE):
                g.append(word)
                break
        else:
            groups.append([word])
    return [{"kind": "spelt", "sites": sorted(set().union(*(where[w] for w in g[1:]))), "size": len(g),
             "text": ", ".join(f"“{w}” ({len(where[w])})" for w in g)} for g in groups if len(g) > 1]
