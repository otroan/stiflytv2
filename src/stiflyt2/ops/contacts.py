"""Who looks after a route, and who to ask there.

The first is for everybody signed in: which of DNT's associations a maintainer's name is, however Turrutebasen spells
it, with its page on dnt.no and the address it has for everybody (`directory`).

The second is the feature `contacts`: a person in an association, for all of it or for one area, with an e-mail
address, a telephone number and a note, written down by those who work with them. It is about people, so it is kept
apart: shown only to those with the feature, in no list or data set others get, not in the undo log, and told of as an
event without what it said. What is taken out is gone, but for the backups of the days before.
"""
from __future__ import annotations

import re

from stiflyt2 import features, scope
from stiflyt2.domain import association_pages, associations
from stiflyt2.ops import events
from stiflyt2.refusals import Invalid, NotFound
from stiflyt2.say import tx
from stiflyt2.sql import rows as _rows

features.feature("contacts", "see and change who to ask in each association: names, e-mail addresses and telephone numbers",
                 "ask the route responsible for the feature `contacts`")

_event = events.about("contact")
_FIELDS = "id::text, association, area, name, email, phone, note, said_at, said_by"


def directory(conn) -> dict:
    """DNT's associations with their pages and addresses, and which of them each maintainer's name is, as routes and
    Turrutebasen spell them (`names`)."""
    known = [{"name": n, "parent": associations.PARENT.get(n), "page": association_pages.ROOT + page, "email": email}
             for n, (page, email) in sorted(association_pages.PAGES.items())]
    # Turrutebasen's spellings are told with the index; only what the routes alone say is worked out here (it is slow).
    names = dict(conn.execute("SELECT name, association FROM source_index.maintainer").fetchall())
    ours = {m for (m,) in conn.execute("""SELECT DISTINCT m FROM core.route, unnest(maintainers) m
                                          UNION SELECT DISTINCT m FROM core.route_leg, unnest(maintainers) m""") if m}
    names |= dict(conn.execute(f"SELECT m, ({associations.names_sql()})[{associations.sql('m')}] FROM unnest(%s::text[]) m",
                               (sorted(ours - names.keys()),)).fetchall())
    return {"associations": known, "names": {m: a for m, a in names.items() if a}}


def listed(conn) -> list[dict]:
    """Everybody written down, by association; those for all of it before those for one area."""
    return _rows(conn, f"SELECT {_FIELDS} FROM ops.association_contact ORDER BY association, area NULLS FIRST, name")


def _said(association: str, area: str | None, name: str, email: str | None, phone: str | None, note: str | None) -> dict:
    """What is to be written down, tidied; refused where it cannot be right."""
    tidy = {k: " ".join(v.split()) or None if v else None
            for k, v in (("name", name), ("email", email), ("phone", phone), ("note", note))}
    if association not in association_pages.PAGES:
        raise Invalid(tx("{0} is not one of DNT's associations", association))
    if not tidy["name"]:
        raise Invalid(tx("a contact needs a name"))
    if tidy["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", tidy["email"]):
        raise Invalid(tx("that is not an e-mail address"))
    if tidy["phone"] and not re.fullmatch(r"\+?[\d ]{5,20}", tidy["phone"]):
        raise Invalid(tx("that is not a telephone number"))
    return {**tidy, "association": association, "area": area.lower() if area else None}


def _may(association: str, area: str | None) -> None:
    """Refuse one whose changes are limited to some areas, or some associations, what is outside them."""
    person = scope.CURRENT.get()
    if person is None or not getattr(person, "limited", False):
        return
    theirs = person.may_maintainers is None or scope.association(association) in {scope.association(m) for m in person.may_maintainers}
    if not theirs or (person.may_areas is not None and area not in person.may_areas):
        raise scope.OutOfScope(tx("you may write down contacts only for {0}", scope.described(person)))


def _one(conn, contact_id: str) -> dict:
    found = _rows(conn, f"SELECT {_FIELDS} FROM ops.association_contact WHERE id = %s FOR UPDATE", (contact_id,))
    if not found:
        raise NotFound(tx("no such contact"))
    return found[0]


def add(conn, author, association: str, name: str, area: str | None = None, email: str | None = None,
        phone: str | None = None, note: str | None = None) -> dict:
    """Write down somebody to ask in an association, for all of it or for one area."""
    said = _said(association, area, name, email, phone, note)
    _may(said["association"], said["area"])
    made = conn.execute("""INSERT INTO ops.association_contact (association, area, name, email, phone, note, said_by)
                           VALUES (%(association)s, %(area)s, %(name)s, %(email)s, %(phone)s, %(note)s, %(who)s)
                           RETURNING id::text""", {**said, "who": str(author)}).fetchone()[0]
    _event(conn, author, made, "contact.added", {"association": said["association"], "area": said["area"]})
    return _one(conn, made)


def change(conn, author, contact_id: str, association: str, name: str, area: str | None = None, email: str | None = None,
           phone: str | None = None, note: str | None = None) -> dict:
    """Say anew what is written down of somebody: all of it, as `add`."""
    was = _one(conn, contact_id)
    said = _said(association, area, name, email, phone, note)
    _may(was["association"], was["area"])
    _may(said["association"], said["area"])
    conn.execute("""UPDATE ops.association_contact SET association = %(association)s, area = %(area)s, name = %(name)s,
                        email = %(email)s, phone = %(phone)s, note = %(note)s, said_at = now(), said_by = %(who)s
                    WHERE id = %(id)s""", {**said, "who": str(author), "id": contact_id})
    _event(conn, author, contact_id, "contact.changed", {"association": said["association"], "area": said["area"]})
    return _one(conn, contact_id)


def remove(conn, author, contact_id: str) -> None:
    """Take somebody out: nothing of what was written down is kept."""
    was = _one(conn, contact_id)
    _may(was["association"], was["area"])
    conn.execute("DELETE FROM ops.association_contact WHERE id = %s", (contact_id,))
    _event(conn, author, contact_id, "contact.removed", {"association": was["association"], "area": was["area"]})
