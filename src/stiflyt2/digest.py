"""The morning e-mail: what is new on the routes of one's areas (the feature `digest`; M3 of the review of 2026-12).

One who has switched it on (in the menu at the top right of the pages, or `stiflyt2 digest on`) is sent one e-mail
in the morning, after the nightly job, when there is something to tell:

- the issues and notices others have said on the routes of their areas since the e-mail before (or since it was
  switched on): what, on which route, by whom, with a link to it;
- the notices (closed, warning) on those routes that end within a week: each once, the morning it comes within the
  week, and again if it is moved on and comes within a week again.

Their areas are those they chose on the front page ("Your areas"), with the routes added to them from other areas.
What they said themselves is not told them, nor anything they may not see (issues, without the feature `issues`).
It is in Norwegian, as the people who get it are.

Each e-mail moves `access.profile.digest_since` on to when it was made. One that could not be sent does not: what
it would have told is told the next morning.
"""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from stiflyt2 import access, features, mail, seasons
from stiflyt2.config import settings
from stiflyt2.ops import areas as areas_of
from stiflyt2.ops import issues
from stiflyt2.say import day, listed, many, speaking, tx
from stiflyt2.sql import rows as _rows

features.feature("digest", "be sent an e-mail in the morning with what is new on the routes of one's areas",
                 "it is for all who are let in: switch it on in the menu at the top right")

ENDING_DAYS = 7         # a notice that ends within this many days is told of
LANGUAGE = "nb"
HERE = ZoneInfo("Europe/Oslo")


_SAID = """
    SELECT e.id::text, e.kind, e.state, e.text, e.valid_from, e.valid_until, e.made_at, e.made_by, e.area,
           r.code, r.name, r.season
    FROM ops.entry e JOIN core.route r ON r.id = e.route_id
    WHERE (e.area = ANY(%(areas)s) OR e.route_id = ANY(%(added)s::uuid[]))"""


def news(conn, who: access.Person, areas: list[str], since: dt.datetime, now: dt.datetime) -> dict:
    """What `who` is to be told of `areas` for the time after `since` up to `now`: `new` (the issues and notices
    others said), `ending` (the notices that came within a week of their end)."""
    if not areas or not who.has("issues"):
        return {"new": [], "ending": []}
    areas = [a.lower() for a in areas]
    added = sorted({r for a in areas for season in seasons.SEASONS for r in areas_of.added_to(conn, a, season=season)})
    today, before = now.astimezone(HERE).date(), since.astimezone(HERE).date()
    p = {"areas": areas, "added": added, "since": since, "now": now, "who": who.name, "today": today,
         "before": before, "days": ENDING_DAYS, "notices": list(issues.NOTICES), "open": list(issues.OPEN)}
    new = _rows(conn, _SAID + """
          AND e.made_at > %(since)s AND e.made_at <= %(now)s AND e.made_by <> %(who)s
        ORDER BY e.area, length(r.code), r.code, e.made_at""", p)
    ending = _rows(conn, _SAID + """
          AND e.kind = ANY(%(notices)s) AND e.state = ANY(%(open)s) AND e.valid_until >= %(today)s
          AND e.valid_until - %(days)s <= %(today)s AND e.valid_until - %(days)s > %(before)s
        ORDER BY e.valid_until, length(r.code), r.code""", p)
    return {"new": new, "ending": ending}


def _link(e: dict) -> str:
    winter = "&season=winter" if e["season"] == seasons.WINTER else ""
    return f"{settings.public_url.rstrip('/')}/?area={e['area']}&view=issues&issue={e['id']}{winter}"


def _what(e: dict) -> str:
    route = f"{e['code']} {e['name']}" if e["name"] else e["code"]
    return f"{route}: {tx(issues.KINDS[e['kind']])}: {e['text']}"


def letter(who: access.Person, areas: list[str], told: dict, since: dt.datetime) -> tuple[str, str]:
    """The e-mail: its subject and its text."""
    with speaking(LANGUAGE):
        parts = [many(len(told["new"]), "new issue or notice", "new issues and notices")] if told["new"] else []
        if told["ending"]:
            parts.append(many(len(told["ending"]), "notice that ends soon", "notices that end soon"))
        lines = [tx("Hello {0},", (who.name or "").split()[0] if who.name else ""), ""]
        if told["new"]:
            lines += [tx("New on the routes of your areas ({0}) since {1}:", ", ".join(areas), day(since.astimezone(HERE))), ""]
            for e in told["new"]:
                lines.append(f"- {_what(e)}")
                said = tx("Said by {0}, {1}.", e["made_by"], day(e["made_at"].astimezone(HERE)))
                if e["kind"] in issues.NOTICES and (e["valid_from"] or e["valid_until"]):
                    said += " " + (tx("From {0} until {1}.", day(e["valid_from"]), day(e["valid_until"]))
                                   if e["valid_from"] and e["valid_until"]
                                   else tx("Until {0}.", day(e["valid_until"])) if e["valid_until"]
                                   else tx("From {0}.", day(e["valid_from"])))
                lines += [f"  {said}", f"  {_link(e)}"]
            lines.append("")
        if told["ending"]:
            lines += [tx("Notices that end within a week: put the date on, or let them end."), ""]
            for e in told["ending"]:
                lines += [f"- {_what(e)}", "  " + tx("Ends {0}.", day(e["valid_until"])), f"  {_link(e)}"]
            lines.append("")
        lines += ["-- ", tx("You are sent this because you switched on the morning e-mail in Stiflyt. It is switched "
                            "off in the menu at the top right of the pages: {0}", settings.public_url.rstrip("/") + "/")]
        return tx("Stiflyt: {0}", listed(parts)), "\n".join(lines) + "\n"


def run(conn, now: dt.datetime | None = None, *, dry: bool = False, send=mail.send) -> list[str]:
    """Send each who has the e-mail on what there is to tell them. Says, one line each, what was done. With `dry`,
    nothing is sent and nothing moves on."""
    now = now or dt.datetime.now(dt.UTC)
    said = []
    for row in _rows(conn, """
            SELECT pr.who AS email, pr.areas, pr.digest_since FROM access.profile pr
            WHERE pr.digest_since IS NOT NULL ORDER BY pr.who""", {}):
        who = access.person(conn, row["email"])
        if not who or not who.has("digest"):
            said.append(f"{row['email']}: not let in, or not let have the e-mail: left")
            continue
        told = news(conn, who, row["areas"], row["digest_since"], now)
        if told["new"] or told["ending"]:
            subject, text = letter(who, row["areas"], told, row["digest_since"])
            if dry:
                said.append(f"{who.name}: would be sent «{subject}»")
                continue
            try:
                send(row["email"], subject, text)
            except Exception as err:            # noqa: BLE001  (the others are sent all the same; this one tomorrow)
                said.append(f"{who.name}: not sent ({err}); told tomorrow")
                continue
            said.append(f"{who.name}: sent «{subject}»")
        else:
            said.append(f"{who.name}: nothing new")
        if not dry:
            conn.execute("UPDATE access.profile SET digest_since = %s WHERE who = %s", (now, row["email"]))
    return said


def preview(conn, who: access.Person, now: dt.datetime | None = None) -> dict:
    """What the next e-mail would say to `who`, were it made now: from when theirs began, or the last week where it
    is off."""
    now = now or dt.datetime.now(dt.UTC)
    mine = access.profile(conn, who)
    since = mine.get("digest_since") or now - dt.timedelta(days=7)
    told = news(conn, who, mine["areas"], since, now)
    subject, text = letter(who, mine["areas"], told, since) if told["new"] or told["ending"] else (None, None)
    return {"on": mine["digest"], "areas": mine["areas"], "since": since, "new": len(told["new"]),
            "ending": len(told["ending"]), "subject": subject, "text": text}
