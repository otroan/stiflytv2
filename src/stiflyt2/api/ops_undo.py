"""Taking back one's own latest decision in operations, over HTTP (F6 of the review): the same pair of endpoints
under each part's address (signs, issues, reports, tracks, winter), each letting in whom its part lets in. They take
back the same thing, one's latest decision in operations, in whichever part it was made (`ops/undo.py`).

Registered where the part's own endpoints are, before any address of the part that takes an id (`/{id}` would
otherwise answer for `/undo`). With no `from __future__ import annotations`: the one asking is a type made here,
in `register`, which FastAPI reads as it stands."""
from typing import Annotated, Any

from fastapi import Depends, FastAPI
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from stiflyt2.ops import undo


class Undo(BaseModel):
    txid: int | None = None     # the decision meant: refused when it is not the latest any more


def register(app: FastAPI, prefix: str, who, read: ConnectionPool, write: ConnectionPool) -> None:
    """`who`: the part's dependency for the one asking (its feature, or the operations role for the signs)."""
    Who = Annotated[Any, Depends(who)]

    @app.get(f"{prefix}/undo")
    def would_undo(author: Who) -> dict:
        """What an undo would take back: your own latest decision in operations, in whichever part."""
        with read.connection() as conn:
            return {"last": undo.last(conn, author)}

    @app.post(f"{prefix}/undo")
    def take_back(author: Who, body: Undo | None = None) -> dict:
        """Take your latest decision in operations back. An order for signs that has been taken out stands."""
        with write.connection() as conn:
            return undo.undo(conn, author, body.txid if body else None)
