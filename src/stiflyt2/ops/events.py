"""What is done in operations is told as an event (`ops.event`): who did it and how they came in (a page, an
assistant, a script), what it was about, and what was said. The one way to write one (F2 of the review)."""
from __future__ import annotations

from psycopg.types.json import Jsonb


def write(conn, author, subject: str, subject_id: str, type_: str, payload: dict) -> None:
    conn.execute("""INSERT INTO ops.event (who, through, subject, subject_id, type, payload)
                    VALUES (%s, %s, %s, %s, %s, %s)""",
                 (str(author), getattr(author, "through", "viewer"), subject, subject_id, type_, Jsonb(payload)))


def about(subject: str):
    """A writer of events about one kind of thing: `about("photo")(conn, author, photo_id, type_, payload)`."""
    def writing(conn, author, subject_id: str, type_: str, payload: dict) -> None:
        write(conn, author, subject, subject_id, type_, payload)
    return writing
