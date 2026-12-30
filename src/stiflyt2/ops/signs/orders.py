"""Orders of the mountains' signs: what an order for an area would hold, and one taken out. The order itself, and the
list for whoever makes the signs, are the same for all signs (`made`).
"""
from __future__ import annotations

from stiflyt2 import seasons
from stiflyt2.ops.signs import made
from stiflyt2.ops.signs.common import COLOURS, season_of
from stiflyt2.ops.signs.decided import (
    _bring_along,
    _next_code,
    _same_post,
    _same_sign,
    _site_parts,
    _site_row,
)
from stiflyt2.ops.signs.made import order, orders
from stiflyt2.ops.signs.worked import _key_parts, listing

__all__ = ["order", "order_rows", "orders", "take_out_order"]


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
    made.fit_to_make(rows)
    codes: dict[str, str] = {}
    for row in rows:            # a site gets its code, like BRE-SS-0001, the first time a sign of it is ordered
        if not row["site"]:
            if row["site_key"] not in codes:
                _, at_type, at_id = _site_parts(row["site_key"])
                kept = _site_row(conn, season, at_type, at_id, area, author)
                codes[row["site_key"]] = kept["code"] or _next_code(conn, kept["area"])
                conn.execute("UPDATE ops.sign_site SET code = %s WHERE id = %s", (codes[row["site_key"]], kept["id"]))
            row["site"] = codes[row["site_key"]]
    return made.take_out(conn, author, area.lower(), rows, lambda rows: _unmark(conn, season, rows), note=note, season=season)


def _unmark(conn, season: str, rows: list[dict]) -> None:
    """Ordered: off the list of what is to be ordered."""
    for row in rows:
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
