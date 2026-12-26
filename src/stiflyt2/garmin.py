"""Tracks from Garmin Connect: a person's own activities, those of them that follow the routes.

Garmin has no way in for a person's own programs. This goes the way its phone app goes, through the library
`garminconnect` (not installed with the rest: `pip install 'stiflyt2[garmin]'`), and may stop working the day
Garmin changes something there. It only reads: the list of a person's activities, and the track of one as GPX.

The person signs in once, by hand (`stiflyt2 tracks garmin-sign-in`). The password is asked for and not kept;
what is kept is what Garmin gives in return (`settings.garmin_dir`, a directory for each person that only the
service's user can read), and that is as good as the password for as long as Garmin takes it.

Most of what a watch has logged was nowhere near a route. So the list is gone through first, and an activity is
fetched only when it can have touched one:

- it is of a kind that can be a walk or a ski trip (not a bike, a boat, a car), and has a position (one done
  indoors has none);
- it began no further from a route than it is long: one that began further off cannot have reached it.

What is fetched is kept only where it follows a route (`tracks.add` with `only_along`). The rest leaves nothing
behind but a line in the person's ledger saying that it has been looked at, so that the next time fetches what
is new and nothing twice.
"""
from __future__ import annotations

import json
import os
import time
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from stiflyt2 import refusals
from stiflyt2.config import settings
from stiflyt2.ops import tracks, undo
from stiflyt2.refusals import Invalid

try:
    from garminconnect import GarminConnectAuthenticationError as Refused
    from garminconnect import GarminConnectConnectionError as Unreachable
    from garminconnect import GarminConnectNotFoundError as NotThere
    from garminconnect import GarminConnectTooManyRequestsError as TooMany
except ImportError:                     # the library is not here: nobody raises these either
    class Refused(Exception):
        pass

    class Unreachable(Exception):
        pass

    class NotThere(Unreachable):
        pass

    class TooMany(Exception):
        pass

TOKENS = "garmin_tokens.json"           # the library's own name for what Garmin gave
LEDGER = "seen.json"
PAGE = 200                              # activities asked for at a time
PAUSE_S = 1.0                           # between two fetches: one who asks too fast is refused for a while
SLACK_M = 500                           # added to an activity's length: a watch finds its place some way into the walk
UNSAID_M = 60_000                       # the reach of an activity whose length is not said
NORWAY = (3.0, 57.0, 33.0, 72.0)        # only what began here is asked of the routes: west, south, east, north
GIVES_UP_AFTER = 5                      # fetches in a row that Garmin did not answer
# Kinds of activity that are no walk and no ski trip, by a part of Garmin's word for them: on wheels, on water,
# by engine or lift, in the air. What is left (hiking, walking, running, mountaineering, the skiing kinds, snow
# shoes, "other") is looked at, and whether it follows a route is for the track itself to say.
OTHER_WAYS = ("cycling", "biking", "bike", "ride", "inline_skat", "swim", "sail", "boat", "rowing", "paddl", "kayak",
              "raft", "surf", "wakeboard", "waterski", "fishing", "driving", "moto", "atv", "snowmobil", "resort",
              "flying", "gliding", "diving", "golf")


class Unavailable(refusals.Unavailable):
    """Garmin Connect cannot be asked now: the library is missing, the person has not signed in, or Garmin says no."""


def _library():
    try:
        import garminconnect
    except ImportError as e:
        raise Unavailable("the library for Garmin Connect is not installed here: pip install 'stiflyt2[garmin]'") from e
    return garminconnect


def _first(e: Exception) -> str:
    return (str(e).strip().splitlines() or [type(e).__name__])[0][:200]


def kept_at(person: str) -> Path:
    """Where what Garmin gave a person is kept, and their ledger: a directory of their own."""
    name = "".join(c if c.isalnum() else "-" for c in str(person).lower()).strip("-")
    if not name:
        raise Invalid("a name is wanted: whose tracks these are")
    return settings.garmin_dir / name


def sign_in(person: str, email: str, password: str, code) -> None:
    """Sign a person in at Garmin Connect and keep what it gives in return, for `client`. The password is not
    kept. `code` is called for the one-time code where Garmin wants one. What was kept before stands until the
    new sign-in has gone through."""
    garmin = _library().Garmin
    where = kept_at(person)
    where.mkdir(parents=True, exist_ok=True)
    os.chmod(where, 0o700)
    token, before = where / TOKENS, where / f"{TOKENS}.before"
    if token.exists():
        os.replace(token, before)       # the library would take this for the sign-in, and never ask Garmin
    try:
        garmin(email, password, prompt_mfa=code).login(str(where.resolve()))
        if not token.exists():
            raise Unavailable(f"signed in, and what Garmin gave could not be kept in {where}")
    except BaseException as e:
        if before.exists():
            os.replace(before, token)
        if isinstance(e, Refused | TooMany | Unreachable):
            raise Unavailable(f"Garmin did not let that in: {_first(e)}") from e
        raise
    before.unlink(missing_ok=True)


def client(person: str):
    """Garmin Connect as the person, by what was kept when they signed in."""
    where = kept_at(person)
    if not (where / TOKENS).exists():
        raise Unavailable(f"{person} has not signed in at Garmin Connect here: stiflyt2 tracks garmin-sign-in --by …")
    asked = _library().Garmin()
    try:
        asked.login(str(where.resolve()))
    except Refused as e:
        raise Unavailable(f"Garmin no longer takes what was kept ({_first(e)}): sign in again, "
                          "stiflyt2 tracks garmin-sign-in --by …") from e
    except (TooMany, Unreachable) as e:
        raise Unavailable(f"Garmin does not answer: {_first(e)}") from e
    return asked


def look(a: dict) -> dict:
    """What is needed of an activity as Garmin lists it: its number and name, its kind, the day, where it began,
    how long it was, and whether Garmin has a line for it."""
    lon, lat = a.get("startLongitude"), a.get("startLatitude")
    placed = lon is not None and lat is not None and (lon, lat) != (0, 0)
    return {"id": str(a.get("activityId")), "name": (a.get("activityName") or "").strip() or None,
            "kind": ((a.get("activityType") or {}).get("typeKey") or "?").lower(),
            "day": str(a.get("startTimeLocal") or a.get("startTimeGMT") or "")[:10],
            "lon": float(lon) if placed else None, "lat": float(lat) if placed else None,
            "metres": float(a.get("distance") or 0), "has_line": bool(a.get("hasPolyline"))}


def activities(asked, since: str | None = None) -> Iterator[dict]:
    """The person's activities as Garmin lists them, the latest first, back to the day named."""
    start = 0
    while True:
        page = asked.get_activities(start, PAGE)
        if not isinstance(page, list):          # nothing, or something that is no list of activities
            return
        for a in map(look, page):
            if since and a["day"] and a["day"] < since:
                return
            yield a
        if len(page) < PAGE:
            return
        start += len(page)


def _reach(conn, began: list[dict], areas: list[str]) -> list[tuple[bool, list[str] | None]]:
    """For each activity, by where it began and how long it was: whether a route of the areas lies within its
    reach, and the other areas with coded routes of DNT's that do."""
    if not began:
        return []
    return conn.execute(f"""
        SELECT EXISTS (SELECT 1 FROM ({tracks.ROUTES}) s WHERE ST_DWithin(s.geom, u.p, u.reach)),
               (SELECT array_agg(DISTINCT o.area_prefix) FROM source_index.route o
                WHERE o.area_prefix IS NOT NULL AND o.area_prefix <> ALL(%(areas)s) AND o.maintainer ~ '(^|; )DNT'
                AND ST_DWithin(o.geom, u.p, u.reach))
        FROM (SELECT n, reach, ST_Transform(ST_SetSRID(ST_MakePoint(lon, lat), 4326), 25833) AS p
              FROM unnest(%(lon)s::float8[], %(lat)s::float8[], %(reach)s::float8[])
              WITH ORDINALITY AS q(lon, lat, reach, n)) u ORDER BY u.n""",
        {"areas": areas, "lon": [a["lon"] for a in began], "lat": [a["lat"] for a in began],
         "reach": [(a["metres"] or UNSAID_M) + SLACK_M for a in began]}).fetchall()


def _ledger(person: str) -> dict:
    try:
        return json.loads((kept_at(person) / LEDGER).read_text())
    except (OSError, ValueError):
        return {}


def _keep_ledger(person: str, ledger: dict) -> None:
    where = kept_at(person)
    where.mkdir(parents=True, exist_ok=True)
    part = where / f".{LEDGER}.part"
    part.write_text(json.dumps(ledger, ensure_ascii=False, separators=(",", ":")))
    os.chmod(part, 0o600)
    os.replace(part, where / LEDGER)


def _holds(was: dict, areas: list[str]) -> bool:
    """Whether what the ledger says of an activity holds for the areas asked for now: that it lay far from their
    routes, or did not follow them, was said of the areas asked for then."""
    return was.get("said") not in ("far", "not_along") or set(areas) <= set(was.get("areas") or ())


def fetch(conn, asked, author, *, areas: list[str], since: str | None = None, dry_run: bool = False,
          again: bool = False, pause: float = PAUSE_S, said=None) -> dict:
    """Go through a person's activities at Garmin Connect, fetch those that can have touched a route of the areas
    named, and keep the ones that follow one, as tracks of theirs (`origin` garmin:<the activity's number>).
    What has been looked at before is left alone (`again`: the ledger is begun anew; what is kept already is
    still not fetched). Dry, nothing is fetched and nothing is written: it says how many would be. `conn` commits by itself, so that what is kept stays kept if the rest
    is stopped. Says what it came to: counts, the tracks kept, the kinds left out, and how many began within reach
    of DNT's coded routes of other areas. `said` is given a line as it goes: when the list has been read, and for
    each activity fetched, with how many are left."""
    said = said or (lambda line: None)
    person = str(author)
    ledger = {} if again else _ledger(person)
    told, kinds, elsewhere = Counter(), Counter(), Counter()
    kept, stopped = [], None

    def note(a: dict, said: str, counted: str | None = None) -> None:
        told[counted or said] += 1
        ledger[a["id"]] = {"said": said, "day": a["day"], "kind": a["kind"], "areas": sorted(areas)}

    try:
        placed, wanted = [], []
        try:
            for a in activities(asked, since):
                told["listed"] += 1
                was = ledger.get(a["id"])
                if was and not again and _holds(was, areas):
                    told["looked_at_before"] += 1
                elif any(way in a["kind"] for way in OTHER_WAYS):
                    kinds[a["kind"]] += 1
                    note(a, "other_kind")
                elif a["lon"] is None and a["has_line"]:
                    wanted.append(a)            # a line, and where it began is not said: the line will say
                elif a["lon"] is None:
                    note(a, "no_position")
                elif not (NORWAY[0] <= a["lon"] <= NORWAY[2] and NORWAY[1] <= a["lat"] <= NORWAY[3]):
                    note(a, "far")
                else:
                    placed.append(a)
        except Refused as e:
            raise Unavailable(f"Garmin no longer takes what was kept ({_first(e)}): sign in again") from e
        except (TooMany, Unreachable) as e:
            raise Unavailable(f"Garmin did not give the list of activities: {_first(e)}") from e
        for a, (near, others) in zip(placed, _reach(conn, placed, areas), strict=True):
            if near:
                wanted.append(a)
            else:
                note(a, "far")
                elsewhere.update(others or ())
        said(f"{told['listed']} activities listed" + (f", {told['looked_at_before']} of them looked at before" if told["looked_at_before"] else "")
             + f": {len(wanted)} began within reach of a route" + (" and would be fetched" if dry_run else ", and are fetched now"))
        if dry_run:
            told["would_fetch"] = len(wanted)
            wanted = []
        unanswered = 0
        for n, a in enumerate(wanted, 1):
            origin, nth = f"garmin:{a['id']}", f"{n:>{len(str(len(wanted)))}}/{len(wanted)}  {a['day']}  {a['kind']}:"
            if conn.execute("SELECT 1 FROM ops.track WHERE origin = %s", (origin,)).fetchone():
                note(a, "kept", "here_before")
                said(f"{nth} kept before")
                continue
            try:
                data = asked.download_activity(a["id"], dl_fmt=asked.ActivityDownloadFormat.GPX)
            except NotThere:
                note(a, "no_track")
                said(f"{nth} Garmin has no track of it")
                continue
            except TooMany:
                stopped = "Garmin says it is asked too much: the rest is fetched the next time"
                break
            except Refused as e:
                stopped = f"Garmin no longer takes what was kept ({_first(e)}): sign in again, and the rest is fetched then"
                break
            except Unreachable as e:
                told["not_answered"] += 1
                unanswered += 1
                said(f"{nth} Garmin did not answer ({_first(e)}): fetched the next time")
                if unanswered >= GIVES_UP_AFTER:
                    stopped = f"Garmin does not answer ({_first(e)}): the rest is fetched the next time"
                    break
                continue
            unanswered = 0
            told["fetched"] += 1
            try:
                with conn.transaction():        # saved as it is made, as one dropped in the page is: it is to stay
                    made = undo.kept_as_made(conn, author, lambda data=data, a=a, origin=origin: tracks.add(
                        conn, author, data, name=a["name"], origin=origin, only_along=areas))
            except Invalid:
                note(a, "no_track")             # an activity with a position and no line: nothing to keep
                said(f"{nth} there is no track in what Garmin gave")
            else:
                if made.get("kept") is False:
                    note(a, "not_along")
                    said(f"{nth} not kept, {made['length_m'] / 1000:.1f} km and {made['followed']['metres']} m of it along a route")
                elif made.get("again"):
                    note(a, "kept", "here_before")
                    said(f"{nth} kept before")
                else:
                    note(a, "kept")
                    kept.append({"day": a["day"], "name": made["name"], "km": round(made["length_m"] / 1000, 1),
                                 "area": made["area"], "routes": made["followed"]["routes"]})
                    said(f"{nth} kept, {kept[-1]['km']} km in {made['area'] or 'no area'}, along {', '.join(kept[-1]['routes'][:4])}")
            time.sleep(pause)
    finally:
        if not dry_run:
            _keep_ledger(person, ledger)
    return {"listed": told.pop("listed", 0), "counts": dict(told), "kept": kept, "other_kinds": dict(kinds.most_common()),
            "elsewhere": dict(elsewhere.most_common()), "stopped": stopped}
