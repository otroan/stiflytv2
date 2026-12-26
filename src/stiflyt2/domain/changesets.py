"""Who changes the routes and places, and in which changeset (d0017, d0020): a person at the map works in an item of
work of their own until they save it; a script and an assistant have what they change saved as it is made. Every
change of the domain is recorded under its changeset, with whose it is and how it came in.

Here since F7 of the review; it was `domain.places`', where it was first needed."""
from __future__ import annotations

from datetime import date

from stiflyt2.sql import rows as _rows

# The author of places made by default. A place it made stays "not reviewed"
# until a person confirms or changes it.
AUTOMATIC = "Stiflyt (automatic)"
PAGE = "viewer"      # the way in that has an item of work: a person at the map


def current_changeset(conn, author: str) -> str:
    """The changeset a change of the author's goes in, for the way they came in.

    For a person at the map it is their item of work (d0017): what they have
    changed since they last saved, opened now if there is none. A script and
    an assistant have none: nobody presses Save for them, and what they
    change is saved as it is made, in a changeset of its own for each
    request, closed from the start (d0020). Each has its own undo all the
    same.
    """
    # For the undo log and the history: whose change this is, and how it came in (the map, an assistant).
    through = getattr(author, "through", "") or ""
    conn.execute("SELECT set_config('stiflyt2.author', %s, true), set_config('stiflyt2.through', %s, true)",
                 (str(author), through))
    if through != PAGE:
        # The one made earlier in this request, if any: now() is when the transaction began.
        row = conn.execute(
            """SELECT id FROM core.changeset WHERE author = %s AND coalesce(through, '') = %s AND created_at = now()
               ORDER BY id LIMIT 1""", (str(author), through)).fetchone()
        return str(row[0] if row else conn.execute(
            """INSERT INTO core.changeset (title, author, through, state, closed_at)
               VALUES (%s, %s, nullif(%s, ''), 'closed', now()) RETURNING id""",
            (f"Changes {date.today().isoformat()}", str(author), through)).fetchone()[0])
    row = conn.execute(
        """SELECT id FROM core.changeset WHERE author = %s AND coalesce(through, '') = %s AND state = 'open'
           ORDER BY created_at DESC LIMIT 1""", (str(author), through)).fetchone()
    if row:
        return str(row[0])
    return str(conn.execute(
        "INSERT INTO core.changeset (title, author, through) VALUES (%s, %s, nullif(%s, '')) RETURNING id",
        (f"Changes {date.today().isoformat()}", str(author), through)).fetchone()[0])


def changeset_status(conn, author: str, through: str | None = None) -> dict | None:
    """The open changeset of an author for one way in (as `current_changeset` finds it), with how much is in it."""
    found = _rows(conn, """
        SELECT c.id, c.title, c.created_at,
               (SELECT count(*) FROM history.event e WHERE e.changeset_id = c.id)::int AS changes
        FROM core.changeset c WHERE c.author = %(a)s AND coalesce(c.through, '') = %(t)s AND c.state = 'open'
        ORDER BY c.created_at DESC LIMIT 1""",
        {"a": str(author), "t": through if through is not None else getattr(author, "through", "") or ""})
    return found[0] if found else None


def close_changeset(conn, author: str) -> None:
    conn.execute("""UPDATE core.changeset SET state = 'closed', closed_at = now()
                    WHERE author = %s AND state = 'open'""", (author,))
