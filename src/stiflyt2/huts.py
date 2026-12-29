"""The huts, as UT.no's own open pages say them: which there are, where, of what kind and whose (the list its map
loads for everybody, `https://ut.no/api/compact-data?cabins=true`: DNT's, Statskog's and private ones), and what
more there is of one (its page, `https://ut.no/hytte/<number>`: its name, when it is staffed, its beds, whose it is).

Neither is an interface somebody has promised to keep: they are read as they are, and where one is no longer put
together as it was, it is said and what was read before stands. The list is one question a night; the pages of DNT's
huts and of those that are places of ours are gone through once a month, some every night, more than a second apart
(decided 2026-12-29). UT.no's robots.txt leaves both open. Its GraphQL API wants a client that UT.no issues, and is
not used.

The telephone number and e-mail address on a page are not taken: some are a person's own. The page says them.
Nothing is written here (`ops/huts.py` keeps what is read).
"""
from __future__ import annotations

import json

import httpx

from stiflyt2 import refusals, utno
from stiflyt2.say import tx

LIST = "https://ut.no/api/compact-data?cabins=true"
PAGE = "https://ut.no/hytte/{number}"
MOST = 6_000_000        # bytes of a page that are read
APART_S = 1.3           # at least this long between two pages
FEWEST = 1000           # a list with fewer huts than this is not the list as it was
# What a hut is, as UT.no has it, by our word for it: its letter in the list, and its word on a page.
KINDS = {"staffed": ("b", "STAFFED"), "self_service": ("a", "SELF_SERVICE"), "unstaffed": ("c", "NO_SERVICE"),
         "food": ("e", "FOOD_SERVICE"), "day": ("f", "NO_SERVICE_NO_BEDS"), "emergency": ("g", "EMERGENCY_SHELTER"),
         "rental": ("i", "RENTAL"), "closed": ("d", "CLOSED"), "unknown": ("h", "UNKNOWN")}
_LETTER = {letter: kind for kind, (letter, _) in KINDS.items()}
_WORD = {word: kind for kind, (_, word) in KINDS.items()}
WHOSE = {"d": "dnt", "s": "statskog", "": "private"}


class Unavailable(refusals.Unavailable):
    """DNT's pages did not answer, or were not as they used to be."""


def _get(http: httpx.Client, address: str) -> httpx.Response:
    try:
        answer = http.get(address)
    except httpx.HTTPError as e:
        raise Unavailable(tx("{0} did not answer ({1})", httpx.URL(address).host, type(e).__name__)) from e
    if answer.url.host not in utno.HOSTS or len(answer.content) > MOST or answer.status_code not in (200, 404, 410):
        raise Unavailable(tx("{0} did not give the page (answered {1})", httpx.URL(address).host, answer.status_code))
    return answer


def listed(http: httpx.Client) -> list[dict]:
    """Every hut on UT.no: its number, position, kind, and whose it is."""
    answer = _get(http, LIST)
    found: dict[int, dict] = {}
    try:
        told = answer.json()["cabins"]
    except (ValueError, KeyError, TypeError):
        told = []
    for line in told:
        try:
            number, lon, lat, whose, kind = line.split(";")
            found[int(number)] = {"number": int(number), "lon": float(lon), "lat": float(lat),
                                  "whose": WHOSE[whose], "kind": _LETTER.get(kind, "unknown")}
        except (ValueError, KeyError, AttributeError):
            pass            # one that is not as the others: the count below says whether the list is
    if len(found) < FEWEST:
        raise Unavailable(tx("the list of huts is not put together as it used to be: {0} found", len(found)))
    return sorted(found.values(), key=lambda h: h["number"])


def page(http: httpx.Client, number: int) -> dict | None:
    """What UT.no's page for a hut says of it. None where there is no such page."""
    answer = _get(http, PAGE.format(number=number))
    if answer.status_code != 200:
        return None
    try:
        hut = json.loads(utno._DATA.search(answer.text).group(1))["props"]["pageProps"]["publicCabinData"]
        if hut is None:
            return None
        if hut["__typename"] != "Cabin" or int(hut["id"]) != number:
            raise KeyError("another thing than the hut asked for")
    except (AttributeError, KeyError, TypeError, ValueError) as e:
        raise Unavailable(tx("UT.no's page for the hut is not put together as it used to be")) from e
    booking = hut.get("bookingUrl") or ""
    return {
        "number": number, "name": (hut.get("name") or "").strip(), "kind": _WORD.get(hut.get("serviceLevel"), "unknown"),
        "public": hut.get("status") == "PUBLIC", "dnt": bool(hut.get("dntCabin")),
        "owner": ((hut.get("ownerGroupConnection") or {}).get("name") or "").strip() or None,
        "open": [{"kind": _WORD.get(s.get("serviceLevel"), "unknown"), "from": (s.get("from") or "")[:10] or None, "to": (s.get("to") or "")[:10] or None,
                  "all_year": bool(s.get("openAllYear")), "beds": s.get("beds"), "key": s.get("key")}
                 for s in hut.get("serviceStatus") or []],
        "beds": {k: hut.get(f"beds{v}") or 0 for k, v in
                 (("staffed", "Staffed"), ("self_service", "SelfService"), ("unstaffed", "NoService"), ("winter", "Winter"))},
        "car": "all year" if hut.get("carAllYear") else "summer" if hut.get("carSummer") else None,
        "booking": booking if booking.startswith("https://") else None, "booking_only": bool(hut.get("bookingOnly")),
        "changed": (hut.get("updatedAt") or "")[:10] or None}

