"""A chapter of a guidebook, made from what is here: an area's map over two pages, its huts, and its routes one by one,
as a chapter of «Til fots i Norge» (2005) was (a trial, asked for 2026-12-29).

Of each route: its number, where it goes, how long it takes and how far it is, its climb and grading, its height
profile, and its text. The text is the route's own description. Where there is none it is what the 2005 edition said,
marked as that: it is twenty years old, and to be read over before it is printed anew. Where there is neither, that is
said. As a draft these marks are on the paper; without, they are left out, and so is a text from 2005, so that nothing
unread slips into a fair copy.

A page of HTML with print styles, the pages of the book's size, as the area map is.
"""
from __future__ import annotations

import datetime as dt
import html
import re

from stiflyt2 import height, terrain
from stiflyt2.domain import overview
from stiflyt2.domain.routes.facts import BOOK, described_from
from stiflyt2.ops import areamap, huts
from stiflyt2.ops import stakingmap as sheet
from stiflyt2.say import day, language, later, listed, many, num, tx
from stiflyt2.sql import rows as _rows

PAGE_MM = (115, 195)
OLD = 2005              # the edition whose text stands in where a route has none of its own
GRADES = {"G": ("#2e8b3a", later("easy")), "B": ("#1565c0", later("medium")), "R": ("#c62828", later("demanding")), "S": ("#111", later("expert"))}
HUTS = ("staffed", "self_service", "unstaffed", "food", "day", "emergency", "rental", "closed", "unknown")
e = html.escape


def gather(conn, area: str) -> dict:
    """What the chapter is made of."""
    drawn = areamap.gather(conn, area)
    told = overview.area(conn, area)
    ids = [r["id"] for r in told["routes"]]
    said = {r["id"]: r for r in _rows(conn, """
        SELECT r.id::text AS id, r.description, r.description_back,
               (SELECT s.detail FROM core.source_reference s WHERE s.subject_type = 'route' AND s.subject_id = r.id AND s.source_key = %(book)s
                  AND s.ref_type = 'claim' AND s.detail->>'edition' = %(old)s ORDER BY s.id DESC LIMIT 1) AS old
        FROM core.route r WHERE r.id = ANY(%(ids)s::uuid[])""", {"ids": ids, "book": BOOK, "old": str(OLD)})}
    heights, taken = height.of_routes(conn, ids, samples=True), described_from(conn, ids)
    for r in told["routes"]:
        r.update(said[r["id"]], taken_from=taken.get(r["id"]), samples=[(s[0], s[1]) for s in heights[r["id"]].get("samples") or [] if s[1] is not None])
        _as_named(r, r["walked"])
    here = [h for h in drawn["huts"] if h["on_route"] and h["kind"]]
    if here and terrain.ready():
        at = conn.execute("""SELECT ST_X(g), ST_Y(g) FROM unnest(%s::float8[], %s::float8[]) WITH ORDINALITY h(lon, lat, i),
                                    LATERAL (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(h.lon, h.lat), 4326), 25833) AS g) x ORDER BY i""",
                          ([h["lon"] for h in here], [h["lat"] for h in here])).fetchall()
        for h, z in zip(here, terrain.heights(at), strict=True):
            h["z"] = z
    return {"drawn": drawn, "area": told, "routes": told["routes"], "huts": here}


def _as_named(route: dict, walked: list[str | None]) -> None:
    """Turn what is said of a route to go the way its name does. A name somebody has given it may be from its other
    end ("Fondsbu – Skogadalsbøen" of a route kept from Skogadalsbøen): then its text, time, climb and profile are
    those of the way back."""
    name = (route["name"] or "").lower().removeprefix("fra ")
    first, last = ((w or "").lower() for w in (walked or [None, None]))
    if not (last and name.startswith(last) and not (first and name.startswith(first))):
        return
    far = route["samples"][-1][0] if route["samples"] else 0
    route["samples"] = [(far - m, z) for m, z in reversed(route["samples"])]
    for one, other in (("description", "description_back"), ("minutes", "minutes_back"), ("up_m", "down_m")):
        route[one], route[other] = route[other], route[one]


_LINK = re.compile(r"\s*\(https?://[^\s)]*\)")     # an address in a text read from UT.no: of no use on paper


def _hours(minutes: int | None) -> str:
    """How long a route takes, as the book said it: in whole and half hours."""
    if not minutes:
        return "–"
    halves = max(1, round(minutes / 30))
    return f"{num(halves / 2, 1 if halves % 2 else 0)} {tx('h')}"


def _text(route: dict) -> tuple[str, str]:
    """A route's text, and where it is from: its own, the old book's, or none. Its own is the one said from the end the
    route is named from; else the one for the other way."""
    for text in (route["description"], route["description_back"]):
        if (text or "").strip():
            return "own", _LINK.sub("", text).strip()
    old = route.get("old") or {}
    return ("old", old["text"].strip()) if (old.get("text") or "").strip() else ("none", "")


def _profile(samples: list, w: int = 104, h: int = 26) -> str:
    """A route's height profile, small: the ground filled, its lowest and highest said beside it."""
    if len(samples) < 3 or samples[-1][0] <= 0:
        return ""
    low, high = min(z for _, z in samples), max(z for _, z in samples)
    span = max(high - low, 200)
    step = max(1, len(samples) // 120)
    line = " L".join(f"{m / samples[-1][0] * w:.1f} {h - 2 - (z - low) / span * (h - 5):.1f}" for m, z in [*samples[::step], samples[-1]])
    return (f'<span class="profile"><svg width="{w}" height="{h}"><path class="ground" d="M0 {h}L{line} L{w} {h}Z"/><path class="line" d="M{line}"/></svg>'
            f'<span>{round(low)}–{round(high)} {e(tx("m a.s.l."))}</span></span>')


def _season(hut: dict, today: dt.date) -> str:
    """What a hut is in the summer to come, and from when until when, where UT.no says."""
    page = (hut.get("utno") or {}).get("page") or {}
    summer = dt.date(today.year + (today > dt.date(today.year, 9, 15)), 7, 15).isoformat()
    left, _ = huts.openings(page.get("open") or [], today)
    now = next((p for p in left if p["all_year"] or ((p["from"] or "") <= summer < (p["to"] or "9999") and (p["from"] or p["to"]))), None)
    if not now:
        return ""
    beds = f", {many(now['beds'], 'bed', 'beds')}" if now["beds"] else ""
    if now["all_year"]:
        return tx("open all year") + beds
    ends = [day(dt.date.fromisoformat(now[k])).rsplit(" ", 1)[0] for k in ("from", "to") if now[k]]
    return " – ".join(ends) + beds


def _hut_pages(found: dict, today: dt.date) -> str:
    out = []
    for dnt, title in ((True, tx("DNT's huts")), (False, tx("Private huts and hotels"))):
        mine = [h for h in found["huts"] if (h["whose"] == "dnt") is dnt]
        if not mine:
            continue
        out.append(f"<h3>{e(title)}</h3>")
        for kind in HUTS:
            some = sorted((h for h in mine if h["kind"] == kind), key=lambda h: h["name"])
            if some:
                out.append(f'<h4><svg width="14" height="14" viewBox="-1 -1 26 26">{sheet.symbol(kind, "dnt" if dnt else "private", 12, 12)}</svg> {e(tx(sheet.KIND[kind]))}</h4>')
            for h in some:
                more = [f"{round(h['z'])} {tx('m a.s.l.')}" if h.get("z") is not None else "", _season(h, today),
                        (((h.get("utno") or {}).get("page") or {}).get("owner") or "") if dnt else ""]
                out.append(f'<p class="hut"><em>{e(h["name"])}</em>, {e(", ".join(m for m in more if m).rstrip("."))}.</p>' if any(more) else f'<p class="hut"><em>{e(h["name"])}</em>.</p>')
    return f'<section><h2>{e(tx("Huts"))}</h2><div class="two">{"".join(out)}</div></section>'


def _route(route: dict, area: str, draft: bool) -> str:
    whence, text = _text(route)
    colour, word = GRADES.get(route["grading"], (None, None))
    facts = [f"{num(route['on_foot_m'] / 1000, 1)} km"]
    if route.get("up_m") is not None:
        facts.append(tx("{0} m up, {1} m down", round(route["up_m"]), round(route["down_m"])))
    if route["water_m"] >= 100:
        facts.append(tx("{0} km by boat", num(route["water_m"] / 1000, 1)))
    grade = f'<i class="grade" style="background:{colour}" title="{e(tx(word))}"></i>' if colour else ""
    if whence == "own":
        body = "".join(f"<p>{e(p.strip())}</p>" for p in re.split(r"\n\s*\n", text) if p.strip())
        if draft and route.get("taken_from") == "ut.no":
            body += f'<p class="whence">{e(tx("From UT.no."))}</p>'
    elif not draft:
        body = ""
    elif whence == "old":
        body = f'<p class="old"><b>{e(tx("From the {0} edition, p. {1}, to be read over:", OLD, (route["old"] or {}).get("page") or "–"))}</b> {e(text)}</p>'
    else:
        body = f'<p class="lacks">{e(tx("No text yet."))}</p>'
    return (f'<article><h4>{grade}<b>{e(areamap.number(route["code"], area))}</b> {e(re.sub(r"\s+-\s+", " – ", route["name"] or tx("no name")))}. {_hours(route["minutes"])}</h4>'
            f'<div class="facts">{_profile(route["samples"])}<span>{e(" · ".join(facts))}</span></div>{body}</article>')


def _intro(found: dict, draft: bool) -> str:
    """What the data says of the area, in a few sentences; the rest of an introduction is somebody's to write."""
    s, name = found["area"]["statistics"], found["drawn"]["name"]
    said = [tx("{0} has {1} over {2} km of ground, {3} of them marked.", name, many(s["routes"], "route", "routes"), num(s["ground_m"] / 1000, 0), num(s["marked_m"] / 1000, 0))]
    if s["highest"]:
        said.append(tx("The highest the routes go is {0} m, on route {1}; the lowest is {2} m, on route {3}.", round(s["highest"]["metres"]),
                       areamap.number(s["highest"]["route"], found["area"]["area"]), round(s["lowest"]["metres"]), areamap.number(s["lowest"]["route"], found["area"]["area"])))
    grades = [f"{s['gradings'][g]} {tx(GRADES[g][1])}" for g in "GBRS" if s["gradings"].get(g)]
    if grades:
        said.append(tx("By how demanding they are: {0}.", listed(grades)))
    kinds = [(k, sum(1 for h in found["huts"] if h["kind"] == k and h["whose"] == "dnt")) for k in ("staffed", "self_service", "unstaffed")]
    if any(n for _, n in kinds):
        said.append(tx("Of DNT's huts on them {0}.", listed([f"{n} {tx(sheet.KIND[k]).lower()}" for k, n in kinds if n])))
    lacks = f'<p class="lacks">{e(tx("An introduction is to be written: what the area is like, how to come there, the most popular routes and good places to start."))}</p>' if draft else ""
    return f"<p>{e(' '.join(said))}</p>{lacks}"


def render(found: dict, draft: bool = True) -> str:
    """The chapter as pages to print."""
    area, name = found["area"]["area"], found["drawn"]["name"]
    today = dt.date.today()
    wide, high = PAGE_MM
    w, h = int(2 * wide * sheet.PX_MM), int(high * sheet.PX_MM) - 1
    relief = areamap.ground.there()
    drawn, _, lacking = areamap.drawn(found["drawn"], w, h, "book", relief)
    halves = "".join(f'<section class="half"><div style="left:{-i * (w // 2)}px">{drawn}</div></section>' for i in (0, 1))
    whence = [_text(r)[0] for r in found["routes"]]
    count = {k: whence.count(k) for k in ("own", "old", "none")}
    state = tx("{0} routes: {1} with a text of their own, {2} with the {3} edition's, {4} with none.", len(whence), count["own"], count["old"], OLD, count["none"])
    if lacking:
        state += " " + tx("On the map there was no room for the numbers {0}.", ", ".join(lacking))
    without = [areamap.number(r["code"], area) for r, k in zip(found["routes"], whence, strict=True) if k == "none"]
    form = (f'<form class="tools"><span class="state">{e(state)}{" " + e(tx("With none: {0}.", ", ".join(without))) if without else ""}</span>'
            f'<label><input type="checkbox" name="draft" value="1"{" checked" if draft else ""}> {e(tx("As a draft: with what lacks, and the old texts"))}</label>'
            f'<input type="hidden" name="as" value="1"><input type="hidden" name="lang" value="{language()}"><button>{e(tx("Show it"))}</button>'
            f'<button type="button" data-print class="main">{e(tx("Print, or save as PDF"))}</button></form>')
    routes = "".join(_route(r, area, draft) for r in found["routes"])
    legend = " ".join(f'<span><i class="grade" style="background:{c}"></i>{e(tx(word))}</span>' for c, word in GRADES.values())
    rule = e(tx("The time is by Naismith's rule, without rests, walked from the first place named."))
    foot = e(tx("Made from DNT's routes in Stiflyt on {0}. Map © Kartverket. Huts: UT.no.", day(today)))
    css = _STYLE.replace("{W}", str(wide)).replace("{H}", str(high)).replace("{PX}", str(int(wide * sheet.PX_MM))).replace("{HPX}", str(h)).replace("{NAME}", name.upper().replace('"', ""))
    return (f'<!doctype html><html lang="{language()}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(name)}</title>'
            f'<link rel="stylesheet" href="/static/vendor/barlow-1/barlow.css"><style>{areamap.style()}{css}</style></head><body class="chapter">{form}<main>'
            f'<section class="first"><h1>{e(name)}</h1>{_intro(found, draft)}</section>{halves}{_hut_pages(found, today)}'
            f'<section class="routes"><h2>{e(tx("Routes"))}</h2><div class="legend">{legend}<div>{rule}</div></div>{routes}<p class="foot">{foot}</p></section></main>'
            '<script src="/static/print.js"></script></body></html>')


_STYLE = """
@page { size: {W}mm {H}mm; margin: 11mm 9mm 13mm; }
@page :left { @bottom-left { content: counter(page); font: 700 9pt "Barlow Semi Condensed", sans-serif; color: #7a1e2c; } @bottom-right { content: "{NAME}"; font: 600 7pt "Barlow Semi Condensed", sans-serif; color: #6b7780; } }
@page :right { @bottom-right { content: counter(page); font: 700 9pt "Barlow Semi Condensed", sans-serif; color: #7a1e2c; } @bottom-left { content: "{NAME}"; font: 600 7pt "Barlow Semi Condensed", sans-serif; color: #6b7780; } }
@page map { margin: 0; @bottom-left { content: none; } @bottom-right { content: none; } }
body.chapter { margin: 0; background: #e8ecef; font: 10.9px/1.36 "Barlow", "Helvetica Neue", Arial, sans-serif; color: #16242e; }
.chapter .tools { width: auto; max-width: 900px; flex-wrap: wrap; } .tools .state { flex-basis: 100%; }
main { width: {PX}px; margin: 0 auto 30px; } section { background: #fff; padding: 11mm 9mm; margin-bottom: 14px; }
.half { page: map; padding: 0; width: {PX}px; height: {HPX}px; position: relative; overflow: clip; contain: strict; break-after: page; } .half > div { position: absolute; top: 0; } .half .map { border: 0; }
h1 { font: 700 34px/1 "Barlow Semi Condensed", sans-serif; color: #7a1e2c; margin: 0 0 10px; }
h2 { font: 700 21px/1.1 "Barlow Semi Condensed", sans-serif; color: #7a1e2c; margin: 0 0 6px; } h3 { font: 700 14px/1.2 "Barlow Semi Condensed", sans-serif; margin: 8px 0 2px; }
h4 { font: 600 12.4px/1.25 "Barlow Semi Condensed", sans-serif; margin: 6px 0 1px; break-after: avoid; } h4 b { font-weight: 700; color: #b3201a; font-size: 14px; } h4 svg { vertical-align: -3px; }
p { margin: 0 0 4px; } .two { columns: 2; column-gap: 5mm; } p.hut { margin: 0 0 1px; font-size: 10.8px; break-inside: avoid; } p.hut em { font-weight: 600; }
article { break-inside: avoid; margin-bottom: 8px; } .facts { display: flex; gap: 9px; align-items: flex-end; color: #46545e; font-size: 9.6px; margin: 1px 0 3px; }
.profile, .facts > span { white-space: nowrap; }
.profile { display: inline-flex; gap: 5px; align-items: flex-end; } .profile .ground { fill: #dfe7dc; } .profile .line { fill: none; stroke: #6d8a63; stroke-width: 1.1; }
.chapter .legend i.grade { width: 8px; }
.grade { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 4px; vertical-align: 1px; }
body.chapter .legend { max-height: none; background: none; padding: 0; font-size: 10.4px; color: #46545e; margin-bottom: 5px; } .chapter .legend span { margin-right: 10px; }
.old { background: #fff4d6; border-left: 3px solid #e0a800; padding: 2px 5px; } .lacks { background: #fbdada; border-left: 3px solid #c62828; padding: 2px 5px; color: #7d1515; }
.whence { color: #6b7780; font-size: 9px; margin-top: -3px; }
.foot { color: #6b7780; font-size: 9.4px; margin-top: 10px; }
.old, .lacks, .grade, .map img, .profile { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
@media print { body.chapter { background: none; } main { width: auto; margin: 0; } section { padding: 0; margin: 0; } .first { break-after: page; } .half { break-after: page; } .routes { break-before: page; } }
"""
