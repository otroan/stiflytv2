"""Take back what was last decided in operations: your own latest, whatever it was (ADR-004).

Every change to what operations keeps leaves the rows as they were in
`ops.undo_log` (import migration 0014), grouped by the transaction that made
it: one request is one action, whether it moved a post or put forty signs on
the order. Undo puts the rows of an action back, newest first, and can be
repeated to go further back.

Whose latest: the one who asks, made the way they ask. Undo in the page takes
back what that person did in the page; an assistant acting as the same person
takes back what the assistant did. What others have done since stays; where
it is about the same sign, post, site or issue, taking the earlier back would lose
it, and nothing is done.

An order that has been taken out stands: it has gone to whoever makes the
signs. What was decided before it about the signs it holds stands with it.
The events are never taken away: they show the change and that it was undone.

What a person has decided in the page since they last saved is their item of
work (import migration 0015), as with the routes: `save` says it stays,
`discard` takes all of it back. Taking out an order saves. A script and an
assistant have none: what they decide is saved as it is made.
"""
from __future__ import annotations

import json

from stiflyt2.ops import events
from stiflyt2.refusals import Conflict
from stiflyt2.say import later, many, speaking, tx
from stiflyt2.sql import rows as _rows

# What an action is called, by the first kind of event it left.
_WHAT = {
    "site.changed": later("what was said of a sign site"),
    "site.put": later("a sign site put on a route"),
    "site.taken_away": later("a sign site taken away"),
    "site.forgotten": later("what was kept about a sign site that is gone, forgotten"),
    "post.moved": later("a post moved"),
    "post.verified": later("a post verified"),
    "post.not_verified": later("a post said not to be verified after all"),
    "post.put_back": later("a post put back where it is assumed to stand"),
    "post.taken_out": later("a post taken out"),
    "post.back_in": later("a post put back"),
    "post.name_sign": later("a name sign on a post"),
    "post.arrows_right": later("the arrows of a post said to be right"),
    "post.forgotten": later("what was kept about a post that is gone, forgotten"),
    "sign.changed": later("what was said of a sign"),
    "sign.added": later("a destination added to a post"),
    "sign.up": later("a sign said to be up"),
    "sign.not_up": later("a sign said not to be up after all"),
    "sign.moved": later("a decision moved to the sign it is about now"),
    "sign.forgotten": later("what was decided about a sign that is gone, forgotten"),
    "entry.reported": later("an issue reported"),
    "entry.changed": later("what was said of an issue"),
    "entry.taken_away": later("an issue taken away"),
    "photo.added": later("a photo added"),
    "photo.changed": later("what was said of a photo"),
    "photo.taken_away": later("a photo taken away"),
    "track.added": later("a track added"),
    "track.changed": later("what was said of a track"),
    "track.cut": later("a part cut out of a track"),
    "track.put_back": later("a part put back in a track"),
    "track.taken_away": later("a track taken away"),
    "report.added": later("a report added"),
    "report.changed": later("what was said in a report"),
    "report.taken_away": later("a report taken away"),
    "report.file_added": later("a file added to a report"),
    "report.file_removed": later("a file taken off a report"),
    "area.route_added": later("a route added to an area"),
    "area.route_taken_out": later("a route taken out of an area"),
    "hut.said": later("what was said of a hut"),
    "trail.local": later("trails said to be local"),
    "trail.near": later("trails said to be near routes"),
    "trail.not_ours": later("trails said not to be ours"),
    "trail.open": later("trails put back on the list of those without a number"),
    "sign_place.kept": later("what was said of a place that signs point to"),
    "sign_place.dropped": later("a place that signs point to, taken off the list"),
    "net_site.made": later("a sign place made"),
    "net_site.changed": later("what was said of a sign place"),
    "net_site.dropped": later("a sign place taken away"),
    "net_site.taken_over": later("a sign place taken over from the sign database"),
    "net_sign.made": later("a sign made"),
    "net_sign.changed": later("what was said of a sign"),
    "net_sign.to_order": later("a sign put on the order, or taken off it"),
    "net_sign.dropped": later("a sign taken away"),
    "net_sign.up": later("a sign said to be up"),
    "net_sign.not_up": later("a sign said not to be up after all"),
    "winter.said": later("when a winter route is staked and open"),
    "winter.track_tied": later("a track tied to a winter route as its staking"),
    "winter.track_untied": later("a track untied from a winter route"),
}


def _whose(author) -> dict:
    return {"who": str(author), "how": getattr(author, "through", "viewer")}


def _describe(conn, txid: int) -> str:
    done = _rows(conn, """SELECT type, payload FROM ops.event
                            WHERE txid = %(t)s AND type NOT LIKE '%%.followed' ORDER BY seq""", {"t": txid})
    if not done:
        return tx("a change")
    first = done[0]
    on_order = [e for e in done if e["type"] in ("sign.changed", "post.name_sign") and "to_order" in e["payload"]]
    if on_order and len(on_order) == len(done):
        n = len(on_order)
        signs = many(n, "sign", "signs")
        return tx("{0} put on the order", signs) if on_order[0]["payload"]["to_order"] else tx("{0} taken off the order", signs)
    what = tx(_WHAT.get(first["type"], first["type"]))
    same = sum(1 for e in done if e["type"] == first["type"])
    return what if same == 1 else tx("{0}, {1} times over", what, same)


def last(conn, author) -> dict | None:
    """The latest action of the one who asks that has not been undone: what an undo would take back."""
    found = _rows(conn, """
        SELECT u.txid, min(u.at) AS at, count(*)::int AS rows, bool_or(u.stands) AS stands
        FROM ops.undo_log u
        WHERE u.undone_at IS NULL AND EXISTS (
            SELECT 1 FROM ops.event e WHERE e.txid = u.txid AND e.who = %(who)s AND e.through = %(how)s)
        GROUP BY u.txid ORDER BY u.txid DESC LIMIT 1""", _whose(author))
    if not found or found[0]["stands"]:
        return None             # nothing of theirs, or an order was taken out last: that stands
    latest = found[0]
    after = _rows(conn, """
        SELECT l.txid FROM ops.undo_log l JOIN ops.undo_log mine ON mine.tbl = l.tbl AND mine.key = l.key
        WHERE mine.txid = %(t)s AND l.txid > %(t)s AND l.undone_at IS NULL ORDER BY l.txid LIMIT 1""",
        {"t": latest["txid"]})
    return {"txid": latest["txid"], "at": latest["at"], "what": _describe(conn, latest["txid"]),
            "in_the_way": _describe(conn, after[0]["txid"]) if after else None}


def undo(conn, author, txid: int | None = None) -> dict:
    """Take the latest action of the one who asks back. Given a txid, only if that is it."""
    latest = last(conn, author)
    if not latest:
        raise Conflict(tx("there is nothing of yours to undo here"))
    if txid is not None and txid != latest["txid"]:
        raise Conflict(tx("something else has been decided since: look again at what would be undone"))
    if latest["in_the_way"]:
        raise Conflict(tx("{0} came after, and is about the same thing: it would be lost", latest['in_the_way']))
    rows = _rows(conn, """SELECT id, tbl, op, key::text AS key, old FROM ops.undo_log
                          WHERE txid = %(t)s AND undone_at IS NULL ORDER BY id DESC FOR UPDATE""",
                 {"t": latest["txid"]})
    conn.execute("SELECT set_config('stiflyt2.undoing', 'on', true)")
    columns: dict[str, str] = {}
    for row in rows:
        table = row["tbl"]
        if table not in columns:
            columns[table] = ", ".join(c for (c,) in conn.execute(
                """SELECT column_name FROM information_schema.columns
                   WHERE table_schema = 'ops' AND table_name = %s ORDER BY ordinal_position""", (table,)))
        if row["op"] == "I":
            conn.execute(f"DELETE FROM ops.{table} WHERE id = %s", (row["key"],))
        elif row["op"] == "U":
            conn.execute(
                f"""UPDATE ops.{table} t SET ({columns[table]}) =
                        (SELECT {columns[table]} FROM jsonb_populate_record(NULL::ops.{table}, %(old)s::jsonb))
                    WHERE t.id = %(id)s""", {"old": json.dumps(row["old"]), "id": row["key"]})
        else:
            conn.execute(f"INSERT INTO ops.{table} SELECT * FROM jsonb_populate_record(NULL::ops.{table}, %(old)s::jsonb)",
                         {"old": json.dumps(row["old"])})
    conn.execute("UPDATE ops.undo_log SET undone_at = now() WHERE txid = %s", (latest["txid"],))
    conn.execute("SELECT set_config('stiflyt2.undoing', 'off', true)")
    with speaking("en"):       # what is kept is in the code's language, whoever asked
        kept = _describe(conn, latest["txid"])
    events.write(conn, author, "action", str(latest["txid"]), "undone", {"what": kept})
    return {"undone": latest["what"], "next": last(conn, author)}


def item(conn, author) -> dict:
    """What the one who asks has decided since they last saved, and stands: their item of work, newest first.

    Usually about one sign site. With what stands in the way of discarding it
    as a whole: a later decision of somebody else's about the same sign, post
    or site.
    """
    mine = _whose(author)
    if mine["how"] != "viewer":     # only a person in the page has one: a script's and an assistant's are saved as made
        return {"changes": [], "in_the_way": None}
    mark = conn.execute("SELECT txid FROM ops.saved WHERE who = %(who)s AND through = %(how)s", mine).fetchone()
    changes = _rows(conn, """
        SELECT u.txid, min(u.at) AS at FROM ops.undo_log u
        WHERE u.undone_at IS NULL AND NOT u.stands AND u.txid > %(mark)s AND EXISTS (
            SELECT 1 FROM ops.event e WHERE e.txid = u.txid AND e.who = %(who)s AND e.through = %(how)s)
        GROUP BY u.txid ORDER BY u.txid DESC LIMIT 100""", {**mine, "mark": mark[0] if mark else 0})
    for c in changes:
        c["what"] = _describe(conn, c["txid"])
    txids = [c["txid"] for c in changes]
    late = _rows(conn, """
        SELECT l.txid FROM ops.undo_log l JOIN ops.undo_log mine ON mine.tbl = l.tbl AND mine.key = l.key
        WHERE mine.txid = ANY(%(t)s) AND l.txid > mine.txid AND l.undone_at IS NULL AND l.txid <> ALL(%(t)s)
        ORDER BY l.txid DESC LIMIT 1""", {"t": txids}) if txids else []
    return {"changes": changes, "in_the_way": _describe(conn, late[0]["txid"]) if late else None}


def save(conn, author) -> dict:
    """Say that what was decided since the last save is to stay: the item of work is done, and the next begins."""
    n = len(item(conn, author)["changes"])
    conn.execute("""INSERT INTO ops.saved (who, through, txid) VALUES (%(who)s, %(how)s, txid_current())
                    ON CONFLICT (who, through) DO UPDATE SET txid = EXCLUDED.txid, at = now()""", _whose(author))
    return {"saved": n}


def discard(conn, author) -> dict:
    """Take back all that was decided since the last save, in one go, newest first."""
    now = item(conn, author)
    if not now["changes"]:
        raise Conflict(tx("there is nothing that is not saved"))
    if now["in_the_way"]:
        raise Conflict(tx("{0} came after, and is about the same thing: it cannot be discarded as a whole", now['in_the_way']))
    told = [undo(conn, author, c["txid"])["undone"] for c in now["changes"]]
    return {"undone": told, "next": last(conn, author)}


def kept_as_made(conn, author, act):
    """Do it, and save it as made when nothing else of the person's waits to be saved or discarded: an issue or a
    photo said in a form, not a decision among others at a sign site. Undo still takes it back."""
    waiting = bool(item(conn, author)["changes"])
    done = act()
    if not waiting:
        save(conn, author)
    return done


def stands(conn) -> None:
    """What this transaction has done is not to be taken back: an order has gone out."""
    conn.execute("UPDATE ops.undo_log SET stands = true WHERE txid = txid_current()")
