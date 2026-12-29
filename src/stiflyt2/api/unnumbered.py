"""DNT's trails without a route number, over HTTP (`stiflyt2.ops.unnumbered`): all of it for one with the feature
`unnumbered`."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Query
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from stiflyt2.api import auth, kept
from stiflyt2.api.params import AreaOrAll
from stiflyt2.ops import undo, unnumbered

V1 = "/api/v1/unnumbered"
May = Annotated[auth.Author, Depends(auth.may("unnumbered"))]


class Said(BaseModel):
    segments: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(
        min_length=1, max_length=unnumbered.MOST, description="Turrutebasen's segments, by their ids")
    kind: Literal["near", "not_ours"] | None = Field(description="near: a near route, DNT's with no number; not_ours; "
                                                                 "null: take back what was said")


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    @app.get(V1)
    def listed(_: May, area: AreaOrAll = None,
               association: Annotated[str | None, Query(max_length=200)] = None) -> dict:
        """The trails that Turrutebasen has as DNT's under no route number and that none of our routes runs over, of
        an area or of an association: those that reach a hut first. The near routes, and what is not ours, apart."""
        with read.connection() as conn:
            return kept.answer(conn, "unnumbered", (area and area.lower(), association),
                               lambda: unnumbered.listed(conn, area, association))

    @app.get(f"{V1}/associations")
    def associations(_: May) -> dict:
        """How far these trails go by association, in all and outside every area; and the maintainers Turrutebasen
        names that are not on DNT's list of its associations."""
        with read.connection() as conn:
            return kept.answer(conn, "unnumbered-associations", (), lambda: unnumbered.by_association(conn))

    @app.put(f"{V1}/said")
    def say(body: Said, author: May) -> dict:
        """Say what trails without a route number are: near routes, or not ours; or take it back."""
        with write.connection() as conn:
            return undo.kept_as_made(conn, author, lambda: unnumbered.say(conn, author, body.segments, body.kind))
