"""A sign as one that is made: what stands on it, and what becomes of it from it is marked to be made until it is up.

Two parts of the tool have signs. In the mountains a sign is worked out from the routes, and points to one place
(`worked`, `decided`). In a trail network near a town a person says what a sign says, up to three places with how far it
is to each (`ops/hungsigns.py`, `ops/signplaces.py`). Where a sign comes from is theirs. From there on it is the same
thing, and is here once: the order, the list for whoever makes the signs, what the last order said of a sign, whether it
says the same now, and whether it is up.

A sign is a dict with `key`, `text` and `km` (its first line), `more` (the lines under it, each with `text` and `km`; left
out where there are none, as in every order before 2026-12-30), `direction`, `colour`, `back_text`, `routes`, `send_to`
and `why`, and `site`, `site_key`, `site_name` for where it stands. An order keeps them as they were, for good.
"""
from __future__ import annotations

from collections.abc import Callable

from psycopg.types.json import Jsonb

from stiflyt2 import seasons
from stiflyt2.ops import events, undo
from stiflyt2.ops.signs.common import km_text
from stiflyt2.refusals import Invalid, NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

MOST_LINES = 3          # a sign has no room for more
COLUMNS = (("antall", "Antall", 7), ("tekst", "Tekst på skiltet", 34), ("km", "Km", 7), ("pilretning", "Pilretning", 12),
           ("baksidetekst", "Baksidetekst", 36), ("skiltfarge", "Skiltfarge", 11), ("ruter", "Ruter", 14),
           ("sendes_til", "Sendes til (navn, adresse)", 30))
_SAYS = ("text", "km", "direction", "colour")       # what is on the wood: other than when it was ordered, it is another sign
_event = events.write


def lines(sign: dict) -> list[dict]:
    """What a sign says, line by line: a place, and how far it is there."""
    return [{"text": sign.get("text"), "km": sign.get("km")}, *(sign.get("more") or [])]


def verified(row: dict) -> dict | None:
    """When and by whom a post was verified: somebody has looked at where it stands, and its arrows are right from there."""
    return {"at": row["verified_at"], "by": row["verified_by"]} if row.get("verified_at") else None


def unsure(direction: str | None, *, by_hand: bool, verified: dict | None) -> bool:
    """Whether an arrow is worked out from a post nobody has verified. It may well point the wrong way: of the arrows held
    against signs that hang there, half did."""
    return direction in ("venstre", "høyre") and not by_hand and not verified


def as_ordered(sign: dict, before: dict | None, up: int | None, says: tuple[str, ...] = _SAYS) -> dict | None:
    """What is told of a sign that has been ordered: in which order, when and by whom, whether it says something else now
    (`changed`), and whether it is up (`up`: the order a person has said is up). None for one that never was: it hangs."""
    if not before:
        return None
    return {"order": before["order"], "at": before["at"], "by": before["by"],
            "changed": any(before.get(k) != sign.get(k) for k in says) or (before.get("more") or []) != (sign.get("more") or []),
            "up": up == before["order"]}


def ordered(conn) -> list[tuple[dict, dict]]:
    """Every sign of every order, the oldest order first, each with the order it is of."""
    return [({**row, "order": order["id"], "at": order["at"], "by": order["by"]}, order)
            for order in _rows(conn, "SELECT id, at, by, area, season, rows FROM ops.sign_order ORDER BY id") for row in order["rows"]]


def fit_to_make(signs: list[dict]) -> None:
    """Refuse an order of nothing, of a sign that does not say where to, and of one with more on it than it has room for."""
    if not signs:
        raise Invalid(tx("nothing to order: no sign is marked to be made. Choose the signs that are to be replaced "
                         "and add them to the order"))
    unnamed = [s for s in signs if any(not line["text"] or "?" in line["text"].split(" via ")[0] for line in lines(s))]
    if unnamed:
        raise Invalid(tx("{0} of the signs point to a place with no name. Name the place, give the sign a text, or "
                         "take the sign off the order", len(unnamed)))
    full = [s for s in signs if len(lines(s)) > MOST_LINES]
    if full:
        raise Invalid(tx("{0} of the signs have more than {1} lines: a sign has no room for that", len(full), MOST_LINES))


def take_out(conn, author, area: str, signs: list[dict], unmark: Callable[[list[dict]], None], *, note: str | None = None,
             season: str = seasons.SUMMER) -> dict:
    """Take out an order for these signs. What each says now is kept with it, and stays whatever is done after.
    `unmark` takes them off the list of what is to be made, where they are kept. It has then gone to whoever makes the
    signs: it is saved, and is not taken back."""
    fit_to_make(signs)
    order_id = conn.execute("""INSERT INTO ops.sign_order (by, area, season, note, rows) VALUES (%s, %s, %s, %s, %s)
                               RETURNING id""", (str(author), area, season, (note or "").strip() or None, Jsonb(signs))).fetchone()[0]
    unmark(signs)
    _event(conn, author, "order", str(order_id), "order.taken_out", {"signs": len(signs), "area": area})
    undo.stands(conn)
    undo.save(conn, author)     # and with it, what was decided up to now is saved
    return {"id": order_id, "signs": len(signs)}


def orders(conn, area: str | None = None, season: str | None = None) -> list[dict]:
    return _rows(conn, """SELECT id, at, by, area, season, note, jsonb_array_length(rows) AS signs FROM ops.sign_order
                          WHERE (%(a)s::text IS NULL OR area = lower(%(a)s)) AND (%(s)s::text IS NULL OR season = %(s)s)
                          ORDER BY id DESC""", {"a": area, "s": season})


def order(conn, order_id: int) -> dict:
    found = _rows(conn, "SELECT id, at, by, area, season, note, rows FROM ops.sign_order WHERE id = %(id)s", {"id": order_id})
    if not found:
        raise NotFound(tx("no such order"))
    return found[0]


def as_workbook(rows: list[dict], title: str) -> bytes:
    """The list for whoever makes the signs, in the form v1 gave it: one row per sign. A sign with more lines than one has
    them under each other in its cells, each distance beside its place."""
    from io import BytesIO

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = title[:31]
    for i, (_, heading, width) in enumerate(COLUMNS, start=1):
        cell = sheet.cell(row=1, column=i, value=heading)
        cell.fill, cell.font = PatternFill("solid", fgColor="1A3A5C"), Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        sheet.column_dimensions[get_column_letter(i)].width = width
    sheet.freeze_panes = "A2"
    for n, row in enumerate(rows, start=2):
        values = {"antall": 1, "tekst": "\n".join(line["text"] or "" for line in lines(row)), "km": "\n".join(km_text(line["km"]) for line in lines(row)), "pilretning": {"begge": "venstre og høyre", "ingen": "ingen (toppskilt)"}.get(row["direction"], row["direction"] or "") + (", tosidig" if row.get("two_sided") else ""),
                  "baksidetekst": row["back_text"] or "", "skiltfarge": row["colour"], "ruter": ", ".join(row["routes"]),
                  "sendes_til": row["send_to"] or ""}
        for i, (key, _, _) in enumerate(COLUMNS, start=1):
            cell = sheet.cell(row=n, column=i, value=values[key])
            cell.font = Font(name="Calibri", size=11)
            cell.alignment = (Alignment(horizontal="right", wrap_text=len(lines(row)) > 1, vertical="top" if len(lines(row)) > 1 else None)
                              if key in ("km", "antall")
                              else Alignment(wrap_text=True, vertical="top"))
    out = BytesIO()
    book.save(out)
    return out.getvalue()
