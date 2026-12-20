"""What the modules ask of the database in the same way, in one place (F1 of the review of 2026-12).

`rows` was written out anew in 31 modules, `is_uuid` in four.
"""
from __future__ import annotations

import uuid

from psycopg.rows import dict_row


def rows(conn, sql: str, params=None) -> list[dict]:
    """What a question gives, each row as a dict by column name. Without `params`, `%%` in it is still a `%`."""
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, {} if params is None else params).fetchall()


def is_uuid(some) -> bool:
    """Whether something is a UUID, as an id asked for in an address must be before the database is asked."""
    try:
        uuid.UUID(str(some))
        return True
    except ValueError:
        return False
