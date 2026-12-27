"""Orders: what an order for an area would hold, an order taken out and kept as it was, the orders there are,
and one as a workbook.
"""
from __future__ import annotations

from psycopg.types.json import Jsonb

from stiflyt2 import seasons
from stiflyt2.ops import undo
from stiflyt2.ops.signs.common import COLOURS, km_text, season_of
from stiflyt2.ops.signs.decided import (
    _bring_along,
    _event,
    _next_code,
    _same_post,
    _same_sign,
    _site_parts,
    _site_row,
)
from stiflyt2.ops.signs.worked import _key_parts, listing
from stiflyt2.refusals import Invalid, NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

COLUMNS = (("antall", "Antall", 7), ("tekst", "Tekst på skiltet", 34), ("km", "Km", 7), ("pilretning", "Pilretning", 12),
           ("baksidetekst", "Baksidetekst", 36), ("skiltfarge", "Skiltfarge", 11), ("ruter", "Ruter", 14),
           ("sendes_til", "Sendes til (navn, adresse)", 30))


def order_rows(conn, area: str, keys: list[str] | None = None, season: str = seasons.SUMMER) -> list[dict]:
    """What an order for an area would hold: one row per sign that is marked to be made, or per sign asked for.

    Not the signs of a site where a person has said there are to be none,
    nor a sign or a post that is taken out.
    """
    rows = []
    for site in listing(conn, area, season)["sites"]:
        if site["no_signs"]:
            continue
        send_to = "\n".join(filter(None, (site["send_to_name"], site["send_to_address"])))
        for post in site["posts"]:
            if post["taken_out"]:
                continue
            top = post["name_sign"]
            if top and (top["to_order"] if keys is None else top["key"] in keys):
                rows.append({"key": top["key"], "site": site["code"], "site_key": site["key"], "site_name": site["name"], "text": top["text"],
                             "km": None, "direction": None, "colour": COLOURS[0], "back_text": site["back_text"],
                             "routes": [], "send_to": send_to, "why": None})
            for sign in post["signs"]:
                if sign["taken_out"] or not (sign["to_order"] if keys is None else sign["key"] in keys):
                    continue
                rows.append({"key": sign["key"], "site": site["code"], "site_key": site["key"], "site_name": site["name"], "text": sign["text"],
                             "km": sign["km"], "direction": sign["direction"], "colour": sign["colour"],
                             "back_text": site["back_text"], "routes": sign["routes"], "send_to": send_to,
                             "why": sign["why"]})
    return rows


def take_out_order(conn, area: str, author, keys: list[str] | None = None, note: str | None = None,
                   season: str = seasons.SUMMER) -> dict:
    """Take out an order for the signs of a season that are marked to be made (or for those asked for). What each sign says
    now is kept with it, and stays whatever happens to the routes. The signs are then no longer marked."""
    _bring_along(conn, author)
    rows = order_rows(conn, area, keys, season)
    if not rows:
        raise Invalid(tx("nothing to order: no sign is marked to be made. Choose the signs that are to be replaced "
                        "and add them to the order"))
    unnamed = [r for r in rows if not r["text"] or "?" in r["text"].split(" via ")[0]]
    if unnamed:
        raise Invalid(tx("{0} of the signs point to a place with no name. Name the place, give the sign a text, or "
                        "take the sign off the order", len(unnamed)))
    codes: dict[str, str] = {}
    for row in rows:            # a site gets its code, like BRE-SS-0001, the first time a sign of it is ordered
        if not row["site"]:
            if row["site_key"] not in codes:
                _, at_type, at_id = _site_parts(row["site_key"])
                kept = _site_row(conn, season, at_type, at_id, area, author)
                codes[row["site_key"]] = kept["code"] or _next_code(conn, kept["area"])
                conn.execute("UPDATE ops.sign_site SET code = %s WHERE id = %s", (codes[row["site_key"]], kept["id"]))
            row["site"] = codes[row["site_key"]]
    order_id = conn.execute("""INSERT INTO ops.sign_order (by, area, season, note, rows) VALUES (%s, %s, %s, %s, %s)
                               RETURNING id""", (str(author), area.lower(), season, (note or "").strip() or None,
                                                 Jsonb(rows))).fetchone()[0]
    for row in rows:            # ordered: off the list of what is to be ordered
        if row["key"].endswith("|name"):
            node, no = season_of(row["key"])[1][:-len("|name")].split(":")
            _same_post(conn, season, node, int(no))
            conn.execute("UPDATE ops.sign_post SET name_to_order = false WHERE season = %s AND node_id = %s AND no = %s",
                         (season, node, int(no)))
        else:
            node, edge, to_type, to_id, apart = _key_parts(row["key"])
            _same_sign(conn, season, node, edge, to_type, to_id, apart)
            conn.execute("""UPDATE ops.sign SET to_order = false, why = NULL WHERE season = %s AND node_id = %s
                            AND first_edge = %s AND to_type = %s AND to_id = %s AND route = %s""", (season, node, edge, to_type, to_id, apart))
    _event(conn, author, "order", str(order_id), "order.taken_out", {"signs": len(rows), "area": area.lower()})
    undo.stands(conn)           # it has gone to whoever makes the signs
    undo.save(conn, author)     # and with it, what was decided up to now is saved
    return {"id": order_id, "signs": len(rows)}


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
    """The list for whoever makes the signs, in the form v1 gave it: one row per sign."""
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
        values = {"antall": 1, "tekst": row["text"], "km": km_text(row["km"]), "pilretning": row["direction"] or "",
                  "baksidetekst": row["back_text"] or "", "skiltfarge": row["colour"], "ruter": ", ".join(row["routes"]),
                  "sendes_til": row["send_to"] or ""}
        for i, (key, _, _) in enumerate(COLUMNS, start=1):
            cell = sheet.cell(row=n, column=i, value=values[key])
            cell.font = Font(name="Calibri", size=11)
            cell.alignment = (Alignment(horizontal="right") if key in ("km", "antall")
                              else Alignment(wrap_text=True, vertical="top"))
    out = BytesIO()
    book.save(out)
    return out.getvalue()
