"""What was decided about a sign, a post or a site that is no longer there, once the routes were mended: what
it said, in words; listed, forgotten, or said to be about the sign it is about now.
"""
from __future__ import annotations

import uuid

from stiflyt2 import seasons
from stiflyt2.ops.signs.common import NO_SIGNS, km_text, season_of, shown_km
from stiflyt2.ops.signs.decided import _bring_along, _event
from stiflyt2.ops.signs.sites import _nearby
from stiflyt2.ops.signs.worked import _key_parts, _worked_out, listing
from stiflyt2.refusals import Conflict, Invalid, NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows


def _decided(kind: str, row: dict) -> list[str]:
    """What a kept row says, in words. Nothing, when it only stands for what is worked out anyway."""
    if kind == "sign":
        said = [tx("arrow {0}", row["direction"]) if row["direction"] else "", tx("colour {0}", row["colour"]) if row["colour"] else "",
                tx("says “{0}”", row["text"]) if row["text"] else "",
                tx("{0} km by hand", km_text(shown_km(row["distance_m"], 1.0))) if row["distance_m"] is not None else "",
                tx("hangs on post {0}", row["post_no"]) if row["post_no"] else "", tx("taken out") if row["taken_out"] else "",
                (tx("on the order ({0})", row["why"]) if row["why"] else tx("on the order")) if row["to_order"] else "",
                tx("said to be up, from order {0}", row["up_order"]) if row["up_order"] else "",
                tx("a destination added by hand") if row["added"] else ""]
    elif kind == "post":
        said = [tx("placed by hand") if row["x"] is not None else "", tx("taken out") if row["taken_out"] else "",
                tx("a further post") if row["no"] > 1 else "",
                (tx("carries a name sign that says “{0}”", row["name_text"]) if row["name_text"] else tx("carries a name sign"))
                if row["name_sign"] else "",
                tx("its name sign on the order") if row["name_to_order"] else ""]
    else:
        said = [tx("code {0}", row["code"]) if row["code"] else "", tx("called “{0}”", row["name"]) if row["name"] else "",
                tx("said to have no signs") if row["status"] == NO_SIGNS else "",
                tx("a text for the back of its signs") if row["back_text"] else "",
                tx("somebody the signs are sent to") if row["send_to_name"] or row["send_to_address"] else ""]
    return [word for word in said if word]


def adrift(conn, season: str | None = None) -> list[dict]:
    """What has been decided about a sign, a post or a sign site that is no longer there to decide about.

    A decision is kept and followed while the routes are mended (`_said`).
    It is adrift when what it was about is gone and nothing came instead,
    or when the routes no longer give such a sign: a hut made on the way,
    so that the sign now points to the hut; a route that no longer passes.
    Nothing is done about it by itself. Each says what it said, where it
    was, why it is adrift, and, for a sign, which signs at the same junction
    it could be moved to (`moves`): those nothing is decided about yet,
    the ones to the same place first. Of one season's signs, or of both.
    """
    return [entry for of in ([season] if season else seasons.SEASONS) for entry in _adrift_in(conn, of)]


def _adrift_in(conn, season: str) -> list[dict]:
    worked_out, said, found = _worked_out(conn, None, season)
    loose = [*said["adrift"]]
    for kind in ("sign", "post", "site"):
        loose += [{"kind": kind, "row": row,
                   "why": {"sign": tx("the routes no longer give a sign from there to there"),
                           "post": tx("no post stands at that junction any more"),
                           "site": tx("there is no sign site there any more")}[kind]}
                  for row in said[f"{kind}s"].values() if row["id"] not in found]
    loose = [item for item in loose if _decided(item["kind"], item["row"])]
    if not loose:
        return []
    # Where each was, and what it pointed to: the junction and the place are kept, also when they are no longer in use.
    junction = {str(i["row"].get("node_id") or i["row"].get("at_id")) for i in loose}
    where = {n["id"]: n for n in _rows(conn, """
        SELECT n.id::text AS id, ST_X(ST_Transform(n.geom, 4326)) AS lon, ST_Y(ST_Transform(n.geom, 4326)) AS lat,
               ST_X(n.geom) AS x, ST_Y(n.geom) AS y,
               (SELECT p.name FROM core.place p WHERE p.id = n.place_id) AS name
        FROM (SELECT id, geom, place_id FROM core.node WHERE id = ANY(%(ids)s::uuid[])
              UNION ALL SELECT id, geom, NULL FROM ops.sign_point WHERE id = ANY(%(ids)s::uuid[])
              UNION ALL SELECT id, geom, id FROM core.place WHERE id = ANY(%(ids)s::uuid[])) n""",
        {"ids": list(junction)})}
    named = dict(conn.execute("SELECT id::text, name FROM core.place WHERE id = ANY(%s::uuid[])",
                              ([str(i["row"]["to_id"]) for i in loose if i["kind"] == "sign"],)).fetchall())
    nameless = [n for n in where.values() if not n["name"]]      # a junction that is no place: what it lies by
    for n, near in zip(nameless, _nearby(conn, [(n["x"], n["y"]) for n in nameless]), strict=True):
        n["name"] = tx("a junction by {0}", near["name"]) if near else tx("a junction with no name")
    free: dict[str, list[dict]] = {}       # the signs at each junction that nothing is decided about yet
    for site in worked_out["sites"]:
        for post in site["posts"]:
            for sign in post["signs"]:
                if not sign["by_hand"] and not sign["to_order"] and not sign["taken_out"] and not sign["ordered"] and not sign["added"]:
                    free.setdefault(season_of(sign["key"])[1].split("|")[0], []).append(
                        {"key": sign["key"], "text": sign["text"], "km": sign["km"], "to": sign["to"]["id"], "site": site["key"]})
    out = []
    for item in loose:
        kind, row = item["kind"], item["row"]
        at = where.get(str(row.get("node_id") or row.get("at_id"))) or {}
        entry = {"id": str(row["id"]), "kind": kind, "season": season, "why": item["why"], "said": _decided(kind, row),
                 "at": at.get("name"), "lon": at.get("lon"), "lat": at.get("lat"),
                 "last_said": row["updated_at"], "by": row.get("updated_by"), "to": None, "moves": []}
        if kind == "sign":
            entry["to"] = row["text"] or named.get(str(row["to_id"])) or tx("where a route ends")
            here = free.get(str(row["node_id"]), [])
            entry["moves"] = [{k: m[k] for k in ("key", "text", "km", "site")}
                              for m in sorted(here, key=lambda m: (m["to"] != str(row["to_id"]), m["text"] or ""))][:8]
        out.append(entry)
    return sorted(out, key=lambda e: (e["kind"] != "sign", e["at"] or "", e["id"]))


def _adrift_row(conn, some_id: str) -> dict:
    try:
        some_id = str(uuid.UUID(str(some_id)))
    except ValueError:
        raise NotFound(tx("nothing adrift is called that")) from None
    found = [entry for entry in adrift(conn) if entry["id"] == some_id]
    if not found:
        raise NotFound(tx("that is not adrift: it finds what it is about, or it is forgotten already"))
    return found[0]


def forget(conn, some_id: str, author) -> dict:
    """Forget what was decided about a sign, a post or a sign site that is no longer there. Only what is
    adrift can be forgotten this way; it can be taken back with undo."""
    _bring_along(conn, author)
    entry = _adrift_row(conn, some_id)
    table = {"sign": "sign", "post": "sign_post", "site": "sign_site"}[entry["kind"]]
    conn.execute(f"DELETE FROM ops.{table} WHERE id = %s", (entry["id"],))
    _event(conn, author, entry["kind"], entry["id"], f"{entry['kind']}.forgotten",
           {"said": entry["said"], "at": entry["at"], "to": entry["to"], "why": entry["why"]})
    return entry


def move(conn, some_id: str, key: str, author) -> dict:
    """Say which sign a decision that is adrift is about now: what was decided is then that sign's.
    Only to a sign nothing is decided about yet."""
    _bring_along(conn, author)
    entry = _adrift_row(conn, some_id)
    if entry["kind"] != "sign":
        raise Invalid(tx("only what was decided about a sign can be moved to another sign"))
    node, edge, to_type, to_id, apart = _key_parts(key)
    listed = {sign["key"]: sign for site in listing(conn, season=entry["season"])["sites"] for post in site["posts"] for sign in post["signs"]}
    if key not in listed:
        raise NotFound(tx("no such sign"))
    if conn.execute("""SELECT 1 FROM ops.sign WHERE season = %s AND node_id = %s AND first_edge = %s AND to_type = %s
                       AND to_id = %s AND route = %s""", (entry["season"], node, edge, to_type, to_id, apart)).fetchone():
        raise Conflict(tx("something is decided about that sign already: change it there, and forget this"))
    conn.execute("""UPDATE ops.sign SET node_id = %s, first_edge = %s, to_type = %s, to_id = %s, route = %s,
                        added = false, updated_at = now(), updated_by = %s WHERE id = %s""",
                 (node, edge, to_type, to_id, apart, str(author), entry["id"]))
    _event(conn, author, "sign", key, "sign.moved", {"said": entry["said"], "was_to": entry["to"], "was_at": entry["at"]})
    return {"key": key, "text": listed[key]["text"]}
